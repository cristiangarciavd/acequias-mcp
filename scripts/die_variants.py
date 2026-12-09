"""Action die variants (#284): nets, inlays, a joint coupon, an icon preview and a README.

Usage (from the repo root; needs the ``cad`` extra):

    uv run python scripts/die_variants.py --out output/die-variants   # a new (or empty) folder

Output folders are never overwritten: the script exits before any CAD work if ``--out``
(default ``output/die-variants/``) already holds any file, hidden ones included, or is a file.
It also refuses the folders of other prints (``PROTECTED``).

For each die of ``acequias.cad.fold_die.VARIANTS`` (snap joint) it writes into
``<variant>/``:

- ``action-die-net.stl``: the net with icon pockets, outer faces down
- ``action-die-inlays.stl``: the 6 icon inlays in the net's frame (second color; load both
  files as parts of one object)
- ``joint-coupon.stl``: one snap pin and one snap clip on small plates, at the die's sizes

and at the top ``icons-14mm.svg`` (the 14 mm die's icons at 1:1) and ``README.md``.
Nothing in ``output/final-print/``, ``output/lifters/`` or the other prints' folders is read
or written.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import final_plates as fp  # noqa: E402 - check_out, out_label
import print_budget as pb  # noqa: E402 - the grams model

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "output" / "die-variants"
PROTECTED = ("final-print", "lifters", "box-b", "score-track", "score-slider", "score-tracker")
"""Folders under ``output/`` this script never writes to."""
COMMAND = "uv run python scripts/die_variants.py"
VARIANT_NAMES = ("A-19mm", "B-14mm")
"""The folders, one per ``acequias.cad.fold_die.VARIANTS`` key (kept here so the paths need no CAD)."""
FILES = ("action-die-net.stl", "action-die-inlays.stl", "joint-coupon.stl")
"""What each variant's folder holds."""
PREVIEW = "icons-14mm.svg"
PREVIEW_EDGE = 14.0
COUPON_PLATE = 8.0
"""Side in mm of the coupon's two square plates."""
COUPON_GAP = 4.0
LABELS = {
    "floodgate": "Floodgate", "release": "Release", "resow": "Resow", "move": "Move",
    "good_season": "Good season", "drought": "Drought",
}


def protected(out: Path) -> bool:
    parts = [p.lower() for p in out.resolve().parts]
    return any(name in parts for name in PROTECTED)


def planned_files(out: Path) -> list[Path]:
    """Every file the script writes under ``out``."""
    files = [out / name / f for name in VARIANT_NAMES for f in FILES]
    return files + [out / PREVIEW, out / "README.md"]


def coupon(edge: float, wall: float = 2.0):
    """One snap pin and one snap clip, each on a ``COUPON_PLATE`` square plate ``wall``
    thick, side by side; the same ``SnapDims`` as the die of edge ``edge``."""
    from build123d import Align, Box, Compound, Location

    from acequias.cad.fold_die import snap_clip, snap_dims, snap_pin

    dims = snap_dims()
    bottom = (Align.CENTER, Align.CENTER, Align.MIN)
    step = (COUPON_PLATE + COUPON_GAP) / 2
    on_plate = Location((0, 0, wall))
    clip = Box(COUPON_PLATE, COUPON_PLATE, wall, align=bottom)
    for finger in snap_clip(dims):
        clip = clip + finger.moved(on_plate)
    pin = Box(COUPON_PLATE, COUPON_PLATE, wall, align=bottom) + snap_pin(dims).moved(on_plate)
    return Compound([clip.solids()[0].moved(Location((-step, 0, 0))),
                     pin.solids()[0].moved(Location((step, 0, 0)))])


def _path(face) -> str:
    """An SVG path (mm, y down) of ``face``'s outline and holes."""
    out = []
    for wire in [face.outer_wire(), *face.inner_wires()]:
        points = [wire.position_at(i / 240) for i in range(240)]
        out.append("M " + " L ".join(f"{p.X:.3f} {-p.Y:.3f}" for p in points) + " Z")
    return " ".join(out)


def icons_svg(edge: float = PREVIEW_EDGE) -> str:
    """The six icons of the ``edge`` die at 1:1 (print at 100 %), each on its face:
    the square is the die's edge, the dashed one the flat part of the face."""
    from acequias.cad.fold_die import DEFAULT_EDGE_RADIUS, FACES, icon_sketch

    cell, top = edge + 6, 8
    width, height = 3 * cell, 2 * (cell + 4) + top
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:g}mm" height="{height:g}mm" '
           f'viewBox="0 0 {width:g} {height:g}" font-family="sans-serif">',
           f'<text x="1" y="4" font-size="2.6">Action die icons at {edge:g} mm, 1:1 '
           '(print at 100 %)</text>']
    flat = edge - 2 * DEFAULT_EDGE_RADIUS
    for i, face in enumerate(FACES):
        cx = (i % 3) * cell + cell / 2
        cy = top + (i // 3) * (cell + 4) + cell / 2
        out.append(f'<rect x="{cx - edge / 2:.3f}" y="{cy - edge / 2:.3f}" width="{edge:g}" '
                   f'height="{edge:g}" rx="{DEFAULT_EDGE_RADIUS:g}" fill="#f2efe8" '
                   'stroke="#999" stroke-width="0.1"/>')
        out.append(f'<rect x="{cx - flat / 2:.3f}" y="{cy - flat / 2:.3f}" width="{flat:g}" '
                   f'height="{flat:g}" fill="none" stroke="#bbb" stroke-width="0.08" '
                   'stroke-dasharray="0.4 0.4"/>')
        paths = " ".join(_path(f) for f in icon_sketch(face, edge).faces())
        out.append(f'<path transform="translate({cx:.3f} {cy:.3f})" d="{paths}" '
                   'fill="#1d3557" fill-rule="evenodd"/>')
        out.append(f'<text x="{cx:.3f}" y="{cy + edge / 2 + 3:.3f}" font-size="2.2" '
                   f'text-anchor="middle">{LABELS[face]}</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


def readme(out: Path, rows: list[dict], icons: dict[str, tuple[float, float, float]]) -> str:
    from acequias.cad import fold_die as fd

    dims = fd.snap_dims()
    lines = [
        "# Action die variants (#284)",
        "",
        f"Made by `{COMMAND} --out {fp.out_label(out, OUT_DIR)}`. Output folders are never "
        "overwritten: the next run needs a new `--out` folder.",
        "",
        "Two smaller foldable action dice held shut by snap joints instead of the 21 mm die's "
        "press-fit posts. Each folder holds the net with icon pockets, the icon inlays for a "
        "second color (load both STLs as parts of one object, as for the full set's die) and a "
        "joint coupon. Print the coupon first.",
        "",
        "## Variants",
        "",
        "| Folder | Edge | Tile | Net outline (mm) | Boss base / top / gap | Grams |",
        "| --- | ---: | ---: | --- | --- | ---: |",
    ]
    for r in rows:
        lines.append(
            f"| `{r['name']}/` | {r['edge']:g} mm | {fd.DEFAULT_WALL:g} mm | "
            f"{r['x']:.1f} x {r['y']:.1f} x {r['z']:.1f} | "
            f"{r['boss'][0]:.2f} / {r['boss'][1]:.2f} / {r['gap']:.2f} mm | {r['grams']:.1f} |")
    lines += [
        "",
        "Grams by the `_docs/print-budget.md` method (`scripts/print_budget.py`), net and inlays. "
        f"Both: rounded cube ({fd.DEFAULT_EDGE_RADIUS:g} mm edge radius), tiles "
        f"{fd.DEFAULT_WALL:g} mm thick with 45 degree edges, {fd.DEFAULT_FOLD_GAP:g} mm apart "
        f"when folded, fold bridges {fd.DEFAULT_BRIDGE_THICKNESS:g} mm (2 layers) on the 5 fold "
        f"lines, locating balls {fd.DEFAULT_BALL_DIAMETER:g} mm in sockets "
        f"{fd.DEFAULT_SNAP_CLEARANCE:g} mm wider, one central boss per tile, icons as flush "
        f"inlays {fd.DEFAULT_INLAY_DEPTH:g} mm deep.",
        "",
        "## Snap joint",
        "",
        "One snap pair in the middle of each of the 12 edges: a ball-head pin on one tile and a "
        "split clip of two fingers on the other. Each tile has 2 pins (on opposite edges) and 2 "
        "clips, so the die stays balanced (its center of mass is at its center).",
        "",
        f"- Pin: ball {dims.ball_diameter:g} mm, its top cut {fd.SNAP_FLAT:g} mm flat, on a "
        f"{dims.neck_diameter:g} mm neck through a 45 degree cone; the ball's center is "
        f"{dims.depth:.2f} mm from both inner faces at the edge",
        f"- Clip: two fingers {2 * dims.cover:.2f} mm long and {dims.finger_height:.2f} mm tall, "
        f"a slot {dims.opening:.2f} mm wide between them, and a spherical seat "
        f"{2 * dims.seat_radius:.2f} mm across cut in them; each finger is at least "
        f"{fd.SNAP_FINGER:g} mm thick (at the seat) and {dims.finger_half_width - dims.opening / 2:.2f} "
        "mm elsewhere",
        f"- Interference {dims.interference:.2f} mm (ball radius minus half the slot): the "
        f"fingers bend aside as the ball goes in or out. Engaged, the ball sits in the seat with "
        f"{fd.SNAP_RECESS_CLEARANCE:g} mm clearance, so the closed die does not press",
        "- No supports: pins and fingers stand straight up from the inner faces in the net, the "
        "ball's underside is a 45 degree cone, and the seat's overhang is under 35 degrees",
        "",
        "Folding: fold two neighboring sides up together, then the other two, then the top; each "
        "ball goes into its clip along the slot. On the top's two side edges the ball comes in "
        "about 25 degrees off the slot: press those edges home by hand.",
        "",
        "## Joint coupon",
        "",
        f"`joint-coupon.stl`: one clip and one pin, each on an {COUPON_PLATE:g} mm plate, at the "
        "die's sizes. Push the pin into the clip (straight down or from the side, along the "
        "slot) and pull it out a few times. Report: does it click, does it hold, does a finger "
        "crack. If it is too stiff or too loose, change `DEFAULT_SNAP_INTERFERENCE` (0.10-0.30) "
        "and print again.",
        "",
        f"## Icons at {PREVIEW_EDGE:g} mm",
        "",
        f"`{PREVIEW}` shows them at 1:1. The icons scale with the edge; on a smaller die their "
        f"strokes are widened back to at least {fd.MIN_FEATURE:g} mm and holes that would close "
        "are filled (the truck's window, the release gate's window). At 14 mm the drought "
        "icon's two upper hooks touch.",
        "",
        "| Icon | Width (mm) | Height (mm) | Narrowest stroke (mm) |",
        "| --- | ---: | ---: | ---: |",
    ]
    for face, (w, h, stroke) in icons.items():
        lines.append(f"| {LABELS[face]} | {w:.2f} | {h:.2f} | {stroke:.2f} |")
    lines += [
        "",
        "Owner checks: name each icon at print size; snap feel, hold and durability after "
        "games, from the coupon and the folded dice.",
        "",
    ]
    return "\n".join(lines)


def build(out: Path) -> None:
    from acequias.cad import fold_die as fd
    from acequias.cad.hex_tile import export_stl

    if tuple(fd.VARIANTS) != VARIANT_NAMES:
        raise SystemExit(f"VARIANT_NAMES {VARIANT_NAMES} differ from fold_die.VARIANTS")
    rows = []
    for name, params in fd.VARIANTS.items():
        edge = params["edge"]
        net = fd.action_die_net("inlay", **params)
        inlays = fd.action_die_inlays(**params)
        folder = out / name
        export_stl(net, folder / FILES[0])
        export_stl(inlays, folder / FILES[1])
        export_stl(coupon(edge), folder / FILES[2])
        box = net.bounding_box().size
        grams = pb.grams_of(net.volume, net.area) + sum(
            pb.grams_of(s.volume, s.area) for s in inlays.solids())
        rows.append({"name": name, "edge": edge, "x": box.X, "y": box.Y, "z": box.Z,
                     "boss": fd._boss_sizes(edge, fd.DEFAULT_WALL, fd.snap_dims()),
                     "gap": fd._default_boss_gap(edge), "grams": grams})
        print(f"  {name}: net {box.X:.1f} x {box.Y:.1f} mm, {grams:.1f} g", flush=True)
    (out / PREVIEW).write_text(icons_svg(PREVIEW_EDGE), encoding="utf-8")
    icons = fd.icon_measures(PREVIEW_EDGE)
    (out / "README.md").write_text(readme(out, rows, icons), encoding="utf-8")
    print(f"wrote {len(rows)} variants to {out}", flush=True)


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
