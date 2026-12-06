"""Score slider concepts (#275): per-player score trackers, without any CAD.

A tracker is a player aid that replaces the paper score track: a base in the player's color
and one or more sliders that stop on each score. Five concepts, each built for the ranges
that make sense (``RANGES``), are compared side by side by ``scripts/score_slider_plates.py``:

- ``u``: one captive rail bent in a U (two straight legs and a half circle)
- ``spiral``: one captive rail in an outward spiral (half circles on two centers)
- ``vina``: vine rows seen from above, one straight rib per block of 10; the slider straddles
  the rib and is lifted to the next row
- ``tens``: a short captive rail 0..10 and a row of owner-peg holes, 10 points per filled hole
  (negatives: a short row of holes worth -10 each)
- ``tens_units``: two short captive rails, tens and units, read as 10 x tens + units

Captive rails (``GrooveSpec``) run **inside** a groove: a slot through a lip, then a 45-degree
dovetail undercut, so the base prints without supports. The slider is a round pin (cap, neck,
conical foot) that turns freely, so it rides through bends of any radius over the groove's
half width. It goes in through a keyhole beyond the last score and a plug (crush ribs) closes
the keyhole: the closed start pocket and the plug stop both ends, the lip keeps it in when
tilted. The detent is gravity only: a nub under the foot drops into a dimple in the groove
floor at each score (the foot has ``LIFT_ROOM`` of play to climb out). The vine rows use the
other style, a saddle riding **on top** of a rib, because their slider must lift out.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

# --- Print ------------------------------------------------------------------------

BED = 200.0
"""Every part must fit the bed on all axes (Bambu Lab A1 and the box's own limit)."""
MIN_WALL = 0.8
"""Two widths of the 0.4 mm nozzle."""

# --- Scores and marks -------------------------------------------------------------------

RANGES = ((0, 50), (-20, 50), (-20, 60))
"""Ranges compared: positives only (debt kept as debt tokens), and two full ranges."""
PITCH = 4.0
"""mm between two scores along a rail: a dot each, a number on multiples of 5."""
TENS_PITCH = 11.0
"""mm between two tens on the tens rail of ``tens_units`` (every one has a number)."""
NUMBER_SIZE = 6.0
"""Font size in mm of the numbers: digits come out about 4.3 mm tall (a test checks >= 4)."""
MIN_DIGIT_HEIGHT = 4.0
ENGRAVE_DEPTH = 0.5
"""Depth in mm of the numbers and dots (2-3 layers)."""
DOT_RADIUS = 0.6
"""Dot on every score that is not a multiple of 5."""
BIG_DOT_RADIUS = 1.0
"""Dot on the multiples of 5, under the number."""
DOT_OFFSET = 5.3
"""mm from the rail's center line to the dots: clear of the slider's cap and of the undercut."""
NUMBER_GAP = 0.8
"""mm between the dot row and the numbers."""
EDGE = 1.5
"""mm of base outside every feature."""
CORNER = 3.0
"""Corner radius in mm of the rectangular bases."""

# --- Captive groove and its pin slider --------------------------------------------


@dataclass(frozen=True)
class GrooveSpec:
    """The groove's cross-section and its slider, for one sliding clearance per side."""

    clearance: float = 0.3
    neck_radius: float = 1.8
    lip: float = 1.2
    dovetail: float = 1.6
    straight: float = 1.0
    floor: float = 1.2
    cap_radius: float = 4.0
    cap_height: float = 2.0
    cap_gap: float = 0.4
    nub_height: float = 0.5
    nub_base_radius: float = 0.9
    dimple_radius: float = 1.0
    dimple_depth: float = 0.4
    seat: float = 0.15
    plug_fit: float = 0.1
    rib_interference: float = 0.1

    @property
    def slot_half(self) -> float:
        return self.neck_radius + self.clearance

    @property
    def groove_half(self) -> float:
        """Half width of the groove at the bottom of the dovetail and below."""
        return self.slot_half + self.dovetail

    @property
    def depth(self) -> float:
        return self.lip + self.dovetail + self.straight

    @property
    def thickness(self) -> float:
        """The base's thickness under a groove."""
        return self.depth + self.floor

    @property
    def foot_radius(self) -> float:
        return self.groove_half - self.clearance - 0.1

    @property
    def foot_band(self) -> float:
        """Height of the foot's straight band, under its 45-degree cone."""
        return 0.4

    @property
    def keyhole_radius(self) -> float:
        return self.foot_radius + self.clearance

    @property
    def plug_radius(self) -> float:
        return self.keyhole_radius - self.plug_fit

    @property
    def end_extension(self) -> float:
        """Rail beyond the last score to the keyhole's center: the plug stops the slider there."""
        return self.foot_radius + self.plug_radius + 0.2

    @property
    def lift_room(self) -> float:
        """How far the seated slider can rise before its cone meets the dovetail."""
        cone_top_depth = self.depth - self.seat - self.foot_band - (self.foot_radius - self.neck_radius)
        # The cone and the dovetail are both 45 degrees: the horizontal gap is the vertical room.
        dovetail_half = self.slot_half + (cone_top_depth - self.lip)
        return dovetail_half - self.neck_radius

    @property
    def tracker_height(self) -> float:
        """Base plus the slider's cap over it."""
        return self.thickness + self.cap_gap + self.cap_height


GROOVE = GrooveSpec()
LIFT_NEEDED = GROOVE.nub_height - GROOVE.seat
"""How high the nub lifts the slider between two dimples."""
COUPON_CLEARANCES = (0.2, 0.3, 0.4)
"""The test coupon's three clearances per side (print it first)."""


def marks_band(spec: GrooveSpec = GROOVE) -> float:
    """mm from a rail's center line to the outer edge of its numbers."""
    return DOT_OFFSET + BIG_DOT_RADIUS + NUMBER_GAP + digit_height()


def digit_height() -> float:
    """Digit height in mm at ``NUMBER_SIZE`` (Atkinson Hyperlegible Bold: 0.70 em)."""
    return round(0.7 * NUMBER_SIZE, 2)


# --- Vine rows: rib and saddle ------------------------------------------------------

PLATE = 2.0
"""The vine rows' plate under the ribs."""
RIB_WIDTH, RIB_HEIGHT = 4.0, 3.0
SADDLE_CLEARANCE = 0.3
SADDLE_WALL = 1.6
SADDLE_TOP = 2.0
SADDLE_LENGTH = 8.0
ROW_PITCH = 16.0
"""Between two vine rows: the lower row's numbers, then the upper saddle's half width."""
ROW_SPAN = 10
"""Scores per row step (a row shows 11 scores: its block of 10 and the next row's first)."""


def saddle_width() -> float:
    return RIB_WIDTH + 2 * (SADDLE_CLEARANCE + SADDLE_WALL)


# --- Tens counter -----------------------------------------------------------------

PEG_HOLE_DIAMETER = 4.3
"""The owner peg's hole (``channel.CANAL_HOLE_DIAMETER``)."""
PEG_HOLE_DEPTH = 2.0
PEG_PITCH = 12.0

# --- Paths -----------------------------------------------------------------------


@dataclass(frozen=True)
class Seg:
    """A straight (``arc_r == 0``) or circular piece of a rail's center line."""

    x: float
    y: float
    heading: float = 0.0
    length: float = 0.0
    cx: float = 0.0
    cy: float = 0.0
    arc_r: float = 0.0
    a0: float = 0.0
    sweep: float = 0.0

    @property
    def size(self) -> float:
        return abs(self.sweep) * self.arc_r if self.arc_r else self.length

    def at(self, t: float) -> tuple[float, float, float]:
        """``(x, y, heading)`` at distance ``t`` along the piece."""
        if not self.arc_r:
            return (self.x + t * math.cos(self.heading), self.y + t * math.sin(self.heading),
                    self.heading)
        sign = 1 if self.sweep > 0 else -1
        a = self.a0 + sign * t / self.arc_r
        return (self.cx + self.arc_r * math.cos(a), self.cy + self.arc_r * math.sin(a),
                a + sign * math.pi / 2)


def line(x: float, y: float, heading: float, length: float) -> Seg:
    return Seg(x, y, heading=heading, length=length)


def arc(cx: float, cy: float, r: float, a0: float, sweep: float) -> Seg:
    return Seg(cx + r * math.cos(a0), cy + r * math.sin(a0), cx=cx, cy=cy, arc_r=r, a0=a0,
               sweep=sweep)


@dataclass(frozen=True)
class Rail:
    """A captive rail: its center line, its scores (one every ``pitch`` from the start) and
    the side its marks are on (``+1`` right of travel, ``-1`` left)."""

    segs: tuple[Seg, ...]
    values: tuple[int, ...]
    pitch: float = PITCH
    side: int = 1
    every_number: bool = False

    @property
    def length(self) -> float:
        return sum(s.size for s in self.segs)

    def at(self, d: float) -> tuple[float, float, float]:
        for s in self.segs:
            if d <= s.size + 1e-9:
                return s.at(d)
            d -= s.size
        raise ValueError("past the end of the rail")

    def positions(self) -> list[tuple[int, float, float, float]]:
        """``(value, x, y, heading)`` of every score."""
        return [(v, *self.at(i * self.pitch)) for i, v in enumerate(self.values)]

    def end(self) -> tuple[float, float, float]:
        return self.at(self.length)

    def numbered(self, value: int) -> bool:
        return self.every_number or value % 5 == 0


def right_normal(heading: float) -> tuple[float, float]:
    return math.sin(heading), -math.cos(heading)


def rail_length_needed(values: int, pitch: float = PITCH, spec: GrooveSpec = GROOVE) -> float:
    return (values - 1) * pitch + spec.end_extension


# --- Concepts -------------------------------------------------------------------


@dataclass
class Concept:
    """One tracker: what the CAD builds and the README explains."""

    key: str
    lo: int
    hi: int
    rails: list[Rail] = field(default_factory=list)
    ribs: list[tuple[float, float, float, tuple[int, ...]]] = field(default_factory=list)
    """Vine rows: ``(x0, x1, y, values)``, scores from ``x0 + SADDLE_LENGTH / 2``."""
    holes: list[tuple[float, float, str]] = field(default_factory=list)
    """Peg holes ``(x, y, label)``."""
    round_base: bool = False

    @property
    def name(self) -> str:
        return f"{CONCEPT_NAMES[self.key]} {self.lo}..{self.hi}"

    @property
    def slug(self) -> str:
        return f"{self.key.replace('_', '-')}_{self.lo}_{self.hi}".replace("-", "m", 1) \
            if False else f"{self.key.replace('_', '-')}-{self.lo}-{self.hi}".replace("--", "-m")


CONCEPT_NAMES = {"u": "U rail", "spiral": "Spiral rail", "vina": "Vine rows",
                 "tens": "Tens counter", "tens_units": "Tens + units", "coupon": "Clearance coupon"}


def u_concept(lo: int, hi: int, spec: GrooveSpec = GROOVE) -> Concept:
    """Bottom leg east, a half circle north, top leg west back to the start's ``x``; marks outside."""
    n = hi - lo + 1
    r = spec.groove_half + spec.lip / 2  # lane = 2r: groove, a lip-thick wall, groove
    leg = (rail_length_needed(n, spec=spec) - math.pi * r) / 2
    segs = (line(0, 0, 0, leg), arc(leg, r, r, -math.pi / 2, math.pi), line(leg, 2 * r, math.pi, leg))
    return Concept("u", lo, hi, rails=[Rail(segs, tuple(range(lo, hi + 1)))])


SPIRAL_START = 4.5
"""Radius in mm of the spiral's first half circle (over the groove's half width)."""
SPIRAL_LANE = 16.0
"""mm between two turns: groove, the marks and a wall."""


def spiral_concept(lo: int, hi: int, spec: GrooveSpec = GROOVE) -> Concept:
    """Half circles alternately on (0, 0) and (-lane/2, 0), each lane/2 wider: an outward spiral
    with a constant lane, turning counterclockwise, marks outside."""
    need = rail_length_needed(hi - lo + 1, spec=spec)
    segs, k, total = [], 0, 0.0
    while total < need - 1e-9:
        r = SPIRAL_START + k * SPIRAL_LANE / 2
        cx, a0 = (0.0, math.pi) if k % 2 == 0 else (-SPIRAL_LANE / 2, 0.0)
        sweep = min(math.pi, (need - total) / r)
        segs.append(arc(cx, 0.0, r, a0, sweep))
        total += sweep * r
        k += 1
    return Concept("spiral", lo, hi, rails=[Rail(tuple(segs), tuple(range(lo, hi + 1)))],
                   round_base=True)


def vina_concept(lo: int, hi: int) -> Concept:
    """One rib per block of 10, lowest block at the bottom, scores west to east."""
    ribs = []
    for row, start in enumerate(range(lo, hi, ROW_SPAN)):
        values = tuple(range(start, start + ROW_SPAN + 1))
        x0 = -SADDLE_LENGTH / 2 - 1.0
        x1 = ROW_SPAN * PITCH + SADDLE_LENGTH / 2 + 1.0
        ribs.append((x0, x1, row * ROW_PITCH, values))
    return Concept("vina", lo, hi, ribs=ribs)


def tens_concept(lo: int, hi: int, spec: GrooveSpec = GROOVE) -> Concept:
    """A units rail 0..10 east, marks south; peg holes north of it: ``-10`` each west, then
    ``+10`` each, labels over them."""
    n = 11
    rail = Rail((line(0, 0, 0, rail_length_needed(n, spec=spec)),), tuple(range(0, n)))
    neg, pos = -lo // 10, hi // 10
    y = spec.groove_half + MIN_WALL + PEG_HOLE_DIAMETER / 2 + 0.7
    width = (neg + pos - 1) * PEG_PITCH + (4.0 if neg else 0.0)
    x = rail.length / 2 - width / 2
    holes = []
    for k in range(neg, 0, -1):
        holes.append((x, y, f"-{10 * k}"))
        x += PEG_PITCH
    if neg:
        x += 4.0
    for k in range(1, pos + 1):
        holes.append((x, y, str(10 * k)))
        x += PEG_PITCH
    return Concept("tens", lo, hi, rails=[rail], holes=holes)


def tens_units_concept(lo: int, hi: int, spec: GrooveSpec = GROOVE) -> Concept:
    """Units 0..9 east along ``y = 0`` (marks south), tens north of it (marks north)."""
    lane = 2 * spec.groove_half + spec.lip
    units = Rail((line(0, 0, 0, rail_length_needed(10, spec=spec)),), tuple(range(10)))
    tens_values = tuple(range(lo, hi + 1, 10))
    tens = Rail((line(0, lane, 0, rail_length_needed(len(tens_values), TENS_PITCH, spec)),),
                tens_values, pitch=TENS_PITCH, side=-1, every_number=True)
    return Concept("tens_units", lo, hi, rails=[units, tens])


BUILDERS = {"u": u_concept, "spiral": spiral_concept, "vina": vina_concept,
            "tens": tens_concept, "tens_units": tens_units_concept}


def concepts() -> list[Concept]:
    """Every concept in every range of ``RANGES``."""
    return [BUILDERS[key](lo, hi) for key in BUILDERS for lo, hi in RANGES]


def covers(c: Concept) -> list[int]:
    """Every total the concept can show, sorted (with one marker per rail / row / hole)."""
    if c.key in ("u", "spiral"):
        return list(c.rails[0].values)
    if c.key == "vina":
        return sorted({v for *_, values in c.ribs for v in values})
    if c.key == "tens":
        neg = sum(1 for *_, label in c.holes if label.startswith("-"))
        pos = len(c.holes) - neg
        return sorted({10 * (p - q) + u for p in range(pos + 1) for q in range(neg + 1)
                       for u in c.rails[0].values})
    units, tens = c.rails
    return sorted({t + u for t in tens.values for u in units.values})


# --- Storage on the roulette's deck --------------------------------------------------

DECK_RADIUS = 80.0 - 1.0
"""The roulette's deck (Ø160) less 1 mm from its rim."""
POINTER_HALF = 37.0 / 2 + 1.0
"""Half the pointer's bar plus 1 mm."""
BOX_B_BAG = 30.0
"""Box B keeps the debt tokens' and floodgates' bag on the deck east of the pointer."""
CURRENT_FREE = 51.5 - 1.6 - 35.0 - 4.0
"""Height in mm over the deck in the current box (10.9): base 51.5 inside, QR plates 1.6 under
the lid, roulette on the 35 mm walls, deck 4 mm up. Assumes the #270 segments are not there."""
BOX_B_FREE = 39.9 - 20.0 - 4.0
"""Height in mm over the deck in Box B (15.9); over 9.9 it uses the bags' spare height."""
HEADROOM = 1.0


def strip_count(w: float, h: float, x_in: float, x_out: float, gap: float = 1.0) -> int:
    """How many ``w`` x ``h`` rectangles fit on the deck between ``x_in`` and ``x_out`` from its
    center line, in strips ``w`` wide (``h`` along the pointer)."""
    count, x = 0, x_in
    while x + w <= x_out + 1e-9:
        outer = x + w
        chord = 2 * math.sqrt(max(DECK_RADIUS ** 2 - outer ** 2, 0.0))
        count += max(0, int((chord + gap) // (h + gap)))
        x = outer + gap
    return count


def deck_count(w: float, h: float, height: float, box: str) -> int:
    """Trackers (outline ``w`` x ``h``, ``height`` tall) that lie on the roulette's deck in
    ``box`` (``"current"`` or ``"box_b"``), either way round, in as many layers as fit."""
    free = (CURRENT_FREE if box == "current" else BOX_B_FREE) - HEADROOM
    layers = int(free // height)
    if box == "current":
        sides = [(POINTER_HALF, DECK_RADIUS)] * 2
    else:
        sides = [(POINTER_HALF, DECK_RADIUS), (POINTER_HALF + BOX_B_BAG + 1.0, DECK_RADIUS)]
    per_layer = max(sum(strip_count(a, b, *s) for s in sides) for a, b in ((w, h), (h, w)))
    return per_layer * layers
