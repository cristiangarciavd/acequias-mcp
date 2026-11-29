"""The roulette's sizes, sector layout, and plate counts, without any CAD.

The printed roulette (``acequias.cad.roulette``) is a black base with one
pocket per sector, a colored wedge glued into each, a pointer resting on a
bearing cone under its hub, and a capped pin. This
module holds what the plate layout and the set counts need without
build123d: the fixed sizes, the wedge's bounding box, the pointer's width,
the sector layout (``SECTOR_LAYOUT``: the sectors of
``acequias.config.V3_ROULETTE_SECTORS`` with colors spread so no two
neighbours match), and the ``build_plate`` entries (``roulette_entries()``, one plate per
wedge color).

Sector ``k`` is centered at ``k * SECTOR_ANGLE`` degrees clockwise from north
(``+y``), so sector 0 points north.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from acequias.cad.piece_set import CLUSTER_COLORS
from acequias.config import V3_ROULETTE_SECTORS
from acequias.model import Varietal

SECTOR_COUNT = len(V3_ROULETTE_SECTORS)
"""Equal sectors on the wheel, as in ``acequias.config.V3_ROULETTE_SECTORS``."""

SECTOR_ANGLE = 360.0 / SECTOR_COUNT
"""Angle of one sector, in degrees."""

DEFAULT_ROULETTE_DIAMETER = 160.0
"""Diameter in mm of the base (owner decision, 2026-11-28)."""

MIN_ROULETTE_DIAMETER = 120.0
"""Below this the initials no longer fit the sectors."""

MAX_ROULETTE_DIAMETER = 240.0
"""Above this the base no longer fits the 256 mm bed with its margin."""

BASE_FLOOR = 2.0
"""Thickness in mm of the base under the pockets."""

POCKET_DEPTH = 2.0
"""Depth in mm of each pocket, down from the top of the ridges."""

RIDGE_WIDTH = 2.0
"""Width in mm of the raised ridge between two pockets."""

RIM_WIDTH = 3.0
"""Width in mm of the raised rim around the pockets."""

POCKET_INNER_RADIUS = 14.0
"""Distance in mm from the center to each pocket's straight inner edge, outside the boss."""

BOSS_DIAMETER = 16.0
"""Diameter in mm of the central boss the pointer rests on."""

BOSS_HEIGHT = 3.0
"""Height in mm of the boss above the ridges, so the pointer clears the initials."""

PIN_DIAMETER = 3.7
"""Diameter in mm of the pivot pin's shaft: a hand push into the base's
4.1 mm boss hole (a 4.0 mm pin did not go in, test print 3, #243)."""

BOSS_HOLE_DIAMETER = 4.0
"""Nominal diameter in mm of the boss hole, widened by ``pin_fit``. Fixed, not
taken from ``PIN_DIAMETER``: the printed base stays as is (#243)."""

PIN_TIP_CHAMFER = 0.5
"""Chamfer in mm on the pin's tip, so it finds the boss hole."""

PIN_HOLE_FLOOR = 1.0
"""Base left in mm under the pin hole in the boss."""

PIN_CAP_DIAMETER = 10.0
"""Diameter in mm of the pin's cap, wider than the hub's hole so the pointer cannot lift off."""

PIN_CAP_HEIGHT = 1.6
"""Thickness in mm of the pin's cap."""

PIN_BOTTOM_GAP = 0.5
"""Gap in mm left under the pin's tip in the boss hole."""

DEFAULT_PIN_FIT = 0.1
"""How much wider in mm the boss hole is than ``BOSS_HOLE_DIAMETER``: 4.1 mm, as printed."""

DEFAULT_WEDGE_CLEARANCE = 0.2
"""Gap in mm on every side between a wedge and its pocket."""

DEFAULT_WEDGE_THICKNESS = 1.6
"""Thickness in mm of a wedge, so the ridges stand 0.4 mm over it."""

WEDGE_INITIALS_DEPTH = 0.5
"""How deep in mm the initials are debossed into the wedge's top, so the
spinning pointer never catches on them (test print 3, #232)."""

DEFAULT_POINTER_LENGTH = 150.0
"""Length in mm of the pointer, tail to tip: a little less than the diameter."""

MIN_POINTER_LENGTH = 120.0
"""Below this the arrow head gets narrower than the hub."""

MAX_POINTER_LENGTH = 200.0
"""Above this the bar gets too long for its width."""

DEFAULT_POINTER_THICKNESS = 3.0
"""Thickness in mm of the pointer, a flat plate."""

DEFAULT_HUB_CLEARANCE = 0.8
"""How much wider in mm the hub's hole is than the pin (0.4 per side), so the
pointer spins freely (#243)."""

HUB_DIAMETER = 14.0
"""Diameter in mm of the hub ring around the pointer's hole."""

HUB_CONE_HEIGHT = 1.5
"""Height in mm of the bearing cone under the pointer's hub (#243)."""

HUB_CONE_TIP_RADIUS = 3.2
"""Radius in mm of the cone's narrow end, the ring the pointer rests on the boss
with: outside the hub's hole, so the pointer touches the base only there."""

HUB_CONE_BASE_RADIUS = 5.0
"""Radius in mm of the cone's wide end, where it meets the pointer's plate."""

DEFAULT_END_PLAY = 0.8
"""Room in mm the pin leaves between its cap and the pointer, so it spins
freely (0.5 clamped it, test print 3, #243)."""

POINTER_STYLES = ("cluster", "bottle", "arrow")
"""The pointer variants: (a) grape cluster tip and vine leaf tail, (b) slim wine
bottle with the neck pointing, (c) plain arrow with a leaf tail."""

POINTER_LENGTH_SHARE: dict[str, float] = {"cluster": 1.0, "bottle": 0.9, "arrow": 1.0}
"""Each variant's length over the pointer ``length``: the bottle's center of mass
sits toward its body, so it is shorter to keep its neck inside the rim
(reach 74 mm at the default length)."""

POINTER_WIDTH_RATIO: dict[str, float] = {"cluster": 37 / 150, "bottle": 22 / 150, "arrow": 20 / 150}
"""Width of each pointer variant over its own length (its widest part: the cluster's
top row, the bottle's body, the arrow head)."""

VARIETAL_COLOR: dict[Varietal, str] = {
    varietal: color for color, varietals in CLUSTER_COLORS.items() for varietal in varietals
}
"""The print color of each varietal's wedge (the clusters' colors)."""


def spread_sectors(sectors: Sequence[Varietal]) -> tuple[Varietal, ...]:
    """The wedges of ``sectors`` (a multiset of varietals) laid around the wheel,
    clockwise from north, colors spread evenly so no two neighbours share a
    color where possible, and each color's varietals taken in turn.

    Each color's wedges get evenly spaced ideal places around the wheel, each
    color shifted by a share of its spacing, and the wedges go round in the
    order of their places. If two neighbours still match, a search looks for
    a color order with none (keeping the first if there is none).
    """
    total = len(sectors)
    by_color = {
        color: [v for v in varietals for _ in range(list(sectors).count(v))]
        for color, varietals in CLUSTER_COLORS.items()
    }
    by_color = {color: wedges for color, wedges in by_color.items() if wedges}
    if sum(len(wedges) for wedges in by_color.values()) != total:
        raise ValueError(f"every sector needs a varietal with a print color, got {sectors!r}")
    colors = list(by_color)
    places = sorted(
        ((i + c / len(colors)) * total / len(by_color[color]), c, color)
        for c, color in enumerate(colors)
        for i in range(len(by_color[color]))
    )
    order = [color for _, _, color in places]
    if _touching(order):
        order = _search(colors, {c: len(w) for c, w in by_color.items()}, total) or order
    queues = {color: _interleave(wedges) for color, wedges in by_color.items()}
    return tuple(queues[color].pop(0) for color in order)


def _touching(order: Sequence[str]) -> bool:
    return any(order[k] == order[k - 1] for k in range(len(order))) if len(order) > 1 else False


def _search(colors: list[str], left: dict[str, int], total: int) -> list[str] | None:
    """A color order with no matching neighbours (round the wheel), or None."""
    order: list[str] = []

    def place() -> bool:
        if len(order) == total:
            return order[0] != order[-1]
        for color in sorted(colors, key=lambda c: -left[c]):
            if left[color] and (not order or order[-1] != color):
                order.append(color)
                left[color] -= 1
                if place():
                    return True
                left[color] += 1
                order.pop()
        return False

    return order if place() else None


def _interleave(wedges: list[Varietal]) -> list[Varietal]:
    """``wedges`` reordered so the same varietal comes round as late as it can:
    the most common first, then one of each in turn."""
    counts = {v: wedges.count(v) for v in dict.fromkeys(wedges)}
    out: list[Varietal] = []
    while counts:
        for varietal in sorted(counts, key=lambda v: -counts[v]):
            out.append(varietal)
            counts[varietal] -= 1
        counts = {v: n for v, n in counts.items() if n}
    return out


SECTOR_LAYOUT: tuple[Varietal, ...] = spread_sectors(V3_ROULETTE_SECTORS)
"""The varietal of each wedge, clockwise from north: ``acequias.config.V3_ROULETTE_SECTORS``
spread by ``spread_sectors``, so it follows any change to the sectors there."""

BASE_COLOR = "black"
"""The print color of the base, the pointer, and the pin."""


def pocket_radii(diameter: float) -> tuple[float, float]:
    """The inner edge distance and outer radius in mm of the pockets on a base
    ``diameter`` across (the inner edge is straight, the outer an arc)."""
    return POCKET_INNER_RADIUS, diameter / 2 - RIM_WIDTH


def wedge_outline(diameter: float, clearance: float) -> tuple[float, float, float]:
    """The inner edge distance, outer radius, and side offset in mm of a wedge.

    The wedge is the pocket shrunk by ``clearance``: its straight edges run
    parallel to the sector's edges, ``RIDGE_WIDTH / 2 + clearance`` inside.
    """
    inner, outer = pocket_radii(diameter)
    return inner + clearance, outer - clearance, RIDGE_WIDTH / 2 + clearance


def wedge_box(diameter: float, clearance: float) -> tuple[float, float]:
    """Width and depth in mm of a wedge's bounding box, its axis along ``y``."""
    inner, outer, offset = wedge_outline(diameter, clearance)
    half = math.radians(SECTOR_ANGLE / 2)
    width = 2 * (math.sqrt(outer**2 - offset**2) * math.sin(half) - offset * math.cos(half))
    return width, outer - inner


def pin_shaft_length(pointer_thickness: float, end_play: float) -> float:
    """Length in mm of the pin's shaft: through the hub and its bearing cone, the
    end play, and into the boss."""
    insertion = BASE_FLOOR + POCKET_DEPTH + BOSS_HEIGHT - PIN_HOLE_FLOOR - PIN_BOTTOM_GAP
    return pointer_thickness + HUB_CONE_HEIGHT + end_play + insertion


def roulette_entries(pointer_style: str = "cluster") -> list[dict[str, Any]]:
    """The ``build_plate`` entries for one roulette: base, pointer, and pin in
    ``BASE_COLOR``, and the wedges of ``SECTOR_LAYOUT`` by color, one plate per color."""
    entries: list[dict[str, Any]] = [
        {"piece": {"type": "roulette_base"}, "count": 1, "color": BASE_COLOR},
        {"piece": {"type": "roulette_pointer", "style": pointer_style}, "count": 1, "color": BASE_COLOR},
        {"piece": {"type": "roulette_pin"}, "count": 1, "color": BASE_COLOR},
    ]
    for color, varietals in CLUSTER_COLORS.items():
        for varietal in varietals:
            if varietal not in SECTOR_LAYOUT:
                continue
            entries.append(
                {
                    "piece": {"type": "roulette_wedge", "varietal": varietal.name.lower()},
                    "count": SECTOR_LAYOUT.count(varietal),
                    "color": color,
                }
            )
    return entries
