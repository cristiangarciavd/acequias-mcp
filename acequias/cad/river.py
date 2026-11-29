"""Printed river segments and their water inlays (#150), built with build123d.

The river strip is four fixed segments that sit on the table with no
joints (layout in ``acequias.cad.river_dims``): the base for 2 players in
the middle, one extension per extra player on alternate ends. Each segment
is one row band per river hex: the river hex plus its row of hexes to the
west, cut by a straight west edge, so neighboring segments meet along hex
edges and the east side is the river hexes' own outline, where canal tiles
(``acequias.cad.hex_tile``, same side and height) fit.

- West: brown land with low mountains, and the segment's use embossed
  (``+3``, ``+4``, ``+5``; the base has none)
- East: a recess ``RIM`` inside the river hexes' outline, ``INLAY_THICKNESS``
  deep, for a separately printed light-blue inlay (``river_inlay``), glued
  in flush
- Each river hex: a groove like a canal's (``acequias.cad.channel``, same
  width and depth) from its center out through its east edge, so the
  water runs on into the canal placed there; the inlay is notched around it

CAD frame as ``hex_tile``: ``x`` east, ``y`` north, ``z`` up, in mm. A
segment is centered on ``x = y = 0`` by its bounding box, bottom on
``z = 0``; ``river_dims.segment_offset`` moves it back into the strip.

Needs the optional ``cad`` extra (``uv sync --extra cad``).
"""

from __future__ import annotations

import math

from build123d import Face, Pos, Rot, Solid, Vector, Wire, extrude

from acequias.cad.channel import GROOVE_DEPTH, GROOVE_WIDTH, MIN_WALL
from acequias.cad.hex_tile import DEFAULT_HEIGHT, DEFAULT_SIDE
from acequias.cad.river_dims import (
    INLAY_CLEARANCE,
    LABELS,
    RIM,
    check_players,
    check_side,
    hex_center,
    hex_corners,
    inset_loop,
    land_hexes,
    segment_box,
    segment_offset,
    segment_river,
    west_x,
)
from acequias.cad.text import text_faces

INLAY_THICKNESS = 1.2
"""Thickness in mm of the water inlay, and depth of its recess (flush top)."""

TEXT_SIZE = 8.0
"""Em size in mm of the embossed label."""

TEXT_HEIGHT = 0.6
"""How far the label stands above the top face, in mm."""

TEXT_MARGIN = 1.5
"""Distance in mm from the west edge to the label."""

MOUNTAIN_RADIUS = 7.0
"""Base radius in mm of a mountain, one per row on the land."""

MOUNTAIN_TOP = 1.5
"""Top radius in mm of a mountain (a blunt peak)."""

MOUNTAIN_HEIGHTS = (3.0, 4.5)
"""Mountain heights above the top face in mm, alternating by row."""

FILE_NAMES: dict[int, str] = {2: "base", 3: "plus3", 4: "plus4", 5: "plus5"}
"""A file name suffix for each segment."""

_OVERSHOOT = 1.0


def river_segment(
    players: int, side: float = DEFAULT_SIDE, height: float = DEFAULT_HEIGHT
) -> Solid:
    """The printed river segment that ``players`` adds (2 is the base), in mm.

    Raises ``ValueError`` for a player count other than 2-5, a side not
    above 0, or a height that leaves less than ``MIN_WALL`` under the groove.
    """
    check_players(players)
    check_side(side)
    if isinstance(height, bool) or not isinstance(height, (int, float)) or not (
        math.isfinite(height) and height - GROOVE_DEPTH >= MIN_WALL
    ):
        raise ValueError(
            f"height must leave at least {MIN_WALL} mm under the {GROOVE_DEPTH} mm "
            f"groove, got {height!r}"
        )
    outline = _outline(players, side)
    piece = extrude(outline, height)
    recess = extrude(_polygon(inset_loop(players, side, RIM)), INLAY_THICKNESS + _OVERSHOOT)
    piece = piece - recess.translate((0, 0, height - INLAY_THICKNESS))
    piece = piece - _groove_tool(players, side, height, 0.0, height - GROOVE_DEPTH)

    clip = extrude(outline, height + 20)
    for extra in _relief(players, side, height):
        piece = piece + (extra & clip)
    dx, dy = segment_offset(players, side)
    return _single(piece.translate((-dx, -dy, 0)))


def river_inlay(
    players: int,
    side: float = DEFAULT_SIDE,
    clearance: float = INLAY_CLEARANCE,
    *,
    height: float = DEFAULT_HEIGHT,
    seated: bool = False,
) -> Solid:
    """The light-blue water inlay for the segment ``players`` adds, in mm.

    The recess shrunk by ``clearance`` on every side, notched around each
    groove with the same gap, ``INLAY_THICKNESS`` thick. As printed it is
    centered on ``x = y = 0`` by its bounding box, bottom on ``z = 0``;
    ``seated=True`` puts it in its recess instead, in the frame of
    ``river_segment(players, side, height)``, top flush with the segment.

    Raises ``ValueError`` for a bad player count or side, or a clearance
    outside 0 to 1 mm.
    """
    check_players(players)
    check_side(side)
    if isinstance(clearance, bool) or not isinstance(clearance, (int, float)) or not (
        0 <= clearance <= 1
    ):
        raise ValueError(f"clearance must be 0 to 1 mm, got {clearance!r}")
    points = inset_loop(players, side, RIM + clearance)
    body = extrude(_polygon(points), INLAY_THICKNESS)
    inlay = body - _groove_tool(players, side, INLAY_THICKNESS, clearance, -_OVERSHOOT)
    if seated:
        dx, dy = segment_offset(players, side)
        return _single(inlay.translate((-dx, -dy, height - INLAY_THICKNESS)))
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return _single(inlay.translate((-(min(xs) + max(xs)) / 2, -(min(ys) + max(ys)) / 2, 0)))


def _outline(players: int, side: float) -> Face:
    """The segment's footprint in the strip frame: its hexes cut at the west edge."""
    faces = [_polygon(hex_corners(h, side)) for h in land_hexes(players, side)]
    shape = faces[0].fuse(*faces[1:]).clean() if len(faces) > 1 else faces[0]
    (x0, y0), (x1, y1) = segment_box(players, side)
    cut = _polygon([(x0, y0 - 1), (x1 + 1, y0 - 1), (x1 + 1, y1 + 1), (x0, y1 + 1)])
    faces_out = (shape & cut).faces()
    if len(faces_out) != 1:
        raise RuntimeError(f"segment {players} outline is {len(faces_out)} faces, not 1")
    return faces_out[0]


def _relief(players: int, side: float, height: float) -> list[Solid]:
    """One mountain per row on the land, and the embossed label along the west edge."""
    west = west_x(side)
    cap = TEXT_SIZE * 0.66  # capital height
    text_x = west + TEXT_MARGIN + cap / 2
    land_start = text_x + cap / 2 + 1.0
    extras = []
    for h in segment_river(players):
        cx, cy = hex_center(h, side)
        land_end = cx - math.sqrt(3) * side / 2 - 0.5
        radius = min(MOUNTAIN_RADIUS, (land_end - land_start) / 2)
        if radius <= MOUNTAIN_TOP:
            continue
        tall = MOUNTAIN_HEIGHTS[h.r % 2]
        cone = Solid.make_cone(radius, MOUNTAIN_TOP, tall + 0.5)
        extras.append(cone.translate(((land_start + land_end) / 2, cy, height - 0.5)))
    (_, y0), (_, y1) = segment_box(players, side)
    for face in text_faces(LABELS[players], TEXT_SIZE) if LABELS[players] else ():
        placed = Pos(text_x, (y0 + y1) / 2, height - 0.1) * Rot(0, 0, 90) * face
        extras.append(extrude(placed, TEXT_HEIGHT + 0.1))
    return extras


def _groove_tool(players: int, side: float, height: float, widen: float, bottom: float) -> Solid:
    """Per river hex, a hub and a spoke out through its east edge, ``widen`` wider per side."""
    half = GROOVE_WIDTH / 2 + widen
    tall = height - bottom + _OVERSHOOT
    reach = math.sqrt(3) * side / 2 + _OVERSHOOT
    tool = None
    for h in segment_river(players):
        cx, cy = hex_center(h, side)
        hub = Solid.make_cylinder(half, tall).translate((cx, cy, bottom))
        spoke = Solid.make_box(reach, 2 * half, tall).translate((cx, cy - half, bottom))
        part = hub + spoke
        tool = part if tool is None else tool + part
    return tool


def _polygon(points) -> Face:
    return Face(Wire.make_polygon([Vector(x, y, 0) for x, y in points], close=True))


def _single(shape) -> Solid:
    solids = shape.solids()
    if len(solids) != 1:
        raise RuntimeError(f"expected one solid, got {len(solids)}")
    return solids[0].clean()
