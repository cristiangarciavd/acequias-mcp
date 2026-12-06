"""The score track and its markers (#270), as printed.

``score_track_segment(index)`` is segment ``index`` (0 to 8) of the track from -20 to 60:
a flat bar ``SEGMENT_LENGTH`` x ``SEGMENT_WIDTH`` x ``SEGMENT_THICKNESS`` mm lying on
``z = 0``, centered at ``x = y = 0``, with one owner-peg hole per space (the hole row in the
middle). Under each hole row a number is engraved on every multiple of 5 (0 larger, with a
ring round its hole) and a dot on every other space; above it, at the left end the segment's
letter and at the right end the next segment's letter, so the ends are marked and a segment
joins the one named at its right end. ``score_marker()`` is a player's marker: the owner
peg's peg on a ``MARKER_CAP_DIAMETER`` x ``MARKER_CAP_HEIGHT`` cap, printed cap down (its
color is the player's). Sizes are in ``acequias.cad.score_track_dims`` (no CAD).
"""

from __future__ import annotations

from build123d import Pos, Solid, extrude

from acequias.cad.channel import HOLE_DEPTH, owner_token
from acequias.cad.score_track_dims import (
    ENGRAVE_DEPTH,
    HOLE_DIAMETER,
    LETTER_SIZE,
    LETTERS,
    MARKER_CAP_DIAMETER,
    MARKER_CAP_HEIGHT,
    NUMBER_SIZE,
    SEGMENT_COUNT,
    SEGMENT_LENGTH,
    SEGMENT_THICKNESS,
    SEGMENT_WIDTH,
    ZERO_SIZE,
    hole_x,
    segment_scores,
)
from acequias.cad.text import text_faces

HOLE_ROW_Y = 0.0
NUMBER_ROW_Y = -4.7
LETTER_ROW_Y = 4.7


def _engrave(text: str, size: float, x: float, y: float) -> Solid:
    cut = None
    for face in text_faces(text, size):
        piece = extrude(Pos(x, y, SEGMENT_THICKNESS - ENGRAVE_DEPTH) * face, ENGRAVE_DEPTH + 0.1)
        cut = piece if cut is None else cut + piece
    return cut


def score_track_segment(index: int) -> Solid:
    """Segment ``index`` (from 0) of the track, as it prints (top face up)."""
    if not 0 <= index < SEGMENT_COUNT:
        raise ValueError(f"index must be 0 to {SEGMENT_COUNT - 1}, got {index!r}")
    body = Solid.make_box(SEGMENT_LENGTH, SEGMENT_WIDTH, SEGMENT_THICKNESS).translate(
        (-SEGMENT_LENGTH / 2, -SEGMENT_WIDTH / 2, 0))
    cuts = []
    for k, score in enumerate(segment_scores(index)):
        x = hole_x(k) - SEGMENT_LENGTH / 2
        cuts.append(Solid.make_cylinder(HOLE_DIAMETER / 2, HOLE_DEPTH + 0.1).translate(
            (x, HOLE_ROW_Y, SEGMENT_THICKNESS - HOLE_DEPTH)))
        if score == 0:
            ring = (Solid.make_cylinder(2.85, ENGRAVE_DEPTH + 0.1)
                    - Solid.make_cylinder(2.45, ENGRAVE_DEPTH + 0.1))
            cuts.append(ring.translate((x, HOLE_ROW_Y, SEGMENT_THICKNESS - ENGRAVE_DEPTH)))
        if score % 5 == 0:
            cuts.append(_engrave(str(score), ZERO_SIZE if score == 0 else NUMBER_SIZE, x, NUMBER_ROW_Y))
        else:
            cuts.append(Solid.make_cylinder(0.6, ENGRAVE_DEPTH + 0.1).translate(
                (x, NUMBER_ROW_Y, SEGMENT_THICKNESS - ENGRAVE_DEPTH)))
    left = hole_x(0) - SEGMENT_LENGTH / 2
    right = hole_x(8) - SEGMENT_LENGTH / 2
    cuts.append(_engrave(LETTERS[index], LETTER_SIZE, left, LETTER_ROW_Y))
    if index + 1 < SEGMENT_COUNT:
        cuts.append(_engrave(LETTERS[index + 1] + ">", LETTER_SIZE, right - 0.5, LETTER_ROW_Y))
    for cut in cuts:
        body = body - cut
    solids = body.solids()
    if len(solids) != 1:
        raise RuntimeError(f"segment {index} came out as {len(solids)} solids, not 1")
    return solids[0]


def score_marker() -> Solid:
    """A player's marker: the owner peg's peg on a taller, narrower cap, cap down.

    The cap's underside (the face on the bed) has a track-size hole, so another marker's peg
    fits it: markers on the same space stack, up to ``PLAYERS`` high."""
    marker = owner_token(cap_diameter=MARKER_CAP_DIAMETER, cap_height=MARKER_CAP_HEIGHT)
    hole = Solid.make_cylinder(HOLE_DIAMETER / 2, HOLE_DEPTH)
    solids = (marker - hole).solids()
    if len(solids) != 1:
        raise RuntimeError(f"the marker came out as {len(solids)} solids, not 1")
    return solids[0]
