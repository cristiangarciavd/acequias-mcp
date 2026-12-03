"""Lifters for the box base's pockets, without any CAD (#261).

The box base (``acequias.cad.box``) is already printed, so its sizes stay as
they are; a lifter is a loose part that rests on a pocket's floor under the
pieces and comes out with them, like an elevator:

- **grape lifter**: a thin disc on the grape pocket's floor (loose, not
  snapped) and a thin strip standing on its rim, curved to the pocket's
  wall. The strip sits in the gap between a canal hex's flat and the round
  wall (the hexes stack with a flat to it), so a finger pulls it up and the
  stack rises with it
- **tray** (``"tray"``): a thin-walled open box that fills a rectangular
  compartment ("cajoncito")
- **L profile** (``"L"``): a floor and one upright end

Every lifter slides in its pocket with ``SLIDE_CLEARANCE`` each side, a gap
far thinner than any piece, so nothing drops under it. Its top is flush with
the walls inside (``WALL_TOP``), where the roulette lies; where the lifter
touches the box's OUTER wall at a place outside every spot the roulette can
cover, its upright rises ``GRIP_RISE`` higher against the outer wall: a
finger presses it to the wall and lifts. ``ROULETTE_MARGIN`` keeps that grip
off the roulette's rim wherever it slides inside the outer wall (the box
does not hold the roulette in one place: it lies loose on the walls).

Frame: the box base's (``box_dims.box_layout``), ``z`` up from the base's floor.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from acequias.cad.box_dims import (
    COMPARTMENTS,
    DEFAULT_RIVER_HEIGHT,
    BoxLayout,
    Rect,
    box_layout,
)
from acequias.cad.roulette_dims import DEFAULT_ROULETTE_DIAMETER

# --- Sizes ---------------------------------------------------------------------

WALL_TOP = DEFAULT_RIVER_HEIGHT
"""Height in mm of the walls inside the base (35), where the roulette lies: no lifter rises above it under the roulette."""

SLIDE_CLEARANCE = 0.35
"""Gap in mm between a lifter and its pocket's walls, each side: it slides
without binding, and no piece (the thinnest is 2 mm) can drop through."""

DISC_THICKNESS = 1.0
"""Thickness in mm of a grape lifter's disc (five 0.2 mm layers)."""

STRIP_THICKNESS = 1.6
"""Thickness in mm of a grape lifter's strip (radially): four nozzle widths, it fits between a hex's flat and the wall."""

STRIP_WIDTH = 8.0
"""Width in mm of a grape lifter's strip (its chord): narrow, so a hex's flat covers it even off center."""

TRAY_WALL = 0.8
"""Thickness in mm of a tray's walls (``box_dims.MIN_WALL``, two nozzle widths)."""

TRAY_FLOOR = 0.8
"""Thickness in mm of a tray's floor (four layers)."""

L_THICKNESS = 1.2
"""Thickness in mm of an L profile's floor and upright (no box around it to stiffen them)."""

GRIP_RISE = 8.0
"""How far in mm a grip against the outer wall rises over ``WALL_TOP`` (a design choice: tune here)."""

GRIP_WIDTH = 8.0
"""Width in mm of a grip that rises over ``WALL_TOP`` along the outer wall (a tray's or L's tab)."""

ROULETTE_MARGIN = 1.0
"""The least gap in mm, seen from above, between a grip over ``WALL_TOP`` and the roulette's rim, wherever it lies."""

ROULETTE_RADIUS = DEFAULT_ROULETTE_DIAMETER / 2
"""Radius in mm of the assembled roulette lying on the walls."""

VARIANTS = ("tray", "L")
"""The two lifters of a rectangular compartment; each is a full set on its own plates."""

_SIDE_ANGLE = {"E": 0.0, "N": 90.0, "W": 180.0, "S": 270.0}
_EPS = 1e-6


# --- The roulette's reach ------------------------------------------------------


def roulette_play(layout: BoxLayout) -> tuple[float, float]:
    """How far in mm the roulette's center can move from the base's center, in ``x`` and ``y``.

    It lies loose on the walls inside the outer wall, so its rim can touch the outer wall anywhere.
    """
    return layout.inner[0] / 2 - ROULETTE_RADIUS, layout.inner[1] / 2 - ROULETTE_RADIUS


def roulette_clearance(x: float, y: float, layout: BoxLayout) -> float:
    """Gap in mm, seen from above, from ``(x, y)`` to the roulette wherever it lies (negative: under it)."""
    px, py = roulette_play(layout)
    return math.hypot(max(abs(x) - px, 0.0), max(abs(y) - py, 0.0)) - ROULETTE_RADIUS


def _clearance(points, layout: BoxLayout) -> float:
    return min(roulette_clearance(x, y, layout) for x, y in points)


# --- Grape lifters -------------------------------------------------------------


def disc_radius(layout: BoxLayout) -> float:
    """Radius in mm of a grape lifter's disc (and of its strip's outer face)."""
    return layout.grape_radius - SLIDE_CLEARANCE


def strip_radii(layout: BoxLayout) -> tuple[float, float, float]:
    """A grape strip's inner and outer radius in mm and its half angle in degrees."""
    outer = disc_radius(layout)
    return outer - STRIP_THICKNESS, outer, math.degrees(math.asin(STRIP_WIDTH / 2 / outer))


@dataclass(frozen=True)
class GrapeLifter:
    """A grape pocket's lifter: the pocket ``index`` (``BoxLayout.grapes``), its
    ``center``, the direction of its strip (``angle``, degrees from east, counter-
    clockwise) and whether the strip rises ``GRIP_RISE`` over ``WALL_TOP``
    against the outer wall (``grip``)."""

    index: int
    center: tuple[float, float]
    angle: float
    grip: bool

    @property
    def name(self) -> str:
        return f"lifter-grape-{self.index}"

    @property
    def top(self) -> float:
        """Height in mm of the strip's top over the base's floor."""
        return WALL_TOP + (GRIP_RISE if self.grip else 0.0)


def grape_outer_sides(layout: BoxLayout, center: tuple[float, float]) -> list[str]:
    """The outer walls (``"S"``, ``"W"``, ``"E"``, ``"N"``) a grape pocket touches."""
    hx, hy = layout.inner[0] / 2, layout.inner[1] / 2
    reach = layout.grape_radius + layout.inner_wall + _EPS
    x, y = center
    near = {"S": y + hy, "W": x + hx, "E": hx - x, "N": hy - y}
    return [side for side in ("S", "W", "E", "N") if near[side] <= reach]


def strip_points(layout: BoxLayout, center: tuple[float, float], angle: float) -> list[tuple[float, float]]:
    """Points over a grape strip's top view (box frame), for clearance checks."""
    inner, outer, half = strip_radii(layout)
    points = []
    for i in range(9):
        r = inner + (outer - inner) * i / 8
        for j in range(17):
            a = math.radians(angle - half + 2 * half * j / 16)
            points.append((center[0] + r * math.cos(a), center[1] + r * math.sin(a)))
    return points


def grape_lifters(layout: BoxLayout | None = None) -> list[GrapeLifter]:
    """A lifter for every grape pocket, canal stacks and the die's alike.

    The strip faces the first outer wall the pocket touches (south, west, east,
    north) where a grip clears the roulette by ``ROULETTE_MARGIN``, and rises
    there; otherwise it faces south (or the first outer wall) and stays flush.
    """
    layout = box_layout() if layout is None else layout
    out = []
    for index, center in enumerate(layout.grapes):
        sides = grape_outer_sides(layout, center)
        chosen = next((s for s in sides
                       if _clearance(strip_points(layout, center, _SIDE_ANGLE[s]), layout) >= ROULETTE_MARGIN),
                      None)
        side = chosen or (sides[0] if sides else "S")
        out.append(GrapeLifter(index, center, _SIDE_ANGLE[side], chosen is not None))
    return out


# --- Rectangular lifters -------------------------------------------------------


@dataclass(frozen=True)
class RectLifter:
    """A rectangular compartment's lifter.

    ``variant`` is ``"tray"`` or ``"L"``; ``compartment`` names it
    (``box_dims.COMPARTMENTS``) and ``rect`` is its rectangle. ``side``
    (``"E"``, ``"N"``, ``"W"``, ``"S"``) is the wall the upright stands at
    (the L's end; the tray's wall that carries the grip), and ``tab`` is
    where along that wall (``x`` or ``y`` in the box frame) the grip's center
    lies, or ``None`` for a lifter flush with ``WALL_TOP``.
    """

    variant: str
    compartment: str
    rect: Rect
    side: str
    tab: float | None

    @property
    def name(self) -> str:
        return f"{self.variant}-{self.compartment.replace('.', '-')}"

    @property
    def size(self) -> tuple[float, float]:
        """Outer ``(x, y)`` size in mm: the compartment less ``SLIDE_CLEARANCE`` each side."""
        _, _, w, h = self.rect
        return w - 2 * SLIDE_CLEARANCE, h - 2 * SLIDE_CLEARANCE

    @property
    def thickness(self) -> float:
        """Thickness in mm of the upright (the tray's walls, the L's end)."""
        return TRAY_WALL if self.variant == "tray" else L_THICKNESS

    @property
    def floor(self) -> float:
        return TRAY_FLOOR if self.variant == "tray" else L_THICKNESS

    @property
    def top(self) -> float:
        """Height in mm of the lifter's highest point over the base's floor."""
        return WALL_TOP + (GRIP_RISE if self.tab is not None else 0.0)

    def room(self) -> tuple[float, float, float]:
        """The room in mm left for pieces: along ``x``, along ``y``, and high (to ``WALL_TOP``).

        A tray's inside; an L's floor less its upright (pieces may lean on
        the compartment's other walls, but are counted only over the floor).
        """
        w, h = self.size
        if self.variant == "tray":
            return w - 2 * TRAY_WALL, h - 2 * TRAY_WALL, WALL_TOP - TRAY_FLOOR
        if self.side in ("E", "W"):
            return w - L_THICKNESS, h, WALL_TOP - L_THICKNESS
        return w, h - L_THICKNESS, WALL_TOP - L_THICKNESS

    def tab_rect(self, tab: float | None = None) -> Rect | None:
        """The grip's top view (box frame) with its center at ``tab`` along the wall (default ``self.tab``)."""
        tab = self.tab if tab is None else tab
        if tab is None:
            return None
        cx, cy, _, _ = self.rect
        w, h = self.size
        t = self.thickness
        if self.side in ("E", "W"):
            x = cx + (1 if self.side == "E" else -1) * (w - t) / 2
            return x, tab, t, GRIP_WIDTH
        y = cy + (1 if self.side == "N" else -1) * (h - t) / 2
        return tab, y, GRIP_WIDTH, t


def _rect_points(rect: Rect) -> list[tuple[float, float]]:
    cx, cy, w, h = rect
    return [(cx + w * (i / 8 - 0.5), cy + h * (j / 8 - 0.5)) for i in range(9) for j in range(9)]


def compartment_outer_sides(layout: BoxLayout, rect: Rect) -> list[str]:
    """The outer walls a compartment touches, its short sides (its ends) first."""
    cx, cy, w, h = rect
    hx, hy = layout.inner[0] / 2, layout.inner[1] / 2
    touch = {"E": cx + w / 2 >= hx - _EPS, "W": cx - w / 2 <= -hx + _EPS,
             "N": cy + h / 2 >= hy - _EPS, "S": cy - h / 2 <= -hy + _EPS}
    ends = ("E", "W", "N", "S") if h <= w else ("N", "S", "E", "W")
    return [s for s in ends if touch[s]]


def _best_tab(lifter: RectLifter, layout: BoxLayout) -> tuple[float, float]:
    """The grip's center along the lifter's wall that clears the roulette most, and that clearance."""
    cx, cy, _, _ = lifter.rect
    w, h = lifter.size
    middle, span = (cy, h) if lifter.side in ("E", "W") else (cx, w)
    low, high = middle - span / 2 + GRIP_WIDTH / 2, middle + span / 2 - GRIP_WIDTH / 2
    best = (middle, -math.inf)
    for i in range(41):
        tab = low + (high - low) * i / 40
        gap = _clearance(_rect_points(lifter.tab_rect(tab)), layout)
        if gap > best[1]:
            best = (tab, gap)
    return best


def rect_lifters(variant: str, layout: BoxLayout | None = None) -> list[RectLifter]:
    """A ``variant`` lifter (``"tray"`` or ``"L"``) for every rectangular compartment.

    Its upright stands at the first outer wall the compartment touches (its
    ends first) where a grip clears the roulette by ``ROULETTE_MARGIN``, with
    the grip where it clears most; otherwise at its first outer wall, or its
    east end, flush.
    """
    if variant not in VARIANTS:
        raise ValueError(f"variant must be one of {VARIANTS}, got {variant!r}")
    layout = box_layout() if layout is None else layout
    out = []
    for name in COMPARTMENTS:
        rect = layout.compartments[name]
        sides = compartment_outer_sides(layout, rect)
        chosen = None
        for side in sides:
            tab, gap = _best_tab(RectLifter(variant, name, rect, side, None), layout)
            if gap >= ROULETTE_MARGIN:
                chosen = RectLifter(variant, name, rect, side, tab)
                break
        if chosen is None:
            _, _, w, h = rect
            fallback = sides[0] if sides else ("E" if h <= w else "N")
            chosen = RectLifter(variant, name, rect, fallback, None)
        out.append(chosen)
    return out


def all_lifters(layout: BoxLayout | None = None) -> dict[str, list]:
    """Every lifter: ``"grape"`` and each of ``VARIANTS``, a full set each."""
    return {"grape": grape_lifters(layout), **{v: rect_lifters(v, layout) for v in VARIANTS}}
