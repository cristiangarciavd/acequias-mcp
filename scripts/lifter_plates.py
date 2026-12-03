"""Lifter plates for the box base (#261): one Bambu Studio project, STLs and a README.

Usage (from the repo root; needs the ``cad`` extra):

    uv run python scripts/lifter_plates.py --out output/lifters-2   # a new (or empty) folder
    uv run python scripts/lifter_plates.py --list     # the plate list only, no CAD

Output folders are never overwritten: the script exits before any CAD work if ``--out``
(default ``output/lifters/``) already holds any file, hidden ones included, or is a file.
Pick a new folder name each time.

Every lifter of ``acequias.cad.lifter_dims`` (one per grape pocket, and a tray and an L
profile per rectangular compartment) on the Bambu Lab A1's whole ``PRINTER_BED``:

- ``box-base``: the box base as printed (``output/final-print``), for comparison only
- ``grapes-trays``: the 10 grape lifters and the 9 trays
- ``grapes-L``: the 10 grape lifters and the 9 L profiles

Each variant is a full set on its own plate(s) (split if it ever outgrows a bed), so
deleting one variant's plates leaves the other and one set of grape lifters. It writes
``acequias-lifters.3mf`` (every plate, one filament, objects named ``lifter-grape-3``,
``tray-side-2``, ``L-row-0``), ``stl/<object>.stl`` per part, and ``README.md`` with grams
and time per plate. The writers are ``scripts/final_plates.py``'s; nothing in
``output/final-print/`` is read or written.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import final_plates as fp  # noqa: E402 - the project and STL writers
import print_budget as pb  # noqa: E402 - the grams model

from acequias.cad.box_dims import box_layout  # noqa: E402
from acequias.cad.lifter_dims import (  # noqa: E402
    GRIP_RISE,
    SLIDE_CLEARANCE,
    VARIANTS,
    disc_radius,
    grape_lifters,
    rect_lifters,
)
from acequias.plate import CircleFootprint, Piece, Placement, Plate, RectFootprint, pack_plates  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "output" / "lifters"
PROJECT_NAME = "acequias-lifters"
BED = fp.PRINTER_BED
"""The whole A1 bed in mm: the lifters are a plate set of their own."""
MARGIN = 5.0
GAP = 3.0
COLOR = "box"
"""Every lifter prints in the box's filament."""
GROUPS = {"tray": "grapes-trays", "L": "grapes-L"}
"""The plate name of each variant (grape lifters included)."""


def plan() -> tuple[list[Plate], dict[str, tuple[str, str]]]:
    """The plates (box base first) and each object id's ``(kind, lifter name)``.

    Object ids are the lifter names; a grape lifter's id gets its plate's group
    (``grapes-trays/lifter-grape-3``) since it is on both variants' plates.
    """
    layout = box_layout()
    by_id: dict[str, tuple[str, str]] = {"box-base": ("box", "box-base")}
    plates = [Plate(1, "box-base", (Placement("box-base", BED[0] / 2, BED[1] / 2),))]
    for variant in VARIANTS:
        group = GROUPS[variant]
        pieces = []
        for g in grape_lifters(layout):
            pid = f"{group}/{g.name}"
            pieces.append(Piece(pid, CircleFootprint(2 * disc_radius(layout)), group))
            by_id[pid] = ("grape", g.name)
        for r in rect_lifters(variant, layout):
            pieces.append(Piece(r.name, RectFootprint(*r.size), group))
            by_id[r.name] = (variant, r.name)
        for p in pack_plates(pieces, bed=BED, margin=MARGIN, gap=GAP):
            plates.append(Plate(len(plates) + 1, group, p.placements))
    return plates, by_id


def plate_name(plate: Plate, plates: Sequence[Plate]) -> str:
    same = [p for p in plates if p.color_group == plate.color_group]
    suffix = f"-{same.index(plate) + 1}" if len(same) > 1 else ""
    return f"plate-{plate.number}-{plate.color_group}{suffix}"


def object_name(piece_id: str) -> str:
    return piece_id.split("/")[-1]


def build(out: Path) -> None:
    from acequias.cad.box import box_base
    from acequias.cad.lifters import all_lifter_solids, as_printed

    plates, by_id = plan()
    solids = {"box-base": box_base()}
    for items in all_lifter_solids().values():
        solids.update({name: as_printed(solid) for name, solid in items})
    meshes: dict[str, fp.Mesh] = {}
    grams: dict[str, float] = {}
    for name, solid in solids.items():
        vertices, triangles = solid.tessellate(fp.TOLERANCE, fp.ANGULAR_TOLERANCE)
        box = solid.bounding_box()
        cx, cy, z0 = box.center().X, box.center().Y, box.min.Z
        meshes[name] = ([(v.X - cx, v.Y - cy, v.Z - z0) for v in vertices], triangles)
        grams[name] = pb.grams_of(solid.volume, solid.area)
        if name != "box-base":
            fp.write_stl(out / "stl" / f"{name}.stl", [meshes[name]], title=name)
    shift = fp.BED_OFFSET[0]  # write_bambu_project adds it; our plates use the whole bed
    project = []
    rows = []
    for plate in plates:
        objects = []
        for p in plate.placements:
            name = object_name(p.piece_id)
            objects.append((name, [("body", name, 1)], (p.x - shift, p.y)))
        project.append((plate_name(plate, plates), objects))
        g = sum(grams[object_name(p.piece_id)] for p in plate.placements)
        minutes = g * pb.MIN_PER_GRAM["bulk"] + pb.PREP_MINUTES
        rows.append((plate_name(plate, plates), [object_name(p.piece_id) for p in plate.placements],
                     g, minutes))
        print(f"{rows[-1][0]}: {len(plate.placements)} objects, {g:.1f} g, {minutes:.0f} min", flush=True)
    fp.write_bambu_project(out / f"{PROJECT_NAME}.3mf", project, meshes,
                           [fp.FILAMENT_COLORS[COLOR]], title="Acequias box lifters")
    (out / "README.md").write_text(readme(rows, out), encoding="utf-8")


def readme(rows: Sequence[tuple[str, list[str], float, float]], out: Path | None = None) -> str:
    lines = [
        "# Box lifters (#261)",
        "",
        "Lifters for the printed box base, made by `uv run python scripts/lifter_plates.py "
        f"--out {fp.out_label(out, OUT_DIR)}`. Output folders are never overwritten: the next "
        "run needs a new `--out` folder. "
        f"`{PROJECT_NAME}.3mf` is a Bambu Studio project (Bambu Lab A1, 256 mm bed, one "
        "filament); `stl/` holds one STL per lifter. The box base is plate 1 only to compare "
        "against the printed one: do not print it again.",
        "",
        "Each rectangular-compartment variant is a full set on its own plate(s), with a full "
        "set of grape lifters: delete the plates of the variant you do not want. Every lifter "
        f"slides with {SLIDE_CLEARANCE:g} mm each side; grips against the outer wall rise "
        f"{GRIP_RISE:g} mm over the 35 mm walls, outside the roulette's reach.",
        "",
        "Grams and time: the `_docs/print-budget.md` method (bulk class, 6 min prep per plate).",
        "",
        "| Plate | Objects | Grams | Time |",
        "| --- | --- | ---: | ---: |",
    ]
    for name, objects, grams, minutes in rows:
        lines.append(f"| `{name}` | {', '.join(objects)} | {grams:.1f} | "
                     f"{minutes // 60:.0f} h {minutes % 60:02.0f} min |")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--list", action="store_true", help="print the plate list only (no CAD)")
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)
    if args.list:
        plates, _ = plan()
        for plate in plates:
            names = ", ".join(object_name(p.piece_id) for p in plate.placements)
            print(f"{plate_name(plate, plates)}: {names}")
        return 0
    if "final-print" in args.out.resolve().parts:
        raise SystemExit("refusing to write into output/final-print/")
    fp.check_out(args.out, "uv run python scripts/lifter_plates.py")
    build(args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
