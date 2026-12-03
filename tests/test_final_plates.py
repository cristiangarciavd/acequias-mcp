"""scripts/final_plates.py (#254): the final plate list, the 200 mm bed, and the writers.

No CAD: the plate list comes from the footprints, the writers get tiny meshes.
"""

from __future__ import annotations

import importlib
import itertools
import math
import struct
import sys
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from pathlib import Path

import pytest

from acequias.cad.piece_set import set_entries
from acequias.plate import CircleFootprint, HexFootprint, Piece, RectFootprint, pack_plates

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
fp = importlib.import_module("final_plates")


@pytest.fixture(scope="module")
def plan():
    pieces, by_id = fp.set_pieces()
    return pieces, by_id, fp.final_plates(pieces)


def test_every_piece_of_the_set_is_on_exactly_one_plate(plan):
    pieces, by_id, plates = plan
    ids = [p.piece_id for plate in plates for p in plate.placements]
    assert len(ids) == len(set(ids)) == len(pieces)
    assert set(ids) == {p.id for p in pieces}
    want: Counter[str] = Counter()
    for entry in set_entries():
        want[(fp.piece_label(entry["piece"]), entry["color"])] += entry["count"]
    colors = {p.id: p.color_group for p in pieces}
    got = Counter((fp.piece_label(by_id[i]), colors[i]) for i in ids)
    assert got == want
    assert sum(want.values()) == 279  # the trimmed set (#248)


def test_one_color_per_plate_in_print_order(plan):
    pieces, _, plates = plan
    colors = {p.id: p.color_group for p in pieces}
    assert [p.number for p in plates] == list(range(1, len(plates) + 1))
    for plate in plates:
        assert {colors[p.piece_id] for p in plate.placements} == {plate.color_group}
    order = [fp.PRINT_ORDER.index(p.color_group) for p in plates]
    assert order == sorted(order)
    assert plates[-1].color_group == "box"


def test_plate_counts(plan):
    _, _, plates = plan
    assert Counter(p.color_group for p in plates) == {
        "brown": 1, "light_blue": 1, "neutral": 3, "black": 2, "violet": 1, "red": 1,
        "fluorescent_green": 1, "player1": 1, "player2": 1, "player3": 1, "player4": 1,
        "player5": 1, "die": 1, "die_icons": 1, "white": 1, "box": 2,
    }


def _check_plate(plate, footprints, bed, margin, gap):
    for p in plate.placements:
        x0, y0, x1, y1 = fp.extent(footprints[p.piece_id], p.x, p.y)
        assert x0 >= margin - 1e-9 and y0 >= margin - 1e-9
        assert x1 <= bed[0] - margin + 1e-9 and y1 <= bed[1] - margin + 1e-9
    for a, b in itertools.combinations(plate.placements, 2):
        fa, fb = footprints[a.piece_id], footprints[b.piece_id]
        if isinstance(fa, HexFootprint) and isinstance(fb, HexFootprint):
            # Honeycomb: centers at least a width plus the gap apart (flat to flat).
            assert math.dist((a.x, a.y), (b.x, b.y)) >= max(fa.width, fb.width) + gap - 1e-6
        else:
            ea, eb = fp.extent(fa, a.x, a.y), fp.extent(fb, b.x, b.y)
            apart_x = max(eb[0] - ea[2], ea[0] - eb[2])
            apart_y = max(eb[1] - ea[3], ea[1] - eb[3])
            assert max(apart_x, apart_y) >= gap - 1e-6, (a.piece_id, b.piece_id)


def test_no_plate_leaves_the_200_mm_bed_or_overlaps(plan):
    pieces, _, plates = plan
    footprints = {p.id: p.footprint for p in pieces}
    assert fp.BED == (200.0, 200.0)
    for plate in plates:
        _check_plate(plate, footprints, fp.BED, fp.MARGIN, fp.GAP)


def test_pack_plates_shelves_small_pieces_beside_large_ones():
    pieces = [Piece(f"w{i}", RectFootprint(30, 60), "c") for i in range(3)]
    pieces += [Piece(f"c{i}", CircleFootprint(10), "c") for i in range(20)]
    pieces += [Piece(f"h{i}", HexFootprint(10), "c") for i in range(5)]
    plates = pack_plates(pieces, bed=(120, 120), margin=5, gap=2)
    # Squares on one plate (a 30 x 60 grid cell for each circle would need more),
    # hexes on their own.
    assert [len(p.placements) for p in plates] == [23, 5]
    footprints = {p.id: p.footprint for p in pieces}
    for plate in plates:
        _check_plate(plate, footprints, (120, 120), 5, 2)


def test_pack_plates_spills_onto_a_new_plate():
    pieces = [Piece(f"r{i}", RectFootprint(100, 100), "c") for i in range(3)]
    plates = pack_plates(pieces, bed=(110, 110), margin=5, gap=2)
    assert [len(p.placements) for p in plates] == [1, 1, 1]
    with pytest.raises(ValueError, match="too big"):
        pack_plates([Piece("big", RectFootprint(101, 10), "c")], bed=(110, 110), margin=5)


TETRA = ([(0, 0, 0), (10, 0, 0), (0, 10, 0), (0, 0, 10)], [(0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)])


def test_write_3mf(tmp_path):
    path = tmp_path / "plate.3mf"
    fp.write_3mf(path, [("one", [("body", TETRA)]), ("qr", [("base", TETRA), ("modules", TETRA)])])
    with zipfile.ZipFile(path) as archive:
        assert {"[Content_Types].xml", "_rels/.rels", "3D/3dmodel.model"} <= set(archive.namelist())
        root = ET.fromstring(archive.read("3D/3dmodel.model"))
    ns = {"m": fp.CORE_NS}
    assert root.get("unit") == "millimeter"
    objects = root.findall("m:resources/m:object", ns)
    assert len(objects) == 4  # one mesh, two part meshes and their components object
    assert len(root.findall("m:build/m:item", ns)) == 2
    assert len(objects[0].findall("m:mesh/m:vertices/m:vertex", ns)) == 4
    assert len(objects[3].findall("m:components/m:component", ns)) == 2


def test_write_stl(tmp_path):
    path = tmp_path / "plate.stl"
    fp.write_stl(path, [TETRA, TETRA])
    data = path.read_bytes()
    assert struct.unpack("<I", data[80:84])[0] == 8
    assert len(data) == 84 + 8 * 50


def test_plate_svg_draws_every_piece(plan):
    pieces, by_id, plates = plan
    footprints = {p.id: p.footprint for p in pieces}
    for plate in plates:
        root = ET.fromstring(fp.plate_svg(plate, footprints, by_id))
        shapes = [e for e in root if e.tag.split("}")[-1] in ("polygon", "circle", "rect")]
        assert len(shapes) == len(plate.placements) + 2  # the bed and its margin


def read_bambu_project(path):
    """The plates of a Bambu Studio project 3MF as ``[(name, {object name: [(slot, part
    name)]}, {object name: (x, y)})]``, and its filament colors (slot n is the n-th)."""
    with zipfile.ZipFile(path) as archive:
        settings = ET.fromstring(archive.read("Metadata/model_settings.config"))
        model = ET.fromstring(archive.read("3D/3dmodel.model"))
        colors = fp.json.loads(archive.read("Metadata/project_settings.config"))["filament_colour"]
        mesh_file = archive.read("3D/Objects/acequias-full-set.model")
    ns = {"m": fp.CORE_NS, "p": fp.PROD_NS}
    meshes = {o.get("id") for o in ET.fromstring(mesh_file).findall("m:resources/m:object", ns)}
    meta = lambda e, key: e.find(f"metadata[@key='{key}']").get("value")  # noqa: E731
    items = {i.get("objectid"): [float(v) for v in i.get("transform").split()[9:11]]
             for i in model.findall("m:build/m:item", ns)}
    for obj in model.findall("m:resources/m:object", ns):
        for comp in obj.findall("m:components/m:component", ns):
            assert comp.get(f"{{{fp.PROD_NS}}}path") == "/3D/Objects/acequias-full-set.model"
            assert comp.get("objectid") in meshes
    objects = {o.get("id"): o for o in settings.findall("object")}
    plates = []
    for plate in settings.findall("plate"):
        parts, where = {}, {}
        for inst in plate.findall("model_instance"):
            obj = objects[meta(inst, "object_id")]
            name = meta(obj, "name")
            parts[name] = [(int(meta(p, "extruder")), meta(p, "name")) for p in obj.findall("part")]
            assert int(meta(obj, "extruder")) == parts[name][0][0]
            where[name] = items[obj.get("id")]
        plates.append((meta(plate, "plater_name"), parts, where))
    return plates, colors


def test_bambu_project_holds_every_plate_on_its_filament(plan, tmp_path):
    pieces, by_id, plates = plan
    project = fp.project_plates(plates, by_id)
    meshes = {k: TETRA for _, objects in project for _, parts, _ in objects for _, k, _ in parts}
    path = tmp_path / "set.3mf"
    fp.write_bambu_project(path, project, meshes, list(fp.FILAMENT_COLORS.values()))
    got, colors = read_bambu_project(path)

    assert colors == list(fp.FILAMENT_COLORS.values())
    assert len(set(colors)) == len(colors) == 16
    assert colors[fp.filament_slot("black") - 1] == "#000000"
    assert colors[fp.filament_slot("white") - 1] == "#FFFFFF"
    assert len(got) == len(plates) == 20
    for plate, (name, parts, where) in zip(plates, got):
        assert name == fp.plate_name(plate)
        assert list(parts) == [p.piece_id for p in plate.placements]
        ox, oy = fp.plate_origin(plate.number - 1, 20)
        for p in plate.placements:
            slots = parts[p.piece_id]
            if by_id[p.piece_id]["type"] == "qr_plate":
                assert [n for _, n in slots] == [
                    f"{p.piece_id} base", f"{p.piece_id} modules"]
                assert [colors[s - 1] for s, _ in slots] == ["#FFFFFF", "#000000"]
            else:
                assert slots == [(fp.filament_slot(plate.color_group), p.piece_id)]
                assert colors[slots[0][0] - 1] == fp.FILAMENT_COLORS[plate.color_group]
            x, y = where[p.piece_id]
            assert x == pytest.approx(ox + fp.BED_OFFSET[0] + p.x, abs=1e-3)
            assert y == pytest.approx(oy + fp.BED_OFFSET[1] + p.y, abs=1e-3)
            # Inside that plate's A1 bed, in Bambu Studio's plate grid.
            assert ox <= x <= ox + fp.PRINTER_BED[0] and oy <= y <= oy + fp.PRINTER_BED[1]


def test_bambu_plate_grid():
    # Bambu Studio: about sqrt(n) columns, rounded up; a bed and a fifth apart.
    stride = 256 * 1.2
    assert fp.plate_origin(0, 4) == (0, 0)
    assert fp.plate_origin(2, 4) == (0, pytest.approx(-stride))
    assert fp.plate_origin(4, 20) == (pytest.approx(4 * stride), 0)
    assert fp.plate_origin(5, 20) == (0, pytest.approx(-stride))
    assert fp.plate_origin(19, 20) == (pytest.approx(4 * stride), pytest.approx(-3 * stride))


# --- never overwrite (#263): no CAD needed, the check runs before any build ---

lp = importlib.import_module("lifter_plates")
SCRIPT_MODULES = [fp, lp]


@pytest.mark.parametrize("mod", SCRIPT_MODULES)
@pytest.mark.parametrize("name", ["acequias-full-set.3mf", ".hidden", "README.md"])
def test_non_empty_out_is_refused_and_untouched(mod, name, tmp_path):
    (tmp_path / name).write_bytes(b"owner edit")
    before = (tmp_path / name).stat().st_mtime_ns
    with pytest.raises(SystemExit) as err:
        mod.main(["--out", str(tmp_path)])
    assert str(tmp_path) in str(err.value) and "--out" in str(err.value)
    assert [p.name for p in tmp_path.iterdir()] == [name]
    assert (tmp_path / name).read_bytes() == b"owner edit"
    assert (tmp_path / name).stat().st_mtime_ns == before


@pytest.mark.parametrize("mod", SCRIPT_MODULES)
def test_out_that_is_a_file_is_refused(mod, tmp_path):
    target = tmp_path / "file.txt"
    target.write_text("x")
    with pytest.raises(SystemExit) as err:
        mod.main(["--out", str(target)])
    assert "is a file" in str(err.value)


@pytest.mark.parametrize("mod", SCRIPT_MODULES)
def test_list_works_with_non_empty_out(mod, tmp_path, capsys):
    (tmp_path / "keep.txt").write_text("x")
    assert mod.main(["--list", "--out", str(tmp_path)]) == 0
    assert capsys.readouterr().out
    assert [p.name for p in tmp_path.iterdir()] == ["keep.txt"]


@pytest.mark.parametrize("mod", SCRIPT_MODULES)
def test_new_and_empty_out_pass_the_check(mod, tmp_path):
    fp.check_out(tmp_path, "cmd")
    fp.check_out(tmp_path / "new", "cmd")


@pytest.mark.parametrize("mod", SCRIPT_MODULES)
def test_no_force_flag(mod, capsys):
    with pytest.raises(SystemExit):
        mod.main(["--help"])
    assert "force" not in capsys.readouterr().out.lower()
