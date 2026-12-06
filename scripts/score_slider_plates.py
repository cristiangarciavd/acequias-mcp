"""Score slider concepts (#275): one comparison Bambu Studio project, STLs and a README.

Usage (from the repo root; needs the ``cad`` extra):

    uv run python scripts/score_slider_plates.py --out output/score-slider   # a new (or empty) folder

Output folders are never overwritten: the script exits before any CAD work if ``--out``
(default ``output/score-slider/``) already holds any file, hidden ones included, or is a file
(#263). It also refuses the folders of other prints (``PROTECTED``).

Every concept of ``acequias.cad.score_slider_dims`` in every range of ``RANGES``, one
player's tracker each, plus a clearance coupon. The script writes:

- ``acequias-score-slider.3mf``: one Bambu plate per concept and range (named after it) and a
  ``coupon`` plate; everything in slot 1 (one player's color)
- ``stl/<plate>/<part>.stl``: each part on its own
- ``README.md``: outline, grams and time per player and for 5 players (the
  ``_docs/print-budget.md`` method), storage in both boxes, pros and cons

The writers are ``scripts/final_plates.py``'s; nothing in ``output/final-print/``,
``output/lifters/``, ``output/box-b/`` or ``output/score-track/`` is read or written.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import final_plates as fp  # noqa: E402 - the project and STL writers, check_out
import print_budget as pb  # noqa: E402 - the grams model

from acequias.cad.score_slider_dims import (  # noqa: E402
    BED,
    COUPON_CLEARANCES,
    GROOVE,
    PITCH,
    RIB_HEIGHT,
    PLATE,
    Concept,
    concepts,
    deck_count,
)

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "output" / "score-slider"
PROTECTED = ("final-print", "lifters", "box-b", "score-track")
"""Folders under ``output/`` this script never writes to."""
PROJECT_NAME = "acequias-score-slider"
COMMAND = "uv run python scripts/score_slider_plates.py"
FILAMENTS = [fp.FILAMENT_COLORS["player1"]]
PLAYERS = 5
BASE_CENTER = (100.0, 112.0)
"""Where each plate's base sits; the small parts go in a row at ``SMALL_Y``."""
SMALL_Y, SMALL_STEP = 14.0, 12.0

PROS_CONS = {
    "u": ("one slider, reads like a ruler, no carry", "long: the full range in one strip"),
    "spiral": ("one slider, the most square outline", "numbers turn round the spiral; wider than the U"),
    "vina": ("vine-row look; slider lifts out, nothing to assemble",
             "saddle is loose (can be lost); one hop per 10"),
    "tens": ("small; uses owner pegs for the tens", "pegs are loose; adds pegs per player"),
    "tens_units": ("smallest; two sliders, no loose parts", "the player carries 9 to 0 by hand"),
}
STYLE = {
    "u": "inside a groove", "spiral": "inside a groove", "vina": "on top (saddle over a rib)",
    "tens": "inside a groove", "tens_units": "inside a groove",
}

Mesh = fp.Mesh


def protected(out: Path) -> bool:
    parts = [p.lower() for p in out.resolve().parts]
    return any(name in parts for name in PROTECTED)


def tessellate(shape) -> Mesh:
    """``shape``'s mesh centered on ``x = y = 0`` with its bottom on ``z = 0``."""
    b = shape.bounding_box()
    vertices, triangles = shape.tessellate(fp.TOLERANCE, fp.ANGULAR_TOLERANCE)
    c = b.center()
    return [(v.X - c.X, v.Y - c.Y, v.Z - b.min.Z) for v in vertices], triangles


def grams_minutes(solid, kind: str) -> tuple[float, float]:
    grams = pb.grams_of(solid.volume, solid.area)
    return grams, grams * pb.MIN_PER_GRAM[kind]


def hm(minutes: float) -> str:
    return f"{minutes // 60:.0f} h {minutes % 60:02.0f} min"


def height_of(c: Concept) -> float:
    """Stored height: base plus slider caps (vine rows: base and ribs, saddle loose)."""
    return PLATE + RIB_HEIGHT if c.key == "vina" else GROOVE.tracker_height


def fits(w: float, d: float, h: float) -> dict[str, int]:
    return {box: deck_count(w, d, h, box) for box in ("current", "box_b")}


def fit_text(n: int) -> str:
    return f"no ({n})" if n < 2 else ("all 5" if n >= 5 else f"up to {n}")


def readme(out: Path, rows: list[dict], coupon: list[dict]) -> str:
    lines = [
        "# Score slider concepts (#275)",
        "",
        f"Made by `{COMMAND} --out {fp.out_label(out, OUT_DIR)}`. Output folders are never "
        "overwritten: the next run needs a new `--out` folder.",
        "",
        "One player's tracker per plate, in one Bambu Studio project "
        f"(`{PROJECT_NAME}.3mf`, all in slot 1: print each player's in their color). "
        "`stl/` has every part on its own. Print the `coupon` plate first.",
        "",
        "## Concepts",
        "",
        "| Plate | Slider | Outline (mm) | Grams / player | Time / player | Grams, 5 players | "
        "Current box | Box B | Pros | Cons |",
        "| --- | --- | --- | ---: | ---: | ---: | --- | --- | --- | --- |",
    ]
    for r in rows:
        pro, con = PROS_CONS[r["key"]]
        lines.append(
            f"| `{r['plate']}` | {STYLE[r['key']]} | {r['w']:.0f} x {r['d']:.0f} x {r['h']:.1f} | "
            f"{r['grams']:.1f} | {hm(r['minutes'])} | {r['grams'] * PLAYERS:.0f} | "
            f"{fit_text(r['current'])} | {fit_text(r['box_b'])} | {pro} | {con} |")
    lines += [
        "",
        "Outline: the base's width x depth, and the height with the slider on it. Grams and time "
        "by the `_docs/print-budget.md` method (`scripts/print_budget.py`): bases `bulk`, sliders, "
        f"plugs, saddles and pegs `tiny`; add {pb.PREP_MINUTES:g} min of prep per plate. "
        "Box columns: how many players' trackers lie on the roulette's deck beside the pointer "
        "(current box: both sides, 9.9 mm under the lid, so one layer, and only if the #270 "
        "segments are not there; Box B: west side and east of the debt bag, 14.9 mm, two layers "
        "of grooved trackers, which uses the bags' spare height over the pointer). The vine rows' "
        "saddles and the tens counter's pegs go in the player's bag.",
        "",
        "## Mechanism",
        "",
        f"- Scores every {PITCH:g} mm (tens rail: 11 mm). A dot on every score, a bigger dot and an "
        "engraved number (Atkinson Hyperlegible Bold, digits 4.2 mm tall, 0.5 mm deep) on the "
        "multiples of 5",
        f"- Captive rails run **inside a groove**: a {2 * GROOVE.slot_half:.1f} mm slot through a "
        f"{GROOVE.lip:g} mm lip, a 45-degree dovetail undercut to {2 * GROOVE.groove_half:.1f} mm, "
        f"{GROOVE.thickness:g} mm base. No supports: the undercut is 45 degrees. The slider is a round "
        f"pin, cap down when printed: {2 * GROOVE.cap_radius:g} mm cap, {2 * GROOVE.neck_radius:g} mm "
        f"neck, 45-degree cone to a {2 * GROOVE.foot_radius:.1f} mm foot. Clearance "
        f"{GROOVE.clearance:g} mm per side at the neck, {GROOVE.clearance + 0.1:g} mm at the foot. "
        "Being round, it turns freely and goes through the bends",
        "- Why inside a groove: the base prints flat with no overhang over 45 degrees, the slider "
        "is one small solid printed cap down, and the slider stays low (7.4 mm in all). A saddle "
        "riding on top of a rail needs a T rail with lips on the slider, which are short "
        "overhangs on a small part, and it cannot turn through the U or the spiral",
        f"- Captive: the slider goes in through a keyhole ({2 * GROOVE.keyhole_radius:.1f} mm) past "
        "the last score, then the plug (crush ribs, 0.1 mm interference; a drop of glue if loose) "
        "closes it. The start is a closed round pocket, the plug stops the other end, and the lip "
        "holds the foot when the base is tilted or upside down",
        f"- Detent: a nub ({GROOVE.nub_height:g} mm) under the foot drops into a dimple in the "
        f"groove floor at each score. Gravity only: the slider rises {GROOVE.nub_height - GROOVE.seat:.2f} mm "
        f"between scores and has {GROOVE.lift_room:.2f} mm of room. No flexing arm: PLA arms this "
        "small flex across layers and crack",
        "- Vine rows ride **on top**: a saddle (channel 0.3 mm per side over a 4 mm rib) with the "
        "same nub and dimples. On top because the saddle must lift out to hop to the next row; "
        "a groove would need a keyhole per row",
        "- Print-in-place was not used: the foot's underside would print over 0.3 mm of air "
        "inside the groove and fuse on a first print",
        "",
        "## Coupon",
        "",
        "A four-score rail at each clearance per side; print it first and keep the one that "
        "slides freely but does not rattle (the trackers use 0.3).",
        "",
        "| Plate part | Grams | Time |",
        "| --- | ---: | ---: |",
    ]
    for r in coupon:
        lines.append(f"| `{r['name']}` | {r['grams']:.1f} | {hm(r['minutes'])} |")
    lines.append("")
    return "\n".join(lines)


def build(out: Path) -> None:
    from acequias.cad.score_slider import coupon_parts, tracker_parts

    meshes: dict[str, Mesh] = {}
    plates = []
    rows = []

    def add_plate(plate: str, parts: dict) -> tuple[float, float]:
        objects = []
        grams = minutes = 0.0
        small = [k for k in parts if k != "base" and not k.startswith("coupon-")]
        bases = [k for k in parts if k not in small]
        x0 = BED / 2 - (len(small) - 1) * SMALL_STEP / 2
        for i, name in enumerate(bases):
            solid = parts[name]
            size = solid.bounding_box().size
            if max(size.X, size.Y, size.Z) > BED:
                raise SystemExit(f"{plate} {name} is over the {BED:g} mm bed: {size}")
            y = BASE_CENTER[1] if len(bases) == 1 else 45.0 + i * 55.0
            if size.Y / 2 > 200 - y or y - size.Y / 2 < SMALL_Y + 8:
                raise SystemExit(f"{plate} {name} does not fit its plate")
            key = f"{plate}/{name}"
            meshes[key] = tessellate(solid)
            objects.append((key, [("body", key, 1)], (BASE_CENTER[0], y)))
            g, m = grams_minutes(solid, "bulk")
            grams, minutes = grams + g, minutes + m
        for i, name in enumerate(small):
            key = f"{plate}/{name}"
            meshes[key] = tessellate(parts[name])
            objects.append((key, [("body", key, 1)], (x0 + i * SMALL_STEP, SMALL_Y)))
            g, m = grams_minutes(parts[name], "tiny")
            grams, minutes = grams + g, minutes + m
        plates.append((plate, objects))
        return grams, minutes

    for c in concepts():
        parts = tracker_parts(c)
        base = parts["base"].bounding_box().size
        grams, minutes = add_plate(c.slug, parts)
        h = height_of(c)
        rows.append({"key": c.key, "plate": c.slug, "w": base.X, "d": base.Y, "h": h,
                     "grams": grams, "minutes": minutes, **fits(base.X, base.Y, h)})
        print(f"  {c.slug}: {base.X:.0f} x {base.Y:.0f} mm, {grams:.1f} g", flush=True)

    coupon = {}
    coupon_rows = []
    for k, clearance in enumerate(COUPON_CLEARANCES):
        for name, solid in coupon_parts(clearance).items():
            part = f"coupon-{clearance:.1f}" if name == "base" else f"{name}-{clearance:.1f}"
            coupon[part] = solid
            g, m = grams_minutes(solid, "bulk" if name == "base" else "tiny")
            coupon_rows.append({"name": part, "grams": g, "minutes": m})
    add_plate("coupon", coupon)

    for key, mesh in meshes.items():
        fp.write_stl(out / "stl" / f"{key}.stl", [mesh], title=key)
    fp.write_bambu_project(out / f"{PROJECT_NAME}.3mf", plates, meshes, FILAMENTS,
                           title="Acequias score slider concepts")
    (out / "README.md").write_text(readme(out, rows, coupon_rows), encoding="utf-8")
    print(f"wrote {len(plates)} plates to {out}", flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)
    if protected(args.out):
        raise SystemExit(f"{args.out} is another print's folder: pick a new one")
    fp.check_out(args.out, COMMAND)
    build(args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
