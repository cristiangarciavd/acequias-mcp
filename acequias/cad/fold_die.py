"""The foldable action die (#202): one printed cross net of 6 tiles, held shut
by interleaving posts (#233, the default) or snap joints (#284).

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
  swing past each other sideways as the tile folds, so they never collide.
  This is ``joint="press"``; the posts fit only from about a 21 mm edge
- ``joint="snap"`` (#284) instead makes solid tiles: each is the whole
  pyramid from its face up to ``boss_gap`` from the center (its top is the
  boss), so neighboring bevels meet face to face, with a pocket at the
  middle of each edge (``_pocket``), its floor ``wall`` under the outer
  face. In each pair of pockets sits one snap pair (``SnapDims``): a
  ball-head pin on one tile and a split clip of two fingers on the
  neighbor; the ball sits on the diagonal plane halfway up, reaches the clip
  in the slot between the fingers, bends them aside by ``snap_interference``
  and settles in their spherical seat. ``_snap_plan`` puts the clip of each
  edge that closes skewed (``FOLD_ORDER``) on the tile that already stands
  and turns its slot to the ball's path, so every ball goes straight into
  its clip; every tile has 2 pins and 2 clips, so the die stays balanced.
  Pins and fingers stand straight up in the net, with the ball's underside
  a 45 degree cone: they print without supports

``edge`` (or ``size``) sets the cube; the icons and the boss scale with it
(the icons keep strokes of at least ``MIN_FEATURE``). ``VARIANTS`` names
the 19 mm and 14 mm dies of #284.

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
from dataclasses import dataclass
from functools import lru_cache
from itertools import product

from build123d import (
    Align,
    Axis,
    Box,
    Circle,
    Compound,
    Cone,
    Cylinder,
    Face,
    Location,
    Plane,
    Polygon,
    Pos,
    Rectangle,
    Rot,
    Solid,
    Vector,
    extrude,
    offset,
    scale,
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

JOINTS: tuple[str, ...] = ("snap", "press")
"""How the folded die is held shut: ``"snap"`` (#284) or ``"press"`` (#233)."""

DEFAULT_JOINT = "press"
"""The default stays the 21 mm press die of the full set; ``VARIANTS`` use the snap joint."""

DEFAULT_SNAP_BALL_DIAMETER = 2.6
"""Diameter in mm of each snap pin's ball head."""

DEFAULT_SNAP_INTERFERENCE = 0.15
"""Ball radius minus half the clip's slot, in mm (tune 0.10-0.30): how far
the fingers bend aside, together, as the ball goes in or out."""

SNAP_NECK_DIAMETER = 1.6
"""Diameter in mm of the pin's neck, under the ball head."""

SNAP_RECESS_CLEARANCE = 0.05
"""How much larger in mm the clip's spherical seat is than the ball, so an
engaged joint does not press (the closed die has no overlap)."""

SNAP_FINGER = 0.8
"""Thinnest part in mm of each clip finger, at the seat: two nozzle widths."""

SNAP_FLOOR = 0.35
"""Least gap in mm between a snap feature and the inner face it does not stand on."""

SNAP_FLAT = 0.2
"""How far in mm the pin's ball top is cut flat (it prints cleanly)."""

SNAP_SPACING = 0.2
"""Least gap in mm between the snap pairs of two edges that meet at a corner."""

BOSS_CLEARANCE = 0.3
"""Least gap in mm between a boss and the snap features around it."""

VARIANTS: dict[str, dict[str, float | str]] = {
    "A-19mm": {"edge": 19.0, "joint": "snap"},
    "B-14mm": {"edge": 14.0, "joint": "snap"},
}
"""The die variants of #284 (``scripts/die_variants.py``): the parameters
that differ from the defaults."""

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


@dataclass(frozen=True)
class SnapDims:
    """The sizes of one snap pair (#284), in mm.

    Local frame of a pin or a clip: it stands on its tile's inner face at
    ``z = 0``, the ball's center at ``(0, 0, depth)``. The clip's two fingers
    stand on either side of the ball along ``y`` (along the die's edge) and
    bend in ``y``; the slot between them, ``opening`` wide, is the ``xz``
    plane, so the ball goes in from any direction in that plane.
    """

    ball_diameter: float
    neck_diameter: float
    interference: float
    opening: float
    """Width of the slot between the fingers, ``ball_diameter - 2 * interference``."""
    seat_radius: float
    """Radius of the spherical seat cut in the fingers (ball radius plus clearance)."""
    cover: float
    """How far each finger reaches past the ball's center in the slot plane."""
    depth: float
    """Distance from the ball's center to each of the two inner faces at the edge."""
    finger_half_width: float
    """Distance from the slot's middle to each finger's outer side."""

    @property
    def finger_height(self) -> float:
        """Height of the fingers over their inner face."""
        return self.depth + self.cover


def snap_dims(
    ball_diameter: float = DEFAULT_SNAP_BALL_DIAMETER,
    interference: float = DEFAULT_SNAP_INTERFERENCE,
) -> SnapDims:
    """The snap pair's sizes; raises ``ValueError`` naming a parameter out of range."""
    _check("snap_ball_diameter", ball_diameter, 2.0, 3.4)
    _check("snap_interference", interference, 0.05, 0.35)
    r = ball_diameter / 2
    opening = ball_diameter - 2 * interference
    if SNAP_NECK_DIAMETER / 2 > opening / 2 - 0.1 or r / math.sqrt(2) > opening / 2 - 0.05:
        raise ValueError(
            f"snap_interference: the slot ({opening:.2f} mm) must be wider than the pin's "
            f"neck and its 45 degree cone, got {interference!r}"
        )
    seat = r + SNAP_RECESS_CLEARANCE
    # The fingers cover the seat wherever it is wider than the slot, plus 0.2 mm.
    cover = math.sqrt(seat * seat - opening * opening / 4) + 0.2
    return SnapDims(
        ball_diameter=ball_diameter,
        neck_diameter=SNAP_NECK_DIAMETER,
        interference=interference,
        opening=opening,
        seat_radius=seat,
        cover=cover,
        depth=max(r, cover) + SNAP_FLOOR,
        finger_half_width=seat + SNAP_FINGER,
    )


def _boss_sizes(size: float, wall: float, dims: SnapDims | None) -> tuple[float, float]:
    """``(base, top)`` sides of the central boss: ``BOSS_BASE`` and ``BOSS_TOP``
    scaled with the edge, the base narrowed to clear the snap pairs."""
    k = size / DEFAULT_SIZE
    base, top = BOSS_BASE * k, BOSS_TOP * k
    if dims is not None:
        base = min(base, 2 * (size / 2 - wall - dims.depth - dims.cover - BOSS_CLEARANCE))
    return base, min(top, base)


SNAP_POCKET_CLEARANCE = 0.35
"""Gap in mm between a snap pair and the side walls of its pocket."""

SNAP_POCKET_REACH = 1.0
"""Gap in mm between a snap pair and the far wall of its pocket: the ball
swings this much sideways on its way into the clip when the top folds."""


def _pocket(dims: SnapDims) -> tuple[float, float]:
    """``(reach, half_width)`` of the pocket for one snap pair in a solid tile: it
    runs ``reach`` in from the edge's two pocket floors (past the pin's ball top
    and the fingers' tips) and ``half_width`` each way along the edge."""
    r = dims.ball_diameter / 2
    tip = max(dims.depth + r - SNAP_FLAT, dims.finger_height)
    return tip + SNAP_POCKET_REACH, dims.finger_half_width + SNAP_POCKET_CLEARANCE


def _default_boss_gap(size: float) -> float:
    return DEFAULT_BOSS_GAP * size / DEFAULT_SIZE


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
    joint: str = "press",
    snap_ball_diameter: float = DEFAULT_SNAP_BALL_DIAMETER,
    snap_interference: float = DEFAULT_SNAP_INTERFERENCE,
) -> SnapDims | None:
    """Raise ``ValueError`` naming the first parameter out of range; return the
    snap sizes (``None`` for the press joint)."""
    if joint not in JOINTS:
        raise ValueError(f'joint must be "snap" or "press", got {joint!r}')
    _check("edge (size)", size, 13.0, 30.0)
    _check("wall", wall, 1.2, 3.0)
    _check("edge_radius", edge_radius, 1.0, min(3.0, wall + 1.0))
    _check("bridge_thickness", bridge_thickness, 0.2, 0.8)
    _check("fold_gap", fold_gap, 0.1, 1.0)
    _check("snap_clearance", snap_clearance, 0.05, 0.3)
    _check("ball_diameter", ball_diameter, 0.8, 1.8)
    _check("icon_depth", icon_depth, 0.4, wall - MIN_FEATURE)
    dims = None
    if joint == "press":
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
    else:
        dims = snap_dims(snap_ball_diameter, snap_interference)
        # Two pairs meet at each corner of a tile's inner face: each reaches
        # finger_half_width along its edge and depth + cover in from it.
        room = size / 2 - wall - dims.depth - dims.cover
        if room < dims.finger_half_width + SNAP_SPACING:
            raise ValueError(
                f"edge: the snap pairs of two edges meet at each corner and need "
                f"{dims.finger_half_width + SNAP_SPACING:.2f} mm, but only {room:.2f} mm fit "
                "(a larger edge, a thinner wall or a smaller snap_ball_diameter)"
            )
    _, top = _boss_sizes(size, wall, dims)
    _check("boss_gap", boss_gap, top / 2 + 0.3, size / 2 - wall - 1.0)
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
    return dims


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


def snap_pin(dims: SnapDims) -> Solid:
    """The snap pin in its local frame (``SnapDims``): a neck, a 45 degree cone
    and the ball head, its top cut ``SNAP_FLAT`` flat. Printed upright, no
    overhang is over 45 degrees."""
    r = dims.ball_diameter / 2
    rn = dims.neck_diameter / 2
    p = dims.depth
    bottom = (Align.CENTER, Align.CENTER, Align.MIN)
    # The cone is tangent to the ball where its surface turns 45 degrees and
    # runs 0.05 mm on into it, so the two meet in a clean seam.
    tangent = p - r / math.sqrt(2)
    cone_bottom = tangent - (r / math.sqrt(2) - rn)
    cone = Cone(rn, r / math.sqrt(2) + 0.05, tangent + 0.05 - cone_bottom, align=bottom).moved(
        Location((0, 0, cone_bottom))
    )
    neck = Cylinder(rn, cone_bottom + 0.06, align=bottom).moved(Location((0, 0, -0.01)))
    # Poles on the axis: the lower one inside the cone, the upper one cut off.
    ball = Solid.make_sphere(r, plane=Plane(origin=(0, 0, p), z_dir=(0, 0, 1)))
    ball = ball & Box(3 * r, 3 * r, 2 * r - SNAP_FLAT, align=bottom).moved(Location((0, 0, p - r)))
    return _one_solid(neck + cone + ball)


def snap_clip(dims: SnapDims, angle: float = 0.0) -> list[Solid]:
    """The snap clip's two fingers in their local frame (``SnapDims``): a block
    split by the ``opening`` slot, with the spherical seat cut in it.

    ``angle`` (degrees) turns the slot about the clip's axis, so a ball that
    comes in skewed (``_snap_plan``) still enters along it. A turned clip is
    trimmed to the unturned clip's reach (clear of the neighbor tile and the
    next edge's pair) and has a channel for the pin's neck and cone, which
    still run along ``x``; the channel is narrower than the ball.
    """
    p = dims.depth
    r = dims.ball_diameter / 2
    bottom = (Align.CENTER, Align.CENTER, Align.MIN)
    cover = dims.cover
    block = Box(2 * cover, 2 * dims.finger_half_width, dims.finger_height + 0.01, align=bottom)
    block = block.moved(Location((0, 0, -0.01)))
    slot = Box(2 * dims.finger_half_width + 2, dims.opening, 2 * dims.finger_height + 1)
    fingers = block - slot
    if angle:
        fingers = fingers.rotate(Axis.Z, angle)
        reach = Box(2 * (p - 0.3), 2 * dims.finger_half_width, 3 * dims.finger_height)
        fingers = fingers & reach
        # A channel for the pin's neck and cone, which run along x, swept a
        # little along the slot as the ball comes in.
        ray = math.radians(angle)
        neck = r / math.sqrt(2) + 0.15
        for step in (0.0, 0.3, 0.6, 0.9):
            # Along x, centered: a teardrop (a round channel with a 45 degree
            # roof), so the fingers print without supports over it.
            channel = Cylinder(neck, p + 1).rotate(Axis.Y, 90)
            channel = channel + Box(p + 1, 2 * neck, 2 * neck).rotate(Axis.X, 45)
            fingers = fingers - channel.moved(Location(
                (0.4 + (p + 1) / 2 + step * math.cos(ray), step * math.sin(ray), p)))
    # The seat's poles are in the slot, so none is left on its surface.
    seat = Solid.make_sphere(dims.seat_radius, plane=Plane(origin=(0, 0, p), z_dir=(0, 0, 1)))
    fingers = fingers - seat
    solids = sorted(fingers.solids(), key=lambda s: s.center().Y)
    if len(solids) != 2:
        raise RuntimeError(f"expected two clip fingers, got {len(solids)}")
    return solids


_TEMPLATE_EDGES = ((1, 0, 0), (0, 1, 0), (-1, 0, 0), (0, -1, 0))
"""Outward directions of the template's 4 edges; edge ``k`` is edge 0 turned
``90 * k`` degrees about ``z``."""

FOLD_ORDER: tuple[tuple[tuple[int, int, int], ...], ...] = (
    ((0, 0, -1),),
    ((1, 0, 0), (-1, 0, 0)),
    ((0, 1, 0), (0, -1, 0)),
    ((0, 0, 1),),
)
"""The order to fold the net (snap joint): the bottom lies still; fold the
``+x`` and ``-x`` sides up (the top hangs on ``+x``), then ``+y`` and ``-y``,
then the top. Tiles of one step share no edge."""

MAX_CLIP_ANGLE = 35.0
"""The most a clip's slot is turned to meet a skewed ball, in degrees."""


def _step(normal) -> int:
    return next(i for i, group in enumerate(FOLD_ORDER) if tuple(normal) in group)


@lru_cache(maxsize=None)
def _neighbors() -> dict[tuple[int, int, int], list[tuple[int, int, int]]]:
    """Face normal -> the neighbor's normal across each template edge."""
    result = {}
    for normal, _, turn in _LAYOUT:
        found = []
        for d in _TEMPLATE_EDGES:
            marker = turn(Pos(*(6 * x for x in d)) * Box(0.1, 0.1, 0.1)).center()
            found.append(tuple(int(round(v / 6)) for v in (marker.X, marker.Y, marker.Z)))
        result[normal] = found
    return result


def fold_motion(a, b, size: float, edge_radius: float):
    """``(moving, origin, direction)``: of faces ``a`` and ``b``, the one that
    folds shut later (``FOLD_ORDER``), and its fold line; turning it by
    ``+angle`` about the line opens it by that angle."""
    parents = {child: parent for parent, child in _HINGES}
    moving = a if _step(a) > _step(b) else b
    origin, direction = _hinge_axis(parents[moving], moving, size, edge_radius)
    return moving, origin, direction


def snap_approach(clip, pin, size: float, wall: float, edge_radius: float,
                  depth: float) -> float | None:
    """The angle in degrees to turn the clip on face ``clip`` (``snap_clip``'s
    ``angle``) so that the ball on face ``pin`` reaches it along its slot when
    the later of the two tiles folds shut (``FOLD_ORDER``); ``None`` if no turn
    of the slot can take it (the ball comes along the edge, as for a clip on
    the tile that moves)."""
    nc, np_ = Vector(*clip), Vector(*pin)
    _, origin, direction = fold_motion(clip, pin, size, edge_radius)
    center = (nc + np_) * (size / 2 - wall - depth)
    v = direction.cross(center - origin)  # the moving tile's velocity there
    v = v - nc * v.dot(nc)  # its part along the clip's plane
    if v.length < 1e-9:
        return None
    axis = -nc  # the clip's axis, out of its tile's inner face
    angle = math.degrees(math.atan2(np_.cross(v).dot(axis), np_.dot(v)))
    angle = (angle + 90) % 180 - 90  # a slot is a line: -90 to 90
    return angle if abs(angle) <= MAX_CLIP_ANGLE else None


@lru_cache(maxsize=None)
def _snap_plan(size: float, wall: float, edge_radius: float, depth: float
               ) -> dict[tuple[int, int, int], tuple[tuple[str, float], ...]]:
    """Face normal -> ``(role, angle)`` on each template edge: ``"pin"``, or
    ``"clip"`` turned ``angle`` degrees (``snap_approach``).

    On every edge one tile has the pin and the other the clip; where the ball
    comes in skewed (an edge that does not run along the fold line closing
    it), the clip is on the tile that already stands and its slot is turned
    to the ball's path. Each tile has 2 pins and 2 clips, so the die's center
    of mass stays at its center; among such plans, the least turning wins.
    """
    neighbors = _neighbors()
    edges = sorted({tuple(sorted((n, m))) for n in neighbors for m in neighbors[n]})
    options = []
    for a, b in edges:
        choice = []
        for clip, pin in ((a, b), (b, a)):
            angle = snap_approach(clip, pin, size, wall, edge_radius, depth)
            if angle is not None:
                choice.append((clip, pin, angle))
        options.append(choice)
    best = None
    for picks in product(*options):
        pins = {n: 0 for n in neighbors}
        for _, pin, _ in picks:
            pins[pin] += 1
        if any(count != 2 for count in pins.values()):
            continue
        cost = sum(abs(angle) for _, _, angle in picks)
        if best is None or cost < best[0] - 1e-9:
            best = (cost, picks)
    if best is None:
        raise RuntimeError("no snap plan with 2 pins and 2 clips per tile")
    role = {}
    for clip, pin, angle in best[1]:
        role[(clip, pin)] = ("clip", angle)
        role[(pin, clip)] = ("pin", 0.0)
    return {n: tuple(role[(n, m)] for m in neighbors[n]) for n in neighbors}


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
    dims: SnapDims | None = None,
) -> Solid:
    """The bottom tile (outer face ``-z``) of the assembled die, without an icon.

    With ``dims`` (the snap joint) it has a pin on the edges of
    ``_snap_plan()``'s pattern and a clip on the others; else the press posts.
    """
    h = size / 2
    rounded = _rounded_cube(size, edge_radius)
    inner = Box(size - 2 * wall, size - 2 * wall, size - 2 * wall)
    # The tile's pyramid: -z >= max(|x|, |y|) + offset, the mitre planes moved
    # fold_gap / 2 away from the true diagonal planes.
    mitre = fold_gap / 2 * math.sqrt(2)
    # The solid tile's pyramid must reach up to boss_gap from the center.
    near, far = mitre + (1.0 if dims is None else 0.4), h + 1.0
    pyramid = Solid.make_loft(
        [
            Rectangle(2 * (near - mitre), 2 * (near - mitre)).wire().moved(Location((0, 0, -near))),
            Rectangle(2 * (far - mitre), 2 * (far - mitre)).wire().moved(Location((0, 0, -far))),
        ]
    )
    if dims is None:
        tile = (rounded & pyramid) - inner
        boss_height = h - wall - boss_gap
        boss_base, boss_top = _boss_sizes(size, wall, dims)
        boss = Solid.make_loft(
            [
                Rectangle(boss_base, boss_base).wire().moved(Location((0, 0, -(h - wall) - 0.01))),
                Rectangle(boss_top, boss_top).wire().moved(Location((0, 0, -(h - wall) + boss_height))),
            ]
        )
        tile = tile + boss
    else:
        # Solid: the whole pyramid up to boss_gap from the center (its top is
        # the boss), with a pocket at each edge for the snap pair.
        tile = rounded & pyramid
        tile = tile - Box(size, size, size, align=(Align.CENTER, Align.CENTER, Align.MIN)).moved(
            Location((0, 0, -boss_gap)))
        c = h - wall
        reach, half = _pocket(dims)
        for k in range(4):
            pocket = Box(h + 1 - (c - reach), 2 * half, h + c,
                         align=(Align.MIN, Align.CENTER, Align.MIN))
            tile = tile - pocket.moved(Location((c - reach, 0, -c))).rotate(Axis.Z, 90 * k)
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
    if dims is None:
        for post in _posts(size, wall, post_diameter, post_interference):
            tile = tile + post
        return _one_solid(tile)
    return _one_solid(tile)


def _snap_tile(base: Solid, size: float, wall: float, dims: SnapDims,
               plan: tuple[tuple[str, float], ...]) -> Solid:
    """``base`` (the solid tile with its joint pockets) with a pin or a clip on each edge."""
    c = size / 2 - wall
    # The ball's center is depth from both pocket floors at the edge: on the
    # diagonal plane, where the neighbor's pin or clip meets this tile's.
    place = Location((c - dims.depth, 0, -c))
    tile = base
    for k, (role, angle) in enumerate(plan):
        parts = [snap_pin(dims)] if role == "pin" else snap_clip(dims, angle)
        for part in parts:
            tile = tile + part.moved(place).rotate(Axis.Z, 90 * k)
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


def _dilate(sketch, amount: float):
    """``sketch`` with every outline moved ``amount`` outward and every hole
    shrunk by as much: its strokes get ``2 * amount`` wider. A hole that would
    end up narrower than ``MIN_FEATURE`` is filled instead (it would not print)."""
    result = None
    for face in sketch.faces():
        grown = offset(Face(face.outer_wire()), amount)
        for hole in face.inner_wires():
            size = Face(hole).bounding_box().size
            if min(size.X, size.Y) - 2 * amount >= MIN_FEATURE:
                grown = grown - offset(Face(hole), -amount)
        result = grown if result is None else result + grown
    return result


THINNEST_STROKE = 0.7
"""The thinnest stroke in ``ICONS`` at the 21 mm size, in mm: the frame round
the truck's window. ``icon_sketch`` widens the strokes of a smaller die's
icons so that this one is still ``MIN_FEATURE`` wide."""


def icon_sketch(face: str, size: float = DEFAULT_SIZE):
    """The icon of ``face`` for a die of edge ``size``: ``ICONS[face]`` scaled by
    ``size / DEFAULT_SIZE``. On a smaller die its strokes are then widened
    (``_dilate``) so that none is under ``MIN_FEATURE``."""
    k = size / DEFAULT_SIZE
    sketch = ICONS[face]()
    if k == 1:
        return sketch
    sketch = scale(sketch, by=k)
    widen = (MIN_FEATURE - k * THINNEST_STROKE) / 2
    if k < 1 and widen > 0:
        sketch = _dilate(sketch, widen)
    return sketch


def _erode_ok(face, amount: float) -> bool:
    """True if shrinking every stroke of ``face`` by ``amount`` per side keeps it
    whole: it does not vanish or split and no hole breaks through."""
    try:
        shrunk = offset(Face(face.outer_wire()), -amount)
        for hole in face.inner_wires():
            shrunk = shrunk - offset(Face(hole), amount)
    except Exception:  # noqa: BLE001 - the offset collapses: the stroke is gone
        return False
    faces = shrunk.faces() if shrunk is not None else []
    return len(faces) == 1 and len(faces[0].inner_wires()) == len(face.inner_wires())


def _narrowest(face) -> float:
    """Twice the largest per-side shrink that keeps ``face`` whole, to 0.01 mm."""
    low, high = 0.0, 2.0
    while high - low > 0.005:
        mid = (low + high) / 2
        low, high = (mid, high) if _erode_ok(face, mid) else (low, mid)
    return 2 * low


def icon_measures(size: float = DEFAULT_SIZE) -> dict[str, tuple[float, float, float]]:
    """Each face's icon at edge ``size``: ``(width, height, narrowest stroke)`` in mm.

    The narrowest stroke is measured on each drawn part of the icon on its
    own (``_narrowest``), widened as in ``icon_sketch``: where two parts end
    up touching, their join is not a stroke. Sharp tips and corners only get
    trimmed by the shrink, so they do not count.
    """
    k = size / DEFAULT_SIZE
    widen = (MIN_FEATURE - k * THINNEST_STROKE) / 2
    result = {}
    for face in FACES:
        box = icon_sketch(face, size).bounding_box()
        parts = ICONS[face]() if k == 1 else scale(ICONS[face](), by=k)
        narrowest = math.inf
        for part in parts.faces():
            if k < 1 and widen > 0:
                part = _dilate(part, widen).faces()[0]
            narrowest = min(narrowest, _narrowest(part))
        result[face] = (box.size.X, box.size.Y, narrowest)
    return result


def _icon_body(face: str, size: float, depth: float) -> Solid:
    """The icon of ``face`` as a body ``depth`` deep under the template's outer face."""
    body = extrude(icon_sketch(face, size), amount=depth, dir=(0, 0, 1))
    solids = body.solids()
    if len(solids) > 1:
        # Parts that touch after widening become one body (no shared faces in the STL).
        body = solids[0].fuse(*solids[1:]).clean()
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
    dims: SnapDims | None = None,
) -> dict[tuple[int, int, int], tuple[Solid, Solid | None]]:
    """Each face normal -> (tile, inlay or None), in the assembled frame."""
    template = _template(size, wall, edge_radius, fold_gap, snap_clearance, ball_diameter, boss_gap,
                         post_diameter, post_interference, dims)
    plan = _snap_plan(size, wall, edge_radius, dims.depth) if dims is not None else None
    result = {}
    for normal, face, turn in _LAYOUT:
        body = template if plan is None else _snap_tile(template, size, wall, dims, plan[normal])
        if icon_depth is None:
            tile, inlay = body, None
        else:
            icon = _icon_body(face, size, icon_depth)
            tile, inlay = _one_solid(body - icon), icon & body
            inlay = turn(inlay)
        result[normal] = (turn(tile), inlay)
    return result


def _resolve(edge: float | None, size: float, boss_gap: float) -> tuple[float, float]:
    """``(size, boss_gap)``: ``edge`` overrides ``size`` (one parameter, two names);
    ``boss_gap`` is given for the 21 mm die and scales with the edge."""
    if edge is not None:
        if size != DEFAULT_SIZE and size != edge:
            raise ValueError(f"edge and size are the same parameter, got {edge!r} and {size!r}")
        size = edge
    if isinstance(size, (int, float)) and math.isfinite(size) and isinstance(boss_gap, (int, float)):
        boss_gap = boss_gap * size / DEFAULT_SIZE
    return size, boss_gap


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
    *,
    edge: float | None = None,
    joint: str = DEFAULT_JOINT,
    snap_ball_diameter: float = DEFAULT_SNAP_BALL_DIAMETER,
    snap_interference: float = DEFAULT_SNAP_INTERFERENCE,
) -> dict[str, tuple[Solid, Solid | None]]:
    """The folded die: face name -> (tile, inlay or None), centered on the origin.

    ``part`` is ``"inlay"`` (pockets ``inlay_depth`` deep, with their inlays),
    ``"debossed"`` (``deboss_depth`` deep, no inlays) or ``"plain"`` (no
    icons). Same parameters and checks as ``action_die_net``.
    """
    depth = {"inlay": inlay_depth, "debossed": deboss_depth, "plain": None}
    if part not in depth:
        raise ValueError(f'part must be "inlay", "debossed" or "plain", got {part!r}')
    size, boss_gap = _resolve(edge, size, boss_gap)
    dims = _check_params(
        size, wall, edge_radius, DEFAULT_BRIDGE_THICKNESS, fold_gap, snap_clearance,
        ball_diameter, boss_gap, depth[part] if depth[part] is not None else DEFAULT_INLAY_DEPTH,
        post_diameter, post_interference, joint, snap_ball_diameter, snap_interference,
    )
    tiles = _tiles(
        size, wall, edge_radius, fold_gap, snap_clearance, ball_diameter, boss_gap, depth[part],
        post_diameter, post_interference, dims,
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
    *,
    edge: float | None = None,
    joint: str = DEFAULT_JOINT,
    snap_ball_diameter: float = DEFAULT_SNAP_BALL_DIAMETER,
    snap_interference: float = DEFAULT_SNAP_INTERFERENCE,
) -> Solid | Compound:
    """One printable part of the die, as laid on the plate (outer faces down).

    ``part`` is one of ``PARTS``:

    - ``"inlay"``: the whole net, icon pockets ``inlay_depth`` deep
    - ``"inlays"``: the 6 icon bodies that fill those pockets, in the same
      frame, to print in a second color (a ``Compound``)
    - ``"debossed"``: the whole net for a single-color printer, icons cut
      ``deboss_depth`` deep
    - ``"prototype"``: the bottom and ``+x`` tiles, no icons, with their
      fold bridge, to tune ``bridge_thickness``, ``snap_clearance`` and the
      joint (the snap pair or the crossing posts on their shared edge)

    ``edge`` (alias ``size``, default ``DEFAULT_SIZE``) is the cube's edge;
    ``boss_gap`` (default ``DEFAULT_BOSS_GAP``) is given for the 21 mm die and
    scales with the edge. ``joint`` is
    ``"snap"`` (``snap_ball_diameter``, ``snap_interference``) or ``"press"``
    (``post_diameter``, ``post_interference``).

    The net (and the prototype) is centered at ``x = y = 0`` with its outer
    faces on ``z = 0``; the inlays share its frame. Its footprint is
    ``acequias.cad.footprints.piece_footprint("action_die_net", ...)``.
    Raises ``ValueError`` naming the parameter for a size out of range.
    """
    if part not in PARTS:
        allowed = ", ".join(f'"{p}"' for p in PARTS)
        raise ValueError(f"part must be one of {allowed}, got {part!r}")
    size, boss_gap = _resolve(edge, size, boss_gap)
    depth = deboss_depth if part == "debossed" else inlay_depth
    dims = _check_params(size, wall, edge_radius, bridge_thickness, fold_gap, snap_clearance,
                         ball_diameter, boss_gap, depth, post_diameter, post_interference,
                         joint, snap_ball_diameter, snap_interference)
    icon_depth = None if part == "prototype" else depth
    tiles = _tiles(size, wall, edge_radius, fold_gap, snap_clearance, ball_diameter, boss_gap,
                   icon_depth, post_diameter, post_interference, dims)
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
