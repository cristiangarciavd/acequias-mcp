"""Score slider concepts (#275): ranges covered, captive fit, marks size, output folder."""

import importlib
import importlib.util
import math
import sys
from pathlib import Path

import pytest

from acequias.cad import score_slider_dims as d

CAD = all(importlib.util.find_spec(name) for name in ("build123d", "trimesh"))
cad = pytest.mark.skipif(
    not CAD, reason="needs the optional 'cad' extra (build123d, trimesh): uv sync --extra cad"
)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
ssp = importlib.import_module("score_slider_plates")


def test_every_concept_shows_every_score_of_its_range():
    for c in d.concepts():
        shown = set(d.covers(c))
        assert set(range(c.lo, c.hi + 1)) <= shown, c.name


def test_rails_hold_their_scores_and_the_keyhole():
    for c in d.concepts():
        for rail in c.rails:
            need = (len(rail.values) - 1) * rail.pitch + d.GROOVE.end_extension
            assert rail.length == pytest.approx(need), c.name


def test_groove_keeps_the_slider_and_lets_the_detent_lift_it():
    g = d.GROOVE
    assert g.clearance == 0.3
    assert g.foot_radius > g.slot_half + 1.0  # the lip holds the foot
    assert g.keyhole_radius > g.foot_radius  # the foot goes in through the keyhole
    assert g.lift_room >= d.LIFT_NEEDED + 0.3
    assert g.floor - g.dimple_depth >= d.MIN_WALL - 1e-9
    assert g.lip >= 3 * 0.2 and g.cap_radius > g.slot_half


def test_bends_are_wider_than_the_groove():
    for c in d.concepts():
        for rail in c.rails:
            for seg in rail.segs:
                if seg.arc_r:
                    assert seg.arc_r > d.GROOVE.groove_half, c.name


def test_numbers_are_tall_enough():
    assert d.digit_height() >= d.MIN_DIGIT_HEIGHT


def test_deck_count():
    assert d.deck_count(30, 60, 7.4, "current") >= 2
    assert d.deck_count(200, 200, 5, "box_b") == 0
    assert d.deck_count(30, 60, 20, "current") == 0


def test_script_refuses_other_prints_and_non_empty_folders(tmp_path):
    for name in ssp.PROTECTED:
        with pytest.raises(SystemExit):
            ssp.main(["--out", str(tmp_path / "output" / name)])
    (tmp_path / "x").mkdir()
    (tmp_path / "x" / "a.txt").write_text("keep")
    with pytest.raises(SystemExit):
        ssp.main(["--out", str(tmp_path / "x")])
    assert (tmp_path / "x" / "a.txt").read_text() == "keep"


@cad
def test_engraved_digits_are_tall_enough():
    from acequias.cad.score_slider import text_height

    assert text_height() >= d.MIN_DIGIT_HEIGHT


def _overlap(a, b) -> float:
    r = a & b
    return 0.0 if r is None else r.volume


@cad
@pytest.mark.parametrize("key", ["u", "tens_units"])
def test_slider_runs_free_and_stays_captive(key):
    from acequias.cad.score_slider import plug, slider_in_use, tracker_parts

    g = d.GROOVE
    c = d.BUILDERS[key](0, 50)
    parts = tracker_parts(c)
    base = parts["base"]
    for solid in parts.values():
        size = solid.bounding_box().size
        assert max(size.X, size.Y, size.Z) <= d.BED
    for rail in c.rails:
        pos = rail.positions()
        for _, x, y, h in (pos[0], pos[len(pos) // 2], pos[-1]):
            seated = slider_in_use(g, x, y, g.thickness)
            assert _overlap(base, seated) < 0.1  # only the nub touching its dimple
            assert _overlap(base, seated.translate((0, 0, d.LIFT_NEEDED))) == 0
            assert _overlap(base, seated.translate((0, 0, g.lift_room + 0.1))) > 0  # captive
        xe, ye, _ = rail.end()
        p = plug(g).translate((xe, ye, g.thickness - g.depth))
        _, x, y, h = pos[-1]
        assert _overlap(slider_in_use(g, x, y, g.thickness), p) == 0
        past = slider_in_use(g, x + math.cos(h), y + math.sin(h), g.thickness)
        assert _overlap(past, p) > 0  # the plug stops it


def test_tracker_script_refuses_protected_and_non_empty_folders(tmp_path):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    stp = importlib.import_module("score_tracker_plates")
    for name in (*ssp.PROTECTED, "score-slider"):
        with pytest.raises(SystemExit):
            stp.main(["--out", str(tmp_path / "output" / name)])
    (tmp_path / "x").mkdir()
    (tmp_path / "x" / "a.txt").write_text("keep")
    with pytest.raises(SystemExit):
        stp.main(["--out", str(tmp_path / "x")])
    assert (tmp_path / "x" / "a.txt").read_text() == "keep"


def test_tracker_fits_five_on_one_plate_and_clearance_is_a_parameter():
    stp = importlib.import_module("score_tracker_plates")
    assert len(stp.layout(86, 34)) == 1
    assert stp.tracker_spec(0.4).clearance == 0.4
    c = d.tens_units_concept(0, 60, stp.tracker_spec(0.2))
    assert set(range(0, 61)) <= set(d.covers(c))
