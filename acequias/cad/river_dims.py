"""The layout of the printed river segments (#150), with no CAD.

The river hexes come from the engine (``acequias.board.river_strip``) for
the most players (``RIVER_ROWS``, owner's river E: 5 / 8 / 10 / 12 river
hexes for 2 / 3 / 4 / 5 players). The strip is cut into fixed segments
north to south in ``SEGMENT_PLAYERS`` order: the base (2 players, 5 hexes)
in the middle, the extensions on alternate ends (``+3`` north, ``+4``
south, ``+5`` north). ``acequias.cad.river`` builds them;
``acequias.cad.footprints`` reads their plate size from here.

Frame: the strip's CAD frame, ``x`` east and ``y`` north in mm, the hex
``Hex(0, 0)`` centered on the origin (``Hex.to_pixel`` with ``y`` flipped).
"""

from __future__ import annotations

import math
from functools import cache

from acequias.board import river_strip
from acequias.config import RIVER_HEXES_PER_SEGMENT
from acequias.hex import SQRT3, Hex

RIVER_ROWS: dict[int, int] = {2: 5, 3: 8, 4: 10, 5: 12}
"""River hexes in total by player count (owner's river E, #224)."""

SEGMENT_PLAYERS: tuple[int, ...] = (5, 3, 2, 4)
"""The segments north to south, by the player count that adds them."""

LABELS: dict[int, str] = {2: "", 3: "+3", 4: "+4", 5: "+5"}
"""What each segment has embossed: when it is used. The base has no mark (owner, test print 3)."""

LAND_WIDTH = 1.5
"""How far the west edge sits west of the westmost river hex center, in hex widths."""

RIM = 1.2
"""Wall in mm left around the inlay recess, inside the river hexes' outline."""

INLAY_CLEARANCE = 0.2
"""Gap in mm on each side between the inlay and its recess."""

Point = tuple[float, float]


def check_players(players: object) -> None:
    """Raise ``ValueError`` unless ``players`` is 2, 3, 4 or 5."""
    if type(players) is not int or players not in LABELS:
        raise ValueError(f"players must be 2, 3, 4 or 5, got {players!r}")


def check_side(side: object) -> None:
    """Raise ``ValueError`` unless ``side`` is a finite number above 0."""
    if isinstance(side, bool) or not isinstance(side, (int, float)) or not (
        math.isfinite(side) and side > 0
    ):
        raise ValueError(f"side must be a finite number above 0, got {side!r}")


@cache
def strip_hexes() -> tuple[Hex, ...]:
    """The river hexes of the full strip, north to south, from the engine."""
    strip = river_strip(max(RIVER_ROWS), RIVER_HEXES_PER_SEGMENT, RIVER_ROWS)
    return tuple(strip.river)


@cache
def segment_rows() -> dict[int, tuple[int, ...]]:
    """The strip rows (indexes into ``strip_hexes``) of each segment, by player count."""
    sizes = {n: RIVER_ROWS[n] - RIVER_ROWS.get(n - 1, 0) for n in RIVER_ROWS}
    rows: dict[int, tuple[int, ...]] = {}
    start = 0
    for n in SEGMENT_PLAYERS:
        rows[n] = tuple(range(start, start + sizes[n]))
        start += sizes[n]
    return rows


def segment_river(players: int) -> tuple[Hex, ...]:
    """The river hexes of the segment ``players`` adds (2 is the base), north to south."""
    check_players(players)
    hexes = strip_hexes()
    return tuple(hexes[r] for r in segment_rows()[players])


def hex_center(h: Hex, side: float) -> Point:
    """Center of ``h`` in the strip's CAD frame (``y`` north)."""
    x, y = h.to_pixel(side)
    return (x, -y)


def hex_corners(h: Hex, side: float) -> list[Point]:
    """The corners of ``h`` in the strip's CAD frame, counterclockwise."""
    return [(x, -y) for x, y in h.corners(side)]


def west_x(side: float) -> float:
    """The ``x`` of every segment's straight west edge."""
    return min(hex_center(h, side)[0] for h in strip_hexes()) - LAND_WIDTH * SQRT3 * side


def land_hexes(players: int, side: float) -> list[Hex]:
    """Every hex the segment covers: each river hex and its row out to the west edge."""
    west = west_x(side)
    out = []
    for river in segment_river(players):
        q = river.q
        while True:
            h = Hex(q, river.r)
            out.append(h)
            if hex_center(h, side)[0] - SQRT3 * side / 2 <= west:
                break
            q -= 1
    return out


def segment_box(players: int, side: float) -> tuple[Point, Point]:
    """The segment's bounding rectangle ``((min x, min y), (max x, max y))`` in the strip frame."""
    check_side(side)
    river = segment_river(players)
    xs = [hex_center(h, side)[0] for h in river]
    ys = [hex_center(h, side)[1] for h in river]
    return ((west_x(side), min(ys) - side), (max(xs) + SQRT3 * side / 2, max(ys) + side))


def segment_offset(players: int, side: float) -> Point:
    """Where the segment piece's origin sits in the strip frame: its box center."""
    (x0, y0), (x1, y1) = segment_box(players, side)
    return ((x0 + x1) / 2, (y0 + y1) / 2)


def segment_size(players: int, side: float) -> Point:
    """The segment's size on the plate, ``(x, y)`` in mm."""
    (x0, y0), (x1, y1) = segment_box(players, side)
    return (x1 - x0, y1 - y0)


def river_loop(players: int, side: float) -> list[Point]:
    """The outline of the segment's river hexes, counterclockwise, no inner edges.

    Built from the hex edges that belong to only one of the hexes, chained
    into one loop.
    """
    edges: dict[frozenset, tuple[Point, Point]] = {}
    for h in segment_river(players):
        pts = hex_corners(h, side)
        for a, b in zip(pts, pts[1:] + pts[:1]):
            key = frozenset((_key(a), _key(b)))
            if key in edges:
                del edges[key]
            else:
                edges[key] = (a, b)
    nxt = {_key(a): b for a, b in edges.values()}
    start = next(iter(edges.values()))[0]
    loop = [start]
    point = nxt[_key(start)]
    while _key(point) != _key(start):
        loop.append(point)
        point = nxt[_key(point)]
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(loop, loop[1:] + loop[:1]))
    return loop if area > 0 else loop[::-1]


def inset_loop(players: int, side: float, distance: float) -> list[Point]:
    """``river_loop`` moved ``distance`` mm inward, corners kept sharp."""
    loop = river_loop(players, side)
    n = len(loop)
    lines = []
    for i in range(n):
        (ax, ay), (bx, by) = loop[i], loop[(i + 1) % n]
        length = math.hypot(bx - ax, by - ay)
        nx, ny = -(by - ay) / length, (bx - ax) / length  # inward: left of a CCW loop
        lines.append(((ax + nx * distance, ay + ny * distance), (bx - ax, by - ay)))
    points = []
    for i in range(n):
        (p, d), (q, e) = lines[i - 1], lines[i]
        cross = d[0] * e[1] - d[1] * e[0]
        t = ((q[0] - p[0]) * e[1] - (q[1] - p[1]) * e[0]) / cross
        points.append((p[0] + d[0] * t, p[1] + d[1] * t))
    return points


def inlay_size(players: int, side: float, clearance: float) -> Point:
    """The inlay's size on the plate, ``(x, y)`` in mm."""
    check_side(side)
    pts = inset_loop(players, side, RIM + clearance)
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return (max(xs) - min(xs), max(ys) - min(ys))


def _key(point: Point) -> Point:
    return (round(point[0], 6), round(point[1], 6))
