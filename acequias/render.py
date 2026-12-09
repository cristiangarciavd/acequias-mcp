"""A picture of the shipped board (Rules v3.1) as a plain SVG string.

``board_svg`` draws the river strip, the placed canals with their owners,
openings and water, the floodgates, the planted vineyards and the bodegas.
It holds no game rules: water comes from ``acequias.flow``. The same board
always gives the same string.
"""

from __future__ import annotations

import math
import zlib
from collections.abc import Iterable
from xml.sax.saxutils import escape

from acequias.flow import wet_canals
from acequias.hex import SQRT3, Direction, Hex, Vertex
from acequias.model import Board, Varietal

__all__ = ["board_svg", "PLAYER_COLORS", "VARIETAL_COLORS"]

SIZE = 30.0
"""Hex side in SVG units."""

PLAYER_COLORS: tuple[str, ...] = (
    "#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b",
)
"""One color per player, picked from the id (``p3`` is always the third)."""

VARIETAL_COLORS: dict[Varietal, tuple[str, str]] = {
    Varietal.MALBEC: ("Violet", "#7b2d8e"),
    Varietal.SYRAH: ("Violet", "#7b2d8e"),
    Varietal.BONARDA: ("Violet", "#7b2d8e"),
    Varietal.CABERNET_SAUVIGNON: ("Red", "#c4161c"),
    Varietal.MERLOT: ("Red", "#c4161c"),
    Varietal.CABERNET_FRANC: ("Red", "#c4161c"),
    Varietal.TORRONTES: ("Fluorescent green", "#7dff2e"),
    Varietal.CHARDONNAY: ("Fluorescent green", "#7dff2e"),
}
"""Each varietal's print color name and hex, as in ``_docs/varietals.md``."""

TABLE, MOUNTAIN, RIVER = "#f3ead3", "#b8b2a7", "#bcd9ee"
WATER, DRY_HEX, INK, GATE = "#1e90ff", "#d9cfb4", "#222222", "#111111"
MARGIN, TABLE_HEXES, LEGEND_ROW = 20.0, 4, 20.0


def _player_color(owner: str) -> str:
    digits = "".join(c for c in owner if c.isdigit())
    index = int(digits) - 1 if digits else zlib.crc32(owner.encode("utf-8"))
    return PLAYER_COLORS[index % len(PLAYER_COLORS)]


def _f(value: float) -> str:
    text = f"{value:.2f}"
    return "0.00" if text == "-0.00" else text


def _pts(points: Iterable[tuple[float, float]]) -> str:
    return " ".join(f"{_f(x)},{_f(y)}" for x, y in points)


def _toward(hex: Hex, direction: Direction, fraction: float) -> tuple[float, float]:
    """The point ``fraction`` of the way from the center of ``hex`` to the middle of its ``direction`` edge."""
    cx, cy = hex.to_pixel(SIZE)
    angle = math.radians(60 * list(Direction).index(direction))
    reach = SIZE * SQRT3 / 2 * fraction
    return cx + reach * math.cos(angle), cy - reach * math.sin(angle)


def board_svg(board: Board, players: Iterable[str] = ()) -> str:
    """The picture of ``board`` as an SVG string.

    River hexes are polygons labeled with their strip row ``r``; the
    mountain lies west of them and the open table east. ``players`` adds ids
    to the legend; every owner on the board is listed anyway.
    Raises ``ValueError`` for a board with no river strip, an item the
    picture cannot place, or a varietal with no print color.
    """
    if not isinstance(board, Board):
        raise TypeError(f"board_svg needs a Board, got {board!r}")
    strip = board.strip
    if strip is None:
        raise ValueError("board_svg draws the river strip; this board has none")
    river = strip.river
    rows = len(river)
    for canal in board.canals:
        if not strip.is_land(canal.hex):
            raise ValueError(f"canal on {canal.hex} is not on the open table")
    for gate in board.floodgates:
        if board.canal_at(gate.hex) is None:
            raise ValueError(f"floodgate on {gate.hex} {gate.direction.name} has no canal")
    for item in (*board.planted, *board.bodegas):
        if not any(h.r in range(rows) for h in item.vertex.hexes):
            raise ValueError(f"vertex {item.vertex} is off the board")
    colors = {}
    for vineyard in board.planted:
        if vineyard.varietal not in VARIETAL_COLORS:
            raise ValueError(f"no print color for varietal {vineyard.varietal!r}")
        colors[vineyard.varietal] = VARIETAL_COLORS[vineyard.varietal]

    wet = wet_canals(board)
    owners = sorted(
        {*players, *(c.owner for c in board.canals),
         *(v.owner for v in board.planted), *(b.owner for b in board.bodegas)}
    )

    # Extent of the board part.
    xs = [x for h in river for x, _ in h.corners(SIZE)]
    ys = [y for h in river for _, y in h.corners(SIZE)]
    east = max(x for x, _ in (h.to_pixel(SIZE) for h in river)) + SQRT3 * SIZE * TABLE_HEXES
    for c in board.canals:
        east = max(east, c.hex.to_pixel(SIZE)[0] + SIZE * SQRT3 / 2)
    for item in (*board.planted, *board.bodegas):
        east = max(east, item.vertex.to_pixel(SIZE)[0] + SIZE / 2)
    left, top, bottom = min(xs) - SQRT3 * SIZE * 1.5, min(ys), max(ys)
    legend_rows = 1 + len(owners) + len(colors) + 2
    legend_top = bottom + MARGIN
    width = east - left + 2 * MARGIN
    height = bottom - top + 3 * MARGIN + legend_rows * LEGEND_ROW
    ox, oy = MARGIN - left, MARGIN - top

    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{_f(width)}" height="{_f(height)}" viewBox="0 0 {_f(width)} {_f(height)}">',
        f'<g transform="translate({_f(ox)},{_f(oy)})" font-family="sans-serif" font-size="11">',
        f'<rect x="{_f(left)}" y="{_f(top)}" width="{_f(east - left)}" height="{_f(bottom - top)}" '
        f'fill="{TABLE}" id="table"/>',
    ]
    west = [(left, top)]
    for h in river:
        west.extend(h.corners(SIZE)[i] for i in (2, 3, 4, 5))
    west.append((left, bottom))
    out.append(f'<path id="mountain" d="M {_pts(west)} Z" fill="{MOUNTAIN}"/>')
    out.append(f'<text x="{_f(left + 6)}" y="{_f(top + 14)}" fill="{INK}">Mountain</text>')
    out.append(f'<text x="{_f(east - 6)}" y="{_f(top + 14)}" fill="{INK}" text-anchor="end">Open table</text>')
    for h in river:
        cx, cy = h.to_pixel(SIZE)
        out.append(
            f'<polygon class="river" data-r="{h.r}" points="{_pts(h.corners(SIZE))}" '
            f'fill="{RIVER}" stroke="{INK}" stroke-width="1"/>'
        )
        out.append(f'<text x="{_f(cx)}" y="{_f(cy + 4)}" text-anchor="middle" fill="{INK}">r{h.r}</text>')

    for canal in sorted(board.canals, key=lambda c: c.hex):
        h, color = canal.hex, _player_color(canal.owner)
        cx, cy = h.to_pixel(SIZE)
        is_wet = h in wet
        out.append(
            f'<g class="canal{" wet" if is_wet else " dry"}" data-q="{h.q}" data-r="{h.r}" '
            f'data-kind="{escape(canal.kind.value)}" data-rotation="{canal.rotation}" '
            f'data-owner="{escape(canal.owner)}">'
        )
        out.append(
            f'<path d="M {_pts(h.corners(SIZE))} Z" fill="{DRY_HEX}" stroke="{INK}" '
            'stroke-width="0.5" stroke-opacity="0.4"/>'
        )
        for d in sorted(canal.edges, key=lambda d: list(Direction).index(d)):
            x, y = _toward(h, d, 1.0)
            out.append(
                f'<line x1="{_f(cx)}" y1="{_f(cy)}" x2="{_f(x)}" y2="{_f(y)}" '
                f'stroke="{color}" stroke-width="7" stroke-linecap="butt"/>'
            )
            if is_wet:
                out.append(
                    f'<line x1="{_f(cx)}" y1="{_f(cy)}" x2="{_f(x)}" y2="{_f(y)}" '
                    f'stroke="{WATER}" stroke-width="3"/>'
                )
        out.append(f'<circle cx="{_f(cx)}" cy="{_f(cy)}" r="6" fill="{color}"/>')
        if is_wet:
            out.append(f'<circle class="water" cx="{_f(cx)}" cy="{_f(cy)}" r="3.5" fill="{WATER}"/>')
        out.append("</g>")

    seen = set()
    for gate in sorted(board.floodgates, key=lambda g: sorted(g.edge, key=lambda e: (e[0], e[1].name))[0][0]):
        if gate in seen:
            continue
        seen.add(gate)
        i = list(Direction).index(gate.direction)
        corners = gate.hex.corners(SIZE)
        (x1, y1), (x2, y2) = corners[i], corners[(i + 1) % 6]
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        x1, y1, x2, y2 = (mx + (x1 - mx) * 0.7, my + (y1 - my) * 0.7, mx + (x2 - mx) * 0.7, my + (y2 - my) * 0.7)
        out.append(
            f'<g class="floodgate" data-q="{gate.hex.q}" data-r="{gate.hex.r}" '
            f'data-direction="{gate.direction.name}">'
            f'<line x1="{_f(x1)}" y1="{_f(y1)}" x2="{_f(x2)}" y2="{_f(y2)}" stroke="{GATE}" '
            'stroke-width="6" stroke-linecap="square"/>'
            f'<line x1="{_f(x1)}" y1="{_f(y1)}" x2="{_f(x2)}" y2="{_f(y2)}" stroke="#ffffff" '
            'stroke-width="2" stroke-dasharray="3 3"/></g>'
        )

    def at(v: Vertex) -> tuple[float, float]:
        return v.to_pixel(SIZE)

    for vineyard in sorted(board.planted, key=lambda p: p.vertex):
        x, y = at(vineyard.vertex)
        name, color = colors[vineyard.varietal]
        out.append(
            f'<circle class="vineyard" cx="{_f(x)}" cy="{_f(y)}" r="8" fill="{color}" '
            f'stroke="{_player_color(vineyard.owner)}" stroke-width="3" '
            f'data-varietal="{escape(vineyard.varietal.display_name)}" '
            f'data-owner="{escape(vineyard.owner)}">'
            f'<title>{escape(vineyard.varietal.display_name)} ({escape(vineyard.owner)})</title></circle>'
        )
    for bodega in sorted(board.bodegas, key=lambda b: b.vertex):
        x, y = at(bodega.vertex)
        out.append(
            f'<rect class="bodega" x="{_f(x - 8)}" y="{_f(y - 8)}" width="16" height="16" fill="#ffffff" '
            f'stroke="{_player_color(bodega.owner)}" stroke-width="3" data-owner="{escape(bodega.owner)}">'
            f'<title>Bodega ({escape(bodega.owner)})</title></rect>'
        )

    # Legend, below the board.
    y = legend_top + LEGEND_ROW
    x0 = left
    out.append(f'<g class="legend"><text x="{_f(x0)}" y="{_f(y)}" font-weight="bold">Players</text>')
    for owner in owners:
        y += LEGEND_ROW
        out.append(
            f'<circle cx="{_f(x0 + 7)}" cy="{_f(y - 4)}" r="6" fill="{_player_color(owner)}"/>'
            f'<text x="{_f(x0 + 20)}" y="{_f(y)}">{escape(owner)}</text>'
        )
    y += LEGEND_ROW
    out.append(f'<text x="{_f(x0)}" y="{_f(y)}" font-weight="bold">Varietals</text>')
    for varietal in sorted(colors, key=lambda v: list(Varietal).index(v)):
        y += LEGEND_ROW
        name, color = colors[varietal]
        out.append(
            f'<circle cx="{_f(x0 + 7)}" cy="{_f(y - 4)}" r="6" fill="{color}" stroke="{INK}" stroke-width="0.5"/>'
            f'<text x="{_f(x0 + 20)}" y="{_f(y)}">{escape(varietal.display_name)} ({escape(name)})</text>'
        )
    y += LEGEND_ROW
    out.append(
        f'<rect x="{_f(x0 + 1)}" y="{_f(y - 10)}" width="12" height="12" fill="#fff" stroke="{INK}" stroke-width="2"/>'
        f'<text x="{_f(x0 + 20)}" y="{_f(y)}">Bodega</text>'
    )
    y += LEGEND_ROW
    out.append(
        f'<line x1="{_f(x0)}" y1="{_f(y - 4)}" x2="{_f(x0 + 14)}" y2="{_f(y - 4)}" stroke="{GATE}" stroke-width="5"/>'
        f'<text x="{_f(x0 + 20)}" y="{_f(y)}">Floodgate; blue = canal with water</text></g>'
    )
    out.append("</g></svg>")
    return "\n".join(out) + "\n"
