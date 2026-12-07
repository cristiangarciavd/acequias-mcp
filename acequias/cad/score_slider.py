"""Score slider concepts (#275), as printed. Sizes and layouts: ``score_slider_dims`` (no CAD).

``tracker_parts(concept)`` gives every printed part of one player's tracker, each lying on
``z = 0`` as it prints: ``base`` (grooves or ribs, dots, numbers, peg holes engraved on top),
and per captive rail a ``slider`` (printed cap down) and a ``plug`` (printed upright) that
closes the rail's keyhole once the slider is in; the vine rows get one ``saddle`` (printed top
down) instead, and the tens counter its owner pegs. ``coupon_parts(clearance)`` is a short rail
to test the sliding fit first. ``slider_in_use(spec, x, y)`` places a slider seated at a score,
to check it against the base.

Needs the optional ``cad`` extra (``uv sync --extra cad``).
"""

from __future__ import annotations

import math

from build123d import (
    Axis,
    Face,
    Pos,
    RectangleRounded,
    Rot,
    Solid,
    Wire,
    extrude,
)

from acequias.cad.channel import owner_token
from acequias.cad.score_slider_dims import (
    BIG_DOT_RADIUS,
    CORNER,
    DOT_OFFSET,
    DOT_RADIUS,
    EDGE,
    ENGRAVE_DEPTH,
    GROOVE,
    MIN_WALL,
    NUMBER_GAP,
    NUMBER_SIZE,
    PEG_HOLE_DEPTH,
    PEG_HOLE_DIAMETER,
    PITCH,
    PLATE,
    RIB_HEIGHT,
    RIB_WIDTH,
    SADDLE_CLEARANCE,
    SADDLE_LENGTH,
    SADDLE_TOP,
    Concept,
    GrooveSpec,
    Rail,
    line,
    right_normal,
    saddle_width,
)
from acequias.cad.text import text_faces

_OVER = 0.1


def _single(shape, what: str) -> Solid:
    solids = shape.solids()
    if len(solids) != 1:
        raise RuntimeError(f"{what} came out as {len(solids)} solids, not 1")
    return solids[0]


# --- Grooves ------------------------------------------------------------------------


def _profile(spec: GrooveSpec, top: float) -> list[tuple[float, float]]:
    """The groove's cross-section ``(n, z)``: slot, 45-degree dovetail, straight sides."""
    s, g = spec.slot_half, spec.groove_half
    z_lip, z_dove, z_floor = top - spec.lip, top - spec.lip - spec.dovetail, top - spec.depth
    return [(-s, top + _OVER), (s, top + _OVER), (s, z_lip), (g, z_dove), (g, z_floor),
            (-g, z_floor), (-g, z_dove), (-s, z_lip)]


def _end_pocket(spec: GrooveSpec, top: float, x: float, y: float) -> Solid:
    """The groove's cross-section turned round a vertical axis: the round end of a rail."""
    g, s = spec.groove_half, spec.slot_half
    z = top - spec.depth
    body = Solid.make_cylinder(g, spec.straight).translate((0, 0, z))
    body = body + Solid.make_cone(g, s, spec.dovetail).translate((0, 0, z + spec.straight))
    body = body + Solid.make_cylinder(s, spec.lip + _OVER).translate((0, 0, top - spec.lip))
    return body.translate((x, y, 0))


def groove_cutters(rail: Rail, spec: GrooveSpec, top: float) -> list[Solid]:
    """Every solid to cut for ``rail``: the groove, its closed start, its keyhole, the dimples."""
    cuts = []
    prof = _profile(spec, top)
    for seg in rail.segs:
        if not seg.arc_r:
            nx, ny = -math.sin(seg.heading), math.cos(seg.heading)
            pts = [(seg.x + n * nx, seg.y + n * ny, z) for n, z in prof]
            face = Face(Wire.make_polygon(pts, close=True))
            d = (seg.length * math.cos(seg.heading), seg.length * math.sin(seg.heading), 0)
            cuts.append(Solid.extrude(face, d))
        else:
            start = seg.a0 if seg.sweep > 0 else seg.a0 + seg.sweep
            face = Face(Wire.make_polygon([(seg.arc_r + n, 0, z) for n, z in prof], close=True))
            ring = Solid.revolve(face, math.degrees(abs(seg.sweep)), Axis.Z)
            cuts.append(ring.rotate(Axis.Z, math.degrees(start)).translate((seg.cx, seg.cy, 0)))
    x0, y0, _ = rail.at(0)
    cuts.append(_end_pocket(spec, top, x0, y0))
    xe, ye, _ = rail.end()
    cuts.append(Solid.make_cylinder(spec.keyhole_radius, spec.depth + _OVER).translate(
        (xe, ye, top - spec.depth)))
    floor = top - spec.depth
    for _, x, y, _ in rail.positions():
        cuts.append(Solid.make_cone(0.05, spec.dimple_radius, spec.dimple_depth + _OVER).translate(
            (x, y, floor - spec.dimple_depth)))
    return cuts


# --- Marks ------------------------------------------------------------------------


def _text_cut(text: str, x: float, y: float, angle: float, top: float) -> list[Solid]:
    out = []
    for face in text_faces(text, NUMBER_SIZE):
        placed = Pos(x, y, top - ENGRAVE_DEPTH) * (Rot(0, 0, angle) * face)
        out.append(extrude(placed, ENGRAVE_DEPTH + _OVER))
    return out


def _readable(heading: float) -> float:
    """The text angle in degrees along ``heading``, turned so it never reads upside down."""
    a = math.degrees(heading) % 360
    return a - 180 if 90 < a <= 270 else a


def text_height() -> float:
    """Height in mm of the digits as engraved (the tallest of 0 to 9)."""
    from build123d import Compound

    return max(Compound(text_faces(d, NUMBER_SIZE)).bounding_box().size.Y for d in "0123456789")


def mark_cutters(positions, side: int, numbered, top: float) -> list[Solid]:
    """A dot beside every score and a number outside it on the numbered ones.

    ``positions`` are ``(value, x, y, heading)``; the marks go on ``side`` (+1 right of travel).
    """
    h = text_height()
    cuts = []
    for value, x, y, heading in positions:
        rx, ry = right_normal(heading)
        nx, ny = side * rx, side * ry
        big = numbered(value)
        r = BIG_DOT_RADIUS if big else DOT_RADIUS
        cuts.append(Solid.make_cylinder(r, ENGRAVE_DEPTH + _OVER).translate(
            (x + DOT_OFFSET * nx, y + DOT_OFFSET * ny, top - ENGRAVE_DEPTH)))
        if big:
            off = DOT_OFFSET + BIG_DOT_RADIUS + NUMBER_GAP + h / 2
            cuts += _text_cut(str(value), x + off * nx, y + off * ny, _readable(heading), top)
    return cuts


def _number_reach() -> float:
    return DOT_OFFSET + BIG_DOT_RADIUS + NUMBER_GAP + text_height()


# --- Outline ------------------------------------------------------------------------


def _rail_points(rail: Rail, spec: GrooveSpec) -> list[tuple[float, float]]:
    """Points the base must cover around ``rail``: the groove's walls and the marks."""
    pts = []
    inner = spec.groove_half + MIN_WALL + EDGE
    outer = _number_reach() + EDGE
    steps = max(2, int(rail.length))
    for i in range(steps + 1):
        x, y, h = rail.at(rail.length * i / steps)
        rx, ry = right_normal(h)
        rx, ry = rail.side * rx, rail.side * ry
        pts += [(x + outer * rx, y + outer * ry), (x - inner * rx, y - inner * ry)]
    for x, y, _ in (rail.at(0), rail.end()):
        r = spec.keyhole_radius + MIN_WALL + EDGE
        pts += [(x + r * math.cos(a), y + r * math.sin(a)) for a in
                (k * math.pi / 8 for k in range(16))]
    # Numbers are long along the rail: cover their ends too.
    half = 7.0
    for _, x, y, h in rail.positions():
        rx, ry = right_normal(h)
        rx, ry = rail.side * rx, rail.side * ry
        tx, ty = math.cos(h), math.sin(h)
        for s in (-half, half):
            pts.append((x + outer * rx + s * tx, y + outer * ry + s * ty))
    return pts


def _base(pts, thickness: float, round_base: bool) -> tuple[Solid, tuple[float, float]]:
    """A slab over ``pts``: a rounded rectangle, or a disc; returns it and its center."""
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    if round_base:
        r = max(math.hypot(x - cx, y - cy) for x, y in pts)
        return Solid.make_cylinder(r, thickness).translate((cx, cy, 0)), (cx, cy)
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    slab = extrude(RectangleRounded(w, h, CORNER), thickness)
    return _single(slab, "base slab").translate((cx, cy, 0)), (cx, cy)


# --- Moving parts -------------------------------------------------------------------


def slider(spec: GrooveSpec = GROOVE) -> Solid:
    """The pin slider, cap down: cap, neck, 45-degree cone, a straight band, the detent nub."""
    cone_h = spec.foot_radius - spec.neck_radius
    cone_top_depth = spec.depth - spec.seat - spec.foot_band - cone_h
    neck = spec.cap_gap + cone_top_depth
    z = spec.cap_height
    body = Solid.make_cylinder(spec.cap_radius, z)
    body = body + Solid.make_cylinder(spec.neck_radius, neck + _OVER).translate((0, 0, z - _OVER / 2))
    z += neck
    body = body + Solid.make_cone(spec.neck_radius, spec.foot_radius, cone_h).translate((0, 0, z))
    z += cone_h
    body = body + Solid.make_cylinder(spec.foot_radius, spec.foot_band).translate((0, 0, z))
    z += spec.foot_band
    a, h = spec.nub_base_radius, spec.nub_height
    r = (a * a + h * h) / (2 * h)
    body = body + Solid.make_sphere(r).translate((0, 0, z + h - r))
    return _single(body, "the slider")


def slider_in_use(spec: GrooveSpec, x: float, y: float, top: float) -> Solid:
    """``slider(spec)`` turned cap up and seated at ``(x, y)`` on a base whose top is ``top``."""
    s = slider(spec).rotate(Axis.X, 180)
    return s.translate((x, y, top + spec.cap_gap + spec.cap_height))


def plug(spec: GrooveSpec = GROOVE) -> Solid:
    """The keyhole's plug, upright: the groove's full depth, three crush ribs round it."""
    h = spec.depth
    body = Solid.make_cylinder(spec.plug_radius, h)
    rib = 0.35
    at = spec.keyhole_radius + spec.rib_interference - rib
    for k in range(3):
        a = 2 * math.pi * k / 3
        body = body + Solid.make_cylinder(rib, h).translate((at * math.cos(a), at * math.sin(a), 0))
    return _single(body, "the plug")


def saddle() -> Solid:
    """The vine rows' slider, top down: a block with a channel over the rib and a nub in it."""
    w = saddle_width()
    walls = RIB_HEIGHT + GROOVE.seat - 0.5
    body = Solid.make_box(SADDLE_LENGTH, w, SADDLE_TOP + walls).translate(
        (-SADDLE_LENGTH / 2, -w / 2, 0))
    chan = RIB_WIDTH + 2 * SADDLE_CLEARANCE
    body = body - Solid.make_box(SADDLE_LENGTH + 1, chan, walls + 1).translate(
        (-SADDLE_LENGTH / 2 - 0.5, -chan / 2, SADDLE_TOP))
    a, h = GROOVE.nub_base_radius, GROOVE.nub_height
    r = (a * a + h * h) / (2 * h)
    body = body + Solid.make_sphere(r).translate((0, 0, SADDLE_TOP + h - r))
    return _single(body, "the saddle")


# --- Trackers -----------------------------------------------------------------------


def _grooved(concept: Concept, spec: GrooveSpec, extra_pts=(), extra_cuts=()) -> Solid:
    top = spec.thickness
    pts = [p for rail in concept.rails for p in _rail_points(rail, spec)] + list(extra_pts)
    body, _ = _base(pts, top, concept.round_base)
    cuts = list(extra_cuts)
    for rail in concept.rails:
        cuts += groove_cutters(rail, spec, top)
        cuts += mark_cutters(rail.positions(), rail.side, rail.numbered, top)
    return _single(body.cut(*cuts), f"{concept.name} base")


def _vina_base(concept: Concept) -> Solid:
    reach = _number_reach()
    pts = []
    for x0, x1, y, _ in concept.ribs:
        pts += [(x0 - 6.0 - EDGE, y - reach - EDGE), (x1 + 6.0 + EDGE, y + saddle_width() / 2 + EDGE)]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    pts = [(min(xs), min(ys)), (max(xs), max(ys))]
    body, _ = _base(pts, PLATE, False)
    cuts = []
    top = PLATE + RIB_HEIGHT
    for x0, x1, y, values in concept.ribs:
        body = body + Solid.make_box(x1 - x0, RIB_WIDTH, RIB_HEIGHT + _OVER).translate(
            (x0, y - RIB_WIDTH / 2, PLATE - _OVER))
        positions = [(v, i * PITCH, y, 0.0) for i, v in enumerate(values)]
        cuts += mark_cutters(positions, 1, lambda v: v % 5 == 0, PLATE)
        for _, x, _, _ in positions:
            cuts.append(Solid.make_cone(0.05, GROOVE.dimple_radius, GROOVE.dimple_depth + _OVER)
                        .translate((x, y, top - GROOVE.dimple_depth)))
    return _single(body.cut(*cuts), f"{concept.name} base")


def _tens_extras(concept: Concept, spec: GrooveSpec):
    top = spec.thickness
    r = PEG_HOLE_DIAMETER / 2
    h = text_height()
    pts, cuts = [], []
    for x, y, label in concept.holes:
        cuts.append(Solid.make_cylinder(r, PEG_HOLE_DEPTH + _OVER).translate((x, y, top - PEG_HOLE_DEPTH)))
        ly = y + r + NUMBER_GAP + h / 2
        cuts += _text_cut(label, x, ly, 0.0, top)
        pts += [(x - 7.0 - EDGE, y - r - EDGE), (x + 7.0 + EDGE, ly + h / 2 + EDGE)]
    return pts, cuts


def tracker_parts(concept: Concept, spec: GrooveSpec = GROOVE) -> dict[str, Solid]:
    """Every printed part of one player's tracker, keyed by name, each as it prints."""
    if concept.key == "vina":
        return {"base": _vina_base(concept), "saddle": saddle()}
    extra_pts, extra_cuts = _tens_extras(concept, spec) if concept.holes else ((), ())
    parts = {"base": _grooved(concept, spec, extra_pts, extra_cuts)}
    for i, _ in enumerate(concept.rails, 1):
        parts[f"slider-{i}"] = slider(spec)
        parts[f"plug-{i}"] = plug(spec)
    for k, _ in enumerate(concept.holes, 1):
        parts[f"peg-{k}"] = owner_token()
    return parts


def coupon_parts(clearance: float) -> dict[str, Solid]:
    """A four-score straight rail at ``clearance`` per side, its label engraved, slider, plug."""
    spec = GrooveSpec(clearance=clearance)
    rail = Rail((line(0, 0, 0, 3 * PITCH + spec.end_extension),), (0, 1, 2, 3))
    c = Concept("coupon", 0, 3, rails=[rail])
    top = spec.thickness
    label = f"{clearance:.1f}"
    h = text_height()
    pts = [(-8.0, spec.groove_half + 2 * NUMBER_GAP + h + EDGE)]
    cuts = _text_cut(label, rail.length / 2, spec.groove_half + NUMBER_GAP + h / 2 + 0.6, 0.0, top)
    base = _grooved(c, spec, pts, cuts)
    return {"base": base, "slider": slider(spec), "plug": plug(spec)}
