"""The storage box for a full 5-player set: two layers in a box at most 200 mm square (#193, #250).

Two prints, each at most ``BOX_MAX`` mm on a side:

- ``box_base()``: thin walls on a thin floor, a rectangle. Walls inside,
  ``DEFAULT_RIVER_HEIGHT`` high, hold the river pocket (the four segments
  stacked), round grape pockets (canal stacks and the folded die) and
  compartments for the loose pieces; the assembled roulette lies flat on
  them, over everything, under the lid
- ``box_lid()``: a thin top with a skirt that slides over the base's wall
  (a friction fit), a vine leaf and "ACEQUIAS" engraved on top (#255), and
  inside two framed spots
  for the QR plates. Printed top down, so it needs no supports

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
    BOX_MAX,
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
    LEAF_STROKE,
    LOOSE_FACTOR,
    MAX_DEPTH,
    MAX_FIT,
    MAX_WALL,
    MIN_DEPTH,
    MIN_WALL,
    PLAYERS,
    QR_PLATES,
    QR_SPOT_CLEARANCE,
    QR_SPOT_GAP,
    QR_SPOT_RIM,
    ROULETTE_HEADROOM,
    TITLE,
    TITLE_SIZE,
    TITLE_Y,
    BoxLayout,
    box_layout,
    leaf_outline,
    leaf_petiole,
    leaf_veins,
    lid_size,
    per_stack,
    stacks_needed,
)
from acequias.cad.markers import _check_range
from acequias.cad.piece_set import (
    CLUSTERS_PER_VARIETAL,
    DEBT_TOKENS_IN_SET,
    FLOODGATES_IN_SET,
    OWNER_PEGS_PER_PLAYER,
)
from acequias.cad.qr_plate import (
    DEFAULT_QR_BASE_HEIGHT,
    DEFAULT_QR_MODULE_HEIGHT,
    DEFAULT_QR_SIZE,
)
from acequias.cad.text import text_faces
from acequias.cad.tokens import _check_size, _single_solid

_OVERSHOOT = 1.0
"""How far in mm a cutting tool pokes past the face it cuts."""

QR_PLATE_THICKNESS = DEFAULT_QR_BASE_HEIGHT + DEFAULT_QR_MODULE_HEIGHT
"""Thickness in mm of a QR plate glued in the lid (1.6): it reaches below its frame."""


# --- Base ----------------------------------------------------------------------


def _inner_walls(layout: BoxLayout) -> Sketch:
    """Every wall inside the base, as one sketch on ``z = 0``: the grapes' rings and the straight walls."""
    walls = Sketch()
    for grape in layout.grapes:
        walls += Pos(*grape) * (
            Circle(layout.grape_radius + layout.inner_wall) - Circle(layout.grape_radius)
        )
    for cx, cy, w, h in layout.walls:
        walls += Pos(cx, cy) * Rectangle(w, h)
    return walls.clean()  # the rings poke into the outer wall, never past it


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

    A ``floor`` under an outer wall ``wall`` thick and ``depth`` high, around
    the inside of ``box_dims.box_layout``; inside, walls ``inner_wall`` thick
    and ``river_height`` high: the river pocket's (``river_length`` x
    ``river_width``, for the stacked river segments, #194), a ring around
    every grape pocket, and the compartments'. The assembled roulette lies
    on them.

    Raises ``ValueError`` naming the parameter for a size that is not finite
    or not above 0, a wall or floor under ``MIN_WALL``, a depth outside
    ``MIN_DEPTH``..``MAX_DEPTH`` or too shallow for the roulette over the
    walls inside, too few canal hexes per grape, or a base or lid over ``BOX_MAX``.
    """
    layout = _checked_layout(wall, pocket_clearance, well_clearance, inner_wall,
                             river_length, river_width)
    _check_size("floor", floor)
    _check_range("floor", floor, MIN_WALL, MAX_WALL)
    _check_size("depth", depth)
    _check_range("depth", depth, MIN_DEPTH, MAX_DEPTH)
    _check_size("river_height", river_height)
    room = depth - river_height - QR_PLATE_THICKNESS - ROULETTE_HEADROOM
    if room < roulette_height() - 1e-9:
        raise ValueError(
            f"depth {depth!r} leaves {room:g} mm over a river_height of {river_height!r} "
            f"(under the QR plates, with {ROULETTE_HEADROOM:g} mm of headroom), "
            f"under the assembled roulette's {roulette_height():g} mm"
        )
    if per_stack(river_height) < 1 or stacks_needed(river_height) > len(layout.grapes) - 1:
        raise ValueError(
            f"river_height {river_height!r} holds too few canal hexes per grape "
            f"for {CANALS_IN_SET} canals"
        )

    body = extrude(Rectangle(*layout.size), floor + depth)
    hollow = Pos(0, 0, floor) * extrude(Rectangle(*layout.inner), depth + _OVERSHOOT)
    walls = Pos(0, 0, floor) * extrude(_inner_walls(layout), river_height)
    return _single_solid(body.cut(hollow).fuse(walls).clean(), "box_base")


def _checked_layout(
    wall: float, pocket_clearance: float, well_clearance: float,
    inner_wall: float = DEFAULT_INNER_WALL,
    river_length: float = DEFAULT_RIVER_LENGTH,
    river_width: float = DEFAULT_RIVER_WIDTH,
) -> BoxLayout:
    for name, value in (("wall", wall), ("inner_wall", inner_wall)):
        _check_size(name, value)
        _check_range(name, value, MIN_WALL, MAX_WALL)
    _check_fit("pocket_clearance", pocket_clearance)
    _check_fit("well_clearance", well_clearance)
    for name, value in (("river_length", river_length), ("river_width", river_width)):
        _check_size(name, value)
    if river_width > river_length:
        raise ValueError(f"river_width must be at most river_length, got {river_width!r}")
    layout = box_layout(wall, pocket_clearance, well_clearance, inner_wall,
                        river_length, river_width)
    width, depth = lid_size(layout)
    if max(width, depth) > BOX_MAX + 1e-9:
        raise ValueError(
            f"river_length {river_length!r} x river_width {river_width!r} makes a lid of "
            f"{width:.1f} x {depth:.1f} mm, over {BOX_MAX:g} mm"
        )
    return layout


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
    base's wall with ``lid_fit`` between them. On top, a vine leaf and
    ``TITLE`` (bundled font) under it are engraved ``engrave_depth`` deep
    (``lid_engraving()``); inside, ``QR_PLATES`` frames ``QR_SPOT_RIM`` high
    hold the QR plates.

    Raises ``ValueError`` naming the parameter for a bad size, an
    engraving that leaves under ``MIN_WALL`` of top, or a lid over ``BOX_MAX``.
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
    if max(width, depth_y) > BOX_MAX + 1e-9:
        raise ValueError(f"lid_fit {lid_fit!r} makes a lid of {width:.1f} x {depth_y:.1f} mm, "
                         f"over {BOX_MAX:g} mm")

    outline = Sketch() + Rectangle(*layout.size)
    # Sharp corners grow straight on the inside of the skirt (arcs there tessellate open).
    inner = offset(outline, lid_fit, kind=Kind.INTERSECTION)
    outer = offset(outline, lid_fit + wall)
    shell = Pos(0, 0, -skirt) * extrude(outer, skirt + top)
    lid = shell.cut(Pos(0, 0, -skirt - _OVERSHOOT) * extrude(inner, skirt + _OVERSHOOT))

    cut = Pos(0, 0, top - engrave_depth) * extrude(lid_engraving(), engrave_depth + _OVERSHOOT)

    frames = Pos(0, 0, -QR_SPOT_RIM) * extrude(_qr_frames(layout), QR_SPOT_RIM)
    lid = lid.cut(cut).fuse(frames).clean()
    # Print top down: turn over about x (a rotation, so the title still reads from above).
    flipped = _single_solid(lid, "box_lid").rotate(Axis.X, 180)
    box = flipped.bounding_box()
    return flipped.translate((-box.center().X, -box.center().Y, -box.min.Z))


def _strip(start: tuple[float, float], end: tuple[float, float], width: float) -> Sketch:
    """A straight strip ``width`` wide from ``start`` to ``end``, with round ends."""
    dx, dy = end[0] - start[0], end[1] - start[1]
    mid = ((start[0] + end[0]) / 2, (start[1] + end[1]) / 2)
    strip = Pos(*mid) * Rot(0, 0, math.degrees(math.atan2(dy, dx))) * Rectangle(math.hypot(dx, dy), width)
    return strip + Pos(*start) * Circle(width / 2) + Pos(*end) * Circle(width / 2)


@lru_cache(maxsize=1)
def lid_engraving() -> Sketch:
    """What the lid's top engraves, top view in the base's frame: the vine leaf and the title.

    The leaf (``box_dims.leaf_outline``) is an outline ``LEAF_STROKE`` wide
    (centered on it) with its veins (``box_dims.leaf_veins``) clipped to it and its stalk
    (``box_dims.leaf_petiole``); ``TITLE`` lies
    under it, centered at ``y = TITLE_Y``.
    """
    points = leaf_outline()
    leaf = Sketch() + Polygon(*points, align=None)
    # A strip along each edge, not an offset: OpenCASCADE's offset fails on the teeth.
    outline = Sketch() + [_strip(a, b, LEAF_STROKE) for a, b in zip(points, points[1:] + points[:1])]
    veins = Sketch() + [_strip(start, end, width) for start, end, width in leaf_veins()]
    title = Pos(0, TITLE_Y) * (Sketch() + text_faces(TITLE, TITLE_SIZE))
    return (outline + (veins & leaf) + _strip(*leaf_petiole()) + title).clean()


def qr_spot_size() -> tuple[float, float]:
    """Inside size in mm of one QR spot: the QR plate and ``QR_SPOT_CLEARANCE`` each side."""
    return (
        DEFAULT_QR_SIZE + 2 * QR_SPOT_CLEARANCE,
        DEFAULT_QR_SIZE + 2 * QR_SPOT_CLEARANCE,
    )


def qr_spot_centers(layout: BoxLayout) -> list[tuple[float, float]]:
    """Centers of the QR spots inside the lid (base frame), side by side in the middle."""
    w, _ = qr_spot_size()
    step = w + 2 * layout.wall + QR_SPOT_GAP
    return [((k - (QR_PLATES - 1) / 2) * step, 0.0) for k in range(QR_PLATES)]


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

    ``space`` names it (``"grape 3"``, ``"row.0"``, ``"river"``, ``"top"``, ``"lid"``),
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
    lid_fit: float = DEFAULT_LID_FIT,
) -> list[FitRow]:
    """Every check that a full 5-player set fits the box, from the pieces' real sizes.

    Size: the base and the lid against ``BOX_MAX``. Grapes: each canal
    stack's radius against the pocket, and the stacks' total against
    ``CANALS_IN_SET``; the die's radius and height. River: each segment's
    length and width, and the stack's height. Top: the assembled roulette's
    diameter inside the outer wall, and its height over the walls inside under
    the QR plates in the lid (their real thickness), with ``ROULETTE_HEADROOM``. Compartments: ``LOOSE_FACTOR`` times the pieces'
    box volume against the compartment's, and each piece's middle and
    smallest size against the compartment's width and height. Lid: each QR
    plate in its spot, and the spots inside the walls.
    """
    layout = box_layout(wall, pocket_clearance, well_clearance, inner_wall,
                        river_length, river_width)
    boxes = piece_boxes()
    rows: list[FitRow] = []
    rows.append(FitRow("base", "print bed", "side", max(layout.size), BOX_MAX))
    rows.append(FitRow("lid", "print bed", "side", max(lid_size(layout, lid_fit)), BOX_MAX))

    grape_d = 2 * layout.grape_radius
    canal = boxes["canal"]
    stacks = [i for i in range(len(layout.grapes)) if i != DIE_GRAPE]
    for i in stacks:
        rows.append(FitRow(f"grape {i}", "canal stack", "diameter", 2 * canal[3], grape_d))
    rows.append(FitRow("grapes", "canal hexes", "count", CANALS_IN_SET,
                       int(river_height // canal[2]) * len(stacks)))
    die = boxes["action_die"]
    rows.append(FitRow(f"grape {DIE_GRAPE}", "action die", "diameter", 2 * die[3], grape_d))
    rows.append(FitRow(f"grape {DIE_GRAPE}", "action die", "height", die[2], river_height))

    segments = {k: v for k, v in boxes.items() if k.startswith("river_segment:")}
    for key, (x, y, _, _) in segments.items():
        rows.append(FitRow("river", key, "length", max(x, y), river_length))
        rows.append(FitRow("river", key, "width", min(x, y), river_width))
    stack = sum(z for _, _, z, _ in segments.values())
    rows.append(FitRow("river", "river segments", "height", stack, river_height))

    roulette = boxes["roulette"]
    rows.append(FitRow("top", "roulette", "diameter", 2 * roulette[3] + 2 * well_clearance,
                       min(layout.inner)))
    rows.append(FitRow(
        "top", "roulette under the qr plates", "height",
        river_height + roulette[2] + max(QR_SPOT_RIM, boxes["qr_plate"][2]) + ROULETTE_HEADROOM,
        depth,
    ))

    for name, holds in COMPARTMENTS.items():
        _, _, w, h = layout.compartments[name]
        piece, group = _loose_group(holds)
        count = sum(n for _, n in group)
        need = LOOSE_FACTOR * sum(n * math.prod(boxes[key][:3]) for key, n in group)
        rows.append(FitRow(name, f"{count} {holds}", "volume", need, w * h * river_height))
        x, y, z, _ = boxes[piece]  # the largest of the group
        middle = sorted((x, y, z))[1]
        rows.append(FitRow(name, holds, "width", middle, min(w, h)))
        rows.append(FitRow(name, holds, "height", min(x, y, z), river_height))

    qr = boxes["qr_plate"]
    w, h = qr_spot_size()
    rows.append(FitRow("lid", "qr plate", "width", qr[0], w))
    rows.append(FitRow("lid", "qr plate", "length", qr[1], h))
    span = QR_PLATES * (w + 2 * wall) + QR_SPOT_GAP * (QR_PLATES - 1)
    rows.append(FitRow("lid", "qr spots", "width", span, layout.inner[0]))
    rows.append(FitRow("lid", "qr spots", "length", h + 2 * wall, layout.inner[1]))
    return rows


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
