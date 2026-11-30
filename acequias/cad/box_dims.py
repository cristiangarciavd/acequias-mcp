"""The storage box's sizes, layout, and contents, without any CAD.

The box (``acequias.cad.box``) is two prints, a base and a lid, shaped like a
vine leaf with a grape cluster hanging from it (owner request on #193: one
base and one lid that fit the 256 mm bed, thin walls):

- the leaf's middle is the **well**: the river segments stacked in their
  pocket on the floor, and the assembled roulette lying on top of them
  (lifted out by its pointer, which the pin holds on)
- each lobe of the leaf is split by its vein into two **compartments** for
  the loose pieces, and two more lie under the roulette beside the river
  pocket (``COMPARTMENTS``)
- each grape of the cluster is a round **pocket**: a stack of canal hexes,
  or the folded action die (``GRAPES``)

The layout is drawn in a design frame with the well's center at the origin
and the leaf's tip at ``TIP_ANGLE`` degrees (counterclockwise from ``+x``); the
cluster hangs the other way. ``box_layout(...)`` places it all and gives the
bounding box, which ``acequias.cad.footprints`` and the bed check read.

The river pocket (``DEFAULT_RIVER_LENGTH``, ``DEFAULT_RIVER_WIDTH``,
``DEFAULT_RIVER_HEIGHT``) holds the four printed river segments (#194) in one
stack, from their sizes in ``acequias.cad.river_dims``. That stack and the
roulette over it set the depth: 51 mm (#227, see ``DEFAULT_DEPTH``).

The outer wall (``DEFAULT_WALL``) is thicker than the walls inside
(``DEFAULT_INNER_WALL``: the well's, the grapes' shared walls, the veins and
the river frame), for stiffness at a low filament cost (#227).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from acequias.cad.river_dims import SEGMENT_PLAYERS, segment_size
from acequias.cad.roulette_dims import DEFAULT_ROULETTE_DIAMETER

# --- Bed and walls -------------------------------------------------------------

BED = 256.0
"""Side in mm of the Bambu Lab A1 bed."""

PLATE_MARGIN = 5.0
"""``build_plate``'s default margin in mm: each print fits ``BED - 2 * PLATE_MARGIN``."""

MIN_WALL = 0.8
"""The thinnest wall in mm (two widths of the 0.4 mm nozzle)."""

MAX_WALL = 3.0
"""The thickest wall, floor, or top in mm."""

MAX_FIT = 2.0
"""The largest clearance or fit in mm."""

DEFAULT_WALL = 1.2
"""Thickness in mm of the outer wall (three nozzle widths), the lid's skirt and its QR frames."""

DEFAULT_INNER_WALL = 0.8
"""Thickness in mm of every wall inside the base (``MIN_WALL``, #227): the
well's, the grapes' shared walls, the lobes' veins and the river frame."""

DEFAULT_FLOOR = 1.2
"""Thickness in mm of the base's floor and of the lid's top."""

DEFAULT_DEPTH = 51.0
"""Height in mm of the base's walls over the floor (#227): the river stack
(``DEFAULT_RIVER_HEIGHT``), the assembled roulette (13.9 mm) and the lid's QR
frames (``QR_SPOT_RIM``) over it, 49.9 mm, and 1.1 mm to spare; twelve canal
hexes per grape.
The 41 mm of #193 leaves 26.1 mm under the roulette: three segments at most."""

MIN_DEPTH, MAX_DEPTH = 30.0, 60.0
"""The range in mm of the base's wall height."""

DEFAULT_POCKET_CLEARANCE = 0.75
"""Gap in mm between a canal hex's corners and its round grape pocket."""

DEFAULT_WELL_CLEARANCE = 1.0
"""Gap in mm between the roulette's rim and the well."""

# --- Lid -----------------------------------------------------------------------

DEFAULT_LID_FIT = 0.2
"""Gap in mm between the base's outer wall and the lid's skirt: a friction fit."""

DEFAULT_TOP = 1.2
"""Thickness in mm of the lid's top (the engraving leaves ``MIN_WALL``)."""

DEFAULT_SKIRT = 8.0
"""How far in mm the lid's skirt reaches down over the base."""

DEFAULT_ENGRAVE_DEPTH = 0.4
"""Depth in mm of the title and the leaf veins engraved on the lid (two layers)."""

TITLE = "ACEQUIAS"
"""The text engraved on the lid, in the bundled font."""

TITLE_SIZE = 24.0
"""Em size in mm of the title (capitals about 16 mm high)."""

VEIN_WIDTH = 1.6
"""Width in mm of the veins engraved on the lid."""

QR_PLATES = 2
"""QR plates glued inside the lid: "reglas" and "rules"."""

QR_SPOT_CLEARANCE = 0.3
"""Gap in mm on every side between a QR plate and its frame inside the lid."""

QR_SPOT_RIM = 1.0
"""Height in mm of the frame around each QR plate's spot inside the lid."""

QR_SPOT_GAP = 6.0
"""Distance in mm between the two QR spots."""

# --- Contents (a full 5-player set) --------------------------------------------

PLAYERS = 5
"""The box holds a set for this many players."""

CANALS_IN_SET = 64
"""Canal hexes in a 5-player set: the bag of 16 pieces per player, at most 64 (``bag_size``, #248)."""

CANAL_SIDE = 16.0
"""Side in mm of a canal hex (``acequias.cad.hex_tile.DEFAULT_SIDE``)."""

CANAL_HEIGHT = 4.0
"""Height in mm of a canal hex (``acequias.cad.hex_tile.DEFAULT_HEIGHT``)."""

# --- River pocket (the printed segments, #194) -----------------------------------

RIVER_SEGMENTS = len(SEGMENT_PLAYERS)
"""River strip segments in a set: the base and one per extra player (+3, +4, +5)."""

RIVER_SEGMENT_HEIGHT = 8.5
"""Height in mm of a river segment: the 4 mm hex and its highest mountain
(``acequias.cad.river.MOUNTAIN_HEIGHTS``); a test checks it on the built segment."""

RIVER_PLAY = 1.0
"""Play in mm around the river stack in its pocket, on each side and on top."""

_SEGMENT_SIZES = [segment_size(p, CANAL_SIDE) for p in SEGMENT_PLAYERS]

DEFAULT_RIVER_LENGTH = math.ceil(10 * (max(y for _, y in _SEGMENT_SIZES) + 2 * RIVER_PLAY)) / 10
"""Length in mm of the river pocket: the longest segment (the base, 128 mm) and the play, up to 0.1 mm."""

DEFAULT_RIVER_WIDTH = math.ceil(10 * (max(x for x, _ in _SEGMENT_SIZES) + 2 * RIVER_PLAY)) / 10
"""Width in mm of the river pocket: the widest segment (+4 and +5, 83.1 mm) and the play, up to 0.1 mm (85.2)."""

DEFAULT_RIVER_HEIGHT = RIVER_SEGMENTS * RIVER_SEGMENT_HEIGHT + RIVER_PLAY
"""Height in mm of the river pocket's walls: the four stacked segments (34 mm) and the play."""

LOOSE_FACTOR = 2.0
"""A compartment holds loose pieces up to 1 / ``LOOSE_FACTOR`` of its volume (their boxes)."""

# --- Shape ---------------------------------------------------------------------

TIP_ANGLE = 135.0
"""Direction in degrees of the leaf's tip in the design frame; the cluster hangs opposite."""


@dataclass(frozen=True)
class Lobe:
    """One lobe of the leaf: its direction from the tip, reach and half width.

    ``angle`` is in degrees counterclockwise from the tip, ``reach`` how far
    in mm the lobe's point lies past the well's wall, and ``half_width`` the
    angle in degrees from the point to where the lobe meets the well.
    """

    name: str
    angle: float
    reach: float
    half_width: float


LOBES: tuple[Lobe, ...] = (
    Lobe("tip", 0.0, 59.0, 34.0),
    Lobe("left", 64.0, 25.0, 30.0),
    Lobe("right", -64.0, 25.0, 30.0),
    Lobe("lower_left", 124.0, 38.0, 28.0),
    Lobe("lower_right", -124.0, 38.0, 28.0),
)
"""The five lobes of a vine leaf: a long tip, two side lobes, two lower lobes.

"left" and "right" as seen with the tip up; the cluster hangs from the
sinus between the lower lobes."""

LOBE_EXPONENT = 0.7
"""Shape of a lobe's sides (below 1: concave, so the lobe ends in a point)."""

LEAF_POINTS = 360
"""Points on the leaf's outline polygon, one per degree."""

CLUSTER_ROWS = (4, 3)
"""Grapes in each row of the cluster, from the leaf down: six canal stacks and
the die (#248: the 64-canal set dropped the third row of two grapes)."""

DIE_GRAPE = 6
"""The grape (index in ``GRAPES`` order) that holds the folded action die."""

COMPARTMENTS: dict[str, str] = {
    "well.north": "vineyard_cluster",
    "well.south": "spare",
    "tip.left": "bodega_token",
    "tip.right": "debt_token",
    "left.left": "owner_token:1",
    "left.right": "owner_token:2",
    "right.left": "owner_token:3",
    "right.right": "owner_token:4",
    "lower_left.right": "owner_token:5",
    "lower_left.left": "spare",
    "lower_right.left": "floodgate",
    "lower_right.right": "spare",
}
"""What each compartment holds: a piece type, a piece type and the player
(owner pegs), or ``"spare"``. ``"<lobe>.<half>"`` is half a lobe (the half as
seen from the well, looking out along the lobe); ``"well.north"`` and
``"well.south"`` lie under the roulette, beside the river pocket, as high as
its walls."""


def stacks_needed(depth: float = DEFAULT_DEPTH) -> int:
    """Grape pockets of canal hexes needed for ``CANALS_IN_SET`` at ``depth``."""
    per_stack = int(depth // CANAL_HEIGHT)
    if per_stack < 1:
        raise ValueError(f"depth must hold at least one canal hex, got {depth!r}")
    return math.ceil(CANALS_IN_SET / per_stack)


@dataclass(frozen=True)
class BoxLayout:
    """Where everything lies, in mm, in the base's print frame (centered on its bounding box).

    ``leaf`` is the leaf's outline polygon, ``well`` the center of the well
    and ``well_radius`` its inner radius, ``grapes`` the grape pocket
    centers (rows from the leaf down) and ``grape_radius`` their inner
    radius, ``veins`` one ``(start, end)`` segment per lobe (in ``LOBES``
    order), ``tip_angle`` the leaf's tip direction, ``size`` the base's
    ``(x, y)`` extent.
    """

    leaf: tuple[tuple[float, float], ...]
    well: tuple[float, float]
    well_radius: float
    grapes: tuple[tuple[float, float], ...]
    grape_radius: float
    veins: tuple[tuple[tuple[float, float], tuple[float, float]], ...]
    size: tuple[float, float]
    wall: float
    inner_wall: float = DEFAULT_INNER_WALL


def leaf_radius(phi: float, sinus: float) -> float:
    """Distance in mm from the well's center to the leaf's edge at ``phi`` degrees from the tip."""
    best = sinus
    for lobe in LOBES:
        off = abs((phi - lobe.angle + 180.0) % 360.0 - 180.0)
        if off < lobe.half_width:
            reach = sinus + lobe.reach
            best = max(best, reach - lobe.reach * (off / lobe.half_width) ** LOBE_EXPONENT)
    return best


def box_layout(
    wall: float = DEFAULT_WALL,
    pocket_clearance: float = DEFAULT_POCKET_CLEARANCE,
    well_clearance: float = DEFAULT_WELL_CLEARANCE,
    inner_wall: float = DEFAULT_INNER_WALL,
) -> BoxLayout:
    """The layout of the base for these sizes (see ``BoxLayout``).

    The leaf's sinuses lie on the well's wall, so every lobe is its own
    space; the top row of grapes touches the well's wall, and neighbouring
    grapes share one wall; walls inside are ``inner_wall`` thick, the outer one ``wall``.
    """
    well_radius = DEFAULT_ROULETTE_DIAMETER / 2 + well_clearance
    sinus = well_radius + wall
    grape_radius = CANAL_SIDE + pocket_clearance
    pitch = 2 * grape_radius + inner_wall

    def at(radius: float, degrees: float) -> tuple[float, float]:
        a = math.radians(degrees + TIP_ANGLE)
        return radius * math.cos(a), radius * math.sin(a)

    leaf = [at(leaf_radius(i * 360 / LEAF_POINTS, sinus), i * 360 / LEAF_POINTS)
            for i in range(LEAF_POINTS)]
    veins = [(at(well_radius, lobe.angle), at(sinus + lobe.reach, lobe.angle)) for lobe in LOBES]

    axis = math.radians(TIP_ANGLE + 180.0)
    ux, uy = math.cos(axis), math.sin(axis)
    reach = well_radius + inner_wall + grape_radius  # touches the well's wall
    first = [(k - (CLUSTER_ROWS[0] - 1) / 2) * pitch for k in range(CLUSTER_ROWS[0])]
    u0 = max(math.sqrt(reach**2 - v**2) for v in first if abs(v) < reach)
    grapes = []
    for row, count in enumerate(CLUSTER_ROWS):
        u = u0 + row * pitch * math.sqrt(3) / 2
        for k in range(count):
            v = (k - (count - 1) / 2) * pitch
            grapes.append((u * ux - v * uy, u * uy + v * ux))

    outer = grape_radius + wall
    xs = [x for x, _ in leaf] + [x + s * outer for x, _ in grapes for s in (-1, 1)]
    ys = [y for _, y in leaf] + [y + s * outer for _, y in grapes for s in (-1, 1)]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2

    def moved(p: tuple[float, float]) -> tuple[float, float]:
        return p[0] - cx, p[1] - cy

    return BoxLayout(
        leaf=tuple(moved(p) for p in leaf),
        well=moved((0.0, 0.0)),
        well_radius=well_radius,
        grapes=tuple(moved(g) for g in grapes),
        grape_radius=grape_radius,
        veins=tuple((moved(a), moved(b)) for a, b in veins),
        size=(max(xs) - min(xs), max(ys) - min(ys)),
        wall=wall,
        inner_wall=inner_wall,
    )


def lid_size(layout: BoxLayout, lid_fit: float = DEFAULT_LID_FIT) -> tuple[float, float]:
    """The lid's ``(x, y)`` extent in mm: the base's, grown by the fit and the skirt's wall."""
    grow = 2 * (lid_fit + layout.wall)
    return layout.size[0] + grow, layout.size[1] + grow
