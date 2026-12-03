"""Box B (#267): a lower storage box with an open base, sized by a packing plan.

Box B sits next to the current box (``acequias.cad.box``), which it does not
change. Same outer length and width (base 173.9 x 181.8 mm, lid 176.7 x
184.6 mm), but:

- ``box_b_base()``: no walls inside, no compartments, no lifter seats. The
  pieces lie loose but organised (``packing_plan()``). The two QR plates sit
  in recesses in the floor, facing up: the floor is ``DEFAULT_FLOOR`` thick,
  and under each plate a pad ``QR_PAD_RISE`` high holds a recess as deep as
  the plate, so the plate's top is flush with the pad and ``MIN_WALL`` of
  floor stays under it. The pads lie under the river stack, which has room
  to spare under the roulette
- ``box_b_lid()``: the current lid (leaf and title, skirt, fit, top, printed
  top down) without the QR frames
- the base's height is ``DEFAULT_DEPTH_B``: the packing plan's height plus
  ``BAG_MARGIN`` (a test checks it)

The packing plan, bottom to top (inner frame: ``x`` east, ``y`` north, from
the inside's south-west corner):

- on the floor: the 64 canal hexes in one bag (``CANAL_STACK`` high stacks in
  a honeycomb, south-west), the river in two stacks of two segments (the base
  and +3 on the QR pads along the north wall, +4 and +5 in the south-east
  corner), the vineyard clusters' bag, one player's bag, the folded die in
  the north-east corner, and two players' bags stacked beside it
- on the river stacks, in the corners the roulette does not cover: one
  player's bag each
- over it all, the assembled roulette, pushed into the south-west corner,
  pointer north; on its deck east of the pointer, the debt tokens and
  floodgates' bag

Every size comes from the built pieces (``box.piece_boxes()``,
``piece_volumes()``) and the roulette's parts. A player's bag holds the
player's 22 owner pegs and bodega.

Needs the optional ``cad`` extra (``uv sync --extra cad``).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import lru_cache

from build123d import Axis, Kind, Pos, Rectangle, Sketch, Solid, extrude, offset

from acequias.cad.box import (
    _OVERSHOOT,
    QR_PLATE_THICKNESS,
    FitRow,
    _check_fit,
    _checked_layout,
    lid_engraving,
    piece_boxes,
)
from acequias.cad.box_dims import (
    BOX_MAX,
    CANAL_SIDE,
    CANALS_IN_SET,
    DEFAULT_ENGRAVE_DEPTH,
    DEFAULT_FLOOR,
    DEFAULT_LID_FIT,
    DEFAULT_POCKET_CLEARANCE,
    DEFAULT_SKIRT,
    DEFAULT_TOP,
    DEFAULT_WALL,
    DEFAULT_WELL_CLEARANCE,
    MAX_DEPTH,
    MAX_WALL,
    MIN_DEPTH,
    MIN_WALL,
    PLAYERS,
    QR_PLATES,
    QR_SPOT_CLEARANCE,
    QR_SPOT_GAP,
    BoxLayout,
    lid_size,
)
from acequias.cad.markers import _check_range
from acequias.cad.piece_set import (
    CLUSTERS_PER_VARIETAL,
    DEBT_TOKENS_IN_SET,
    FLOODGATES_IN_SET,
    OWNER_PEGS_PER_PLAYER,
)
from acequias.cad.qr_plate import DEFAULT_QR_SIZE, QR_LANGUAGES
from acequias.cad.river_dims import segment_size
from acequias.cad.roulette_dims import BASE_FLOOR, POCKET_DEPTH
from acequias.cad.tokens import _check_size, _single_solid

# --- Sizes ---------------------------------------------------------------------

BAG_MARGIN = 6.0
"""Room in mm added over the packing plan's height (6 mm, owner choice on #267; in the README too):
the bags' film, pieces that do not lie quite flat in a bag, and print tolerance."""

BAG_FILL = 0.5
"""A bag holds loose pieces up to this share of its volume (their solid
volume; random piles of small solids fill about 0.55 to 0.64). A bag also
needs at least its pieces' bounding boxes."""

PLAN_GAP = 1.0
"""Gap in mm between two neighbouring items of the plan."""

CANAL_STACK = 5
"""Canal hexes per stack in the canal bag (5 x 4 mm = 20 mm, the height under the roulette)."""

CANAL_ROW_HEXES, CANAL_ROWS = 4, 4
"""The canal bag's stacks in a honeycomb: rows along ``x`` of 4 stacks, and 3
in the rows shifted half a hex; 4 rows from the south wall (14 stacks)."""

RIVER_STACKS = ((2, 3), (4, 5))
"""The river segments, bottom first, in each of the two stacks (by player count): the base and +3, then +4 and +5."""

QR_RECESS_CLEARANCE = QR_SPOT_CLEARANCE
"""Gap in mm on every side between a QR plate and its recess (as the lid's spots, 0.3)."""

QR_PAD_RIM = DEFAULT_WALL
"""Width in mm of a QR pad around its recess (1.2)."""

QR_RECESS_DEPTH = QR_PLATE_THICKNESS
"""Depth in mm of a QR recess: the plate's thickness (1.6), so its top is flush with the pad."""

QR_PAD_RISE = round(QR_RECESS_DEPTH + MIN_WALL - DEFAULT_FLOOR, 6)
"""Height in mm of a QR pad over the floor (1.2): ``MIN_WALL`` of floor stays under each recess."""

DEFAULT_DEPTH_B = 39.9
"""Height in mm of Box B's outer wall over the floor: the packing plan's height
(33.9: 20 mm of canal stacks under the 13.9 mm roulette) plus ``BAG_MARGIN``,
rounded up to 0.1 mm. A test checks it against ``packing_plan()``."""

ROULETTE_DECK = BASE_FLOOR + POCKET_DEPTH
"""Height in mm of the roulette's rim and pockets' top over its bottom: where a bag on it lies (4)."""

DECK_BAG_WIDTH = 30.0
"""Width in mm (``x``) of the bag on the roulette's deck, east of the pointer."""


# --- QR recesses (no measuring) ------------------------------------------------


def qr_recess_size() -> float:
    """Side in mm of a QR recess: the plate and ``QR_RECESS_CLEARANCE`` each side (45.6)."""
    return DEFAULT_QR_SIZE + 2 * QR_RECESS_CLEARANCE


def qr_pad_size() -> float:
    """Side in mm of a QR pad: the recess and ``QR_PAD_RIM`` each side (48)."""
    return qr_recess_size() + 2 * QR_PAD_RIM


def river_stack_size(stack: tuple[int, ...]) -> tuple[float, float]:
    """``(long, short)`` side in mm of a river stack's footprint, from ``river_dims.segment_size``."""
    sizes = [segment_size(p, CANAL_SIDE) for p in stack]
    return max(max(s) for s in sizes), max(min(s) for s in sizes)


def qr_recess_centers(layout: BoxLayout) -> dict[str, tuple[float, float]]:
    """Center of each language's QR recess in the base's frame (centered on it).

    Both lie side by side, ``QR_SPOT_GAP`` apart, in the middle of the first
    river stack's footprint (along the north wall, from the west wall).
    """
    long, short = river_stack_size(RIVER_STACKS[0])
    w, d = layout.inner
    cx, cy = -w / 2 + long / 2, d / 2 - short / 2
    step = qr_pad_size() + QR_SPOT_GAP
    return {lang: (cx + (k - (QR_PLATES - 1) / 2) * step, cy) for k, lang in enumerate(QR_LANGUAGES)}


# --- Base and lid ----------------------------------------------------------------


def box_b_base(
    depth: float = DEFAULT_DEPTH_B,
    wall: float = DEFAULT_WALL,
    floor: float = DEFAULT_FLOOR,
) -> Solid:
    """Box B's base, as printed (floor down), sizes in mm.

    The current base's outline (``box_dims.box_layout``): a ``floor`` under an
    outer wall ``wall`` thick and ``depth`` high, nothing inside but the two
    QR pads with their recesses (``qr_recess_centers``).

    Raises ``ValueError`` naming the parameter for a size that is not finite
    or not above 0, a wall or floor outside ``MIN_WALL``..``MAX_WALL``, a
    depth outside ``MIN_DEPTH``..``MAX_DEPTH``, a floor that leaves under
    ``MIN_WALL`` under a recess, or a base over ``BOX_MAX``.
    """
    layout = _checked_layout(wall, DEFAULT_POCKET_CLEARANCE, DEFAULT_WELL_CLEARANCE)
    for name, value in (("floor", floor), ("depth", depth)):
        _check_size(name, value)
    _check_range("floor", floor, MIN_WALL, MAX_WALL)
    _check_range("depth", depth, MIN_DEPTH, MAX_DEPTH)
    rise = QR_PAD_RISE
    if floor + rise - QR_RECESS_DEPTH < MIN_WALL - 1e-9:
        raise ValueError(f"floor {floor!r} leaves under {MIN_WALL:g} mm under a QR recess")

    body = extrude(Rectangle(*layout.size), floor + depth)
    hollow = Pos(0, 0, floor) * extrude(Rectangle(*layout.inner), depth + _OVERSHOOT)
    base = body.cut(hollow)
    pad, recess = qr_pad_size(), qr_recess_size()
    for cx, cy in qr_recess_centers(layout).values():
        base = base.fuse(Pos(cx, cy, floor) * extrude(Rectangle(pad, pad), rise))
        top = floor + rise
        base = base.cut(Pos(cx, cy, top - QR_RECESS_DEPTH) * extrude(Rectangle(recess, recess),
                                                                     QR_RECESS_DEPTH + _OVERSHOOT))
    return _single_solid(base.clean(), "box_b_base")


def box_b_lid(
    lid_fit: float = DEFAULT_LID_FIT,
    top: float = DEFAULT_TOP,
    skirt: float = DEFAULT_SKIRT,
    engrave_depth: float = DEFAULT_ENGRAVE_DEPTH,
    wall: float = DEFAULT_WALL,
) -> Solid:
    """Box B's lid, as printed (top face down): ``box.box_lid()`` without the QR frames.

    Same outline, skirt, fit, top and engraving (``box.lid_engraving()``);
    same errors.
    """
    layout = _checked_layout(wall, DEFAULT_POCKET_CLEARANCE, DEFAULT_WELL_CLEARANCE)
    _check_fit("lid_fit", lid_fit)
    for name, value in (("top", top), ("skirt", skirt), ("engrave_depth", engrave_depth)):
        _check_size(name, value)
    _check_range("top", top, MIN_WALL, MAX_WALL)
    _check_range("skirt", skirt, 3.0, 20.0)
    if top - engrave_depth < MIN_WALL - 1e-9:
        raise ValueError(
            f"engrave_depth {engrave_depth!r} leaves {top - engrave_depth:g} mm of top, "
            f"under {MIN_WALL:g} mm"
        )
    width, depth_y = lid_size(layout, lid_fit)
    if max(width, depth_y) > BOX_MAX + 1e-9:
        raise ValueError(f"lid_fit {lid_fit!r} makes a lid of {width:.1f} x {depth_y:.1f} mm, "
                         f"over {BOX_MAX:g} mm")
    outline = Sketch() + Rectangle(*layout.size)
    inner = offset(outline, lid_fit, kind=Kind.INTERSECTION)
    outer = offset(outline, lid_fit + wall)
    shell = Pos(0, 0, -skirt) * extrude(outer, skirt + top)
    lid = shell.cut(Pos(0, 0, -skirt - _OVERSHOOT) * extrude(inner, skirt + _OVERSHOOT))
    cut = Pos(0, 0, top - engrave_depth) * extrude(lid_engraving(), engrave_depth + _OVERSHOOT)
    lid = lid.cut(cut).clean()
    flipped = _single_solid(lid, "box_b_lid").rotate(Axis.X, 180)
    box = flipped.bounding_box()
    return flipped.translate((-box.center().X, -box.center().Y, -box.min.Z))


def check_bed(name: str, solid: Solid, limit: float = BOX_MAX) -> None:
    """Raise ``ValueError`` naming ``name`` if ``solid`` is over ``limit`` mm in ``x`` or ``y``."""
    size = solid.bounding_box().size
    if max(size.X, size.Y) > limit + 1e-6:
        raise ValueError(f"{name} is {size.X:.1f} x {size.Y:.1f} mm, over the {limit:g} mm plate")


# --- Packing plan ----------------------------------------------------------------

Box4 = tuple[float, float, float, float]
"""A rectangle in mm in the inner frame: ``x0, y0, x1, y1``."""


@dataclass(frozen=True)
class PlanItem:
    """One item of the packing plan: a rigid piece, a stack, or a bag.

    ``rect`` its footprint in the inner frame (from the inside's south-west
    corner), ``z0`` and ``z1`` its bottom and top over the floor, ``holds``
    what it is, and ``on`` what it rests on (``"floor"``, an item's name or
    ``"roulette"``).
    """

    name: str
    holds: str
    rect: Box4
    z0: float
    z1: float
    on: str = "floor"


@dataclass(frozen=True)
class PackingPlan:
    """The packing plan: its items, the roulette's place, and its height in mm.

    ``roulette`` is ``(center x, center y, radius, bottom z, top z)`` in the
    inner frame; ``pointer`` the pointer's footprint; ``height`` the plan's
    top over the floor; ``inner`` the inside's ``(x, y)``; ``rows`` the
    checks (``box.FitRow``).
    """

    items: tuple[PlanItem, ...]
    roulette: tuple[float, float, float, float, float]
    pointer: Box4
    height: float
    inner: tuple[float, float]
    rows: tuple[FitRow, ...] = field(default=())

    def item(self, name: str) -> PlanItem:
        return next(i for i in self.items if i.name == name)


@lru_cache(maxsize=1)
def piece_volumes() -> dict[str, float]:
    """Solid volume in mm3 of each bagged piece, built at its default sizes (keys as ``piece_boxes``)."""
    from acequias.cad.pieces import build_piece
    from acequias.model import Varietal

    return {
        "vineyard_cluster": build_piece("vineyard_cluster", Varietal.MALBEC).volume,
        "bodega_token": build_piece("bodega_token").volume,
        "owner_token": build_piece("owner_token").volume,
        "floodgate": build_piece("floodgate").volume,
        **{f"debt_token:{v}": build_piece("debt_token", v).volume for v in DEBT_TOKENS_IN_SET},
    }


@lru_cache(maxsize=1)
def roulette_pointer_box() -> Box4:
    """The pointer's footprint in mm, relative to the roulette's center (tip north), from the assembly."""
    from acequias.cad.roulette import roulette_assembly

    pointer = next(s for name, s, _ in roulette_assembly() if name == "pointer")
    b = pointer.bounding_box()
    return b.min.X, b.min.Y, b.max.X, b.max.Y


BAGS: dict[str, list[tuple[str, int]]] = {
    "player": [("owner_token", OWNER_PEGS_PER_PLAYER), ("bodega_token", 1)],
    "clusters": [("vineyard_cluster", sum(CLUSTERS_PER_VARIETAL.values()))],
    "debt_floodgates": [*((f"debt_token:{v}", n) for v, n in DEBT_TOKENS_IN_SET.items()),
                        ("floodgate", FLOODGATES_IN_SET)],
}
"""What each kind of bag holds: ``(piece_boxes key, count)``. One player bag per player."""


def bag_need(kind: str, boxes: dict, volumes: dict) -> float:
    """Volume in mm3 a bag of ``kind`` needs: its pieces' bounding boxes, or their solid volume over ``BAG_FILL``."""
    group = BAGS[kind]
    boxed = sum(n * math.prod(boxes[k][:3]) for k, n in group)
    solid = sum(n * volumes[k] for k, n in group)
    return max(boxed, solid / BAG_FILL)


def bag_piece_dims(kind: str, boxes: dict) -> tuple[float, float]:
    """The ``(smallest, middle)`` size in mm of a bag's largest pieces: its least thickness and width."""
    dims = [sorted(boxes[k][:3]) for k, _ in BAGS[kind]]
    return max(d[0] for d in dims), max(d[1] for d in dims)


def _bag_rows(item: PlanItem, kind: str, boxes: dict, volumes: dict) -> list[FitRow]:
    x0, y0, x1, y1 = item.rect
    w, d, t = x1 - x0, y1 - y0, item.z1 - item.z0
    thin, middle = bag_piece_dims(kind, boxes)
    return [
        FitRow(item.name, item.holds, "volume", bag_need(kind, boxes, volumes), w * d * t),
        FitRow(item.name, item.holds, "thickness", thin, t),
        FitRow(item.name, item.holds, "width", middle, min(w, d)),
    ]


def _overlaps(a: Box4, b: Box4) -> bool:
    return a[0] < b[2] - 1e-9 and b[0] < a[2] - 1e-9 and a[1] < b[3] - 1e-9 and b[1] < a[3] - 1e-9


def _meets_circle(rect: Box4, cx: float, cy: float, r: float) -> bool:
    """Whether ``rect`` reaches inside the circle of radius ``r`` at ``cx``, ``cy``."""
    nx, ny = min(max(cx, rect[0]), rect[2]), min(max(cy, rect[1]), rect[3])
    return math.hypot(nx - cx, ny - cy) < r - 1e-9


def packing_plan(depth: float = DEFAULT_DEPTH_B) -> PackingPlan:
    """The packing plan of a full 5-player set in Box B (see the module doc), with its checks.

    ``rows`` compares every item against its space, ``depth`` included
    (the plan's height and ``BAG_MARGIN`` against the base's inner height).
    """
    from acequias.cad.box_dims import box_layout

    boxes, volumes = piece_boxes(), piece_volumes()
    layout = box_layout()
    W, D = layout.inner
    g, c = PLAN_GAP, DEFAULT_WELL_CLEARANCE
    items: list[PlanItem] = []

    # Canals: a honeycomb of stacks, rows along x, the flats facing east and west.
    across, corners, hex_h = boxes["canal"][0], boxes["canal"][1], boxes["canal"][2]
    stacks = sum(CANAL_ROW_HEXES - (r % 2) for r in range(CANAL_ROWS))
    canal_h = CANAL_STACK * hex_h
    canal_rect = (0.0, 0.0, CANAL_ROW_HEXES * across, corners + (CANAL_ROWS - 1) * 0.75 * corners)
    items.append(PlanItem("canals", f"{CANALS_IN_SET} canal hexes ({stacks} stacks)",
                          canal_rect, 0.0, canal_h))
    under = canal_h  # the roulette's bottom

    # River stacks, measured.
    def stack(players: tuple[int, ...]) -> tuple[float, float, float]:
        segs = [boxes[f"river_segment:{p}"] for p in players]
        return (max(max(s[0], s[1]) for s in segs), max(min(s[0], s[1]) for s in segs),
                sum(s[2] for s in segs))

    l1, s1, h1 = stack(RIVER_STACKS[0])
    river_a = (0.0, D - s1, l1, D)  # lying east-west along the north wall, on the QR pads
    items.append(PlanItem("river A", "river base + +3", river_a, QR_PAD_RISE, QR_PAD_RISE + h1,
                          on="qr pads"))
    l2, s2, h2 = stack(RIVER_STACKS[1])
    river_b = (W - s2, 0.0, W, l2)  # north-south in the south-east corner
    items.append(PlanItem("river B", "river +4 + +5", river_b, 0.0, h2))

    # The roulette, pushed into the south-west corner; tall items stay out of its circle.
    radius = boxes["roulette"][3]
    rx, ry = c + radius, c + radius
    keep = radius + c
    top = under + boxes["roulette"][2]

    def edge_y(x: float, north: bool) -> float:
        """Where the keep-out circle's edge is at ``x`` (north or south side)."""
        dy = math.sqrt(max(0.0, keep ** 2 - (x - rx) ** 2))
        return ry + dy if north else ry - dy

    die = boxes["action_die"]
    die_rect = (W - die[0], D - die[1], W, D)
    items.append(PlanItem("die", "folded action die", die_rect, 0.0, die[2]))

    thin, _ = bag_piece_dims("player", boxes)
    column = river_a[2] + g  # west side of the column east of river A
    clusters = (column, river_b[3] + g, W, edge_y(column, True) - g)
    items.append(PlanItem("clusters", "vineyard clusters bag", clusters, 0.0, under))
    pair = (column, edge_y(column, True), die_rect[0] - g, D)
    items.append(PlanItem("player 1", "pegs + bodega bag", pair, 0.0, thin, on="floor"))
    items.append(PlanItem("player 2", "pegs + bodega bag", pair, thin, 2 * thin, on="player 1"))
    items.append(PlanItem("player 3", "pegs + bodega bag",
                          (canal_rect[2] + g, river_b[3] + g, river_a[2], river_a[1] - g), 0.0, under))
    corner_w = die[0]
    p4 = (W - corner_w, 0.0, W, edge_y(W - corner_w, False))
    items.append(PlanItem("player 4", "pegs + bodega bag", p4, h2, h2 + thin, on="river B"))
    p5 = (0.0, edge_y(corner_w, True), corner_w, D)
    a_top = QR_PAD_RISE + h1
    items.append(PlanItem("player 5", "pegs + bodega bag", p5, a_top, a_top + thin, on="river A"))

    # On the roulette's deck, east of the pointer (tip north).
    px0, py0, px1, py1 = roulette_pointer_box()
    deck_t = boxes["roulette"][2] - ROULETTE_DECK
    need = bag_need("debt_floodgates", boxes, volumes)
    length = math.ceil(need / (DECK_BAG_WIDTH * deck_t))
    bx0 = rx + px1 + g
    deck = (bx0, ry - length / 2, bx0 + DECK_BAG_WIDTH, ry + length / 2)
    items.append(PlanItem("debt + floodgates", "debt tokens + floodgates bag", deck,
                          under + ROULETTE_DECK, top, on="roulette"))

    height = max(top, *(i.z1 for i in items))
    pointer = (rx + px0, ry + py0, rx + px1, ry + py1)
    rows = _plan_rows(items, (rx, ry, radius, under, top), pointer, height, (W, D), depth,
                      boxes, volumes, stacks)
    return PackingPlan(tuple(items), (rx, ry, radius, under, top), pointer, height, (W, D),
                       tuple(rows))


def _plan_rows(items, roulette, pointer, height, inner, depth, boxes, volumes, stacks) -> list[FitRow]:
    rx, ry, radius, under, top = roulette
    W, D = inner
    keep = radius + DEFAULT_WELL_CLEARANCE
    rows: list[FitRow] = []
    by = {i.name: i for i in items}
    for item in items:
        x0, y0, x1, y1 = item.rect
        rows.append(FitRow(item.name, item.holds, "inside x", x1, W))
        rows.append(FitRow(item.name, item.holds, "inside y", y1, D))
        rows.append(FitRow(item.name, item.holds, "min corner", 0.0, min(x0, y0)))
        if item.on == "roulette":
            corner = max(math.hypot(x - rx, y - ry) for x in (x0, x1) for y in (y0, y1))
            rows.append(FitRow(item.name, item.holds, "on the deck", corner, radius))
            rows.append(FitRow(item.name, "clear of the pointer", "gap", 0.0,
                               x0 - pointer[2] if x0 >= pointer[2] else pointer[0] - x1))
            rows.append(FitRow(item.name, item.holds, "under the roulette's top", item.z1, top))
        elif _meets_circle(item.rect, rx, ry, keep):
            rows.append(FitRow(item.name, f"{item.holds} under the roulette", "height", item.z1, under))
        if item.on in by:  # resting on another item: within its footprint, on its top
            base = by[item.on]
            inside = (x0 >= base.rect[0] - 1e-9 and y0 >= base.rect[1] - 1e-9
                      and x1 <= base.rect[2] + 1e-9 and y1 <= base.rect[3] + 1e-9)
            rows.append(FitRow(item.name, f"on {item.on}", "outside its footprint", 0.0 if inside else 1.0, 0.0))
            rows.append(FitRow(item.name, f"on {item.on}", "rests on its top", abs(item.z0 - base.z1), 0.0))
    for a_i, a in enumerate(items):
        for b in items[a_i + 1:]:
            clash = _overlaps(a.rect, b.rect) and a.z0 < b.z1 - 1e-9 and b.z0 < a.z1 - 1e-9
            rows.append(FitRow(f"{a.name} / {b.name}", "no overlap", "overlap", 1.0 if clash else 0.0, 0.0))
    rows.append(FitRow("roulette", "inside the walls", "x", rx + radius + DEFAULT_WELL_CLEARANCE, W))
    rows.append(FitRow("roulette", "inside the walls", "y", ry + radius + DEFAULT_WELL_CLEARANCE, D))
    rows.append(FitRow("canals", "canal hexes", "count", CANALS_IN_SET, stacks * CANAL_STACK))
    for kind, names in (("clusters", ["clusters"]),
                        ("player", [f"player {k}" for k in range(1, PLAYERS + 1)]),
                        ("debt_floodgates", ["debt + floodgates"])):
        for name in names:
            rows += _bag_rows(by[name], kind, boxes, volumes)
    die = boxes["action_die"]
    rows.append(FitRow("die", "folded action die", "height", die[2], height))
    rows.append(FitRow("plan", "height + bag margin", "height", height + BAG_MARGIN, depth))
    return rows


def plan_depth(plan: PackingPlan) -> float:
    """The base's inner height for ``plan``: its height plus ``BAG_MARGIN``, rounded up to 0.1 mm."""
    return math.ceil(round((plan.height + BAG_MARGIN) * 10, 6)) / 10
