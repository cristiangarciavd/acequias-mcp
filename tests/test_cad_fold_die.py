"""The foldable action die (#202, posts #233, snap joint #284): `acequias.cad.fold_die`.

The post tests name `joint="press"` (the default joint). Nets and tiles come from
`die_cache` (#288): each is built once per run, shared with `test_die_variants.py`."""

from __future__ import annotations

import math
from itertools import combinations

import pytest

pytest.importorskip("build123d")
from build123d import Face, offset  # noqa: E402
trimesh = pytest.importorskip("trimesh")

import die_cache  # noqa: E402
from acequias.cad import fold_die, pieces  # noqa: E402
from acequias.cad.fold_die import (  # noqa: E402
    FACES,
    ICONS,
    MIN_FEATURE,
    action_die_net,
)
from acequias.cad.footprints import piece_footprint  # noqa: E402
from acequias.cad.hex_tile import export_stl  # noqa: E402
from acequias.cad.pieces import build_piece  # noqa: E402
from acequias.model import DieFace  # noqa: E402

DEFAULTS = {
    "size": 21.0, "wall": 2.0, "edge_radius": 2.0, "fold_gap": 0.3, "ball_diameter": 1.4,
}


def _center_of_mass(shapes):
    total = sum(s.volume for s in shapes)
    moment = [0.0, 0.0, 0.0]
    for s in shapes:
        c = s.center()  # the center of mass for a solid
        for i, value in enumerate((c.X, c.Y, c.Z)):
            moment[i] += value * s.volume
    return [m / total for m in moment]


@pytest.fixture(autouse=True, scope="module")
def _cached_build_steps():
    with die_cache.steps_cached():
        yield


@pytest.fixture(scope="module")
def tiles():
    return die_cache.tiles("inlay")


@pytest.fixture(scope="module")
def net():
    return die_cache.net("inlay")


@pytest.fixture(scope="module")
def prototype():
    # The default joint is press: also the prototype with ``joint="press"``.
    assert fold_die.DEFAULT_JOINT == "press"
    return die_cache.net("prototype")


def test_faces_are_the_v3_die_faces():
    v3 = {"floodgate", "release", "resow", "move", "good_season", "drought"}
    assert set(FACES) == set(ICONS) == v3
    assert v3 <= {face.value for face in DieFace}


NORMALS = {face: normal for normal, face, _ in fold_die._LAYOUT}


@pytest.fixture(scope="module")
def press_tiles():
    # The default joint is press: also the default ``assembled_tiles("plain")``.
    assert fold_die.DEFAULT_JOINT == "press"
    return die_cache.tiles("plain", joint="press")


@pytest.mark.parametrize("interference", [None, pytest.param(0.05, marks=pytest.mark.slow_cad)])
def test_posts_interleave_and_press_on_all_12_edges(press_tiles, interference):
    # Tiles meet only where two crossing posts press together: two contacts per
    # edge, each exactly `post_interference` deep along the edge.
    if interference is None:
        interference = fold_die.DEFAULT_POST_INTERFERENCE
        tiles = press_tiles
    else:
        tiles = die_cache.tiles("plain", joint="press", post_interference=interference)
    edges = 0
    for a, b in combinations(FACES, 2):
        common = tiles[a][0] & tiles[b][0]
        na, nb = NORMALS[a], NORMALS[b]
        if any(x and x == -y for x, y in zip(na, nb)):
            assert common is None or common.volume < 1e-6, (a, b)  # opposite faces
            continue
        edges += 1
        assert common is not None and len(common.solids()) == 2, (a, b)
        along = next(i for i in range(3) if na[i] == nb[i] == 0)
        for solid in common.solids():
            size = solid.bounding_box().size
            assert (size.X, size.Y, size.Z)[along] == pytest.approx(interference, abs=1e-3)
    assert edges == 12


def test_nothing_pokes_through_the_outer_faces(tiles):
    cube = fold_die._rounded_cube(21.0, 2.0)
    for face, (tile, _) in tiles.items():
        outside = tile - cube
        assert outside is None or outside.volume < 1e-6, face


def test_assembled_tiles_close_the_cube(tiles):
    assert set(tiles) == set(FACES)
    # The folded die is a cube of `size` centered on the origin. The bounding
    # box of the union is the box around the tiles' boxes.
    boxes = [tile.bounding_box() for tile, _ in tiles.values()]
    for axis in "XYZ":
        lo = min(getattr(b.min, axis) for b in boxes)
        hi = max(getattr(b.max, axis) for b in boxes)
        assert lo == pytest.approx(-10.5, abs=1e-3)
        assert hi == pytest.approx(10.5, abs=1e-3)


def test_tiles_are_identical_except_the_icon(tiles, press_tiles):
    # Tile plus inlay is the same solid on every face.
    volumes = [tile.volume + inlay.volume for tile, inlay in tiles.values()]
    assert max(volumes) - min(volumes) < 0.01
    plain = press_tiles
    for face, (tile, inlay) in tiles.items():
        assert tile.volume + inlay.volume == pytest.approx(plain[face][0].volume, abs=0.01)
        assert (tile & inlay) is None or (tile & inlay).volume < 1e-6


@pytest.mark.parametrize("part", ["inlay", pytest.param("debossed", marks=pytest.mark.slow_cad)])
def test_center_of_mass_is_within_0_2_mm_of_the_center(part):
    # Single material (inlays at the same density, or no inlays at all).
    shapes = []
    for tile, inlay in die_cache.tiles(part).values():
        shapes.append(tile)
        if inlay is not None:
            shapes.extend(inlay.solids())
    com = _center_of_mass(shapes)
    assert math.dist(com, (0, 0, 0)) < 0.2


def test_unfolded_tiles_do_not_overlap_in_the_net(tiles):
    flat = [fold_die._unfold(normal, 21.0, 2.0)(tiles[face][0])
            for normal, face, _ in fold_die._LAYOUT]
    for a, b in combinations(flat, 2):
        common = a & b
        assert common is None or common.volume < 1e-6
    for tile in flat:
        assert tile.bounding_box().min.Z == pytest.approx(0, abs=1e-3)


def test_each_ball_reaches_into_the_next_tile_socket(tiles):
    # The ball sticks out past the fold gap, and the socket is wider.
    reach = fold_die.DEFAULT_BALL_DIAMETER / 2 - fold_die.BALL_INSET - fold_die.DEFAULT_FOLD_GAP
    assert reach >= 0.2


def test_net_is_one_flat_watertight_piece(net, tmp_path):
    assert len(net.solids()) == 1
    box = net.bounding_box()
    assert box.min.Z == pytest.approx(0, abs=1e-3)
    # The tallest part is a boss: wall + boss up to boss_gap from the center.
    assert box.max.Z == pytest.approx(10.5 - fold_die.DEFAULT_BOSS_GAP, abs=1e-3)
    assert box.center().X == pytest.approx(0, abs=1e-3)
    assert box.center().Y == pytest.approx(0, abs=1e-3)
    footprint = piece_footprint("action_die_net", "inlay", **DEFAULTS)
    assert box.size.X == pytest.approx(footprint.width, abs=0.01)
    assert box.size.Y == pytest.approx(footprint.depth, abs=0.01)
    assert footprint.width < 256 and footprint.depth < 256
    mesh = trimesh.load_mesh(export_stl(net, tmp_path / "net.stl"))
    assert mesh.is_watertight


def test_net_is_the_tiles_plus_thin_bridges(net, tiles):
    tile_volume = sum(tile.volume for tile, _ in tiles.values())
    extra = net.volume - tile_volume
    # 5 fold lines of at most size long, bridge_thickness thick, a few mm wide.
    assert 0 < extra < 5 * 21 * 0.4 * 3


def test_inlays_fill_the_pockets(net):
    inlays = die_cache.inlays()
    assert len(inlays.solids()) >= 6
    common = net & inlays
    assert common is None or common.volume < 1e-6
    box = inlays.bounding_box()
    # Flush with the outer faces on the bed, inlay_depth deep.
    assert box.min.Z == pytest.approx(0, abs=1e-3)
    assert box.max.Z == pytest.approx(fold_die.DEFAULT_INLAY_DEPTH, abs=1e-3)
    debossed = die_cache.net("debossed")
    assert debossed.volume < net.volume


def test_icons_fit_the_flat_face_and_have_no_thin_strokes():
    for face, draw in ICONS.items():
        icon = draw()
        box = icon.bounding_box()
        assert max(box.size.X, box.size.Y) <= fold_die.ICON_SIZE + 1e-6, face
        # Shrinking by half the thinnest stroke leaves something of every part.
        for part in icon.faces():
            # Outer outline only (build123d cannot offset a face with holes).
            shrunk = offset(Face(part.outer_wire()), -MIN_FEATURE / 2 + 0.01)
            assert shrunk.area > 0, face


def test_prototype_is_two_tiles_and_one_bridge(prototype, press_tiles, tmp_path):
    assert len(prototype.solids()) == 1
    plain = press_tiles
    two = plain["floodgate"][0].volume + plain["good_season"][0].volume
    assert 0 < prototype.volume - two < 21 * 0.4 * 3
    box = prototype.bounding_box()
    footprint = piece_footprint("action_die_net", "prototype", **DEFAULTS)
    assert box.size.X == pytest.approx(footprint.width, abs=0.01)
    assert box.size.Y == pytest.approx(footprint.depth, abs=0.01)
    assert trimesh.load_mesh(export_stl(prototype, tmp_path / "p.stl")).is_watertight


@pytest.mark.parametrize("thickness", [0.3, 0.5])
def test_bridge_thickness_is_tunable(prototype, thickness):
    other = die_cache.net("prototype", bridge_thickness=thickness)
    assert (other.volume > prototype.volume) == (thickness > 0.4)


def test_snap_clearance_widens_the_sockets(prototype):
    loose = die_cache.net("prototype", snap_clearance=0.2)
    assert loose.volume < prototype.volume


def test_prototype_posts_cross_on_its_edge(press_tiles, prototype):
    # The prototype is the two tiles unfolded: their 4 edge posts stand side by
    # side along the fold line, ready to cross when folded.
    common = press_tiles["floodgate"][0] & press_tiles["good_season"][0]
    assert len(common.solids()) == 2
    press = prototype  # joint="press", the default
    assert die_cache.net("prototype", joint="press", post_diameter=2.2).volume > press.volume


def test_build_piece_dispatches_the_die(monkeypatch):
    # The die's generator is action_die_net; the built net comes from the cache.
    assert pieces.GENERATORS["action_die_net"] == (action_die_net, True)
    monkeypatch.setitem(pieces.GENERATORS, "action_die_net", (die_cache.net, True))
    piece = build_piece("action_die_net", "prototype")
    assert len(piece.solids()) == 1
    with pytest.raises(ValueError, match="needs its variant"):
        build_piece("action_die_net")


@pytest.mark.parametrize(
    "kwargs, name",
    [
        ({"part": "lid"}, "part"),
        ({"size": 12.0}, "size"),
        ({"wall": 0.5}, "wall"),
        ({"bridge_thickness": 1.0}, "bridge_thickness"),
        ({"snap_clearance": 0.5}, "snap_clearance"),
        ({"fold_gap": math.nan}, "fold_gap"),
        ({"boss_gap": 0.5}, "boss_gap"),
        ({"part": "debossed", "deboss_depth": 1.5}, "icon_depth"),
        ({"ball_diameter": 1.8}, "ball_diameter"),
        ({"ball_diameter": 0.9, "fold_gap": 0.4}, "ball_diameter"),
        ({"post_diameter": 3.0, "joint": "press"}, "post_diameter"),
        ({"size": 17.0, "joint": "press"}, "post_diameter"),
        ({"post_interference": 0.4, "joint": "press"}, "post_interference"),
    ],
)
def test_bad_sizes_raise_naming_the_parameter(kwargs, name):
    kwargs = {"part": "prototype", **kwargs}
    with pytest.raises(ValueError, match=name):
        action_die_net(**kwargs)
