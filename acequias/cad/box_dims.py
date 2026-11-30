"""The storage box's sizes, layout, and contents, without any CAD.

The box (``acequias.cad.box``) is two prints, a base and a lid, each at most
``BOX_MAX`` mm on a side (the owner's print bed, #250). It holds the set in
two layers:

- **below**, walls ``DEFAULT_RIVER_HEIGHT`` high split the base's floor into
  the river pocket (the four river segments stacked, in one corner), a grid
  of round **grape** pockets (a stack of canal hexes each, or the folded
  action die), and rectangular **compartments** for the loose pieces
  (``COMPARTMENTS``)
- **above**, the assembled roulette lies flat on those walls, over
  everything, and the lid closes over it (lifted out by its pointer, which
  the pin holds on)

So no part needs supports and nothing extra is printed: the roulette is the
tray. ``box_layout(...)`` places it all and gives the outer size, which
``acequias.cad.footprints`` and the size checks read. Frame: ``x`` east,
``y`` north, centered on the base; the river pocket is in the north-west
corner, the grapes along the south wall, the compartments between them and
east of the river.

The outer wall (``DEFAULT_WALL``) is thicker than the walls inside
(``DEFAULT_INNER_WALL``), for stiffness at a low filament cost (#227).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from acequias.cad.river_dims import SEGMENT_PLAYERS, segment_size
from acequias.cad.roulette_dims import DEFAULT_ROULETTE_DIAMETER

# --- Bed and walls -------------------------------------------------------------

BOX_MAX = 200.0
"""The longest side in mm of the base and of the lid, as printed (the owner's print bed, #250)."""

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
river frame, the grapes' rings and the compartments' walls."""

DEFAULT_FLOOR = 1.2
"""Thickness in mm of the base's floor and of the lid's top."""

DEFAULT_DEPTH = 51.5
"""Height in mm of the base's outer wall over the floor (#227, #250): the walls
inside (``DEFAULT_RIVER_HEIGHT``, 35 mm), the assembled roulette lying on them
(13.9 mm), the QR plates glued in the lid over it (1.6 mm, thicker than their
1 mm frames) and ``ROULETTE_HEADROOM``."""

ROULETTE_HEADROOM = 1.0
"""The least gap in mm between the roulette's top and the QR plates in the closed lid (print tolerance)."""

MIN_DEPTH, MAX_DEPTH = 30.0, 60.0
"""The range in mm of the base's wall height."""

DEFAULT_POCKET_CLEARANCE = 0.75
"""Gap in mm between a canal hex's corners and its round grape pocket."""

DEFAULT_WELL_CLEARANCE = 1.0
"""The least gap in mm between the roulette's rim and the outer wall's inside."""

# --- Lid -----------------------------------------------------------------------

DEFAULT_LID_FIT = 0.2
"""Gap in mm between the base's outer wall and the lid's skirt: a friction fit."""

DEFAULT_TOP = 1.2
"""Thickness in mm of the lid's top (the engraving leaves ``MIN_WALL``)."""

DEFAULT_SKIRT = 8.0
"""How far in mm the lid's skirt reaches down over the base."""

DEFAULT_ENGRAVE_DEPTH = 0.4
"""Depth in mm of the title engraved on the lid (two layers)."""

TITLE = "ACEQUIAS"
"""The text engraved on the lid, in the bundled font."""

TITLE_SIZE = 24.0
"""Em size in mm of the title (capitals about 16 mm high)."""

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
"""Length in mm (``x``) of the river pocket: the longest segment (the base, 128 mm) and the play, up to 0.1 mm."""

DEFAULT_RIVER_WIDTH = math.ceil(10 * (max(x for x, _ in _SEGMENT_SIZES) + 2 * RIVER_PLAY)) / 10
"""Width in mm (``y``) of the river pocket: the widest segment (+4 and +5, 83.1 mm) and the play, up to 0.1 mm (85.2)."""

DEFAULT_RIVER_HEIGHT = RIVER_SEGMENTS * RIVER_SEGMENT_HEIGHT + RIVER_PLAY
"""Height in mm of every wall inside the base (35): the four stacked river
segments (34 mm) and the play. The roulette lies on these walls, and a grape
holds ``DEFAULT_RIVER_HEIGHT // CANAL_HEIGHT`` canal hexes (8)."""

LOOSE_FACTOR = 2.0
"""A compartment holds loose pieces up to 1 / ``LOOSE_FACTOR`` of its volume (their boxes)."""

# --- Layout --------------------------------------------------------------------

GRAPE_COLUMNS, GRAPE_ROWS = 5, 2
"""The grape pockets: a square grid along the south wall, rows from the wall up."""

DIE_GRAPE = GRAPE_COLUMNS * GRAPE_ROWS - 1
"""The grape (index in ``BoxLayout.grapes``, row by row) that holds the folded action die; the other 9 hold canals."""

LOOSE_ROW = 24.0
"""Depth in mm (``y``) of the row of compartments between the grapes and the river."""

LOOSE_ROW_SPLIT = (("vineyard_cluster", 100.0), ("debt_token", 35.0), ("bodega_token", None))
"""The row between the grapes and the river, west to east: what each
compartment holds and its length in mm (``None``: the rest)."""

SIDE_COLUMN = ("owner_token:1", "owner_token:2", "owner_token:3", "owner_token:4",
               "owner_token:5", "floodgate")
"""The compartments east of the river, north to south, equal in size."""

MIN_SIDE_COLUMN = 20.0
"""The narrowest the column east of the river may be, in mm."""

COMPARTMENTS: dict[str, str] = {
    **{f"row.{i}": holds for i, (holds, _) in enumerate(LOOSE_ROW_SPLIT)},
    **{f"side.{i}": holds for i, holds in enumerate(SIDE_COLUMN)},
}
"""What each compartment holds: a piece type, or a piece type and the player
(owner pegs). ``"row.<i>"`` lie between the grapes and the river, west to
east; ``"side.<i>"`` east of the river, north to south."""


def per_stack(river_height: float = DEFAULT_RIVER_HEIGHT) -> int:
    """Canal hexes in one grape pocket under walls ``river_height`` high."""
    return int(river_height // CANAL_HEIGHT)


def stacks_needed(river_height: float = DEFAULT_RIVER_HEIGHT) -> int:
    """Grape pockets of canal hexes needed for ``CANALS_IN_SET`` under walls ``river_height`` high."""
    count = per_stack(river_height)
    if count < 1:
        raise ValueError(f"river_height must hold at least one canal hex, got {river_height!r}")
    return math.ceil(CANALS_IN_SET / count)


Rect = tuple[float, float, float, float]
"""A rectangle in mm: center ``x``, center ``y``, size ``x``, size ``y``."""


@dataclass(frozen=True)
class BoxLayout:
    """Where everything lies, in mm, in the base's print frame (centered on it).

    ``size`` is the base's outer ``(x, y)`` extent and ``inner`` the room
    inside its outer wall; ``river`` the river pocket's rectangle; ``grapes``
    the grape pocket centers (row by row from the south wall, west to east)
    and ``grape_radius`` their inner radius; ``walls`` the straight walls
    inside, as rectangles (the grapes' rings are circles); ``compartments``
    each named compartment's rectangle.
    """

    size: tuple[float, float]
    inner: tuple[float, float]
    river: Rect
    grapes: tuple[tuple[float, float], ...]
    grape_radius: float
    walls: tuple[Rect, ...]
    compartments: dict[str, Rect]
    wall: float
    inner_wall: float = DEFAULT_INNER_WALL


def box_layout(
    wall: float = DEFAULT_WALL,
    pocket_clearance: float = DEFAULT_POCKET_CLEARANCE,
    well_clearance: float = DEFAULT_WELL_CLEARANCE,
    inner_wall: float = DEFAULT_INNER_WALL,
    river_length: float = DEFAULT_RIVER_LENGTH,
    river_width: float = DEFAULT_RIVER_WIDTH,
) -> BoxLayout:
    """The layout of the base for these sizes (see ``BoxLayout``).

    The inside is as wide as the widest of: the grape grid, the river and
    ``MIN_SIDE_COLUMN``, and the roulette with ``well_clearance`` each side;
    as deep as the grapes, ``LOOSE_ROW`` and the river (or the roulette).
    Neighbouring grapes share one wall; every grape's ring crosses the outer
    wall and the wall over the grapes (``inner_wall`` and a half thick), so no
    two walls only touch (a touch leaves the mesh open).
    """
    grape_radius = CANAL_SIDE + pocket_clearance
    edge = grape_radius + inner_wall / 2  # a grape's center from the outer wall
    pitch = 2 * grape_radius + inner_wall
    roulette = DEFAULT_ROULETTE_DIAMETER + 2 * well_clearance
    grapes_y = 2 * edge + (GRAPE_ROWS - 1) * pitch + inner_wall  # to the top of the wall over them
    width = max(2 * edge + (GRAPE_COLUMNS - 1) * pitch,
                river_length + inner_wall + MIN_SIDE_COLUMN, roulette)
    depth = max(grapes_y + LOOSE_ROW + inner_wall + river_width, roulette)
    x0, y0, x1, y1 = -width / 2, -depth / 2, width / 2, depth / 2

    def rect(xa: float, ya: float, xb: float, yb: float) -> Rect:
        return ((xa + xb) / 2, (ya + yb) / 2, xb - xa, yb - ya)

    grapes = tuple(
        (x0 + edge + c * pitch, y0 + edge + r * pitch)
        for r in range(GRAPE_ROWS) for c in range(GRAPE_COLUMNS)
    )
    river_y = y1 - river_width  # the river pocket's south side
    river_x = x0 + river_length  # its east side
    row_y0, row_y1 = y0 + grapes_y, river_y - inner_wall
    walls = [
        rect(x0, row_y0 - 1.5 * inner_wall, x1, row_y0),  # over the grapes
        rect(x0, row_y1, x1, river_y),  # the river's south side
        rect(river_x, river_y, river_x + inner_wall, y1),  # the river's east side
    ]
    compartments: dict[str, Rect] = {}
    x = x0
    for i, (_, length) in enumerate(LOOSE_ROW_SPLIT):
        end = x1 if length is None else x + length
        compartments[f"row.{i}"] = rect(x, row_y0, end, row_y1)
        if length is not None:
            walls.append(rect(end, row_y0, end + inner_wall, row_y1))
            x = end + inner_wall
    side_x = river_x + inner_wall
    n = len(SIDE_COLUMN)
    step = (river_width - (n - 1) * inner_wall) / n
    for i in range(n):
        top = y1 - i * (step + inner_wall)
        compartments[f"side.{i}"] = rect(side_x, top - step, x1, top)
        if i < n - 1:
            walls.append(rect(side_x, top - step - inner_wall, x1, top - step))

    return BoxLayout(
        size=(width + 2 * wall, depth + 2 * wall),
        inner=(width, depth),
        river=rect(x0, river_y, river_x, y1),
        grapes=grapes,
        grape_radius=grape_radius,
        walls=tuple(walls),
        compartments=compartments,
        wall=wall,
        inner_wall=inner_wall,
    )


def lid_size(layout: BoxLayout, lid_fit: float = DEFAULT_LID_FIT) -> tuple[float, float]:
    """The lid's ``(x, y)`` extent in mm: the base's, grown by the fit and the skirt's wall."""
    grow = 2 * (lid_fit + layout.wall)
    return layout.size[0] + grow, layout.size[1] + grow
