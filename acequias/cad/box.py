"""The storage box for a full 5-player set: a vine leaf with a grape cluster (#193).

Two prints that each fit the A1 bed:

- ``box_base()``: thin walls on a thin floor, in the outline of a vine leaf
  with a grape cluster hanging from it. The leaf's middle is the well (the
  river pocket on the floor, the assembled roulette over it), each lobe is
  split by its vein into two compartments for the loose pieces, and each
  grape is a round pocket for a stack of canal hexes or the folded die
- ``box_lid()``: a thin top in the same outline with a skirt that slides
  over the base's wall (a friction fit), "ACEQUIAS" and the leaf's veins
  engraved on top, and inside two framed spots for the QR plates, over the
  well. Printed top down, so it needs no supports

``box_fit_report()`` checks that every piece of the set fits, from the
bounding boxes of the pieces as the code builds them; ``box_assembly()``
places the closed box for renders. Layout and counts live in
``acequias.cad.box_dims`` (no CAD). CAD frame as in
``acequias.cad.hex_tile``: each print centered at ``x = y = 0`` by its
bounding box, bottom on ``z = 0``.

Needs the optional ``cad`` extra (``uv sync --extra cad``).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache

from build123d import (
    Axis,
    Circle,
    Face,
    Kind,
    Polygon,
    Pos,
    Rectangle,
    Rot,
    Sketch,
    Solid,
    extrude,
    offset,
)

from acequias.cad.box_dims import (
    BED,
    CANALS_IN_SET,
    COMPARTMENTS,
    DEFAULT_DEPTH,
    DEFAULT_ENGRAVE_DEPTH,
    DEFAULT_FLOOR,
    DEFAULT_INNER_WALL,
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
    LOBES,
    LOOSE_FACTOR,
    MAX_DEPTH,
    MAX_FIT,
    MAX_WALL,
    MIN_DEPTH,
    MIN_WALL,
    PLATE_MARGIN,
    PLAYERS,
    QR_PLATES,
    QR_SPOT_CLEARANCE,
    QR_SPOT_GAP,
    QR_SPOT_RIM,
    TIP_ANGLE,
    TITLE,
    TITLE_SIZE,
    VEIN_WIDTH,
    BoxLayout,
    box_layout,
    lid_size,
    stacks_needed,
)
from acequias.cad.markers import _check_range
from acequias.cad.piece_set import (
    CLUSTERS_PER_VARIETAL,
    DEBT_TOKENS_IN_SET,
    FLOODGATES_IN_SET,
    OWNER_PEGS_PER_PLAYER,
)
from acequias.cad.qr_plate import DEFAULT_QR_SIZE
from acequias.cad.roulette_dims import DEFAULT_ROULETTE_DIAMETER
from acequias.cad.text import text_faces
from acequias.cad.tokens import _check_size, _single_solid

_OVERSHOOT = 1.0
"""How far in mm a cutting tool pokes past the face it cuts."""

_VEIN_START = 0.9
"""Engraved veins on the lid start this share of the well's radius from its center (clear of the title)."""


# --- Outline -------------------------------------------------------------------


def _hull(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """The convex hull of ``points``, counterclockwise (monotone chain)."""
    pts = sorted(set(points))

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower: list[tuple[float, float]] = []
    upper: list[tuple[float, float]] = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def _outline(layout: BoxLayout) -> Sketch:
    """The base's outline: the leaf, the grapes with their wall, and the cluster filled between."""
    shape = Sketch() + Polygon(*layout.leaf, align=None)
    for grape in layout.grapes:
        shape += Pos(*grape) * Circle(layout.grape_radius + layout.wall)
    shape += Polygon(*_hull([layout.well, *layout.grapes]), align=None)
    return shape.clean()


def _spaces(layout: BoxLayout) -> list[Face]:
    """Every space between the lobes' walls, the well's and the grapes' (faces on ``z = 0``)."""
    inside = offset(_outline(layout), -layout.wall)
    wall = layout.inner_wall
    cut = Sketch() + Pos(*layout.well) * Circle(layout.well_radius + wall)
    for grape in layout.grapes:
        cut += Pos(*grape) * Circle(layout.grape_radius + wall)
    for start, end in layout.veins:
        cut += _strip(start, end, wall, extend=wall)
    return list((inside - cut).faces())


def _compartments(layout: BoxLayout) -> dict[str, Face]:
    """The lobe compartments by name (``"<lobe>.<left|right>"``), as faces on ``z = 0``.

    Each is the largest space in its half lobe; the small spaces left
    between the grapes, the well and the lower lobes stay open but unnamed.
    """
    found: dict[str, Face] = {}
    for face in _spaces(layout):
        name = _compartment_name(layout, face)
        if name not in found or face.area > found[name].area:
            found[name] = face
    return found


def _river_walls(layout: BoxLayout, river_length: float, river_width: float) -> Sketch:
    """The river pocket's frame and the two walls from its ends to the well, centered on the well."""
    wall = layout.inner_wall
    frame = Rectangle(river_length + 2 * wall, river_width + 2 * wall) - Rectangle(
        river_length, river_width
    )
    stub = layout.well_radius - river_length / 2 + _OVERSHOOT
    for sign in (-1, 1):
        frame += Pos(sign * (river_length / 2 + stub / 2), 0) * Rectangle(stub, wall)
    return Pos(*layout.well) * frame


def _well_compartments(layout: BoxLayout, river_length: float, river_width: float) -> dict[str, Face]:
    """The two spaces under the roulette beside the river pocket: ``"well.north"`` and ``"well.south"``."""
    well = Sketch() + Pos(*layout.well) * Circle(layout.well_radius)
    river = Pos(*layout.well) * Rectangle(river_length, river_width)
    found: dict[str, Face] = {}
    for face in (well - _river_walls(layout, river_length, river_width) - river).faces():
        name = "well.north" if face.center().Y > layout.well[1] else "well.south"
        found[name] = face
    return found


def _compartment_name(layout: BoxLayout, face: Face) -> str:
    """Which lobe and half a compartment face lies in, from its centroid's direction."""
    c = face.center()
    phi = math.degrees(math.atan2(c.Y - layout.well[1], c.X - layout.well[0])) - TIP_ANGLE

    def off(lobe) -> float:
        return (phi - lobe.angle + 180.0) % 360.0 - 180.0

    lobe = min(LOBES, key=lambda lobe: abs(off(lobe)))
    return f"{lobe.name}.{'left' if off(lobe) > 0 else 'right'}"


def _strip(start, end, width: float, extend: float = 0.0) -> Sketch:
    """A straight strip ``width`` wide from ``start`` to ``end``, ``extend`` longer at the end."""
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = math.hypot(dx, dy)
    angle = math.degrees(math.atan2(dy, dx))
    mid = (start[0] + dx / 2 * (1 + extend / length), start[1] + dy / 2 * (1 + extend / length))
    return Pos(*mid) * Rot(0, 0, angle) * Rectangle(length + extend, width)


# --- Base ----------------------------------------------------------------------


def box_base(
    wall: float = DEFAULT_WALL,
    floor: float = DEFAULT_FLOOR,
    depth: float = DEFAULT_DEPTH,
    pocket_clearance: float = DEFAULT_POCKET_CLEARANCE,
    well_clearance: float = DEFAULT_WELL_CLEARANCE,
    river_length: float = DEFAULT_RIVER_LENGTH,
    river_width: float = DEFAULT_RIVER_WIDTH,
    river_height: float = DEFAULT_RIVER_HEIGHT,
    inner_wall: float = DEFAULT_INNER_WALL,
) -> Solid:
    """The box's base, as printed (floor down), sizes in mm.

    A ``floor`` under walls ``depth`` high: the outer wall, ``wall`` thick,
    in the leaf-and-cluster outline (``box_dims.box_layout``); inside,
    ``inner_wall`` thick, the well's round wall, a wall around every grape
    pocket, and one along each lobe's vein. On the well's floor, the river pocket: a ``river_length`` x
    ``river_width`` frame ``river_height`` high for the stacked river segments (#194), with a
    wall from each end to the well's wall.
    The roulette rests on them, over two compartments ("well.north" and
    "well.south").

    Raises ``ValueError`` naming the parameter for a size that is not finite
    or not above 0, a wall or floor under ``MIN_WALL``, a depth outside
    ``MIN_DEPTH``..``MAX_DEPTH`` or too shallow for the roulette over the
    river, a river pocket that leaves the well, or a box over the bed.
    """
    layout = _checked_layout(wall, pocket_clearance, well_clearance, inner_wall)
    _check_size("floor", floor)
    _check_range("floor", floor, MIN_WALL, MAX_WALL)
    _check_size("depth", depth)
    _check_range("depth", depth, MIN_DEPTH, MAX_DEPTH)
    _check_river(layout, depth, river_length, river_width, river_height)
    if stacks_needed(depth) > len(layout.grapes) - 1:
        raise ValueError(
            f"depth {depth!r} holds too few canal hexes per grape for {CANALS_IN_SET} canals"
        )

    outline = _outline(layout)
    body = extrude(outline, floor + depth)
    cavities = [Pos(*layout.well) * Circle(layout.well_radius)]
    cavities += [Pos(*grape) * Circle(layout.grape_radius) for grape in layout.grapes]
    cavities += _spaces(layout)
    hollow = Pos(0, 0, floor) * extrude(Sketch() + cavities, depth + _OVERSHOOT)
    walls = _river_walls(layout, river_length, river_width)
    river = Pos(0, 0, floor) * extrude(walls, river_height)
    return _single_solid(body.cut(hollow).fuse(river).clean(), "box_base")


def _checked_layout(
    wall: float, pocket_clearance: float, well_clearance: float,
    inner_wall: float = DEFAULT_INNER_WALL,
) -> BoxLayout:
    for name, value in (("wall", wall), ("inner_wall", inner_wall)):
        _check_size(name, value)
        _check_range(name, value, MIN_WALL, MAX_WALL)
    _check_fit("pocket_clearance", pocket_clearance)
    _check_fit("well_clearance", well_clearance)
    return box_layout(wall, pocket_clearance, well_clearance, inner_wall)


def _check_river(layout, depth, river_length, river_width, river_height) -> None:
    for name, value in (("river_length", river_length), ("river_width", river_width),
                        ("river_height", river_height)):
        _check_size(name, value)
    if river_width > river_length:
        raise ValueError(f"river_width must be at most river_length, got {river_width!r}")
    half_diagonal = math.hypot(
        river_length / 2 + layout.inner_wall, river_width / 2 + layout.inner_wall
    )
    if half_diagonal > layout.well_radius:
        raise ValueError(
            f"river_length {river_length!r} x river_width {river_width!r} does not fit the "
            f"well ({2 * layout.well_radius:g} mm across)"
        )
    room = depth - river_height - QR_SPOT_RIM
    if room < roulette_height():
        raise ValueError(
            f"depth {depth!r} leaves {room:g} mm over a river_height of {river_height!r}, "
            f"under the assembled roulette's {roulette_height():g} mm"
        )


def _check_fit(name: str, value: float) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number, got {value!r}")
    if not 0 <= value <= MAX_FIT:
        raise ValueError(f"{name} must be 0 to {MAX_FIT:g} mm, got {value!r}")


@lru_cache(maxsize=1)
def roulette_height() -> float:
    """Height in mm of the assembled roulette (base, pointer, pin), from the built parts."""
    from acequias.cad.roulette import roulette_assembly

    return max(solid.bounding_box().max.Z for _, solid, _ in roulette_assembly())


# --- Lid -----------------------------------------------------------------------


def box_lid(
    wall: float = DEFAULT_WALL,
    pocket_clearance: float = DEFAULT_POCKET_CLEARANCE,
    well_clearance: float = DEFAULT_WELL_CLEARANCE,
    lid_fit: float = DEFAULT_LID_FIT,
    top: float = DEFAULT_TOP,
    skirt: float = DEFAULT_SKIRT,
    engrave_depth: float = DEFAULT_ENGRAVE_DEPTH,
    inner_wall: float = DEFAULT_INNER_WALL,
) -> Solid:
    """The box's lid, as printed (top face down), sizes in mm.

    ``wall``, ``pocket_clearance``, ``well_clearance`` and ``inner_wall``
    must match the base. A top ``top`` thick over the base's outline grown by ``lid_fit``
    and ``wall``; a skirt ``wall`` thick reaches ``skirt`` down outside the
    base's wall with ``lid_fit`` between them. On top, ``TITLE`` (bundled
    font) and one vein per lobe are engraved ``engrave_depth`` deep; inside,
    over the well, ``QR_PLATES`` frames ``QR_SPOT_RIM`` high hold the QR
    plates.

    Raises ``ValueError`` naming the parameter for a bad size, an
    engraving that leaves under ``MIN_WALL`` of top, or a lid over the bed.
    """
    layout = _checked_layout(wall, pocket_clearance, well_clearance, inner_wall)
    _check_fit("lid_fit", lid_fit)
    for name, value in (("top", top), ("skirt", skirt), ("engrave_depth", engrave_depth)):
        _check_size(name, value)
    _check_range("top", top, MIN_WALL, MAX_WALL)
    _check_range("skirt", skirt, 3.0, 20.0)
    if top - engrave_depth < MIN_WALL - 1e-9:
        raise ValueError(
            f"engrave_depth {engrave_depth!r} leaves {top - engrave_depth:g} mm of top, "
            f"under {MIN_WALL:g} mm"
        )
    width, depth_y = lid_size(layout, lid_fit)
    if max(width, depth_y) > BED - 2 * PLATE_MARGIN:
        raise ValueError(f"the lid is {width:.1f} x {depth_y:.1f} mm, over the bed's usable area")

    outline = _outline(layout)
    # Sharp corners grow straight on the inside of the skirt (arcs there tessellate open).
    inner = offset(outline, lid_fit, kind=Kind.INTERSECTION)
    outer = offset(outline, lid_fit + wall)
    shell = Pos(0, 0, -skirt) * extrude(outer, skirt + top)
    lid = shell.cut(Pos(0, 0, -skirt - _OVERSHOOT) * extrude(inner, skirt + _OVERSHOOT))

    engraving = [Pos(*layout.well) * face for face in text_faces(TITLE, TITLE_SIZE)]
    for (start, end), lobe in zip(layout.veins, LOBES):
        a = math.radians(TIP_ANGLE + lobe.angle)
        r0 = _VEIN_START * layout.well_radius
        begin = (layout.well[0] + r0 * math.cos(a), layout.well[1] + r0 * math.sin(a))
        stop = 0.85  # the veins stop short of the lobe's point
        finish = (begin[0] + stop * (end[0] - begin[0]), begin[1] + stop * (end[1] - begin[1]))
        engraving.append(_strip(begin, finish, VEIN_WIDTH))
    cut = Pos(0, 0, top - engrave_depth) * extrude(Sketch() + engraving, engrave_depth + _OVERSHOOT)

    frames = Pos(0, 0, -QR_SPOT_RIM) * extrude(_qr_frames(layout), QR_SPOT_RIM)
    lid = lid.cut(cut).fuse(frames).clean()
    # Print top down: turn over about x (a rotation, so the title still reads from above).
    flipped = _single_solid(lid, "box_lid").rotate(Axis.X, 180)
    box = flipped.bounding_box()
    return flipped.translate((-box.center().X, -box.center().Y, -box.min.Z))


def qr_spot_size() -> tuple[float, float]:
    """Inside size in mm of one QR spot: the QR plate and ``QR_SPOT_CLEARANCE`` each side."""
    return (
        DEFAULT_QR_SIZE + 2 * QR_SPOT_CLEARANCE,
        DEFAULT_QR_SIZE + 2 * QR_SPOT_CLEARANCE,
    )


def qr_spot_centers(layout: BoxLayout) -> list[tuple[float, float]]:
    """Centers of the QR spots inside the lid (base frame), side by side over the well."""
    w, _ = qr_spot_size()
    step = w + 2 * layout.wall + QR_SPOT_GAP
    return [
        (layout.well[0] + (k - (QR_PLATES - 1) / 2) * step, layout.well[1])
        for k in range(QR_PLATES)
    ]


def _qr_frames(layout: BoxLayout) -> Sketch:
    w, h = qr_spot_size()
    wall = layout.wall
    frames = Sketch()
    for center in qr_spot_centers(layout):
        frames += Pos(*center) * (Rectangle(w + 2 * wall, h + 2 * wall) - Rectangle(w, h))
    return frames


# --- Fit report ----------------------------------------------------------------


@dataclass(frozen=True)
class FitRow:
    """One space of the box and what it holds.

    ``space`` names it (``"grape 3"``, ``"tip.left"``, ``"well"``, ``"lid"``),
    ``holds`` says what goes in, ``need`` and ``room`` are the compared sizes
    (in the unit of ``measure``), and ``fits`` is ``need <= room``.
    """

    space: str
    holds: str
    measure: str
    need: float
    room: float

    @property
    def fits(self) -> bool:
        return self.need <= self.room + 1e-9


@lru_cache(maxsize=1)
def piece_boxes() -> dict[str, tuple[float, float, float, float]]:
    """Each stored piece's ``(x, y, z, radius)`` in mm, built at its default sizes.

    ``radius`` is the farthest point from the piece's vertical axis through
    its bounding box's center (what a round pocket must clear). The die is
    the folded die; the roulette is assembled; ``"river_segment:<players>"``
    is each river segment and ``"debt_token:<value>"`` each debt token.
    """
    from build123d import Compound

    from acequias.cad.fold_die import assembled_tiles
    from acequias.cad.pieces import build_piece
    from acequias.cad.river import river_segment
    from acequias.cad.river_dims import SEGMENT_PLAYERS
    from acequias.cad.roulette import roulette_assembly
    from acequias.model import PieceKind, Varietal

    def measure(solids) -> tuple[float, float, float, float]:
        shape = Compound(list(solids))
        box = shape.bounding_box()
        cx, cy = box.center().X, box.center().Y
        radius = max(math.hypot(v.X - cx, v.Y - cy) for v in shape.vertices())
        return box.size.X, box.size.Y, box.size.Z, radius

    die = [part for pair in assembled_tiles("inlay").values() for part in pair if part is not None]
    canals = [measure([build_piece("canal", kind)]) for kind in PieceKind if kind.name != "FLOODGATE"]
    return {
        "canal": max(canals, key=lambda s: s[3]),
        "action_die": measure(die),
        "roulette": measure(solid for _, solid, _ in roulette_assembly()),
        "vineyard_cluster": measure([build_piece("vineyard_cluster", Varietal.MALBEC)]),
        "bodega_token": measure([build_piece("bodega_token")]),
        "owner_token": measure([build_piece("owner_token")]),
        "floodgate": measure([build_piece("floodgate")]),
        "debt_token": max(
            (measure([build_piece("debt_token", v)]) for v in DEBT_TOKENS_IN_SET),
            key=lambda s: s[0] * s[1] * s[2],
        ),
        "qr_plate": measure([build_piece("qr_plate", "rules")]),
        **{f"debt_token:{v}": measure([build_piece("debt_token", v)]) for v in DEBT_TOKENS_IN_SET},
        **{f"river_segment:{p}": measure([river_segment(p)]) for p in SEGMENT_PLAYERS},
    }


def _loose_group(holds: str) -> tuple[str, list[tuple[str, int]]]:
    """The piece a compartment holds and its ``(piece_boxes key, count)`` pairs."""
    piece = holds.split(":")[0]
    if piece == "debt_token":
        return piece, [(f"debt_token:{v}", n) for v, n in DEBT_TOKENS_IN_SET.items()]
    counts = {
        "vineyard_cluster": sum(CLUSTERS_PER_VARIETAL.values()),
        "bodega_token": PLAYERS,
        "owner_token": OWNER_PEGS_PER_PLAYER,
        "floodgate": FLOODGATES_IN_SET,
    }
    return piece, [(piece, counts[piece])]


def box_fit_report(
    wall: float = DEFAULT_WALL,
    depth: float = DEFAULT_DEPTH,
    pocket_clearance: float = DEFAULT_POCKET_CLEARANCE,
    well_clearance: float = DEFAULT_WELL_CLEARANCE,
    river_length: float = DEFAULT_RIVER_LENGTH,
    river_width: float = DEFAULT_RIVER_WIDTH,
    river_height: float = DEFAULT_RIVER_HEIGHT,
    inner_wall: float = DEFAULT_INNER_WALL,
) -> list[FitRow]:
    """Every check that a full 5-player set fits the box, from the pieces' real sizes.

    Grapes: each canal stack's radius against the pocket, and the stacks'
    total against ``CANALS_IN_SET``; the die's radius and height. Well: the
    assembled roulette's radius, each river segment's length and width in
    the river pocket and the stack's height, and the roulette's height over
    the river under the lid's QR frames.
    Compartments: ``LOOSE_FACTOR`` times the pieces' box volume against the
    compartment's, and each piece's middle size against the widest it
    leaves free. Lid: each QR plate in its spot.
    """
    layout = box_layout(wall, pocket_clearance, well_clearance, inner_wall)
    boxes = piece_boxes()
    rows: list[FitRow] = []
    grape_d = 2 * layout.grape_radius
    canal = boxes["canal"]
    per_stack = int(depth // canal[2])
    stacks = [i for i in range(len(layout.grapes)) if i != DIE_GRAPE]
    for i in stacks:
        rows.append(FitRow(f"grape {i}", "canal stack", "diameter", 2 * canal[3], grape_d))
    rows.append(FitRow("grapes", "canal hexes", "count", CANALS_IN_SET, per_stack * len(stacks)))
    die = boxes["action_die"]
    rows.append(FitRow(f"grape {DIE_GRAPE}", "action die", "diameter", 2 * die[3], grape_d))
    rows.append(FitRow(f"grape {DIE_GRAPE}", "action die", "height", die[2], depth))

    roulette = boxes["roulette"]
    rows.append(FitRow("well", "roulette", "diameter", 2 * roulette[3], 2 * layout.well_radius))
    segments = {k: v for k, v in boxes.items() if k.startswith("river_segment:")}
    for key, (x, y, _, _) in segments.items():
        rows.append(FitRow("well", key, "length", max(x, y), river_length))
        rows.append(FitRow("well", key, "width", min(x, y), river_width))
    stack = sum(z for _, _, z, _ in segments.values())
    rows.append(FitRow("well", "river segments", "height", stack, river_height))
    rows.append(FitRow(
        "well", "roulette over the river", "height",
        river_height + roulette[2] + QR_SPOT_RIM, depth,
    ))

    faces = _compartments(layout)
    under = _well_compartments(layout, river_length, river_width)
    for name, holds in COMPARTMENTS.items():
        face, height = (under[name], river_height) if name in under else (faces[name], depth)
        if holds == "spare":
            continue
        piece, group = _loose_group(holds)
        count = sum(n for _, n in group)
        need = LOOSE_FACTOR * sum(n * math.prod(boxes[key][:3]) for key, n in group)
        rows.append(FitRow(name, f"{count} {holds}", "volume", need, face.area * height))
        x, y, z, _ = boxes[piece]  # the largest of the group
        middle = sorted((x, y, z))[1]
        rows.append(FitRow(name, holds, "width", middle, _widest(face)))
        rows.append(FitRow(name, holds, "height", min(x, y, z), height))

    qr = boxes["qr_plate"]
    w, h = qr_spot_size()
    rows.append(FitRow("lid", "qr plate", "width", qr[0], w))
    rows.append(FitRow("lid", "qr plate", "length", qr[1], h))
    half_w = (len(qr_spot_centers(layout)) * (w + 2 * wall) + QR_SPOT_GAP * (QR_PLATES - 1)) / 2
    rows.append(FitRow("lid", "qr spots over the well", "radius",
                       math.hypot(half_w, h / 2 + wall), layout.well_radius))
    return rows


def _widest(face: Face, step: float = 1.0) -> float:
    """The diameter in mm of about the widest circle inside ``face``.

    The boundary is sampled every ``step`` mm, and the answer is twice the
    largest distance from a grid point inside to the nearest sample (so it
    errs low by up to about ``step``).
    """
    import numpy as np

    rings = []
    for wire in face.wires():
        count = max(8, int(wire.length / step))
        rings.append(np.array([(p.X, p.Y) for p in (wire.position_at(i / count) for i in range(count))]))
    boundary = np.concatenate(rings)
    box = face.bounding_box()
    xs = np.arange(box.min.X, box.max.X, step)
    ys = np.arange(box.min.Y, box.max.Y, step)
    grid = np.array([(x, y) for x in xs for y in ys])
    inside = np.zeros(len(grid), dtype=bool)
    for ring in rings:  # even-odd ray casting over every ring
        a, b = ring, np.roll(ring, -1, axis=0)
        for (x1, y1), (x2, y2) in zip(a, b):
            crosses = (y1 > grid[:, 1]) != (y2 > grid[:, 1])
            with np.errstate(divide="ignore", invalid="ignore"):
                at = x1 + (grid[:, 1] - y1) * (x2 - x1) / (y2 - y1)
            inside ^= crosses & (grid[:, 0] < at)
    points = grid[inside]
    if not len(points):
        return 0.0
    best = 0.0
    for chunk in np.array_split(points, max(1, len(points) // 2000)):
        d = np.sqrt(((chunk[:, None, :] - boundary[None, :, :]) ** 2).sum(axis=2)).min(axis=1)
        best = max(best, float(d.max()))
    return 2 * best


# --- Assembly ------------------------------------------------------------------


def box_assembly(
    open_lid: bool = False, base: Solid | None = None, lid: Solid | None = None
) -> list[tuple[str, Solid]]:
    """The base and the lid closed on the table (or the lid beside the base), for renders.

    ``base`` and ``lid`` are the printed parts at their default sizes, built
    here unless given.
    """
    base = box_base() if base is None else base
    lid = (box_lid() if lid is None else lid).rotate(Axis.X, 180)  # top up, as used
    box = lid.bounding_box()
    lid = lid.translate((-box.center().X, -box.center().Y, 0))
    if open_lid:
        shift = (base.bounding_box().size.X + 20, 0, -box.min.Z)
    else:  # the top's underside rests on the base's walls
        shift = (0, 0, DEFAULT_FLOOR + DEFAULT_DEPTH - (box.max.Z - DEFAULT_TOP))
    return [("box_base", base), ("box_lid", lid.translate(shift))]
