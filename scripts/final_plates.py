"""Final print plates for the full 5-player set (#254): 3MF, STL and layout SVG per plate.

Usage (from the repo root; needs the ``cad`` extra):

    uv run python scripts/final_plates.py                # writes output/final-print/
    uv run python scripts/final_plates.py --list         # the plate list only, no CAD

Every piece of ``acequias.cad.piece_set.set_entries()`` (the trimmed set, #248) goes on a
``BED`` bed with a ``MARGIN`` margin and ``GAP`` between pieces, laid out by
``acequias.plate.pack_plates``: one color per plate, plates in ``PRINT_ORDER``. Per plate it
writes ``plate-NN-<color>.3mf`` (one object per piece, already placed; the QR plates are one
object of two parts, the white base and the black modules), ``.stl`` (all pieces in one
mesh) and ``.svg`` (the layout seen from above), and ``README.md`` with grams and time per
plate (the ``_docs/print-budget.md`` method, ``scripts/print_budget.py``).

The 3MF writer is a minimal one (3MF core spec, no extensions): no new dependency.
"""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
import zipfile
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parent))
import print_budget as pb  # noqa: E402 - the grams model and the entry parser

from acequias.cad.footprints import piece_footprint  # noqa: E402
from acequias.cad.piece_set import set_entries  # noqa: E402
from acequias.plate import (  # noqa: E402
    CircleFootprint,
    Footprint,
    HexFootprint,
    Piece,
    Placement,
    Plate,
    pack_plates,
)

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "output" / "final-print"
BED = (200.0, 200.0)
"""The bed in mm (width, depth)."""
MARGIN = 5.0
"""Free border in mm around the bed."""
GAP = 2.0
"""Least gap in mm between two pieces."""
PRINT_ORDER = (
    "brown", "light_blue", "neutral", "black", "violet", "red", "fluorescent_green",
    "player1", "player2", "player3", "player4", "player5", "die", "die_icons", "white", "box",
)
"""Print order by color: the board first (river, its inlays, canals, tokens), then the
roulette and the clusters, the players' pieces, the die, the QR plates, and the box last,
so it can be checked against the printed pieces."""
FILAMENT = {
    "brown": "brown", "light_blue": "light blue", "neutral": "neutral (natural or grey)",
    "black": "black", "violet": "violet", "red": "red", "fluorescent_green": "fluorescent green",
    "die": "die body color", "die_icons": "die icon color (contrasting)",
    "white": "white base + black modules", "box": "box color",
    **{f"player{k}": f"player {k} color" for k in range(1, 6)},
}
"""What to load for each color group."""
TOLERANCE = 0.05
"""Tessellation: largest gap in mm between a surface and its triangles."""
ANGULAR_TOLERANCE = 0.2
"""Tessellation: largest angle in radians between neighboring triangles of a curve."""

CORE_NS = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"


# --- The plate list (no CAD) ----------------------------------------------------


def piece_label(piece: dict[str, Any]) -> str:
    """``canal straight``, ``debt_token 5``: the piece type and its variant, if any."""
    variant = [str(v) for k, v in piece.items() if k != "type"]
    return " ".join([piece["type"], *variant])


def set_pieces() -> tuple[list[Piece], dict[str, dict[str, Any]]]:
    """Every piece of the set as a ``Piece`` (ids like ``canal-straight-03``), and each
    id's ``build_plate`` piece."""
    pieces: list[Piece] = []
    by_id: dict[str, dict[str, Any]] = {}
    for entry in set_entries():
        kind, variant, params = pb._parse(entry["piece"])
        footprint = piece_footprint(kind, variant, **params)
        stem = piece_label(entry["piece"]).replace(" ", "-")
        for i in range(entry["count"]):
            piece_id = f"{stem}-{entry['color']}-{i + 1:02d}"
            pieces.append(Piece(piece_id, footprint, entry["color"]))
            by_id[piece_id] = entry["piece"]
    return pieces, by_id


def final_plates(pieces: Sequence[Piece]) -> list[Plate]:
    """The plates of ``pieces`` on the ``BED``, in ``PRINT_ORDER``, numbered from 1."""
    plates = pack_plates(pieces, bed=BED, margin=MARGIN, gap=GAP)
    order = {color: i for i, color in enumerate(PRINT_ORDER)}
    plates.sort(key=lambda p: (order.get(p.color_group, len(order)), p.number))
    return [Plate(i + 1, p.color_group, p.placements) for i, p in enumerate(plates)]


def plate_name(plate: Plate) -> str:
    return f"plate-{plate.number:02d}-{plate.color_group}"


def plate_contents(plate: Plate, by_id: dict[str, dict[str, Any]]) -> Counter[str]:
    """How many of each piece label are on ``plate``."""
    return Counter(piece_label(by_id[p.piece_id]) for p in plate.placements)


def extent(footprint: Footprint, x: float, y: float) -> tuple[float, float, float, float]:
    """The footprint's bounding box centered at ``x``, ``y``: (min x, min y, max x, max y)."""
    return (x - footprint.width / 2, y - footprint.depth / 2,
            x + footprint.width / 2, y + footprint.depth / 2)


# --- Writers (no CAD) -----------------------------------------------------------

Mesh = tuple[Sequence[tuple[float, float, float]], Sequence[tuple[int, int, int]]]
"""Vertices in mm and triangles (vertex indices, counter-clockwise seen from outside)."""


def write_3mf(path: Path, objects: Sequence[tuple[str, Sequence[tuple[str, Mesh]]]],
              title: str = "") -> None:
    """Write a 3MF file (core spec only): one build item per ``(name, parts)`` object.

    An object of one part is a mesh object; one of more parts is a components object
    over one mesh object per part (the slicer shows them as parts of one object, each
    with its own filament). Coordinates are in mm, already placed on the bed.
    """
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<model unit="millimeter" xml:lang="en-US" xmlns="{CORE_NS}">',
        f' <metadata name="Title">{escape(title)}</metadata>',
        " <resources>",
    ]
    next_id = 1
    items: list[int] = []
    for name, parts in objects:
        if not parts:
            raise ValueError(f"object {name!r} has no parts")
        part_ids = []
        for part_name, (vertices, triangles) in parts:
            label = name if len(parts) == 1 else f"{name} {part_name}"
            lines.append(f' <object id="{next_id}" type="model" name="{escape(label)}"><mesh><vertices>')
            lines.extend(f'<vertex x="{x:.4f}" y="{y:.4f}" z="{z:.4f}"/>' for x, y, z in vertices)
            lines.append("</vertices><triangles>")
            lines.extend(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in triangles)
            lines.append("</triangles></mesh></object>")
            part_ids.append(next_id)
            next_id += 1
        if len(parts) == 1:
            items.append(part_ids[0])
        else:
            comps = "".join(f'<component objectid="{i}"/>' for i in part_ids)
            lines.append(f' <object id="{next_id}" type="model" name="{escape(name)}">'
                         f"<components>{comps}</components></object>")
            items.append(next_id)
            next_id += 1
    lines.append(" </resources>")
    lines.append(" <build>" + "".join(f'<item objectid="{i}"/>' for i in items) + "</build>")
    lines.append("</model>")
    files = {
        "[Content_Types].xml": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
            "</Types>"),
        "_rels/.rels": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Target="/3D/3dmodel.model" Id="rel0" '
            'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>'
            "</Relationships>"),
        "3D/3dmodel.model": "\n".join(lines),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, text in files.items():
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, text.encode("utf-8"))


def write_stl(path: Path, meshes: Sequence[Mesh], title: str = "") -> None:
    """Write all ``meshes`` as one binary STL."""
    triangles = [(v, t) for v, ts in meshes for t in ts]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as handle:
        handle.write(title.encode("ascii", "replace")[:80].ljust(80, b" "))
        handle.write(struct.pack("<I", len(triangles)))
        for vertices, (a, b, c) in triangles:
            p, q, r = vertices[a], vertices[b], vertices[c]
            u = [q[i] - p[i] for i in range(3)]
            w = [r[i] - p[i] for i in range(3)]
            n = (u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])
            size = math.sqrt(sum(c * c for c in n)) or 1.0
            handle.write(struct.pack("<12fH", *(c / size for c in n), *p, *q, *r, 0))


def plate_svg(plate: Plate, footprints: dict[str, Footprint],
              by_id: dict[str, dict[str, Any]]) -> str:
    """The plate seen from above (y to the back drawn up), bed and margin included."""
    w, d = BED
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-2 -12 {w + 4} {d + 14}" '
           f'width="{3 * (w + 4):g}" height="{3 * (d + 14):g}" font-family="sans-serif">',
           f'<text x="0" y="-4" font-size="6">{escape(plate_name(plate))}: '
           f'{len(plate.placements)} pieces</text>',
           f'<rect x="0" y="0" width="{w}" height="{d}" fill="#f4f4f4" stroke="#333" stroke-width="0.4"/>',
           f'<rect x="{MARGIN}" y="{MARGIN}" width="{w - 2 * MARGIN}" height="{d - 2 * MARGIN}" '
           'fill="none" stroke="#999" stroke-width="0.3" stroke-dasharray="2 2"/>']
    for placement in plate.placements:
        fp = footprints[placement.piece_id]
        x, y = placement.x, d - placement.y
        style = 'fill="#cfe3f5" stroke="#235" stroke-width="0.3"'
        if isinstance(fp, HexFootprint):
            pts = " ".join(f"{px:.2f},{d - py:.2f}" for px, py in fp.outline(placement.x, placement.y))
            out.append(f'<polygon points="{pts}" {style}/>')
        elif isinstance(fp, CircleFootprint):
            out.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{fp.diameter / 2:.2f}" {style}/>')
        else:
            out.append(f'<rect x="{x - fp.width / 2:.2f}" y="{y - fp.depth / 2:.2f}" '
                       f'width="{fp.width:.2f}" height="{fp.depth:.2f}" {style}/>')
        label = piece_label(by_id[placement.piece_id]).split(" ", 1)[-1]
        size = max(1.5, min(4.0, fp.width / max(len(label), 1) * 1.6))
        out.append(f'<text x="{x:.2f}" y="{y + size / 3:.2f}" font-size="{size:.2f}" '
                   f'text-anchor="middle">{escape(label)}</text>')
    out.append("</svg>")
    return "\n".join(out)


# --- CAD ------------------------------------------------------------------------


def piece_meshes(piece: dict[str, Any]) -> list[tuple[str, Mesh]]:
    """The parts of one piece, tessellated, centered on its bounding box in x and y with
    its lowest point at z = 0 (the QR plate: base and modules, in the same frame)."""
    from acequias.cad.pieces import build_piece
    from acequias.cad.qr_plate import qr_plate_parts

    kind, variant, params = pb._parse(piece)
    solid = build_piece(kind, variant, **params)
    box = solid.bounding_box()
    cx, cy, z0 = (box.min.X + box.max.X) / 2, (box.min.Y + box.max.Y) / 2, box.min.Z
    if kind == "qr_plate":
        base, code = qr_plate_parts(variant, **params)
        parts = [("base", base), ("modules", code)]
    else:
        parts = [("body", solid)]
    meshes = []
    for name, shape in parts:
        vertices, triangles = shape.tessellate(TOLERANCE, ANGULAR_TOLERANCE)
        meshes.append((name, ([(v.X - cx, v.Y - cy, v.Z - z0) for v in vertices], triangles)))
    return meshes


def placed(mesh: Mesh, placement: Placement) -> Mesh:
    vertices, triangles = mesh
    return [(x + placement.x, y + placement.y, z) for x, y, z in vertices], triangles


def build(out: Path) -> None:
    pieces, by_id = set_pieces()
    footprints = {p.id: p.footprint for p in pieces}
    plates = final_plates(pieces)
    cache: dict[str, list[tuple[str, Mesh]]] = {}
    grams_cache: dict = {}
    rows = []
    for plate in plates:
        name = plate_name(plate)
        objects, meshes = [], []
        grams = minutes = 0.0
        for placement in plate.placements:
            piece = by_id[placement.piece_id]
            key = json.dumps(piece, sort_keys=True)
            if key not in cache:
                cache[key] = piece_meshes(piece)
                print(f"  built {piece_label(piece)}", flush=True)
            parts = [(part, placed(mesh, placement)) for part, mesh in cache[key]]
            box = mesh_box([m for _, m in parts])
            if box[0] < -1e-6 or box[1] < -1e-6 or box[2] > BED[0] + 1e-6 or box[3] > BED[1] + 1e-6:
                raise ValueError(f"{placement.piece_id} on {name} is off the bed: {box}")
            objects.append((placement.piece_id, parts))
            meshes += [m for _, m in parts]
            g = pb.measure(piece, grams_cache)["grams"]
            grams += g
            minutes += g * pb.MIN_PER_GRAM[pb.TIME_CLASS[piece["type"]]]
        minutes += pb.PREP_MINUTES
        write_3mf(out / f"{name}.3mf", objects, title=name)
        write_stl(out / f"{name}.stl", meshes, title=name)
        (out / f"{name}.svg").write_text(plate_svg(plate, footprints, by_id), encoding="utf-8")
        rows.append((plate, grams, minutes))
        print(f"{name}: {len(plate.placements)} pieces, {grams:.1f} g, {minutes:.0f} min", flush=True)
    (out / "README.md").write_text(readme(rows, by_id), encoding="utf-8")


def mesh_box(meshes: Sequence[Mesh]) -> tuple[float, float, float, float]:
    xs = [v[0] for vs, _ in meshes for v in vs]
    ys = [v[1] for vs, _ in meshes for v in vs]
    return min(xs), min(ys), max(xs), max(ys)


def readme(rows: Sequence[tuple[Plate, float, float]], by_id: dict[str, dict[str, Any]]) -> str:
    total_g = sum(g for _, g, _ in rows)
    total_min = sum(m for _, _, m in rows)
    pieces = sum(len(p.placements) for p, _, _ in rows)
    lines = [
        "# Final print plates (#254)",
        "",
        f"The full 5-player set (trimmed in #248, {pieces} pieces) on {len(rows)} plates, "
        f"for a {BED[0]:g} x {BED[1]:g} mm bed with a {MARGIN:g} mm margin and {GAP:g} mm "
        "between pieces. Made by `uv run python scripts/final_plates.py`.",
        "",
        "Per plate: a `.3mf` (one object per piece, already placed), an `.stl` (the whole "
        "plate as one mesh) and an `.svg` (the layout seen from above). One color per plate. "
        "The two-color parts: the river inlays and the die's icon inlays are plates of "
        "their own; each QR plate is one object of two parts, `base` (white) and `modules` "
        "(black): give the modules the black filament in the slicer.",
        "",
        "Grams and time are estimates by the `_docs/print-budget.md` method (Bambu Lab A1, "
        "0.4 mm nozzle, PLA, 0.2 mm layers, 2 walls, 15% infill; about 10% on grams and "
        "15% on time), with 6 min of prep per plate. Every plate fits the 200 mm bed.",
        "",
        "Print the plates in their number order: the board (river, inlays, canals, "
        "floodgates and debt), the roulette and the clusters, the players' pegs and "
        "bodegas, the die, the QR plates, and the box last, to check it against the "
        "printed pieces.",
        "",
        "| Plate | Filament | Contents | Grams | Time |",
        "| --- | --- | --- | ---: | ---: |",
    ]
    for plate, grams, minutes in rows:
        contents = ", ".join(f"{n} {label}" for label, n in plate_contents(plate, by_id).items())
        lines.append(f"| `{plate_name(plate)}` | {FILAMENT.get(plate.color_group, plate.color_group)} "
                     f"| {contents} | {grams:.1f} | {minutes // 60:.0f} h {minutes % 60:02.0f} min |")
    lines.append(f"| **Total** | | {pieces} pieces | **{total_g:.0f}** | "
                 f"**{total_min / 60:.1f} h** |")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--list", action="store_true", help="print the plate list only (no CAD)")
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)
    if args.list:
        pieces, by_id = set_pieces()
        for plate in final_plates(pieces):
            contents = ", ".join(f"{n} {k}" for k, n in plate_contents(plate, by_id).items())
            print(f"{plate_name(plate)}: {contents}")
        return 0
    build(args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
