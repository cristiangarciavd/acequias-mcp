"""The foldable action die (#202): one printed cross net of 6 tiles, held shut
by interleaving posts (#233).

The die is a hollow rounded cube cut into 6 identical tiles along the
diagonal (mitre) planes, so each tile is a square plate with a curved outer
face (a section of the rounded cube) and 45 degree edges. The net prints as
one piece, outer faces down: the bottom tile in the middle, the four side
tiles around it, and the top tile beyond the ``+x`` tile. Thin fold bridges
(``bridge_thickness``, 2-3 layers) join the tiles along the 5 fold lines;
you fold it once along them and these features close the cube:

- an edge ball and an edge socket on every 45 degree edge, placed so that
  every ball meets the socket of the neighboring tile (each tile carries
  the same pattern turned by 90 degrees per edge, so all tiles are
  identical); the socket is ``snap_clearance`` wider than the ball, so
  the balls only locate the edges; the posts below hold the cube shut
- a central boss on the inner face (a square pyramid frustum) whose tip
  stops ``boss_gap`` short of the cube's center, so the 6 bosses brace each
  other and the faces cannot be pushed in
- two round posts (``post_diameter`` wide, #233) standing on the inner face
  near each edge, at ``+POST_SPREAD`` and ``-(POST_SPREAD + g)`` along it,
  ``g = post_diameter - post_interference``. Seen from either tile the
  neighbor's posts land at the mirrored places, so along every edge the 4
  posts alternate: two pairs cross each other ``g`` apart and press together
  by ``post_interference`` (a friction fit that holds the cube shut). They
  swing past each other sideways as the tile folds, so they never collide

Icons for the 6 Rules v3 faces are drawn in code (no font) and sit flush in
the outer face: ``action_die_net("inlay")`` has pockets ``inlay_depth``
deep and ``action_die_inlays()`` gives the matching bodies to print in a
second color (load both into the slicer as parts of one object);
``action_die_net("debossed")`` is the single-color variant, the icons cut
``deboss_depth`` deep. The tiles differ only in the icon, so the die stays
fair (its center of mass is at its center, see the tests).
``action_die_prototype()`` is 2 plain tiles and one fold bridge, to tune
``bridge_thickness``, ``snap_clearance`` and ``post_interference`` before
printing the whole net.

Frames: ``assembled_tiles`` gives the 6 tiles as the folded die, centered on
the origin. The net is the same tiles unfolded about each fold line, with
the bottom tile's outer face on ``z = 0`` and the bottom tile centered at
``x = y = 0``. Sizes in mm.

Needs the optional ``cad`` extra (``uv sync --extra cad``).
"""

from __future__ import annotations

import math
from collections.abc import Callable

from build123d import (
    Align,
    Axis,
    Box,
    Circle,
    Compound,
    Cone,
    Cylinder,
    Location,
    Plane,
    Polygon,
    Pos,
    Rectangle,
    Rot,
    Solid,
    Vector,
    extrude,
)

DEFAULT_SIZE = 21.0
"""Edge of the assembled cube in mm (the owner asked for about 20-22)."""

DEFAULT_WALL = 2.0
"""Thickness of each tile in mm, outer face to inner face."""

DEFAULT_EDGE_RADIUS = 2.0
"""Radius in mm of the rounded cube's edges and corners."""

DEFAULT_BRIDGE_THICKNESS = 0.4
"""Thickness in mm of the fold bridges: 2 layers at 0.2 mm (tune 0.3-0.5)."""

DEFAULT_FOLD_GAP = 0.3
"""Gap in mm between two tiles' 45 degree edges in the folded die."""

DEFAULT_SNAP_CLEARANCE = 0.15
"""How much wider in mm each socket is than its ball (tune 0.10-0.20)."""

DEFAULT_BALL_DIAMETER = 1.4
"""Diameter in mm of the edge balls."""

BALL_INSET = 0.1
"""How far in mm each ball's center sits inside its tile's 45 degree edge.
It keeps the sphere's poles inside the tile (an exposed pole leaves a
zero-length gap in the STL mesh); the ball reaches ``ball_diameter / 2 -
BALL_INSET - fold_gap`` into the neighboring tile."""

DEFAULT_BOSS_GAP = 1.6
"""Distance in mm from the cube's center to each boss tip."""

DEFAULT_POST_DIAMETER = 2.0
"""Diameter in mm of the round posts near each edge of a tile's inner face."""

DEFAULT_POST_INTERFERENCE = 0.16
"""How far in mm two crossing posts press into each other (tune 0.05-0.2)."""

POST_SPREAD = 1.6
"""Distance in mm along the edge from its middle to the first post."""

POST_INSET = 0.5
"""Gap in mm between a post's side and the neighboring tile's inner face."""

POST_OVERRUN = 0.7
"""How far in mm a post's tip reaches past the far side of the post it crosses."""

POST_CHAMFER = 0.4
"""Chamfer in mm on each post's tip, to guide it past its partner."""

DEFAULT_INLAY_DEPTH = 0.6
"""Depth in mm of the icon pockets and inlays (3 layers at 0.2 mm)."""

DEFAULT_DEBOSS_DEPTH = 0.8
"""Depth in mm of the debossed icons on the single-color die."""

BOSS_BASE = 7.0
"""Side in mm of each central boss where it meets the inner face."""

BOSS_TOP = 2.0
"""Side in mm of each central boss's flat tip."""

ICON_SIZE = 12.0
"""The icons fit in a square this many mm across, centered on the face."""

MIN_FEATURE = 0.8
"""Thinnest stroke in the icons, in mm: two 0.4 mm nozzle widths."""

FACES: tuple[str, ...] = ("floodgate", "release", "resow", "move", "good_season", "drought")
"""The Rules v3 die faces (``acequias.model.DieFace`` values), one per tile."""

PARTS: tuple[str, ...] = ("inlay", "inlays", "debossed", "prototype")
"""The printable parts of the die, the variant of the ``action_die_net`` piece."""

_BRIDGE_LIFT = 0.05
"""How far in mm the fold bridges sit above the tiles' outermost points, so
the union never meets them along a line."""

# Outward normal of each face, the face shown on it, and the rotation from the
# template tile (the bottom, -z) to it. Opposite faces: floodgate / release,
# resow / move, good season / drought.
_LAYOUT: tuple[tuple[tuple[int, int, int], str, Callable[[Solid], Solid]], ...] = (
    ((0, 0, -1), "floodgate", lambda s: s),
    ((0, 0, 1), "release", lambda s: s.rotate(Axis.X, 180)),
    ((1, 0, 0), "good_season", lambda s: s.rotate(Axis.Y, -90)),
    ((-1, 0, 0), "drought", lambda s: s.rotate(Axis.Y, 90)),
    ((0, 1, 0), "resow", lambda s: s.rotate(Axis.X, 90)),
    ((0, -1, 0), "move", lambda s: s.rotate(Axis.X, -90)),
)

# The fold lines of the cross net: (parent face, child face). The bottom stays
# on the bed; each child unfolds about its fold line with its parent.
_HINGES: tuple[tuple[tuple[int, int, int], tuple[int, int, int]], ...] = (
    ((0, 0, -1), (1, 0, 0)),
    ((0, 0, -1), (-1, 0, 0)),
    ((0, 0, -1), (0, 1, 0)),
    ((0, 0, -1), (0, -1, 0)),
    ((1, 0, 0), (0, 0, 1)),
)


def _check(name: str, value: float, low: float, high: float) -> None:
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number, got {value!r}")
    if not low <= value <= high:
        raise ValueError(f"{name} must be between {low} and {high} mm, got {value!r}")


def _check_params(
    size: float,
    wall: float,
    edge_radius: float,
    bridge_thickness: float,
    fold_gap: float,
    snap_clearance: float,
    ball_diameter: float,
    boss_gap: float,
    icon_depth: float,
    post_diameter: float = DEFAULT_POST_DIAMETER,
    post_interference: float = DEFAULT_POST_INTERFERENCE,
) -> None:
    _check("size", size, 16.0, 30.0)
    _check("wall", wall, 1.2, 3.0)
    _check("edge_radius", edge_radius, 1.0, min(3.0, wall + 1.0))
    _check("bridge_thickness", bridge_thickness, 0.2, 0.8)
    _check("fold_gap", fold_gap, 0.1, 1.0)
    _check("snap_clearance", snap_clearance, 0.05, 0.3)
    _check("ball_diameter", ball_diameter, 0.8, 1.8)
    _check("boss_gap", boss_gap, BOSS_TOP / 2 + 0.3, size / 2 - wall - 1.0)
    _check("icon_depth", icon_depth, 0.4, wall - MIN_FEATURE)
    _check("post_diameter", post_diameter, 1.6, 2.4)
    _check("post_interference", post_interference, 0.0, 0.3)
    _, _, length = _post_layout(size, wall, post_diameter, post_interference)
    reach = POST_SPREAD + 1.5 * post_diameter - post_interference
    room = size / 2 - wall - length - 0.3
    if reach > room:
        raise ValueError(
            f"post_diameter: the posts need {reach:.2f} mm from the middle of each edge "
            f"but only {room:.2f} mm fit before the corner (a larger size or a thinner wall)"
        )
    room = _ball_room(size, wall, edge_radius, fold_gap)
    if ball_diameter / 2 > room:
        raise ValueError(
            f"ball_diameter / 2 must fit in the 45 degree edge ({room:.2f} mm), "
            f"got {ball_diameter!r}"
        )
    if ball_diameter / 2 - BALL_INSET - fold_gap < 0.1:
        raise ValueError(
            "ball_diameter / 2 must reach at least 0.1 mm into the next tile "
            f"(past BALL_INSET + fold_gap), got {ball_diameter!r} and fold_gap {fold_gap!r}"
        )


def _post_layout(size: float, wall: float, post_diameter: float, post_interference: float):
    """``(d, spots, length)``: on the template's ``+x`` edge each post stands at
    ``x = size / 2 - wall - d``, ``y`` in ``spots``, ``length`` tall from the
    inner face."""
    r = post_diameter / 2
    d = r + POST_INSET
    g = post_diameter - post_interference
    return d, (POST_SPREAD, -(POST_SPREAD + g)), d + r + POST_OVERRUN


def _posts(size: float, wall: float, post_diameter: float, post_interference: float) -> list[Solid]:
    """The 8 posts of the template tile, standing on its inner face (``+z`` up)."""
    c = size / 2 - wall
    r = post_diameter / 2
    d, spots, length = _post_layout(size, wall, post_diameter, post_interference)
    bottom = (Align.CENTER, Align.CENTER, Align.MIN)
    stem = length - POST_CHAMFER + 0.01
    result = []
    for k in range(4):
        for y in spots:
            post = Cylinder(r, stem, align=bottom).moved(Location((c - d, y, -c - 0.01)))
            tip = Cone(r, r - POST_CHAMFER, POST_CHAMFER, align=bottom).moved(
                Location((c - d, y, -c + length - POST_CHAMFER))
            )
            result.append((post + tip).rotate(Axis.Z, 90 * k))
    return result


def _ball_offsets(size: float, wall: float, edge_radius: float, fold_gap: float):
    """``(x, u)``: the ball on the template's ``+x`` edge is centered at
    ``(a + x - u, s, -(a + x + u))``, ``a = size / 2 - edge_radius``.

    ``u`` moves the center ``fold_gap / 2 + BALL_INSET`` into the tile across
    its 45 degree edge; ``x`` places it as far from the inner face as from the
    rounded outer surface.
    """
    u = (fold_gap / 2 + BALL_INSET) / math.sqrt(2)
    k = 2 * edge_radius - wall - u
    return -k + math.sqrt(2 * k * k - 2 * u * u), u


def _ball_room(size: float, wall: float, edge_radius: float, fold_gap: float) -> float:
    """The largest ball radius that stays inside the tile, with a 0.1 mm skin."""
    x, u = _ball_offsets(size, wall, edge_radius, fold_gap)
    return x + u + wall - edge_radius - 0.1


def _rounded_cube(size: float, radius: float) -> Solid:
    """A cube of ``size`` with every edge and corner rounded to ``radius``.

    Built as boxes, edge cylinders and corner spheres rather than with a
    fillet: the fillet's corner patches leave zero-length gaps in the STL
    mesh. Each corner sphere's poles point inside the other parts.
    """
    a = size / 2 - radius
    inner = size - 2 * radius
    parts = [Box(size, inner, inner), Box(inner, size, inner), Box(inner, inner, size)]
    for sx in (-1, 1):
        for sy in (-1, 1):
            for sz in (-1, 1):
                plane = Plane(origin=(sx * a, sy * a, sz * a), z_dir=(sx, -sy, -sz))
                parts.append(Solid.make_sphere(radius, plane=plane))
            parts.append(Cylinder(radius, inner).moved(Location((sx * a, sy * a, 0))))
            parts.append(Cylinder(radius, inner, rotation=(90, 0, 0)).moved(Location((sx * a, 0, sy * a))))
            parts.append(Cylinder(radius, inner, rotation=(0, 90, 0)).moved(Location((0, sx * a, sy * a))))
    return _one_solid(parts[0].fuse(*parts[1:]).clean())


def _edge_point(size: float, edge_radius: float) -> float:
    """Coordinate of the rounded edge's outermost point on the mitre plane."""
    return size / 2 - edge_radius + edge_radius / math.sqrt(2)


def _template(
    size: float,
    wall: float,
    edge_radius: float,
    fold_gap: float,
    snap_clearance: float,
    ball_diameter: float,
    boss_gap: float,
    post_diameter: float = DEFAULT_POST_DIAMETER,
    post_interference: float = DEFAULT_POST_INTERFERENCE,
) -> Solid:
    """The bottom tile (outer face ``-z``) of the assembled die, without an icon."""
    h = size / 2
    rounded = _rounded_cube(size, edge_radius)
    inner = Box(size - 2 * wall, size - 2 * wall, size - 2 * wall)
    # The tile's pyramid: -z >= max(|x|, |y|) + offset, the mitre planes moved
    # fold_gap / 2 away from the true diagonal planes.
    offset = fold_gap / 2 * math.sqrt(2)
    near, far = offset + 1.0, h + 1.0
    pyramid = Solid.make_loft(
        [
            Rectangle(2 * (near - offset), 2 * (near - offset)).wire().moved(Location((0, 0, -near))),
            Rectangle(2 * (far - offset), 2 * (far - offset)).wire().moved(Location((0, 0, -far))),
        ]
    )
    tile = (rounded & pyramid) - inner
    boss_height = h - wall - boss_gap
    boss = Solid.make_loft(
        [
            Rectangle(BOSS_BASE, BOSS_BASE).wire().moved(Location((0, 0, -(h - wall) - 0.01))),
            Rectangle(BOSS_TOP, BOSS_TOP).wire().moved(Location((0, 0, -(h - wall) + boss_height))),
        ]
    )
    tile = tile + boss
    x, u = _ball_offsets(size, wall, edge_radius, fold_gap)
    a = h - edge_radius + x
    s = size / 4
    r = ball_diameter / 2
    for k in range(4):
        # Poles along the edge: inside this tile for the ball, in the gap for
        # the socket (which takes the neighbor's ball, mirrored across the
        # diagonal plane).
        ball = Solid.make_sphere(r, plane=Plane(origin=(a - u, s, -a - u), z_dir=(0, 1, 0)))
        socket = Solid.make_sphere(
            r + snap_clearance, plane=Plane(origin=(a + u, -s, -a + u), z_dir=(0, 1, 0))
        )
        tile = (tile + ball.rotate(Axis.Z, 90 * k)) - socket.rotate(Axis.Z, 90 * k)
    for post in _posts(size, wall, post_diameter, post_interference):
        tile = tile + post
    return _one_solid(tile)


def _one_solid(shape) -> Solid:
    solids = shape.solids()
    if len(solids) != 1:
        raise RuntimeError(f"expected one solid, got {len(solids)}")
    return solids[0]


# Icons: 2D faces in the XY plane as seen from outside the die, within
# ICON_SIZE, every stroke at least MIN_FEATURE wide.


def _gate():
    posts = Pos(-5.0, 0) * Rectangle(1.4, 11.0) + Pos(5.0, 0) * Rectangle(1.4, 11.0)
    panel = Pos(0, -0.8) * Rectangle(9.0, 7.6) - Pos(0, 0.9) * Rectangle(3.2, 2.0)
    return posts + panel


def _floodgate_icon():
    return _gate()


def _release_icon():
    # A small gate under an up arrow (the gate is lifted out): a different
    # silhouette from the floodgate, readable at a glance on the die (#240).
    gate = Pos(0, -3.0) * (
        Pos(-3.6, 0) * Rectangle(1.2, 6.0)
        + Pos(3.6, 0) * Rectangle(1.2, 6.0)
        + Pos(0, -0.4) * Rectangle(6.0, 4.2)
        - Pos(0, 0.2) * Rectangle(2.2, 1.2)
    )
    shaft = Pos(0, 2.0) * Rectangle(1.6, 3.2)
    head = Polygon((-3.6, 3.0), (3.6, 3.0), (0, 6.0))
    return gate + shaft + head


def _resow_icon():
    inner, outer = 3.5, 5.0
    mid = (inner + outer) / 2

    def polar(angle, radius):
        a = math.radians(angle)
        return (radius * math.cos(a), radius * math.sin(a))

    ring = Circle(outer) - Circle(inner)
    icon = None
    for start in (10, 190):
        # Each arrow: an arc from start to start + 110, its head at start.
        arc = ring & Polygon((0, 0), *[polar(start + t * 11, 9.0) for t in range(11)])
        head = Polygon(polar(start, 2.4), polar(start, 5.9), polar(start - 36, mid))
        part = arc + head
        icon = part if icon is None else icon + part
    return icon


def _move_icon():
    cargo = Pos(-1.6, 0.9) * Rectangle(7.4, 5.4)
    cab = Polygon((2.6, -1.8), (5.8, -1.8), (5.8, 0.6), (4.6, 2.3), (2.6, 2.3))
    window = Polygon((3.4, 0.6), (4.9, 0.6), (4.1, 1.6), (3.4, 1.6))
    wheels = Pos(-3.2, -2.6) * Circle(1.5) + Pos(3.6, -2.6) * Circle(1.5)
    return cargo + (cab - window) + wheels


def _good_season_icon():
    r, cy, tip = 3.6, -1.6, 5.6
    d = tip - cy
    phi = math.acos(r / d)
    left = (-r * math.sin(phi), cy + r * math.cos(phi))
    right = (r * math.sin(phi), cy + r * math.cos(phi))
    return Pos(0, cy) * Circle(r) + Polygon((0, tip), left, (0, cy), right)


def _drought_icon():
    icon = None
    stroke = 1.0
    for y, length in ((3.0, 9.0), (0.0, 10.4), (-3.0, 7.0)):
        x0 = -5.3
        x1 = x0 + length - 1.6
        bar = Pos((x0 + x1) / 2, y) * Rectangle(x1 - x0, stroke)
        cy = y + 1.2 if y >= 0 else y - 1.2
        hook = Pos(x1, cy) * (Circle(1.2 + stroke / 2) - Circle(1.2 - stroke / 2))
        hook = hook & (Pos(x1 + 1.5, cy) * Rectangle(3.0, 4.0))
        part = bar + hook
        icon = part if icon is None else icon + part
    return icon


ICONS: dict[str, Callable[[], object]] = {
    "floodgate": _floodgate_icon,
    "release": _release_icon,
    "resow": _resow_icon,
    "move": _move_icon,
    "good_season": _good_season_icon,
    "drought": _drought_icon,
}
"""Each face's icon as a function that draws it (a build123d sketch)."""


def _icon_body(face: str, size: float, depth: float) -> Solid:
    """The icon of ``face`` as a body ``depth`` deep under the template's outer face."""
    body = extrude(ICONS[face](), amount=depth, dir=(0, 0, 1))
    # Seen from outside the -z face: turn about x (no mirror), then move down.
    body = body.rotate(Axis.X, 180).moved(Location((0, 0, -size / 2 + depth)))
    return body


def _tiles(
    size: float,
    wall: float,
    edge_radius: float,
    fold_gap: float,
    snap_clearance: float,
    ball_diameter: float,
    boss_gap: float,
    icon_depth: float | None,
    post_diameter: float = DEFAULT_POST_DIAMETER,
    post_interference: float = DEFAULT_POST_INTERFERENCE,
) -> dict[tuple[int, int, int], tuple[Solid, Solid | None]]:
    """Each face normal -> (tile, inlay or None), in the assembled frame."""
    template = _template(size, wall, edge_radius, fold_gap, snap_clearance, ball_diameter, boss_gap,
                         post_diameter, post_interference)
    result = {}
    for normal, face, turn in _LAYOUT:
        if icon_depth is None:
            tile, inlay = template, None
        else:
            icon = _icon_body(face, size, icon_depth)
            tile, inlay = _one_solid(template - icon), icon & template
            inlay = turn(inlay)
        result[normal] = (turn(tile), inlay)
    return result


def assembled_tiles(
    part: str = "inlay",
    size: float = DEFAULT_SIZE,
    wall: float = DEFAULT_WALL,
    edge_radius: float = DEFAULT_EDGE_RADIUS,
    fold_gap: float = DEFAULT_FOLD_GAP,
    snap_clearance: float = DEFAULT_SNAP_CLEARANCE,
    ball_diameter: float = DEFAULT_BALL_DIAMETER,
    boss_gap: float = DEFAULT_BOSS_GAP,
    inlay_depth: float = DEFAULT_INLAY_DEPTH,
    deboss_depth: float = DEFAULT_DEBOSS_DEPTH,
    post_diameter: float = DEFAULT_POST_DIAMETER,
    post_interference: float = DEFAULT_POST_INTERFERENCE,
) -> dict[str, tuple[Solid, Solid | None]]:
    """The folded die: face name -> (tile, inlay or None), centered on the origin.

    ``part`` is ``"inlay"`` (pockets ``inlay_depth`` deep, with their inlays),
    ``"debossed"`` (``deboss_depth`` deep, no inlays) or ``"plain"`` (no
    icons). Same checks as ``action_die_net``.
    """
    depth = {"inlay": inlay_depth, "debossed": deboss_depth, "plain": None}
    if part not in depth:
        raise ValueError(f'part must be "inlay", "debossed" or "plain", got {part!r}')
    _check_params(
        size, wall, edge_radius, DEFAULT_BRIDGE_THICKNESS, fold_gap, snap_clearance,
        ball_diameter, boss_gap, depth[part] if depth[part] is not None else DEFAULT_INLAY_DEPTH,
        post_diameter, post_interference,
    )
    tiles = _tiles(
        size, wall, edge_radius, fold_gap, snap_clearance, ball_diameter, boss_gap, depth[part],
        post_diameter, post_interference,
    )
    faces = {normal: face for normal, face, _ in _LAYOUT}
    return {faces[normal]: pair for normal, pair in tiles.items()}


def _hinge_axis(parent, child, size, edge_radius) -> tuple[Vector, Vector]:
    """Origin and direction of the fold line between two faces, assembled frame.

    The line runs through the rounded edge's outermost point; turning the
    child by +90 degrees about it lays the child flat in the parent's plane.
    """
    e = _edge_point(size, edge_radius)
    n_p, n_c = Vector(*parent), Vector(*child)
    return (n_p + n_c) * e, n_c.cross(n_p)


def _unfold(normal, size, edge_radius) -> Callable[[Solid], Solid]:
    """The transform that takes a shape on face ``normal`` to its place in the net."""
    chain = []
    current = normal
    parents = {child: parent for parent, child in _HINGES}
    while current in parents:
        parent = parents[current]
        chain.append(_hinge_axis(parent, current, size, edge_radius))
        current = parent

    def apply(shape: Solid) -> Solid:
        for origin, direction in chain:
            shape = shape.rotate(Axis(origin, direction), 90)
        return shape.moved(Location((-_edge_point(size, edge_radius), 0, size / 2)))

    return apply


def _bridges(parent, child, size, edge_radius, fold_gap, bridge_thickness, ball_diameter,
             snap_clearance) -> list[Solid]:
    """The fold bridge segments between two faces, in the parent's flat frame.

    Each is a thin strip across the gap between the tiles' 45 degree edges,
    its outer side level with the tiles' outermost points, broken where
    the edge balls and sockets are.
    """
    origin, direction = _hinge_axis(parent, child, size, edge_radius)
    n_p, n_c = Vector(*parent), Vector(*child)
    drop = fold_gap / 2 / math.sqrt(2)
    width = 2 * (fold_gap + bridge_thickness + 0.6)
    keep = size / 2 - edge_radius - 0.5
    hole = ball_diameter / 2 + snap_clearance + 0.4
    s = size / 4
    spans = [(-keep, -s - hole), (-s + hole, s - hole), (s + hole, keep)]
    plane = Plane(origin=origin, x_dir=n_c, z_dir=n_p)
    result = []
    for lo, hi in spans:
        if hi - lo < 0.8:
            continue
        local = Box(width, hi - lo, bridge_thickness).moved(
            Location((0, (lo + hi) / 2, drop - _BRIDGE_LIFT - bridge_thickness / 2))
        )
        # The plane's y axis is z x x = n_p x n_c, opposite to the fold direction;
        # the spans are symmetric, so it does not matter.
        result.append(local.moved(Location(plane)))
    return result


def _net(tiles, hinges, size, edge_radius, fold_gap, bridge_thickness, ball_diameter,
         snap_clearance) -> Solid:
    parts = [_unfold(normal, size, edge_radius)(tile) for normal, tile in tiles.items()]
    for parent, child in hinges:
        place = _unfold(parent, size, edge_radius)
        for bridge in _bridges(parent, child, size, edge_radius, fold_gap, bridge_thickness,
                               ball_diameter, snap_clearance):
            parts.append(place(bridge))
    net = parts[0]
    for part in parts[1:]:
        net = net + part
    return _one_solid(net)


def action_die_net(
    part: str = "inlay",
    size: float = DEFAULT_SIZE,
    wall: float = DEFAULT_WALL,
    edge_radius: float = DEFAULT_EDGE_RADIUS,
    bridge_thickness: float = DEFAULT_BRIDGE_THICKNESS,
    fold_gap: float = DEFAULT_FOLD_GAP,
    snap_clearance: float = DEFAULT_SNAP_CLEARANCE,
    ball_diameter: float = DEFAULT_BALL_DIAMETER,
    boss_gap: float = DEFAULT_BOSS_GAP,
    inlay_depth: float = DEFAULT_INLAY_DEPTH,
    deboss_depth: float = DEFAULT_DEBOSS_DEPTH,
    post_diameter: float = DEFAULT_POST_DIAMETER,
    post_interference: float = DEFAULT_POST_INTERFERENCE,
) -> Solid | Compound:
    """One printable part of the die, as laid on the plate (outer faces down).

    ``part`` is one of ``PARTS``:

    - ``"inlay"``: the whole net, icon pockets ``inlay_depth`` deep
    - ``"inlays"``: the 6 icon bodies that fill those pockets, in the same
      frame, to print in a second color (a ``Compound``)
    - ``"debossed"``: the whole net for a single-color printer, icons cut
      ``deboss_depth`` deep
    - ``"prototype"``: the bottom and ``+x`` tiles, no icons, with their
      fold bridge, to tune ``bridge_thickness``, ``snap_clearance`` and
      ``post_interference`` (the posts on their shared edge cross as on the die)

    The net (and the prototype) is centered at ``x = y = 0`` with its outer
    faces on ``z = 0``; the inlays share its frame. Its footprint is
    ``acequias.cad.footprints.piece_footprint("action_die_net", ...)``.
    Raises ``ValueError`` naming the parameter for a size out of range.
    """
    if part not in PARTS:
        allowed = ", ".join(f'"{p}"' for p in PARTS)
        raise ValueError(f"part must be one of {allowed}, got {part!r}")
    depth = deboss_depth if part == "debossed" else inlay_depth
    _check_params(size, wall, edge_radius, bridge_thickness, fold_gap, snap_clearance,
                  ball_diameter, boss_gap, depth, post_diameter, post_interference)
    icon_depth = None if part == "prototype" else depth
    tiles = _tiles(size, wall, edge_radius, fold_gap, snap_clearance, ball_diameter, boss_gap,
                   icon_depth, post_diameter, post_interference)
    if part == "inlays":
        return Compound(
            [_unfold(normal, size, edge_radius)(inlay) for normal, (_, inlay) in tiles.items()]
        )
    bridge_args = (size, edge_radius, fold_gap, bridge_thickness, ball_diameter, snap_clearance)
    if part == "prototype":
        keep = {(0, 0, -1), (1, 0, 0)}
        chosen = {n: t for n, (t, _) in tiles.items() if n in keep}
        return _net(chosen, _HINGES[:1], *bridge_args)
    return _net({n: t for n, (t, _) in tiles.items()}, _HINGES, *bridge_args)


def action_die_inlays(**params) -> Compound:
    """``action_die_net("inlays", **params)``: the second-color icon bodies."""
    return action_die_net("inlays", **params)
