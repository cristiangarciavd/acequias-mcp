"""Lifters for the printed box base (#261): grape lifters, trays and L profiles."""

import importlib
import importlib.util
import re
import sys
import zipfile
from pathlib import Path

import pytest

from acequias.cad.box_dims import (
    COMPARTMENTS,
    DEFAULT_DEPTH,
    DEFAULT_FLOOR,
    DEFAULT_INNER_WALL,
    DEFAULT_RIVER_HEIGHT,
    DEFAULT_WALL,
    box_layout,
)
from acequias.cad.lifter_dims import (
    GRIP_RISE,
    ROULETTE_MARGIN,
    SLIDE_CLEARANCE,
    VARIANTS,
    WALL_TOP,
    grape_lifters,
    rect_lifters,
    roulette_clearance,
    strip_points,
)

CAD_REASON = "needs the optional 'cad' extra (build123d, trimesh): uv sync --extra cad"
cad = pytest.mark.skipif(
    not all(importlib.util.find_spec(name) for name in ("build123d", "trimesh")), reason=CAD_REASON
)

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
lp = importlib.import_module("lifter_plates")


# --- The printed box stays as it is (no CAD) ---------------------------------------


def test_the_box_sizes_are_the_printed_ones():
    # The base and the lid are printed (#250): the lifters must fit them as they are.
    layout = box_layout()
    assert layout.size == pytest.approx((173.9, 181.8), abs=1e-6)
    assert (DEFAULT_WALL, DEFAULT_INNER_WALL, DEFAULT_FLOOR) == (1.2, 0.8, 1.2)
    assert (DEFAULT_DEPTH, DEFAULT_RIVER_HEIGHT) == (51.5, 35.0)
    assert layout.grape_radius == pytest.approx(16.75)
    sizes = {name: (round(w, 1), round(h, 1)) for name, (_, _, w, h) in layout.compartments.items()}
    assert sizes == {"row.0": (100.0, 24.0), "row.1": (35.0, 24.0), "row.2": (34.9, 24.0),
                     **{f"side.{i}": (40.7, 13.5) for i in range(6)}}


# --- Plan (no CAD) -------------------------------------------------------------


def test_every_pocket_gets_a_lifter_in_every_variant():
    layout = box_layout()
    grapes = grape_lifters()
    assert [g.index for g in grapes] == list(range(len(layout.grapes)))
    for variant in VARIANTS:
        lifters = rect_lifters(variant)
        assert [r.compartment for r in lifters] == list(COMPARTMENTS)
        assert all(r.name.startswith(f"{variant}-") for r in lifters)
    names = [g.name for g in grapes] + [r.name for v in VARIANTS for r in rect_lifters(v)]
    assert len(names) == len(set(names)) == 10 + 2 * 9
    assert "lifter-grape-3" in names and "tray-side-2" in names and "L-row-0" in names


def test_the_slide_clearance_is_small_and_loose():
    assert 0.3 <= SLIDE_CLEARANCE <= 0.4
    for variant in VARIANTS:
        for r in rect_lifters(variant):
            _, _, w, h = r.rect
            assert r.size == pytest.approx((w - 2 * SLIDE_CLEARANCE, h - 2 * SLIDE_CLEARANCE))


def test_grips_rise_only_at_the_outer_wall_and_clear_the_roulette():
    layout = box_layout()
    for g in grape_lifters():
        if g.grip:
            assert g.top == WALL_TOP + GRIP_RISE
            gap = min(roulette_clearance(x, y, layout) for x, y in strip_points(layout, g.center, g.angle))
            assert gap >= ROULETTE_MARGIN
        else:
            assert g.top == WALL_TOP
    # The interior grapes are flush; the corners always have room for a grip.
    assert {g.index for g in grape_lifters() if not g.grip} >= {6, 7, 8}
    assert {g.index for g in grape_lifters() if g.grip} >= {0, 4}
    for variant in VARIANTS:
        lifters = {r.compartment: r for r in rect_lifters(variant)}
        assert lifters["row.1"].tab is None  # interior: flush with the walls
        assert lifters["side.0"].tab is not None  # the north-east corner
        for r in lifters.values():
            if r.tab is None:
                assert r.top == WALL_TOP
                continue
            cx, cy, w, h = r.tab_rect()
            corners = [(cx + sx * w / 2, cy + sy * h / 2) for sx in (-1, 1) for sy in (-1, 1)]
            assert min(roulette_clearance(x, y, layout) for x, y in corners) >= ROULETTE_MARGIN
            # Against the outer wall, SLIDE_CLEARANCE from it.
            hx = layout.inner[0] / 2
            assert r.side == "E" and cx + w / 2 == pytest.approx(hx - SLIDE_CLEARANCE)


def test_the_plates_keep_each_variant_apart():
    plates, by_id = lp.plan()
    names = [lp.plate_name(p, plates) for p in plates]
    assert names == ["plate-1-box-base", "plate-2-grapes-trays", "plate-3-grapes-L"]
    for plate, variant in zip(plates[1:], VARIANTS):
        kinds = [by_id[p.piece_id][0] for p in plate.placements]
        assert sorted(set(kinds)) == sorted({"grape", variant})
        assert kinds.count("grape") == 10 and kinds.count(variant) == 9
        for p in plate.placements:
            assert 0 < p.x < lp.BED[0] and 0 < p.y < lp.BED[1]


# --- CAD ------------------------------------------------------------------------


@pytest.fixture(scope="module")
def base():
    from acequias.cad.box import box_base

    return box_base()


@pytest.fixture(scope="module")
def solids():
    from acequias.cad.lifters import all_lifter_solids

    return {name: solid for items in all_lifter_solids().values() for name, solid in items}


def _overlap(a, b) -> float:
    shared = a.intersect(b)
    if shared is None:
        return 0.0
    parts = shared if isinstance(shared, list) else [shared]  # a ShapeList where pieces split
    return sum(s.volume for part in parts for s in part.solids())


@cad
def test_every_lifter_is_one_watertight_solid(solids, tmp_path):
    import trimesh

    from acequias.cad.hex_tile import export_stl

    assert len(solids) == 28
    for name, solid in solids.items():
        mesh = trimesh.load_mesh(export_stl(solid, tmp_path / f"{name}.stl"), file_type="stl")
        assert mesh.is_watertight, name


@cad
def test_no_lifter_hits_the_base(base, solids):
    for name, solid in solids.items():
        assert _overlap(base, solid) < 1e-6, name
        assert solid.bounding_box().min.Z == pytest.approx(DEFAULT_FLOOR, abs=1e-6), name


@cad
@pytest.mark.parametrize("name", ["lifter-grape-0", "lifter-grape-7", "tray-side-0", "tray-row-1",
                                  "L-row-0", "L-side-3"])
def test_lifters_slide_with_small_gaps(base, solids, name):
    # Shifted by just under the clearance it still clears every wall; by a little more it hits one.
    solid = solids[name]
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        near = SLIDE_CLEARANCE - 0.02
        assert _overlap(base, solid.translate((dx * near, dy * near, 0))) < 1e-6, (name, dx, dy)
        far = SLIDE_CLEARANCE + 0.1
        assert _overlap(base, solid.translate((dx * far, dy * far, 0))) > 1e-3, (name, dx, dy)


@cad
def test_no_gap_lets_a_piece_drop_under_a_lifter():
    from acequias.cad.lifters import largest_gap, thinnest_piece

    piece, size = thinnest_piece()
    assert piece.startswith("debt_token") and size == pytest.approx(2.0, abs=1e-3)
    assert largest_gap() < size / 4


@cad
def test_nothing_rises_under_the_roulette_and_grips_stay_under_the_lid(solids):
    from acequias.cad.box import QR_PLATE_THICKNESS
    from acequias.cad.box_dims import ROULETTE_HEADROOM

    layout = box_layout()
    flush = DEFAULT_FLOOR + WALL_TOP
    under_qr = DEFAULT_FLOOR + DEFAULT_DEPTH - QR_PLATE_THICKNESS - ROULETTE_HEADROOM
    for name, solid in solids.items():
        top = solid.bounding_box().max.Z
        assert top <= under_qr, name
        assert top == pytest.approx(flush, abs=1e-6) or top == pytest.approx(flush + GRIP_RISE, abs=1e-6)
        high = [v for v in solid.vertices() if v.Z > flush + 1e-6]
        assert all(roulette_clearance(v.X, v.Y, layout) >= ROULETTE_MARGIN - 1e-6 for v in high), name


@cad
def test_grips_do_not_touch_the_closed_lid(base, solids):
    from build123d import Compound

    from acequias.cad.box import box_assembly

    lid = dict(box_assembly(base=base))["box_lid"]
    gripped = [s for s in solids.values() if s.bounding_box().max.Z > DEFAULT_FLOOR + WALL_TOP + 1e-6]
    assert gripped
    assert _overlap(lid, Compound(gripped)) < 1e-6


@cad
@pytest.mark.parametrize("variant", VARIANTS)
def test_the_set_still_fits_with_the_lifters(variant):
    from acequias.cad.lifters import lifter_fit_report

    rows = lifter_fit_report(variant)
    assert [row for row in rows if not row.fits] == []
    assert {row.space for row in rows} >= set(COMPARTMENTS) | {f"grape {i}" for i in range(10)}


@cad
def test_the_script_writes_the_project_and_stls(tmp_path):
    lp.build(tmp_path)
    stls = sorted(p.stem for p in (tmp_path / "stl").glob("*.stl"))
    assert len(stls) == 28 and "lifter-grape-9" in stls and "L-side-5" in stls
    with zipfile.ZipFile(tmp_path / f"{lp.PROJECT_NAME}.3mf") as archive:
        config = archive.read("Metadata/model_settings.config").decode()
    plates = re.findall(r'key="plater_name" value="([^"]+)"', config)
    assert plates == ["plate-1-box-base", "plate-2-grapes-trays", "plate-3-grapes-L"]
    assert 'value="tray-side-2"' in config and 'value="L-row-0"' in config
    assert "README.md" in {p.name for p in tmp_path.iterdir()}
