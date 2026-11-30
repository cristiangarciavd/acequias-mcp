"""The storage box (#193, #250): one base and one lid, each at most 200 x 200 mm."""

import importlib.util
import math

import pytest

from acequias.cad.box_dims import (
    BOX_MAX,
    CANAL_HEIGHT,
    CANAL_SIDE,
    CANALS_IN_SET,
    COMPARTMENTS,
    DEFAULT_DEPTH,
    DEFAULT_ENGRAVE_DEPTH,
    DEFAULT_FLOOR,
    DEFAULT_LID_FIT,
    DEFAULT_POCKET_CLEARANCE,
    DEFAULT_RIVER_HEIGHT,
    DEFAULT_RIVER_LENGTH,
    DEFAULT_RIVER_WIDTH,
    DEFAULT_SKIRT,
    DEFAULT_TOP,
    DEFAULT_WALL,
    DEFAULT_WELL_CLEARANCE,
    DIE_GRAPE,
    LEAF_STROKE,
    MIN_WALL,
    PLAYERS,
    QR_SPOT_RIM,
    RIVER_PLAY,
    RIVER_SEGMENT_HEIGHT,
    RIVER_SEGMENTS,
    SIDE_VEIN_WIDTH,
    TITLE,
    TITLE_SIZE,
    TITLE_Y,
    VEIN_WIDTH,
    box_layout,
    leaf_outline,
    leaf_petiole,
    leaf_veins,
    lid_size,
    per_stack,
    stacks_needed,
)
from acequias.cad.footprints import piece_footprint
from acequias.cad.piece_set import DEBT_TOKENS_IN_SET, OWNER_PEGS_PER_PLAYER
from acequias.cad.river_dims import SEGMENT_PLAYERS, segment_size
from acequias.config import preset
from acequias.model import Mode
from acequias.plate import RectFootprint

CAD_REASON = "needs the optional 'cad' extra (build123d, trimesh): uv sync --extra cad"
cad = pytest.mark.skipif(
    not all(importlib.util.find_spec(name) for name in ("build123d", "trimesh")), reason=CAD_REASON
)

BOX = {"wall": DEFAULT_WALL, "pocket_clearance": DEFAULT_POCKET_CLEARANCE,
       "well_clearance": DEFAULT_WELL_CLEARANCE}
RIVER = {"river_length": DEFAULT_RIVER_LENGTH, "river_width": DEFAULT_RIVER_WIDTH}


# --- Layout (no CAD) --------------------------------------------------------------


def test_the_set_counts_come_from_the_config():
    assert CANALS_IN_SET == preset(Mode.NORMAL).bag_size[PLAYERS]
    assert stacks_needed() * int(DEFAULT_RIVER_HEIGHT // CANAL_HEIGHT) >= CANALS_IN_SET
    assert per_stack() == 8


def test_the_river_pocket_holds_the_printed_segments_in_one_stack():
    sizes = [segment_size(p, CANAL_SIDE) for p in SEGMENT_PLAYERS]
    assert RIVER_SEGMENTS == len(SEGMENT_PLAYERS) == 4
    assert DEFAULT_RIVER_LENGTH == pytest.approx(max(y for _, y in sizes) + 2 * RIVER_PLAY, abs=0.1)
    assert DEFAULT_RIVER_WIDTH == pytest.approx(max(x for x, _ in sizes) + 2 * RIVER_PLAY, abs=0.1)
    assert DEFAULT_RIVER_LENGTH >= max(y for _, y in sizes) + 2 * RIVER_PLAY
    assert DEFAULT_RIVER_WIDTH >= max(x for x, _ in sizes) + 2 * RIVER_PLAY
    assert DEFAULT_RIVER_HEIGHT == pytest.approx(RIVER_SEGMENTS * RIVER_SEGMENT_HEIGHT + RIVER_PLAY)


def test_base_and_lid_are_each_at_most_200_mm_square():
    # #250: the owner's print bed is 200 x 200 mm.
    layout = box_layout()
    assert BOX_MAX == 200.0
    assert max(layout.size) <= BOX_MAX
    assert max(lid_size(layout)) <= BOX_MAX
    assert piece_footprint("box_base", **BOX, **RIVER) == RectFootprint(*layout.size)
    assert piece_footprint("box_lid", lid_fit=DEFAULT_LID_FIT, **BOX) == RectFootprint(
        *lid_size(layout)
    )


def test_grapes_hold_the_canal_stacks_and_the_die():
    layout = box_layout()
    assert len(layout.grapes) - 1 >= stacks_needed()  # one grape holds the die
    assert 0 <= DIE_GRAPE < len(layout.grapes)
    assert layout.grape_radius > CANAL_SIDE


def test_walls_between_pockets_are_at_least_one_wall_thick():
    layout = box_layout()
    r, wall = layout.grape_radius, layout.inner_wall
    w, h = layout.inner
    for i, a in enumerate(layout.grapes):
        # half an inner wall, then the outer wall
        assert abs(a[0]) + r <= w / 2 - wall / 2 + 1e-6 and abs(a[1]) + r <= h / 2 - wall / 2 + 1e-6
        for b in layout.grapes[i + 1:]:
            assert math.dist(a, b) - 2 * r >= wall - 1e-6


def _corners(rect):
    cx, cy, w, h = rect
    return cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2


def test_river_compartments_and_grapes_do_not_overlap():
    layout = box_layout()
    spaces = [layout.river, *layout.compartments.values()]
    spaces += [(x, y, 2 * layout.grape_radius, 2 * layout.grape_radius) for x, y in layout.grapes]
    w, h = layout.inner
    for i, a in enumerate(spaces):
        ax0, ay0, ax1, ay1 = _corners(a)
        assert ax0 >= -w / 2 - 1e-6 and ax1 <= w / 2 + 1e-6
        assert ay0 >= -h / 2 - 1e-6 and ay1 <= h / 2 + 1e-6
        for b in spaces[i + 1:]:
            bx0, by0, bx1, by1 = _corners(b)
            gap = max(bx0 - ax1, ax0 - bx1, by0 - ay1, ay0 - by1)
            assert gap >= layout.inner_wall - 1e-6


def test_every_compartment_is_assigned_once_and_the_set_is_covered():
    assert set(COMPARTMENTS) == set(box_layout().compartments)
    holds = list(COMPARTMENTS.values())
    assert sorted(h for h in holds if h.startswith("owner_token")) == [
        f"owner_token:{p}" for p in range(1, PLAYERS + 1)
    ]
    assert {"vineyard_cluster", "bodega_token", "floodgate", "debt_token"} <= set(holds)


# --- Built pieces (CAD) -------------------------------------------------------------


@pytest.fixture(scope="module")
def base():
    from acequias.cad.box import box_base

    return box_base()


@pytest.fixture(scope="module")
def lid():
    from acequias.cad.box import box_lid

    return box_lid()


def _mesh(solid, tmp_path, name):
    import trimesh

    from acequias.cad.hex_tile import export_stl

    path = export_stl(solid, tmp_path / f"{name}.stl")
    return trimesh.load_mesh(path, file_type="stl")


@cad
def test_base_is_one_watertight_solid_of_its_footprint(base, tmp_path):
    box = base.bounding_box()
    layout = box_layout()
    assert box.size.X == pytest.approx(layout.size[0], abs=0.05)
    assert box.size.Y == pytest.approx(layout.size[1], abs=0.05)
    assert box.size.Z == pytest.approx(DEFAULT_FLOOR + DEFAULT_DEPTH, abs=1e-3)
    assert box.min.Z == pytest.approx(0, abs=1e-6)
    assert _mesh(base, tmp_path, "base").is_watertight


@cad
def test_lid_is_one_watertight_solid_of_its_footprint(lid, tmp_path):
    box = lid.bounding_box()
    size = lid_size(box_layout())
    assert box.size.X == pytest.approx(size[0], abs=0.05)
    assert box.size.Y == pytest.approx(size[1], abs=0.05)
    assert box.size.Z == pytest.approx(DEFAULT_TOP + DEFAULT_SKIRT, abs=1e-3)
    assert _mesh(lid, tmp_path, "lid").is_watertight


@cad
def test_box_is_cheap_in_filament(base, lid):
    # Thin walls (0.8 mm inside, 1.2 mm outer): under 185 cm3 for both prints (about 175
    # since #250; the vine leaf of #193 was about 213).
    assert (base.volume + lid.volume) / 1000 < 185


@cad
def test_a_full_five_player_set_fits():
    from acequias.cad.box import box_fit_report

    rows = box_fit_report()
    assert [row for row in rows if not row.fits] == []
    spaces = {row.space for row in rows}
    assert {f"grape {i}" for i in range(stacks_needed() + 1)} <= spaces
    assert set(COMPARTMENTS) <= spaces
    assert {"base", "lid"} <= spaces
    count = next(row for row in rows if row.measure == "count")
    assert count.need == CANALS_IN_SET
    pegs = [row for row in rows if row.measure == "volume" and "owner_token" in row.holds]
    assert len(pegs) == PLAYERS
    assert all(row.holds.startswith(f"{OWNER_PEGS_PER_PLAYER} ") for row in pegs)


@cad
def test_the_fit_report_uses_the_built_pieces():
    from acequias.cad.box import piece_boxes

    boxes = piece_boxes()
    assert boxes["canal"][3] == pytest.approx(CANAL_SIDE, abs=1e-3)
    assert boxes["canal"][2] == pytest.approx(CANAL_HEIGHT, abs=1e-3)
    assert boxes["roulette"][0] == pytest.approx(160.0, abs=1e-3)
    for players in SEGMENT_PLAYERS:
        x, y, z, _ = boxes[f"river_segment:{players}"]
        assert (x, y) == pytest.approx(segment_size(players, CANAL_SIDE), abs=0.05)
        assert z == pytest.approx(RIVER_SEGMENT_HEIGHT, abs=1e-3)
    for value in DEBT_TOKENS_IN_SET:
        assert f"debt_token:{value}" in boxes


@cad
def test_the_old_depth_leaves_no_room_for_the_roulette_over_the_walls():
    # #193's 41 mm walls predate the printed river (#194): the river stack and the roulette need 51.
    from acequias.cad.box import box_fit_report

    failing = [(r.space, r.holds) for r in box_fit_report(depth=41.0) if not r.fits]
    assert failing == [("top", "roulette under the qr plates")]


@cad
def test_the_roulette_clears_the_qr_plates_by_the_headroom():
    # #250 QA: the QR plate is 1.6 mm thick, deeper than its 1 mm frame.
    from acequias.cad.box import QR_PLATE_THICKNESS, piece_boxes, roulette_height
    from acequias.cad.box_dims import ROULETTE_HEADROOM

    assert piece_boxes()["qr_plate"][2] == pytest.approx(QR_PLATE_THICKNESS, abs=1e-3)
    gap = DEFAULT_DEPTH - DEFAULT_RIVER_HEIGHT - roulette_height() - QR_PLATE_THICKNESS
    assert gap >= ROULETTE_HEADROOM - 1e-6


@cad
def test_a_box_over_200_mm_fails_the_report():
    from acequias.cad.box import box_fit_report

    report = {(r.space, r.holds): r for r in box_fit_report(river_width=110.0)}
    assert not report[("lid", "print bed")].fits


@cad
def test_a_bigger_river_does_not_fit():
    from acequias.cad.box import box_fit_report

    report = {(r.space, r.holds, r.measure): r for r in box_fit_report(river_height=30.0)}
    assert not report[("river", "river segments", "height")].fits


@cad
def test_the_walls_inside_are_as_high_as_the_river_pocket(base):
    # The roulette lies on them: a slice just under their top crosses them, one just over does not.
    from build123d import Box, Pos

    w, h = box_layout().inner
    top = DEFAULT_FLOOR + DEFAULT_RIVER_HEIGHT

    def inside_at(z):
        cut = base.intersect(Pos(0, 0, z) * Box(w - 0.1, h - 0.1, 0.2))
        return sum(s.volume for s in (cut if isinstance(cut, list) else [cut]) if s is not None)

    assert inside_at(top - 0.5) > 0
    assert inside_at(top + 0.5) == pytest.approx(0, abs=1e-6)


@cad
def test_lid_skirt_is_never_thinner_than_the_thinnest_wall():
    from build123d import Kind, offset

    from build123d import Rectangle, Sketch

    outline = Sketch() + Rectangle(*box_layout().size)
    inner = offset(outline, DEFAULT_LID_FIT, kind=Kind.INTERSECTION)
    outer = offset(outline, DEFAULT_LID_FIT + DEFAULT_WALL)
    assert inner.wire().distance_to(outer.wire()) >= MIN_WALL - 1e-3
    assert DEFAULT_TOP - DEFAULT_ENGRAVE_DEPTH >= MIN_WALL - 1e-9


def test_the_leaf_strokes_are_at_least_the_thinnest_wall():
    assert min(LEAF_STROKE, VEIN_WIDTH, SIDE_VEIN_WIDTH) >= MIN_WALL
    assert {width for _, _, width in (*leaf_veins(), leaf_petiole())} <= {VEIN_WIDTH, SIDE_VEIN_WIDTH}
    assert len(leaf_veins()) == 5 * 5  # a main vein per lobe, two pairs of side veins each


def _leaf_box() -> tuple[float, float, float, float]:
    """The leaf's ``(x0, y0, x1, y1)`` on the lid, strokes included."""
    points = [*leaf_outline(), *leaf_petiole()[:2]]
    grow = max(LEAF_STROKE, VEIN_WIDTH) / 2
    xs, ys = [x for x, _ in points], [y for _, y in points]
    return min(xs) - grow, min(ys) - grow, max(xs) + grow, max(ys) + grow


@cad
def test_the_leaf_and_the_title_do_not_overlap_and_stay_on_the_top():
    from build123d import Compound

    from acequias.cad.text import text_faces

    title = Compound(text_faces(TITLE, TITLE_SIZE)).bounding_box()
    x0, y0, x1, y1 = _leaf_box()
    assert y0 > TITLE_Y + title.max.Y + 5  # 5 mm between the petiole and the title
    width, depth = box_layout().size  # inside the skirt, a margin of 5 mm
    for x, y in ((x0, y0), (x1, y1), (title.min.X, TITLE_Y + title.min.Y),
                 (title.max.X, TITLE_Y + title.max.Y)):
        assert abs(x) < width / 2 - 5 and abs(y) < depth / 2 - 5


@cad
def test_lid_engraves_the_leaf_and_the_title_on_top(lid):
    # Printed top down: the engraving is in the face on the bed.
    from build123d import Axis

    from acequias.cad.box import lid_engraving
    from acequias.cad.text import text_faces

    bottom = lid.faces().filter_by(Axis.Z).sort_by(Axis.Z)
    engraved = [f for f in bottom if f.center().Z == pytest.approx(DEFAULT_ENGRAVE_DEPTH, abs=1e-3)]
    assert len(engraved) == len(lid_engraving().faces()) >= len(TITLE) + 1
    title = sum(face.area for face in text_faces(TITLE, TITLE_SIZE))
    assert sum(f.area for f in engraved) == pytest.approx(lid_engraving().area, rel=1e-3)
    assert lid_engraving().area > 2 * title  # the leaf, not just the title


@cad
def test_the_qr_frames_are_whole_under_the_engraving(lid):
    # The engraving leaves MIN_WALL of top, so the frames inside keep their full rim.
    from build123d import Axis

    from acequias.cad.box import _qr_frames

    rim = [f for f in lid.faces().filter_by(Axis.Z)
           if f.center().Z == pytest.approx(DEFAULT_TOP + QR_SPOT_RIM, abs=1e-3)]
    assert sum(f.area for f in rim) == pytest.approx(_qr_frames(box_layout()).area, rel=1e-6)


@cad
def test_closed_box_has_the_lid_on_the_walls(base, lid):
    from acequias.cad.box import box_assembly

    parts = dict(box_assembly(base=base, lid=lid))
    base_box = parts["box_base"].bounding_box()
    lid_box = parts["box_lid"].bounding_box()
    assert lid_box.max.Z == pytest.approx(base_box.max.Z + DEFAULT_TOP, abs=1e-3)
    assert lid_box.min.Z == pytest.approx(base_box.max.Z - DEFAULT_SKIRT, abs=1e-3)
    assert lid_box.center().X == pytest.approx(base_box.center().X, abs=1e-3)
    assert lid_box.center().Y == pytest.approx(base_box.center().Y, abs=1e-3)


@cad
@pytest.mark.parametrize(
    "kwargs, name",
    [
        ({"wall": 0.5}, "wall"),
        ({"inner_wall": 0.5}, "inner_wall"),
        ({"floor": 0.5}, "floor"),
        ({"depth": 25.0}, "depth"),
        ({"depth": 32.0}, "depth"),
        ({"river_height": 39.0}, "depth"),
        ({"river_height": 20.0}, "river_height"),
        ({"river_width": 110.0}, "river_length"),
        ({"river_width": 140.0}, "river_width"),
        ({"pocket_clearance": -0.1}, "pocket_clearance"),
        ({"well_clearance": float("nan")}, "well_clearance"),
    ],
)
def test_base_rejects_bad_sizes(kwargs, name):
    from acequias.cad.box import box_base

    with pytest.raises(ValueError, match=name):
        box_base(**kwargs)


@cad
@pytest.mark.parametrize(
    "kwargs, name",
    [
        ({"engrave_depth": 0.6}, "engrave_depth"),
        ({"top": 0.5}, "top"),
        ({"skirt": 1.0}, "skirt"),
        ({"lid_fit": 3.0}, "lid_fit"),
    ],
)
def test_lid_rejects_bad_sizes(kwargs, name):
    from acequias.cad.box import box_lid

    with pytest.raises(ValueError, match=name):
        box_lid(**kwargs)


@cad
def test_registry_builds_the_box():
    from acequias.cad.pieces import PIECE_TYPES, build_piece

    assert PIECE_TYPES[-2:] == ("box_base", "box_lid")
    with pytest.raises(ValueError, match="no variant"):
        build_piece("box_base", "big")

