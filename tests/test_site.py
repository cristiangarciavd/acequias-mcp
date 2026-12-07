"""Checks on the player rulebook site under site/ (#195)."""

import re
from pathlib import Path

import pytest

from acequias.config import Mode, PieceKind, preset
from acequias.setup import bag_counts

SITE = Path(__file__).resolve().parent.parent / "site"
PAGES = {
    "reglas": ("es", "acequias-reglas.pdf"),
    "rules": ("en", "acequias-rules.pdf"),
}


def _page(name):
    return (SITE / name / "index.html").read_text(encoding="utf-8")


def _ids(html):
    return re.findall(r'\bid="([^"]+)"', html)


def test_rulebooks_share_the_same_ids_in_the_same_order():
    es, en = _ids(_page("reglas")), _ids(_page("rules"))
    assert es == en
    for section in ("history", "components", "setup", "turn", "water", "planting", "scoring",
                    "cortes", "bodega", "end", "example", "die", "varietals", "sources"):
        assert section in es


@pytest.mark.parametrize("name", PAGES)
def test_rulebook_is_standalone_and_links_its_pdf(name):
    lang, pdf = PAGES[name]
    html = _page(name)
    assert html.startswith("<!doctype html>")
    assert f'<html lang="{lang}">' in html
    assert "<head>" in html and "</head>" in html and "</html>" in html
    assert f'href="{pdf}"' in html
    assert '<link rel="alternate" hreflang="es" href="../reglas/">' in html
    assert '<link rel="alternate" hreflang="en" href="../rules/">' in html
    assert "© 2026 Cristian García" in html
    assert "CC BY-NC-SA 4.0" in html
    assert "@page{size:A4" in html


@pytest.mark.parametrize("name", PAGES)
def test_rulebook_uses_self_hosted_fonts_and_relative_links(name):
    html = _page(name)
    assert "fonts.googleapis" not in html and "fonts.gstatic" not in html
    assert "/acequias-mcp/" not in html
    for font in re.findall(r'url\("\.\./fonts/([^"]+)"\)', html):
        assert (SITE / "fonts" / font).is_file()
    for href in re.findall(r'href="([^"]+)"', html):
        assert href.startswith(("https://", "../", "acequias-")), href


def test_fonts_ship_their_ofl_texts():
    for family in ("Fraunces", "Figtree", "JetBrainsMono"):
        assert (SITE / "fonts" / f"{family}.ttf").is_file()
        ofl = (SITE / "fonts" / f"{family}-OFL.txt").read_text(encoding="utf-8")
        assert "SIL Open Font License, Version 1.1" in ofl


def test_language_picker_links_both_rulebooks():
    html = (SITE / "index.html").read_text(encoding="utf-8")
    for href in ('href="reglas/"', 'href="rules/"',
                 'href="reglas/acequias-reglas.pdf"', 'href="rules/acequias-rules.pdf"'):
        assert href in html
    assert (SITE / ".nojekyll").is_file()


END_ROWS = (("Normal", 2, 6, 50), ("Normal", 3, 6, 50), ("Normal", 4, 0, 55), ("Normal", 5, 0, 40),
            ("Flash", 2, 6, 30), ("Flash", 3, 6, 35))
"""Rules v3.1 (#280): mode, players, clusters left in the supply that end the game, target."""


@pytest.mark.parametrize("name", PAGES)
def test_rulebook_matches_rules_v3_numbers(name):
    html = _page(name)
    # Clusters left in the supply that end the game, and score targets (_docs/rules-v3.md, Rules v3.1).
    for mode, n, supply, target in END_ROWS:
        assert (f'<b>{mode}</b></td><td class="n">{n}</td><td class="n">{supply}</td>'
                f'<td class="n">{target}</td>') in html


def test_license_files():
    root = SITE.parent
    lic = (root / "LICENSE").read_text(encoding="utf-8")
    assert lic.startswith("Required Notice: Copyright 2026 Cristian García")
    assert "# PolyForm Noncommercial License 1.0.0" in lic
    game = (root / "LICENSE-GAME.md").read_text(encoding="utf-8")
    assert "https://creativecommons.org/licenses/by-nc-sa/4.0/legalcode" in game


def _fact_tags(html):
    block = html[html.index("const VAR=["):html.index("const VBY")]
    tags = set()
    for group in re.findall(r'","([^"]+)"\]', block):
        tags.update(group.split("; "))
    return tags


@pytest.mark.parametrize("name", PAGES)
def test_varietal_source_tags_match_the_sources_list(name):
    html = _page(name)
    listed = html[html.index('id="sources-list"'):html.index("</ul>", html.index('id="sources-list"'))]
    entries = re.findall(r"<li><b>([^<]+)</b>:", listed)
    assert len(entries) == len(set(entries))
    assert _fact_tags(html) == set(entries)


@pytest.mark.parametrize("name", PAGES)
def test_die_page_has_no_notes_or_source_list(name):
    html = _page(name)
    start = html.index('id="die"')
    page = html[start:html.index("</section>", start)]
    assert "<sup>" not in html
    assert "<ol" not in page and 'class="src"' not in page


@pytest.mark.parametrize("name", PAGES)
def test_license_line_is_only_at_the_end(name):
    html = _page(name)
    assert html.count("CC BY-NC-SA 4.0") == 1
    assert html.index("CC BY-NC-SA 4.0") > html.index('id="sources"')
    assert html.index('id="sources"') > html.index('id="cover"')


@pytest.mark.parametrize("name", PAGES)
def test_varietals_wheel_sits_alone_above_the_text(name):
    html = _page(name)
    start = html.index('id="varietals-list"')
    head = html[start:html.index('id="varietal-cards"', start)]
    assert head.index('id="wheel"') < head.index("<p>")
    assert "minmax(0,220px)" not in head


@pytest.mark.parametrize("name", PAGES)
def test_bag_table_matches_the_engine(name):
    html = _page(name)
    table = html[html.index('id="bag-table"'):]
    table = table[:table.index("</table>")]
    rows = [[int(n) for n in re.findall(r'<td class="n">(?:<b>)?(\d+)', r)]
            for r in table.split("<tr>")[2:]]
    for mode in (Mode.NORMAL, Mode.FLASH):
        p = preset(mode)
        for col, players in enumerate((2, 3, 4, 5)):
            if players not in p.player_counts:
                continue
            counts = bag_counts(p.bag_size[players], p)
            kinds = [PieceKind.STRAIGHT, PieceKind.GENTLE_CURVE, PieceKind.SHARP_CURVE,
                     PieceKind.SYMMETRIC_Y, PieceKind.T_BRANCH, PieceKind.CLAW]
            assert [r[col] for r in rows[:-1]] == [counts[k] for k in kinds]
            assert rows[-1][col] == p.bag_size[players]


def test_cover_intro_has_no_pero():
    assert "Llevá el agua del río por tus acequias, plantá viñas en sus esquinas, armá tus cortes y construí tu bodega antes de que se acaben las viñas. Cuidado: una compuerta" in _page("reglas")


def _var_block(html):
    return html[html.index("const VAR=["):html.index("const VBY")]


@pytest.mark.parametrize("name", PAGES)
def test_sources_are_condensed_to_one_inv_entry(name):
    html = _page(name)
    assert _fact_tags(html) == {"INV", "UNCuyo", "Agüero et al. 2003"}
    listed = html[html.index('id="sources-list"'):html.index("</ul>", html.index('id="sources-list"'))]
    inv = next(li for li in listed.split("<li>") if li.startswith("<b>INV</b>:"))
    card = (SITE.parent / "_docs" / "varietals.md").read_text(encoding="utf-8")
    card = card[card.index("### Fact card sources"):card.index("## Research notes")]
    urls = set(re.findall(r"^- INV, .*?: (https://\S+)$", card, re.M))
    assert len(urls) == 16
    assert urls == set(re.findall(r'href="([^"]+)"', inv))


@pytest.mark.parametrize("name", PAGES)
def test_varietal_facts_are_durable(name):
    html = _page(name)
    facts = _var_block(html)
    assert not re.search(r"\b20(1[2-9]|2\d)\b", facts)
    assert not re.search(r"\d[.,]\d{3}", facts)
    assert not re.search(r"\d\s*ha", facts)
    text = html[html.index('id="varietals-list"'):html.index('id="sources-list"')]
    assert len(re.findall(r"[^.]*\b2025\b[^.]*\.", text)) == 1
    assert "INV 2025" not in html and "INV 2024" not in html


def test_merlot_is_rare_and_bonarda_common():
    for name, rare, common in (("reglas", "Es rara", "Es una uva común"), ("rules", "Rare in", "A common grape")):
        facts = _var_block(_page(name))
        merlot = facts[facts.index('{n:"Merlot"'):facts.index('{n:"Cabernet Franc"')]
        bonarda = facts[facts.index('{n:"Bonarda"'):facts.index('{n:"Cabernet Sauvignon"')]
        assert rare in merlot and common in bonarda


def test_end_has_one_mode_table_and_no_round_cap():
    rows = END_ROWS
    for name in ("reglas", "rules"):
        html = _page(name)
        end = html[html.index('id="end"'):html.index('id="example"')]
        for mode, n, supply, target in rows:
            assert (f"<b>{mode}</b></td><td class=\"n\">{n}</td>"
                    f"<td class=\"n\">{supply}</td><td class=\"n\">{target}</td>") in end
        assert end.count("<table>") == 1
        assert "twice" not in end and "doble" not in end
        assert "usually" not in end and "suele" not in end
        cortes = html[html.index('id="cortes"'):html.index('id="bodega"')]
        assert cortes.count("<tr>") == 10 and "·" not in cortes
        assert [int(n) for n in re.findall(r'class="pt" rowspan="\d">(\d)<', cortes)] == [2, 3, 4, 5]


@pytest.mark.parametrize("name", PAGES)
def test_cover_strip_replays_the_example_steps(name):
    html = _page(name)
    start = html.index('document.getElementById("coverStrip")')
    block = html[html.rindex("(()=>{", 0, start) : html.index("})();", start)]
    assert "STEPS.forEach" in block and ".do(" in block
    assert "canals:[]" in block and "vines:[]" in block
    assert "h:[" not in block and "Cabernet" not in block


@pytest.mark.parametrize("name", PAGES)
def test_rulebook_opens_with_its_full_page_cover(name):
    html = _page(name)
    svg = (SITE / name / "cover.svg").read_text(encoding="utf-8")
    assert svg.startswith("<svg") and 'viewBox="0 0 840 1188"' in svg  # A4 ratio
    front = html.index('<section class="front" id="front">')
    assert front < html.index('id="cover"')
    assert '<img src="cover.svg"' in html[front : html.index("</section>", front)]
    assert '@page front{background:url("cover.svg")' in html
    assert ".front{page:front;break-after:page" in html


def test_rules_v31_texts_in_both_rulebooks():
    """#280: 2 spins, no pegs, the escalating bribe with the floodgate-pile aid, the dead round."""
    for name, words in (("reglas", ("<b>2 giros</b>", "Sin pincitos.", "pila aparte",
                                    "Ronda muerta.", "Terminar la ronda", "sacó sequía")),
                        ("rules", ("<b>2 spins</b>", "No pegs.", "separate pile",
                                   "Dead round.", "Finish the round", "rolled a drought"))):
        html = _page(name)
        for word in words:
            assert word in html, (name, word)
        assert "3 giros" not in html and "3 spins" not in html
