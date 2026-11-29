"""Printed river segments and inlays (#150): layout, sizes, inlay fit, hex edge."""

from __future__ import annotations

import pytest

from acequias.board import generate_board
from acequias.cad.river_dims import (
    INLAY_CLEARANCE,
    SEGMENT_PLAYERS,
    hex_center,
    inlay_size,
    land_hexes,
    segment_offset,
    segment_river,
    segment_rows,
    segment_size,
    strip_hexes,
)
from acequias.config import NORMAL_V3, V3_RIVER_ROWS, with_overrides
from acequias.hex import Direction, Hex
from acequias.model import Mode

CAD_REASON = "needs the optional 'cad' extra (build123d, trimesh): uv sync --extra cad"
SIDE, HEIGHT, TOL = 16.0, 4.0, 1e-3
PLAYERS = (2, 3, 4, 5)


# --- Layout (no CAD) ----------------------------------------------------------------


def test_strip_is_the_engine_board_for_five_players():
    preset = with_overrides(NORMAL_V3, river_rows=V3_RIVER_ROWS)
    board = generate_board(5, 1, Mode.NORMAL, preset=preset)
    assert strip_hexes() == tuple(board.strip.river)


@pytest.mark.parametrize("players", PLAYERS)
def test_engine_strip_is_the_printed_segments(players):
    """#194: each player count's board is its printed segments, north to south, in place."""
    strip = generate_board(players, 1, Mode.NORMAL, preset=NORMAL_V3).strip
    printed = [segment_river(n) for n in SEGMENT_PLAYERS if n <= players]
    shift = strip.river[0] - printed[0][0]
    assert strip.segments == tuple(tuple(h + shift for h in seg) for seg in printed)


def test_segments_are_5_3_2_2_hexes_with_the_base_in_the_middle():
    rows = segment_rows()
    assert {n: len(rows[n]) for n in PLAYERS} == {2: 5, 3: 3, 4: 2, 5: 2}
    assert sum((rows[n] for n in SEGMENT_PLAYERS), ()) == tuple(range(12))
    assert SEGMENT_PLAYERS == (5, 3, 2, 4)  # +5 and +3 north, base, +4 south
    # Each player count's strip is one unbroken run of rows.
    for players in PLAYERS:
        used = sorted(r for n in PLAYERS if n <= players for r in rows[n])
        assert used == list(range(used[0], used[0] + V3_RIVER_ROWS[players]))


def test_land_reaches_the_west_edge_only_through_each_rivers_own_row():
    for players in PLAYERS:
        river = {h.r: h for h in segment_river(players)}
        for h in land_hexes(players, SIDE):
            assert h.r in river and h.q <= river[h.r].q


@pytest.mark.parametrize("players", [0, 1, 6, True, "2", 2.0])
def test_bad_player_count_raises(players):
    with pytest.raises(ValueError, match="players"):
        segment_river(players)


# --- Solids --------------------------------------------------------------------------

build123d = pytest.importorskip("build123d", reason=CAD_REASON)
pytest.importorskip("trimesh", reason=CAD_REASON)

from acequias.cad.footprints import piece_footprint  # noqa: E402
from acequias.cad.hex_tile import hex_tile  # noqa: E402
from acequias.cad.pieces import build_piece  # noqa: E402
from acequias.cad.river import INLAY_THICKNESS, river_inlay, river_segment  # noqa: E402

_CACHE: dict = {}


def _segment(players):
    key = ("s", players)
    if key not in _CACHE:
        _CACHE[key] = river_segment(players)
    return _CACHE[key]


def _seated(players):
    key = ("i", players)
    if key not in _CACHE:
        _CACHE[key] = river_inlay(players, seated=True)
    return _CACHE[key]


def _overlap(a, b) -> float:
    common = a & b
    return 0.0 if common is None else sum(s.volume for s in common.solids())


def _local(h: Hex, players: int) -> tuple[float, float]:
    x, y = hex_center(h, SIDE)
    dx, dy = segment_offset(players, SIDE)
    return (x - dx, y - dy)


@pytest.mark.parametrize("players", PLAYERS)
def test_segment_size_and_footprint(players):
    piece = build_piece("river_segment", players)
    assert piece.is_valid
    box = piece.bounding_box()
    w, h = segment_size(players, SIDE)
    assert box.size.X == pytest.approx(w, abs=TOL)
    assert box.size.Y == pytest.approx(h, abs=TOL)
    assert box.min.Z == pytest.approx(0, abs=TOL)
    assert HEIGHT < box.max.Z <= HEIGHT + 5  # mountains and label stand above the top
    assert abs(box.center().X) < TOL and abs(box.center().Y) < TOL
    footprint = piece_footprint("river_segment", players, side=SIDE, height=HEIGHT)
    assert (footprint.width, footprint.depth) == pytest.approx((w, h))


@pytest.mark.parametrize("players", PLAYERS)
def test_inlay_size_and_footprint(players):
    inlay = build_piece("river_inlay", players)
    box = inlay.bounding_box()
    w, h = inlay_size(players, SIDE, INLAY_CLEARANCE)
    assert (box.size.X, box.size.Y) == pytest.approx((w, h), abs=TOL)
    assert box.min.Z == pytest.approx(0, abs=TOL)
    assert box.size.Z == pytest.approx(INLAY_THICKNESS, abs=TOL)
    footprint = piece_footprint("river_inlay", players, side=SIDE, clearance=INLAY_CLEARANCE)
    assert (footprint.width, footprint.depth) == pytest.approx((w, h))


@pytest.mark.parametrize("players", PLAYERS)
def test_inlay_fits_its_recess_flush_with_the_clearance(players):
    segment, inlay = _segment(players), _seated(players)
    assert inlay.bounding_box().max.Z == pytest.approx(HEIGHT, abs=TOL)
    assert _overlap(segment, inlay) < TOL
    nudge = INLAY_CLEARANCE * 0.9
    for dx, dy in ((nudge, 0), (-nudge, 0), (0, nudge), (0, -nudge)):
        assert _overlap(segment, inlay.translate((dx, dy, 0))) < TOL
    # A bit more than the clearance, and the inlay hits a wall in every direction.
    push = INLAY_CLEARANCE + 0.1
    for dx, dy in ((push, 0), (-push, 0), (0, push), (0, -push)):
        assert _overlap(segment, inlay.translate((dx, dy, 0))) > TOL


@pytest.mark.parametrize("players", PLAYERS)
def test_canal_tiles_fit_against_the_east_edge(players):
    segment = _segment(players)
    covered = set(land_hexes(players, SIDE))
    for river in segment_river(players):
        for direction in (Direction.E, Direction.NE, Direction.SE):
            dq, dr = direction.value
            neighbor = Hex(river.q + dq, river.r + dr)
            if neighbor in covered or neighbor.r not in {h.r for h in segment_river(players)}:
                continue
            x, y = _local(neighbor, players)
            tile = hex_tile(SIDE, HEIGHT).translate((x, y, 0))
            assert _overlap(segment, tile) < TOL, (river, direction)
            # Touching: moved 0.2 mm toward the river hex, it overlaps.
            rx, ry = _local(river, players)
            step = 0.2 / ((rx - x) ** 2 + (ry - y) ** 2) ** 0.5
            moved = tile.translate(((rx - x) * step, (ry - y) * step, 0))
            assert _overlap(segment, moved) > TOL, (river, direction)


@pytest.mark.parametrize("players", PLAYERS)
def test_each_river_hex_has_a_canal_groove_out_its_east_edge(players):
    from build123d import Vector

    segment, inlay = _segment(players), _seated(players)
    apothem = 3**0.5 * SIDE / 2
    for river in segment_river(players):
        x, y = _local(river, players)
        for along in (0.0, apothem / 2, apothem - 0.3):
            inside = Vector(x + along, y, HEIGHT - 1.5 + 0.2)  # just over the canal's groove floor
            assert not segment.is_inside(inside) and not inlay.is_inside(inside)
            assert segment.is_inside(Vector(x + along, y, HEIGHT - 1.5 - 0.2))


def test_segments_meet_along_hex_edges_without_overlap():
    placed = {}
    for players in PLAYERS:
        dx, dy = segment_offset(players, SIDE)
        placed[players] = _segment(players).translate((dx, dy, 0))
    order = SEGMENT_PLAYERS
    for a, b in zip(order, order[1:]):
        assert _overlap(placed[a], placed[b]) < TOL
        # They touch: moving the southern one 0.2 mm north makes them overlap.
        assert _overlap(placed[a], placed[b].translate((0, 0.2, 0))) > TOL


def test_bad_sizes_raise():
    with pytest.raises(ValueError, match="height"):
        river_segment(2, height=2.0)
    with pytest.raises(ValueError, match="side"):
        river_segment(2, side=0)
    with pytest.raises(ValueError, match="clearance"):
        river_inlay(2, clearance=-0.1)
    with pytest.raises(ValueError, match="players"):
        build_piece("river_segment", 6)


def test_base_segment_has_no_mark():
    """Owner (test print 3): the base segment carries no 'BASE' word; extensions keep +3/+4/+5."""
    from acequias.cad.river_dims import LABELS

    assert LABELS == {2: "", 3: "+3", 4: "+4", 5: "+5"}
