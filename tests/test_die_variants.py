"""Action die variants (#284): edge size, snap joint, 14 mm icons, the variants script.

Nets and tiles come from `die_cache` (#288): each is built once per run, shared
with `test_cad_fold_die.py`."""

from __future__ import annotations

import importlib
import importlib.util
import functools
import math
import sys
from itertools import combinations
from pathlib import Path

import pytest

CAD = all(importlib.util.find_spec(name) for name in ("build123d", "trimesh"))
cad = pytest.mark.skipif(
    not CAD, reason="needs the optional 'cad' extra (build123d, trimesh): uv sync --extra cad"
)
slow_cad = pytest.mark.slow_cad
"""Heavy die geometry: run on the Ubuntu CI jobs, skipped on Windows (#288)."""

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
dv = importlib.import_module("die_variants")
import die_cache  # noqa: E402

# ``action_die_net("inlay")`` on main before #284 (press posts, 21 mm): one solid,
# its bounding box in mm.
MAIN_PRESS_NET_BOX = (79.0936, 59.2652, 8.9)


# --- The script (no CAD) -------------------------------------------------------------


def test_script_refuses_non_empty_and_other_prints_folders(tmp_path):
    for name in ("final-print", "lifters", *dv.PROTECTED):
        with pytest.raises(SystemExit):
            dv.main(["--out", str(tmp_path / "output" / name)])
    full = tmp_path / "die-variants"
    full.mkdir()
    (full / "a.txt").write_text("keep")
    with pytest.raises(SystemExit):
        dv.main(["--out", str(full)])
    assert [p.name for p in full.iterdir()] == ["a.txt"]
    assert (full / "a.txt").read_text() == "keep"


def test_script_writes_only_under_its_own_folder():
    assert dv.OUT_DIR == dv.ROOT / "output" / "die-variants"
    files = dv.planned_files(dv.OUT_DIR)
    assert len(files) == 2 * 3 + 2
    for path in files:
        assert path.resolve().is_relative_to(dv.OUT_DIR.resolve())
        parts = {p.lower() for p in path.resolve().parts}
        assert not parts & {"final-print", "lifters"}
    assert {p.parent.name for p in files} == {*dv.VARIANT_NAMES, "die-variants"}


# --- The die (CAD) -------------------------------------------------------------------

if CAD:
    from acequias.cad import fold_die as fd
    from acequias.cad.fold_die import action_die_net

EDGES = {"A-19mm": 19.0, "B-14mm": 14.0}


@pytest.fixture(autouse=True, scope="module")
def _cached_build_steps():
    if not CAD:
        yield
        return
    with die_cache.steps_cached():
        yield


def _union_box(tiles):
    """The bounding box of the tiles' union: the box around their boxes,
    as ``(lo, hi)`` per axis."""
    boxes = [tile.bounding_box() for tile, _ in tiles.values()]
    return [(min(getattr(b.min, axis) for b in boxes), max(getattr(b.max, axis) for b in boxes))
            for axis in "XYZ"]


def _disjoint(a, b) -> bool:
    """Whether the bounding boxes of two solids are apart (they cannot overlap)."""
    p, q = a.bounding_box(), b.bounding_box()
    return any(getattr(p.max, x) < getattr(q.min, x) or getattr(q.max, x) < getattr(p.min, x)
               for x in "XYZ")


def _center_of_mass(shapes):
    total = sum(s.volume for s in shapes)
    return [sum(getattr(s.center(), axis) * s.volume for s in shapes) / total for axis in "XYZ"]


def _tiles(key: str):
    """Assembled plain tiles for a variant name, ``"21-snap"`` or ``"21-press"``."""
    if key == "21-press":
        # Posts touching (no interference), so the closed die can be checked for overlap.
        return die_cache.tiles("plain", joint="press", post_interference=0.0)
    if key == "21-snap":
        return die_cache.tiles("plain", joint="snap")
    return die_cache.tiles("plain", **fd.VARIANTS[key])


@cad
def test_variants_are_the_19_and_14_mm_snap_dice():
    assert {name: v["edge"] for name, v in fd.VARIANTS.items()} == EDGES
    assert {v["joint"] for v in fd.VARIANTS.values()} == {"snap"}
    assert tuple(fd.VARIANTS) == dv.VARIANT_NAMES
    # The full set's die stays the 21 mm press die.
    assert fd.DEFAULT_JOINT == "press" and fd.DEFAULT_SIZE == 21.0
    assert fd.DEFAULT_WALL >= 2.0  # tile thickness in both variants


@cad
@pytest.mark.parametrize("key", ["A-19mm", "B-14mm", "21-snap", "21-press"])
def test_wall_is_at_least_2_mm(key):
    # No variant sets its own wall: every tile is DEFAULT_WALL thick.
    assert "wall" not in fd.VARIANTS.get(key, {})
    assert fd.DEFAULT_WALL >= 2.0


@cad
def test_press_reference_matches_main():
    # The default net is the 21 mm press die (edge=21, joint="press").
    assert fd.DEFAULT_SIZE == 21.0 and fd.DEFAULT_JOINT == "press"
    net = die_cache.net("inlay")
    assert len(net.solids()) == 1
    size = net.bounding_box().size
    assert (size.X, size.Y, size.Z) == pytest.approx(MAIN_PRESS_NET_BOX, abs=1e-3)
    assert len(die_cache.tiles("plain", joint="press")) == 6
    # edge and size are one parameter (the default prototype has size 21.0)
    assert die_cache.net("prototype").volume == pytest.approx(
        die_cache.net("prototype", edge=21.0).volume)
    with pytest.raises(ValueError, match="edge"):
        action_die_net("prototype", edge=19.0, size=20.0)


@cad
@slow_cad
@pytest.mark.parametrize(
    "key, edge", [("A-19mm", 19.0), ("B-14mm", 14.0), ("21-snap", 21.0), ("21-press", 21.0)])
def test_folded_die_is_a_cube_of_its_edge(key, edge):
    for lo, hi in _union_box(_tiles(key)):
        assert hi - lo == pytest.approx(edge, abs=0.05)
        assert (hi + lo) / 2 == pytest.approx(0, abs=0.05)


@cad
@slow_cad
@pytest.mark.parametrize("key", ["A-19mm", "B-14mm", "21-snap", "21-press"])
def test_folded_die_is_closed_with_no_overlap(key):
    tiles = _tiles(key)
    assert len(tiles) == 6
    for a, b in combinations(tiles, 2):
        if _disjoint(tiles[a][0], tiles[b][0]):
            continue  # opposite tiles: their boxes do not meet
        common = tiles[a][0] & tiles[b][0]
        assert common is None or common.volume < 0.001, (key, a, b)


@cad
@slow_cad
@pytest.mark.parametrize("name", ["A-19mm", "B-14mm", "21-snap"])
def test_center_of_mass_is_within_0_1_mm_with_the_real_icons(name):
    # Tiles and their inlays as one material: the six icons differ. The 21 mm
    # snap die is checked without icons (21-press: test_cad_fold_die.py).
    shapes = []
    tiles = _tiles(name) if name == "21-snap" else die_cache.tiles("inlay", **fd.VARIANTS[name])
    for tile, inlay in tiles.values():
        shapes.append(tile)
        if inlay is not None:
            shapes.extend(inlay.solids())
    com = _center_of_mass(shapes)
    assert all(abs(v) < 0.1 for v in com), com


@cad
@slow_cad
@pytest.mark.parametrize("name", ["A-19mm", "B-14mm"])
def test_each_edge_has_one_pin_and_one_clip(name):
    from build123d import Box, Pos

    edge = fd.VARIANTS[name]["edge"]
    dims = fd.snap_dims()
    c = edge / 2 - fd.DEFAULT_WALL
    tiles = _tiles(name)
    normals = {face: n for n, face, _ in fd._LAYOUT}

    def solid_at(tile, point) -> bool:
        common = tile & (Pos(*point) * Box(0.05, 0.05, 0.05))
        return common is not None and common.volume > 1e-6

    pins = dict.fromkeys(tiles, 0)
    edges = 0
    for a, b in combinations(tiles, 2):
        na, nb = normals[a], normals[b]
        if any(x and x == -y for x, y in zip(na, nb)):
            continue
        edges += 1
        # The ball's center: depth in from both inner faces, mid-edge.
        center = [(c - dims.depth) * (x + y) for x, y in zip(na, nb)]
        along = [na[1] * nb[2] - na[2] * nb[1], na[2] * nb[0] - na[0] * nb[2],
                 na[0] * nb[1] - na[1] * nb[0]]
        finger = [p + t * (dims.opening / 2 + 0.4) for p, t in zip(center, along)]
        has_pin = [solid_at(tiles[f][0], center) for f in (a, b)]
        has_clip = [solid_at(tiles[f][0], finger) for f in (a, b)]
        assert sorted(has_pin) == [False, True], (a, b)
        assert has_clip == [not p for p in has_pin], (a, b)
        pins[a if has_pin[0] else b] += 1
    assert edges == 12
    assert set(pins.values()) == {2}  # 2 pins and 2 clips per tile


@cad
@pytest.mark.parametrize("name", ["A-19mm", "B-14mm"])
def test_snap_interference_is_0_10_to_0_30_mm_measured(name):
    from build123d import Box, Pos

    dims = fd.snap_dims()
    pin = fd.snap_pin(dims)
    ball_radius = pin.bounding_box().size.X / 2
    # The clip's opening: the gap between its fingers above the seat.
    z = dims.finger_height - 0.05
    cut = Pos(0, 0, z) * Box(10, 10, 0.02)
    low, high = (finger & cut for finger in fd.snap_clip(dims))
    opening = high.bounding_box().min.Y - low.bounding_box().max.Y
    assert opening == pytest.approx(dims.opening, abs=1e-3)
    assert 0.10 <= ball_radius - opening / 2 <= 0.30
    # The fingers are at least two nozzle widths thick, also at the seat.
    seat = Pos(0, 0, dims.depth) * Box(0.05, 10, 0.05)
    for finger in fd.snap_clip(dims):
        assert (finger & seat).bounding_box().size.Y >= 0.8 - 1e-6
        assert finger.bounding_box().size.X >= 0.8


@cad
def test_snap_parts_print_without_supports():
    # Printed as in the net: standing on z = 0. No face overhangs more than 45
    # degrees, except the bottom on the bed.
    dims = fd.snap_dims()
    for part in [fd.snap_pin(dims), *fd.snap_clip(dims), *fd.snap_clip(dims, 25.5),
                 *fd.snap_clip(dims, -19.0)]:
        vertices, triangles = part.tessellate(0.01, 0.1)
        steep = 0.0
        for a, b, c in triangles:
            p, q, r = vertices[a], vertices[b], vertices[c]
            u, w = q - p, r - p
            n = u.cross(w)
            area = n.length / 2
            if area < 1e-9 or min(p.Z, q.Z, r.Z) < 0.01:
                continue
            if n.Z / n.length < -math.cos(math.radians(44)):
                steep += area
        assert steep < 0.01


@cad
def test_walls_below_0_8_mm_and_dice_too_small_for_their_joint_raise():
    with pytest.raises(ValueError, match="wall"):
        action_die_net("prototype", edge=14, wall=0.6, joint="snap")
    with pytest.raises(ValueError, match="edge"):
        action_die_net("prototype", edge=13, joint="snap")
    with pytest.raises(ValueError, match="post_diameter"):
        action_die_net("prototype", edge=14, joint="press")
    with pytest.raises(ValueError, match="joint"):
        action_die_net("prototype", joint="glue")
    with pytest.raises(ValueError, match="snap_interference"):
        action_die_net("prototype", joint="snap", snap_interference=0.5)
    # The material under an icon pocket stays at least 0.8 mm.
    assert fd.DEFAULT_WALL - fd.DEFAULT_INLAY_DEPTH >= fd.MIN_FEATURE


@cad
@slow_cad
@pytest.mark.parametrize("name", ["A-19mm", "B-14mm"])
def test_nets_have_bridges_balls_and_bosses(name, tmp_path):
    import trimesh

    from acequias.cad.hex_tile import export_stl

    params = fd.VARIANTS[name]
    edge = params["edge"]
    net = die_cache.net("inlay", **params)
    tiles = die_cache.tiles("inlay", **params)
    assert len(net.solids()) == 1
    assert trimesh.load_mesh(export_stl(net, tmp_path / "net.stl")).is_watertight
    inlays = die_cache.inlays(**params)
    assert trimesh.load_mesh(export_stl(inlays, tmp_path / "inlays.stl")).is_watertight
    # Bridges: 5 fold lines, at most edge long, 0.4 mm thick, a few mm wide.
    extra = net.volume - sum(tile.volume for tile, _ in tiles.values())
    assert 0 < extra < 5 * edge * fd.DEFAULT_BRIDGE_THICKNESS * 3
    # The bosses are the tallest part, their tips the scaled gap from the center.
    gap = fd.DEFAULT_BOSS_GAP * edge / fd.DEFAULT_SIZE
    assert net.bounding_box().max.Z == pytest.approx(edge / 2 - gap, abs=1e-3)
    # The locating ball of every edge pokes past the bottom tile's 45 degree
    # face (the template's frame), on all 4 edges.
    from build123d import Box, Pos

    bottom = tiles["floodgate"][0]
    x, u = fd._ball_offsets(edge, fd.DEFAULT_WALL, fd.DEFAULT_EDGE_RADIUS, fd.DEFAULT_FOLD_GAP)
    a = edge / 2 - fd.DEFAULT_EDGE_RADIUS + x
    s = edge / 4
    out = 0.6 / math.sqrt(2)  # past the face (0.25 mm out), inside the 0.7 mm ball
    for k in range(4):
        cos, sin = round(math.cos(k * math.pi / 2)), round(math.sin(k * math.pi / 2))
        px, py = a - u + out, s
        point = (cos * px - sin * py, sin * px + cos * py, -a - u + out)
        probe = bottom & (Pos(*point) * Box(0.05, 0.05, 0.05))
        assert probe is not None and probe.volume > 1e-6, k


@cad
def test_icons_at_14_mm_are_5_mm_with_0_8_mm_strokes():
    measures = fd.icon_measures(14.0)
    assert set(measures) == set(fd.FACES)
    for face, (w, h, stroke) in measures.items():
        assert max(w, h) >= 5.0 and min(w, h) >= 5.0, face
        assert stroke >= fd.MIN_FEATURE, face
        # On the flat face, at least 1 mm from the tile's edge.
        assert max(w, h) / 2 <= 14.0 / 2 - fd.DEFAULT_EDGE_RADIUS, face
        assert max(w, h) / 2 + 1.0 <= 14.0 / 2 - fd.DEFAULT_FOLD_GAP / 2, face
    assert fd.DEFAULT_INLAY_DEPTH == 0.6


@cad
def test_icons_scale_with_the_edge():
    for face in fd.FACES:
        big = fd.icon_sketch(face, 21.0).bounding_box().size
        small = fd.icon_sketch(face, 19.0).bounding_box().size
        assert small.X < big.X and small.Y < big.Y, face
        assert fd.icon_sketch(face, 21.0).area == pytest.approx(fd.ICONS[face]().area)


@cad
def test_coupon_and_preview(tmp_path):
    coupon = dv.coupon(14.0)
    assert len(coupon.solids()) == 2
    svg = dv.icons_svg(14.0)
    assert svg.startswith("<svg") and svg.count("<path") == 6


# --- Folding (#284 QA): every ball goes straight into its clip ------------------------


@functools.lru_cache(maxsize=None)
def _designed_engage_overlap() -> float:
    """The most the pin overlaps the fingers when the ball goes straight into an
    unturned clip, in the slot's plane at 45 degrees (as on a fold line), mm^3."""
    from build123d import Axis, Location

    dims = fd.snap_dims()
    # The pin as its tile holds it: neck along +x, ball in the seat.
    pin = fd.snap_pin(dims).moved(Location((0, 0, -dims.depth))).rotate(Axis.Y, -90)
    pin = pin.moved(Location((0, 0, dims.depth)))
    fingers = fd.snap_clip(dims)
    peak = 0.0
    for i in range(1, 30):
        step = i * 0.1 / math.sqrt(2)
        moved = pin.moved(Location((step, 0, step)))
        peak = max(peak, sum((f & moved).volume if (f & moved) is not None else 0.0
                             for f in fingers))
    return peak


# One edge of each kind (#288). On main at #284 the sweep of all 12 edges gave
# the same peak for every edge of a kind, in both variants.
FOLD_EDGES = {
    # +x folds up about its fold line with the bottom
    "fold line": ((1, 0, 0), (0, 0, -1)),
    # the top closes onto the -x tile, the edge across from its fold line
    "top's far edge": ((0, 0, 1), (-1, 0, 0)),
    # +y folds onto the standing +x tile, whose clip is turned to the ball's path
    "turned clip": ((0, 1, 0), (1, 0, 0)),
}


def _edge_kind(moving, standing, edge: float) -> str:
    """Which ``FOLD_EDGES`` kind the edge is, ``moving`` folding onto ``standing``."""
    parents = {child: parent for parent, child in fd._HINGES}
    if parents[moving] == standing:
        return "fold line"
    plan = fd._snap_plan(edge, fd.DEFAULT_WALL, fd.DEFAULT_EDGE_RADIUS, fd.snap_dims().depth)
    role, angle = plan[standing][fd._neighbors()[standing].index(moving)]
    if role == "clip" and angle:
        return "turned clip"
    assert moving == (0, 0, 1), (moving, standing)
    return "top's far edge"


def _fold_peak(key: str, edge: float, moving, standing) -> float:
    """The most the two tiles overlap near their snap pair while ``moving``
    folds shut about its real fold line, in the documented ``FOLD_ORDER``
    (``standing`` already stands), mm^3."""
    from build123d import Axis, Pos, Sphere, Vector

    tiles = _tiles(key)
    dims = fd.snap_dims()
    c = edge / 2 - fd.DEFAULT_WALL
    faces = {n: face for n, face, _ in fd._LAYOUT}
    mover, origin, direction = fd.fold_motion(moving, standing, edge, fd.DEFAULT_EDGE_RADIUS)
    assert mover == moving, (moving, standing)
    center = (Vector(*moving) + Vector(*standing)) * (c - dims.depth)
    near = tiles[faces[standing]][0] & (Pos(center) * Sphere(3.0))
    # Only the moving tile's part within reach of `near` can meet it: turning
    # by at most 16 degrees moves a point at most 2 r sin(8 deg), r its
    # distance from the fold line (at most the center's plus 3 mm).
    r = (center - origin).cross(direction.normalized()).length + 3.0
    reach = 3.0 + 2 * r * math.sin(math.radians(8)) + 0.5
    mover = tiles[faces[moving]][0] & (Pos(center) * Sphere(reach))
    peak = 0.0
    for i in range(1, 9):  # 2 to 16 degrees open: every peak is in there
        turned = mover.rotate(Axis(origin, direction), 2.0 * i)
        common = turned & near
        peak = max(peak, common.volume if common is not None else 0.0)
    return peak


@cad
@slow_cad
@pytest.mark.parametrize("kind", list(FOLD_EDGES))
@pytest.mark.parametrize("key, edge", [("A-19mm", 19.0), ("B-14mm", 14.0)])
def test_every_ball_goes_straight_into_its_clip_while_folding(key, edge, kind):
    # The 21 mm snap die is not swept (#288); its closed die is checked in
    # test_folded_die_is_closed_with_no_overlap.
    designed = _designed_engage_overlap()
    assert 0.05 < designed < 0.2
    moving, standing = FOLD_EDGES[kind]
    assert _edge_kind(moving, standing, edge) == kind
    peak = _fold_peak(key, edge, moving, standing)
    assert peak <= 1.5 * designed, (key, kind, peak, designed)
    assert peak > 0, (key, kind)  # the ball still snaps in on this edge


@cad
@pytest.mark.parametrize("edge", [19.0, 14.0])
def test_the_12_edges_are_of_the_3_swept_kinds(edge):
    # Every edge is of a FOLD_EDGES kind: 5 fold lines, the top's far edge
    # and 6 turned clips.
    faces = [n for n, _, _ in fd._LAYOUT]
    kinds = []
    for a, b in combinations(faces, 2):
        if any(x and x == -y for x, y in zip(a, b)):
            continue
        moving, _, _ = fd.fold_motion(a, b, edge, fd.DEFAULT_EDGE_RADIUS)
        kinds.append(_edge_kind(moving, b if moving == a else a, edge))
    assert sorted(kinds) == sorted(["fold line"] * 5 + ["top's far edge"] + ["turned clip"] * 6)


@cad
def test_skewed_edges_have_turned_clips_on_the_standing_tile():
    plan = fd._snap_plan(14.0, fd.DEFAULT_WALL, fd.DEFAULT_EDGE_RADIUS, fd.snap_dims().depth)
    neighbors = fd._neighbors()
    turned = 0
    for normal, roles in plan.items():
        assert sorted(role for role, _ in roles) == ["clip", "clip", "pin", "pin"]
        for other, (role, angle) in zip(neighbors[normal], roles):
            if role == "clip" and angle:
                turned += 1
                assert fd._step(normal) < fd._step(other)  # the clip's tile stands first
                assert abs(angle) <= fd.MAX_CLIP_ANGLE
    assert turned == 6  # the 4 side edges and the top's two side edges
