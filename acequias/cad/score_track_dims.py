"""The score track's sizes and where it lies in each box (#270), without any CAD.

The track runs from ``TRACK_MIN`` (-20) to ``TRACK_MAX`` (60): ``TRACK_SPACES`` (81)
spaces, one hole each, ``SPACE_PITCH`` apart. It is printed in ``SEGMENT_COUNT`` segments
of ``SEGMENT_SPACES`` spaces that join end to end (the pitch carries on across the joint),
so each is far under the 200 mm bed. Each player has one marker (``acequias.cad.score_track``):
the owner peg's peg on a taller, narrower cap.

Both boxes keep the assembled roulette (Ø160, deck 4 mm high, pointer a 37 mm bar over the
middle) flat in them with free room on the deck beside the pointer. The segments lie there,
``SEGMENTS_PER_LAYER`` side by side and the layers stacked: ``deck_layout()`` places them
and ``deck_checks()`` measures them against the roulette's circle and the pointer's bar.
"""

from __future__ import annotations

import math

from acequias.cad.channel import CANAL_HOLE_DIAMETER, HOLE_DEPTH
from acequias.cad.roulette_dims import DEFAULT_ROULETTE_DIAMETER

TRACK_MIN, TRACK_MAX = -20, 60
"""The lowest and highest score the track shows."""
TRACK_SPACES = TRACK_MAX - TRACK_MIN + 1
"""Spaces on the track (81)."""
SEGMENT_SPACES = 9
"""Spaces per segment."""
SEGMENT_COUNT = TRACK_SPACES // SEGMENT_SPACES
"""Segments (9); a test checks that they cover the track exactly."""
SPACE_PITCH = 6.0
"""Distance in mm between two holes (the marker's cap is narrower, so neighbours both fit)."""
SEGMENT_WIDTH = 14.0
"""Width in mm of a segment: the hole row in the middle, the numbers below it, the letter above."""
HOLE_DIAMETER = CANAL_HOLE_DIAMETER
"""Hole across in mm: the canal's owner-peg hole (4.3), so the marker is the owner peg's peg."""
FLOOR = 0.8
"""Plastic in mm under a hole (``MIN_WALL``)."""
SEGMENT_THICKNESS = HOLE_DEPTH + FLOOR
"""Thickness in mm of a segment (2.8)."""
SEGMENT_LENGTH = SEGMENT_SPACES * SPACE_PITCH
"""Length in mm of a segment (54); the first hole is half a pitch from its left end."""
EDGE_WALL = (SPACE_PITCH - HOLE_DIAMETER) / 2
"""Plastic in mm between a hole and the end of its segment (0.85, over ``MIN_WALL``)."""
MARKER_CAP_DIAMETER = 5.9
"""Cap across in mm: under ``SPACE_PITCH``, so markers on neighbouring scores both sit."""
MARKER_CAP_HEIGHT = 3.0
"""Cap height in mm (easy to grip, taller than the owner peg's 1.2)."""
ENGRAVE_DEPTH = 0.4
"""Depth in mm of the numbers, dots, rings and letters."""
NUMBER_SIZE = 3.4
"""Font size in mm of the numbers on multiples of 5 (0 is ``ZERO_SIZE``)."""
ZERO_SIZE = 4.6
LETTER_SIZE = 3.0
"""Font size in mm of the segment letters at both ends (A to I)."""
PLAYERS = 5
STACK_HEIGHT = PLAYERS * MARKER_CAP_HEIGHT
"""Height in mm over the track of 5 stacked markers: each cap holds the next one's peg in a
track-size hole (``HOLE_DEPTH`` deep under its cap), so markers on one space stack. In play only;
the markers are stored loose in a bag, not on the track."""
"""One marker per player."""

LETTERS = "ABCDEFGHI"


def segment_scores(index: int) -> list[int]:
    """The scores of segment ``index`` (from 0), left to right."""
    first = TRACK_MIN + index * SEGMENT_SPACES
    return list(range(first, first + SEGMENT_SPACES))


def hole_x(k: int) -> float:
    """``x`` in mm of the ``k``-th hole of a segment (from 0) from the segment's left end."""
    return (k + 0.5) * SPACE_PITCH


# --- Where they lie in the boxes ------------------------------------------------

POINTER_WIDTH = 37.0
"""The pointer's bar across the roulette's middle (the cluster style, the widest), in mm."""
DECK_CLEARANCE = 1.0
"""Gap in mm kept from the roulette's rim and from the pointer's bar."""
SEGMENTS_PER_LAYER = 3
"""Segments side by side on one layer, along the pointer's west side."""
LAYER_PITCH = SEGMENT_WIDTH + 1.0
ROULETTE_DECK = 4.0
"""Height in mm of the roulette's rim and pockets over its bottom (``roulette_dims``)."""
POINTER_TOP = 13.9
"""Height in mm of the assembled roulette (the pointer's hub, ``DEFAULT_ROULETTE_HEIGHT``)."""

Rect = tuple[float, float, float, float]


def deck_layout() -> list[tuple[Rect, int]]:
    """Each segment as ``((x0, y0, x1, y1), layer)`` in mm, in the roulette's frame (center 0, 0;
    pointer north, so the bar is ``|x| < POINTER_WIDTH / 2``), layer from 0 on the deck.

    The segments lie along ``x`` west of the pointer's bar, flush against it, in rows of
    ``SEGMENTS_PER_LAYER`` centered on ``y = 0``.
    """
    x1 = -(POINTER_WIDTH / 2 + DECK_CLEARANCE)
    out = []
    for i in range(SEGMENT_COUNT):
        layer, row = divmod(i, SEGMENTS_PER_LAYER)
        yc = (row - (SEGMENTS_PER_LAYER - 1) / 2) * LAYER_PITCH
        out.append(((x1 - SEGMENT_LENGTH, yc - SEGMENT_WIDTH / 2, x1, yc + SEGMENT_WIDTH / 2), layer))
    return out


def deck_checks() -> dict[str, float]:
    """Measured fit of ``deck_layout()``: the least gap in mm from a segment's corner to the
    roulette's rim (``rim_gap``), the stack's height over the deck (``stack``) and the room
    left under the pointer's top (``under_pointer``)."""
    radius = DEFAULT_ROULETTE_DIAMETER / 2
    layout = deck_layout()
    gap = min(radius - math.hypot(x, y) for (x0, y0, x1, y1), _ in layout
              for x in (x0, x1) for y in (y0, y1))
    layers = max(layer for _, layer in layout) + 1
    stack = layers * SEGMENT_THICKNESS
    return {"rim_gap": gap, "layers": layers, "stack": stack,
            "under_pointer": POINTER_TOP - ROULETTE_DECK - stack}


BOX_B_INSIDE = 39.9
"""Box B's inner height in mm (``box_b.DEFAULT_DEPTH_B``); the roulette's bottom is 20 mm up."""
BOX_B_ROULETTE_BOTTOM = 20.0
CURRENT_INSIDE = 51.5
"""The current box's inner height (``box_dims.DEFAULT_DEPTH``): the roulette's bottom is at the
35 mm walls, and the two QR plates (1.6 mm) hang from the lid."""
CURRENT_ROULETTE_BOTTOM = 35.0
QR_PLATE_UNDER_LID = 1.6


def box_headroom() -> dict[str, float]:
    """Free height in mm over the stack, in each box, west of the pointer's bar."""
    stack = deck_checks()["stack"]
    return {
        "box_b": BOX_B_INSIDE - (BOX_B_ROULETTE_BOTTOM + ROULETTE_DECK + stack),
        "current": CURRENT_INSIDE - QR_PLATE_UNDER_LID - (CURRENT_ROULETTE_BOTTOM + ROULETTE_DECK + stack),
    }


