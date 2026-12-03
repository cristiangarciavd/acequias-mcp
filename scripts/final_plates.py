"""Final print plates for the full 5-player set (#254): 3MF, STL and layout SVG per plate.

Usage (from the repo root; needs the ``cad`` extra):

    uv run python scripts/final_plates.py --out output/final-print-2   # a new (or empty) folder
    uv run python scripts/final_plates.py --list         # the plate list only, no CAD

Output folders are never overwritten: the script exits before any CAD work if ``--out``
(default ``output/final-print/``) already holds any file, hidden ones included, or is a
file. Pick a new folder name each time.

Every piece of ``acequias.cad.piece_set.set_entries()`` (the trimmed set, #248) goes on a
``BED`` bed with a ``MARGIN`` margin and ``GAP`` between pieces, laid out by
``acequias.plate.pack_plates``: one color per plate, plates in ``PRINT_ORDER``. Per plate it
writes ``plate-NN-<color>.3mf`` (one object per piece, already placed; the QR plates are one
object of two parts, the white base and the black modules), ``.stl`` (all pieces in one
mesh) and ``.svg`` (the layout seen from above), and ``README.md`` with grams and time per
plate (the ``_docs/print-budget.md`` method, ``scripts/print_budget.py``). It also writes
``acequias-full-set.3mf`` (#76): one Bambu Studio project with every plate, each on its own
Bambu plate and each color on its own filament slot (``FILAMENT_COLORS``).

The per-plate 3MF writer is a minimal one (3MF core spec, no extensions); the project
writer mirrors Bambu Studio 2.8's project layout. No new dependency.
"""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
import uuid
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


# --- Bambu Studio project (no CAD) ----------------------------------------------

PROJECT_NAME = "acequias-full-set"
"""The Bambu Studio project with every plate: ``<PROJECT_NAME>.3mf``."""
FILAMENT_COLORS = {
    "brown": "#7A4A24", "light_blue": "#6EC6F0", "neutral": "#B8B8B8", "black": "#000000",
    "violet": "#6A2C91", "red": "#C1272D", "fluorescent_green": "#39FF14",
    "player1": "#1565C0", "player2": "#F9A825", "player3": "#2E7D32", "player4": "#EF6C00",
    "player5": "#EC407A", "die": "#F2E6D0", "die_icons": "#8B0000", "white": "#FFFFFF",
    "box": "#C8A165",
}
"""One filament slot per color group, in ``PRINT_ORDER``: slot ``n`` is the ``n``-th key.
The colors only tell the slots apart in Bambu Studio; black and white are real, the
others are placeholders for whatever filament the owner loads."""
QR_MODULES_COLOR = "black"
"""The QR plates' ``modules`` part prints in this slot's filament (the base in ``white``)."""
PRINTER_BED = (256.0, 256.0)
"""The Bambu Lab A1 bed in mm. Our plates use only the ``BED`` area of it."""
BED_OFFSET = ((PRINTER_BED[0] - BED[0]) / 2, 0.0)
"""Where the ``BED`` area sits on the A1 bed: centered in x, at the front, so the prime
tower (two-color plates) has room behind it."""
PLATE_GAP = 1 / 5
"""Bambu Studio lays plates out in a grid, a fifth of a bed apart."""
BAMBU_VERSION = "02.08.02.61"
"""The Bambu Studio version whose project format this mirrors."""
BAMBU_NS = "http://schemas.bambulab.com/package/2021"
PROD_NS = "http://schemas.microsoft.com/3dmanufacturing/production/2015/06"
REL_3DMODEL = "http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"

ProjectObject = tuple[str, Sequence[tuple[str, str, int]], tuple[float, float]]
"""One object of a project plate: its name, its parts (part name, mesh key, filament slot
from 1) and where its mesh origin goes on the ``BED`` area (x, y in mm)."""


def filament_slot(color_group: str, part: str = "body") -> int:
    """The filament slot (from 1) of ``part`` of a piece in ``color_group``."""
    color = QR_MODULES_COLOR if part == "modules" else color_group
    return list(FILAMENT_COLORS).index(color) + 1


def piece_parts(piece: dict[str, Any]) -> list[str]:
    """The part names of a piece, as ``piece_meshes`` makes them."""
    return ["base", "modules"] if piece["type"] == "qr_plate" else ["body"]


def mesh_key(piece: dict[str, Any], part: str) -> str:
    return json.dumps(piece, sort_keys=True) + "/" + part


def project_plates(plates: Sequence[Plate], by_id: dict[str, dict[str, Any]]
                   ) -> list[tuple[str, list[ProjectObject]]]:
    """Every plate as ``(name, objects)`` for ``write_bambu_project``: one object per piece."""
    return [(plate_name(plate), [
        (p.piece_id,
         [(part, mesh_key(by_id[p.piece_id], part), filament_slot(plate.color_group, part))
          for part in piece_parts(by_id[p.piece_id])],
         (p.x, p.y))
        for p in plate.placements]) for plate in plates]


def plate_origin(index: int, count: int) -> tuple[float, float]:
    """Where Bambu Studio puts plate ``index`` (from 0) of ``count``: a grid of about
    sqrt(count) columns (rounded up), left to right, rows going to the front (-y)."""
    root = math.sqrt(count)
    columns = max(1, round(root) + (1 if root > round(root) else 0))
    row, column = divmod(index, columns)
    return (column * PRINTER_BED[0] * (1 + PLATE_GAP), -row * PRINTER_BED[1] * (1 + PLATE_GAP))


def _uuid(*key: object) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "acequias/" + "/".join(map(str, key))))


def project_settings(filaments: Sequence[str], plates: int) -> dict[str, Any]:
    """The project settings Bambu Studio reads: a Bambu Lab A1 with a 0.4 mm nozzle,
    generic PLA in every slot, one slot per color in ``filaments``. Keys left out keep
    Bambu Studio's own values for those presets."""
    n = len(filaments)

    def each(value: str) -> list[str]:
        return [value] * n

    return {
        "name": "project_settings",
        "from": "project",
        "version": BAMBU_VERSION,
        "printer_technology": "FFF",
        "printer_model": "Bambu Lab A1",
        "printer_settings_id": "Bambu Lab A1 0.4 nozzle",
        "printer_variant": "0.4",
        "printer_structure": "i3",
        "nozzle_diameter": ["0.4"],
        "printable_area": ["0x0", f"{PRINTER_BED[0]:g}x0",
                           f"{PRINTER_BED[0]:g}x{PRINTER_BED[1]:g}", f"0x{PRINTER_BED[1]:g}"],
        "printable_height": "256",
        "bed_exclude_area": [],
        "curr_bed_type": "Textured PEI Plate",
        "extruder_type": ["Direct Drive"],
        "extruder_variant_list": ["Direct Drive Standard"],
        "printer_extruder_id": ["1"],
        "printer_extruder_variant": ["Direct Drive Standard"],
        "print_settings_id": "0.20mm Standard @BBL A1",
        "default_print_profile": "0.20mm Standard @BBL A1",
        "print_compatible_printers": ["Bambu Lab A1 0.4 nozzle"],
        "print_extruder_id": ["1"],
        "print_extruder_variant": ["Direct Drive Standard"],
        "layer_height": "0.2",
        "print_sequence": "by layer",
        "single_extruder_multi_material": "1",
        "filament_settings_id": each("Generic PLA @BBL A1"),
        "filament_type": each("PLA"),
        "filament_vendor": each("Generic"),
        "filament_ids": each("GFL99"),
        "filament_diameter": each("1.75"),
        "filament_colour": list(filaments),
        "filament_multi_colour": list(filaments),
        "filament_colour_type": each("0"),
        "default_filament_colour": each(""),
        "filament_self_index": [str(i + 1) for i in range(n)],
        "filament_map": each("1"),
        "filament_map_mode": "Auto For Flush",
        "filament_extruder_variant": each("Direct Drive Standard"),
        "filament_nozzle_map": each("0"),
        "flush_multiplier": ["1"],
        "flush_volumes_matrix": ["0" if i == j else "300" for i in range(n) for j in range(n)],
        "flush_volumes_vector": ["140"] * (2 * n),
        "enable_prime_tower": "1",
        "prime_tower_width": "35",
        "wipe_tower_x": ["15"] * plates,
        "wipe_tower_y": [f"{BED[1] + 15:g}"] * plates,
    }


def write_bambu_project(path: Path, plates: Sequence[tuple[str, Sequence[ProjectObject]]],
                        meshes: dict[str, Mesh], filaments: Sequence[str],
                        title: str = "") -> None:
    """Write one Bambu Studio project 3MF: every plate on its own Bambu plate, in order.

    ``meshes`` holds each part's mesh in its own frame, keyed as the objects' parts name
    them; every mesh is written once (in ``3D/Objects/``) and each object is a components
    object over its parts, placed by its build item at its plate's place in Bambu
    Studio's plate grid. ``Metadata/model_settings.config`` gives the plates (name and
    objects) and each object's and part's filament slot; ``Metadata/project_settings.config``
    the printer and one filament per color of ``filaments`` (slot ``n`` is its ``n``-th).
    """
    head = (f'<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" '
            f'xmlns="{CORE_NS}" xmlns:BambuStudio="{BAMBU_NS}" xmlns:p="{PROD_NS}" '
            'requiredextensions="p">\n')
    version = ' <metadata name="BambuStudio:3mfVersion">1</metadata>\n'
    next_id = 1
    mesh_ids: dict[str, int] = {}
    mesh_lines = [head, version, " <resources>\n"]
    for key in sorted({k for _, objects in plates for _, parts, _ in objects for _, k, _ in parts}):
        vertices, triangles = meshes[key]
        mesh_ids[key] = next_id
        mesh_lines.append(f'  <object id="{next_id}" p:UUID="{_uuid("mesh", key)}" type="model">'
                          "<mesh><vertices>\n")
        mesh_lines.extend(f'<vertex x="{x:.4f}" y="{y:.4f}" z="{z:.4f}"/>\n' for x, y, z in vertices)
        mesh_lines.append("</vertices><triangles>\n")
        mesh_lines.extend(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>\n' for a, b, c in triangles)
        mesh_lines.append("</triangles></mesh></object>\n")
        next_id += 1
    mesh_lines.append(" </resources>\n <build/>\n</model>\n")
    mesh_path = f"/3D/Objects/{PROJECT_NAME}.model"
    identity = "1 0 0 0 1 0 0 0 1 0 0 0"

    model = [head, f' <metadata name="Application">BambuStudio-{BAMBU_VERSION}</metadata>\n',
             version, f' <metadata name="Title">{escape(title)}</metadata>\n <resources>\n']
    build = [f' <build p:UUID="{_uuid("build")}">\n']
    settings = ['<?xml version="1.0" encoding="UTF-8"?>\n<config>\n']
    plate_xml: list[str] = []
    identify = 1
    for index, (plate, objects) in enumerate(plates):
        ox, oy = plate_origin(index, len(plates))
        plate_xml.append(f'  <plate>\n    <metadata key="plater_id" value="{index + 1}"/>\n'
                         f'    <metadata key="plater_name" value="{escape(plate)}"/>\n'
                         '    <metadata key="locked" value="false"/>\n'
                         '    <metadata key="filament_map_mode" value="Auto For Flush"/>\n'
                         f'    <metadata key="filament_maps" value="{" ".join(["1"] * len(filaments))}"/>\n')
        for name, parts, (x, y) in objects:
            if not parts:
                raise ValueError(f"object {name!r} has no parts")
            object_id = next_id
            next_id += 1
            comps = "".join(f'    <component p:path="{mesh_path}" objectid="{mesh_ids[k]}" '
                            f'p:UUID="{_uuid("part", plate, name, part)}" transform="{identity}"/>\n'
                            for part, k, _ in parts)
            model.append(f'  <object id="{object_id}" p:UUID="{_uuid("object", plate, name)}" '
                         f'type="model">\n   <components>\n{comps}   </components>\n  </object>\n')
            tx, ty = ox + BED_OFFSET[0] + x, oy + BED_OFFSET[1] + y
            build.append(f'  <item objectid="{object_id}" p:UUID="{_uuid("item", plate, name)}" '
                         f'transform="1 0 0 0 1 0 0 0 1 {tx:.4f} {ty:.4f} 0" printable="1"/>\n')
            settings.append(f'  <object id="{object_id}">\n'
                            f'    <metadata key="name" value="{escape(name)}"/>\n'
                            f'    <metadata key="extruder" value="{parts[0][2]}"/>\n')
            for part, k, slot in parts:
                label = name if len(parts) == 1 else f"{name} {part}"
                settings.append(
                    f'    <part id="{mesh_ids[k]}" subtype="normal_part">\n'
                    f'      <metadata key="name" value="{escape(label)}"/>\n'
                    '      <metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/>\n'
                    f'      <metadata key="extruder" value="{slot}"/>\n    </part>\n')
            settings.append("  </object>\n")
            plate_xml.append("    <model_instance>\n"
                             f'      <metadata key="object_id" value="{object_id}"/>\n'
                             '      <metadata key="instance_id" value="0"/>\n'
                             f'      <metadata key="identify_id" value="{identify}"/>\n'
                             "    </model_instance>\n")
            identify += 1
        plate_xml.append("  </plate>\n")
    model += [" </resources>\n", *build, " </build>\n</model>\n"]
    settings += [*plate_xml, "</config>\n"]
    rels = ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
            ' <Relationship Target="{}" Id="rel-1" Type="' + REL_3DMODEL + '"/>\n'
            "</Relationships>\n")
    files = {
        "[Content_Types].xml": (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\n'
            ' <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>\n'
            ' <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>\n'
            "</Types>\n"),
        "_rels/.rels": rels.format("/3D/3dmodel.model"),
        "3D/_rels/3dmodel.model.rels": rels.format(mesh_path),
        "3D/3dmodel.model": "".join(model),
        mesh_path.lstrip("/"): "".join(mesh_lines),
        "Metadata/model_settings.config": "".join(settings),
        "Metadata/project_settings.config": json.dumps(
            project_settings(filaments, len(plates)), indent=4) + "\n",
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


def out_label(out: Path | None, default: Path) -> str:
    """The ``--out`` value for a README: relative to the repo root when inside it."""
    path = out if out is not None else default
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def check_out(out: Path, command: str) -> None:
    """Exit with one line if ``out`` is a file or a non-empty folder (never overwrite)."""
    if out.exists() and not out.is_dir():
        raise SystemExit(f"{out} is a file, not a folder: pass a new folder with --out")
    if out.is_dir() and any(out.iterdir()):
        raise SystemExit(f"{out} is not empty and is never overwritten: "
                         f"use a new folder, e.g. `{command} --out <new folder>`")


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
    meshes = {mesh_key(json.loads(key), part): mesh
              for key, parts in cache.items() for part, mesh in parts}
    write_bambu_project(out / f"{PROJECT_NAME}.3mf", project_plates(plates, by_id), meshes,
                        list(FILAMENT_COLORS.values()), title="Acequias full set")
    print(f"{PROJECT_NAME}.3mf: {len(plates)} plates, {len(FILAMENT_COLORS)} filaments", flush=True)
    (out / "README.md").write_text(readme(rows, by_id, out), encoding="utf-8")


def mesh_box(meshes: Sequence[Mesh]) -> tuple[float, float, float, float]:
    xs = [v[0] for vs, _ in meshes for v in vs]
    ys = [v[1] for vs, _ in meshes for v in vs]
    return min(xs), min(ys), max(xs), max(ys)


def readme(rows: Sequence[tuple[Plate, float, float]], by_id: dict[str, dict[str, Any]],
           out: Path | None = None) -> str:
    total_g = sum(g for _, g, _ in rows)
    total_min = sum(m for _, _, m in rows)
    pieces = sum(len(p.placements) for p, _, _ in rows)
    lines = [
        "# Final print plates (#254)",
        "",
        f"The full 5-player set (trimmed in #248, {pieces} pieces) on {len(rows)} plates, "
        f"for a {BED[0]:g} x {BED[1]:g} mm bed with a {MARGIN:g} mm margin and {GAP:g} mm "
        "between pieces. Made by "
        f"`uv run python scripts/final_plates.py --out {out_label(out, OUT_DIR)}`. Output "
        "folders are never overwritten: the next run needs a new `--out` folder.",
        "",
        "Per plate: a `.3mf` (one object per piece, already placed), an `.stl` (the whole "
        "plate as one mesh) and an `.svg` (the layout seen from above). One color per plate. "
        "The two-color parts: the river inlays and the die's icon inlays are plates of "
        "their own; each QR plate is one object of two parts, `base` (white) and `modules` "
        "(black): give the modules the black filament in the slicer.",
        "",
        f"`{PROJECT_NAME}.3mf` is all of them in one Bambu Studio project (Bambu Lab A1, "
        "256 mm bed; each plate uses its front 200 mm, centered): one Bambu plate per plate "
        "below, in order, and one filament slot per color, already assigned (the QR "
        "modules on the black slot). Only black and white are real colors; the others "
        "tell the slots apart: set each slot to the filament you load. Slots: "
        + ", ".join(f"{i} {c}" for i, c in enumerate(FILAMENT_COLORS, 1)) + ".",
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
    check_out(args.out, "uv run python scripts/final_plates.py")
    build(args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
