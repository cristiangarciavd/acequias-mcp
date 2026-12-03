"""Lifters for the box base's pockets (#261): CAD, fit and clearance checks.

Sizes and placement live in ``acequias.cad.lifter_dims`` (no CAD). Each
builder gives the lifter as it rests in the printed base, in the base's frame
(``acequias.cad.box``: centered, bottom of the base on ``z = 0``), so checks
can set it against ``box_base()``; ``as_printed()`` moves it to the bed
(centered, bottom on ``z = 0``). Every lifter prints floor down, no supports.

Needs the optional ``cad`` extra (``uv sync --extra cad``).
"""

from __future__ import annotations

import math

from build123d import Circle, Polygon, Pos, Rectangle, Rot, Solid, extrude

from acequias.cad.box import FitRow, _loose_group, piece_boxes
from acequias.cad.box_dims import (
    COMPARTMENTS,
    DEFAULT_FLOOR,
    DIE_GRAPE,
    LOOSE_FACTOR,
    BoxLayout,
    box_layout,
    per_stack,
)
from acequias.cad.lifter_dims import (
    DISC_THICKNESS,
    GRIP_RISE,
    SLIDE_CLEARANCE,
    WALL_TOP,
    GrapeLifter,
    RectLifter,
    disc_radius,
    grape_lifters,
    rect_lifters,
    strip_radii,
)
from acequias.cad.tokens import _single_solid

_OVERSHOOT = 1.0


def grape_lifter(lifter: GrapeLifter, layout: BoxLayout | None = None) -> Solid:
    """A grape lifter in the base: the disc on the pocket's floor and its strip up to ``lifter.top``."""
    layout = box_layout() if layout is None else layout
    inner, outer, half = strip_radii(layout)
    disc = extrude(Circle(disc_radius(layout)), DISC_THICKNESS)
    a, reach = math.radians(half), 2 * outer
    wedge = Polygon((0, 0), (reach * math.cos(a), -reach * math.sin(a)),
                    (reach * math.cos(a), reach * math.sin(a)), align=None)
    strip = extrude((Circle(outer) - Circle(inner)) & wedge, lifter.top)
    part = disc.fuse(strip).clean()
    placed = Pos(*lifter.center, DEFAULT_FLOOR) * Rot(0, 0, lifter.angle) * part
    return _single_solid(placed, lifter.name)


def rect_lifter(lifter: RectLifter) -> Solid:
    """A tray or L profile in the base: on the compartment's floor, flush with
    ``WALL_TOP``, with its grip (if any) rising ``GRIP_RISE`` more at ``lifter.tab``."""
    cx, cy, _, _ = lifter.rect
    w, h = lifter.size
    t = lifter.thickness
    if lifter.variant == "tray":
        body = extrude(Rectangle(w, h), WALL_TOP)
        body = body.cut(Pos(0, 0, lifter.floor) * extrude(Rectangle(w - 2 * t, h - 2 * t),
                                                           WALL_TOP + _OVERSHOOT))
    else:
        body = extrude(Rectangle(w, h), lifter.floor)
        sign = 1 if lifter.side in ("E", "N") else -1
        if lifter.side in ("E", "W"):
            upright = Pos(sign * (w - t) / 2, 0) * Rectangle(t, h)
        else:
            upright = Pos(0, sign * (h - t) / 2) * Rectangle(w, t)
        body = body.fuse(extrude(upright, WALL_TOP))
    body = Pos(cx, cy, DEFAULT_FLOOR) * body
    tab = lifter.tab_rect()
    if tab is not None:
        tx, ty, tw, th = tab
        body = body.fuse(Pos(tx, ty, DEFAULT_FLOOR + WALL_TOP) * extrude(Rectangle(tw, th), GRIP_RISE))
    return _single_solid(body.clean(), lifter.name)


def all_lifter_solids(layout: BoxLayout | None = None) -> dict[str, list[tuple[str, Solid]]]:
    """Every lifter, built in the base: ``"grape"``, ``"tray"`` and ``"L"``, each ``(name, solid)``."""
    layout = box_layout() if layout is None else layout
    out = {"grape": [(g.name, grape_lifter(g, layout)) for g in grape_lifters(layout)]}
    for variant in ("tray", "L"):
        out[variant] = [(r.name, rect_lifter(r)) for r in rect_lifters(variant, layout)]
    return out


def as_printed(solid: Solid) -> Solid:
    """``solid`` moved onto the bed: centered on its bounding box, bottom on ``z = 0``."""
    box = solid.bounding_box()
    return solid.translate((-box.center().X, -box.center().Y, -box.min.Z))


# --- Fit -----------------------------------------------------------------------


def lifter_fit_report(variant: str, layout: BoxLayout | None = None) -> list[FitRow]:
    """Every check that the set still fits with the grape lifters and ``variant``'s.

    Grapes: a canal stack on the disc under ``WALL_TOP``; a hex's flat against
    the strip (the strip's inner face, at its ends, nearest the hex); the
    die's height on the disc and its radius inside the strip. Compartments:
    as ``box.box_fit_report`` (``LOOSE_FACTOR`` times the pieces' boxes, each
    piece's middle and smallest size), against the room the lifter leaves.
    """
    layout = box_layout() if layout is None else layout
    boxes = piece_boxes()
    canal, die = boxes["canal"], boxes["action_die"]
    inner, _, half = strip_radii(layout)
    flat = inner * math.cos(math.radians(half))
    rows: list[FitRow] = []
    for g in grape_lifters(layout):
        space = f"grape {g.index}"
        if g.index == DIE_GRAPE:
            rows.append(FitRow(space, "action die", "height", DISC_THICKNESS + die[2], WALL_TOP))
            rows.append(FitRow(space, "action die", "radius", die[3], inner))
        else:
            stack = per_stack() * canal[2]
            rows.append(FitRow(space, "canal stack", "height", DISC_THICKNESS + stack, WALL_TOP))
            rows.append(FitRow(space, "canal stack", "flat", min(canal[0], canal[1]) / 2, flat))
    for lifter in rect_lifters(variant, layout):
        name = lifter.compartment
        x, y, z = lifter.room()
        piece, group = _loose_group(COMPARTMENTS[name])
        count = sum(n for _, n in group)
        need = LOOSE_FACTOR * sum(n * math.prod(boxes[key][:3]) for key, n in group)
        rows.append(FitRow(name, f"{count} {COMPARTMENTS[name]}", "volume", need, x * y * z))
        px, py, pz, _ = boxes[piece]
        rows.append(FitRow(name, COMPARTMENTS[name], "width", sorted((px, py, pz))[1], min(x, y)))
        rows.append(FitRow(name, COMPARTMENTS[name], "height", min(px, py, pz), z))
    return rows


def thinnest_piece() -> tuple[str, float]:
    """The stored loose piece with the smallest size, and that size in mm (what a gap must stay under)."""
    boxes = piece_boxes()
    keys = ["canal", "action_die", "vineyard_cluster", "bodega_token", "owner_token", "floodgate"]
    keys += [k for k in boxes if k.startswith("debt_token:")]
    return min(((k, min(boxes[k][:3])) for k in keys), key=lambda kv: kv[1])


def largest_gap() -> float:
    """The widest gap in mm between any lifter and its pocket's walls (each side)."""
    return SLIDE_CLEARANCE

