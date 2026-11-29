"""The printed roulette (Rules v3): base, wedges, pointer, and pivot pin.

- ``roulette_base()``: a black disc, ``DEFAULT_ROULETTE_DIAMETER`` across,
  with one pocket per sector (``SECTOR_COUNT``), separated by raised ridges inside a raised rim, and a
  central boss with a hole for the pin
- ``roulette_wedge(varietal)``: one colored wedge that fits a pocket (with
  ``clearance`` on every side), the varietal's initials debossed in its top,
  standing radially (bottoms toward the center), read from outside the rim. Printed one plate per color and glued in
- ``roulette_pointer(style)``: a flat pointer, ``"cluster"``, ``"bottle"`` or
  ``"arrow"`` (``POINTER_STYLES``), with its hub ring at the computed center
  of mass, so it spins without favouring a side, and a bearing cone on the
  hub: printed plate down, cone up; on the table it is flipped, so it rests
  on the boss only by the cone's narrow ring
- ``roulette_pin()``: a short pin with a cap; it goes through the hub into
  the boss, so the pointer spins freely but cannot lift off

``roulette_assembly(style)`` places every part as on the table, for checks
and renders. Sizes and the sector layout live in
``acequias.cad.roulette_dims`` (no CAD). Every part prints without supports.
CAD frame as in ``acequias.cad.hex_tile``: each part centered at
``x = y = 0`` by its bounding box, bottom on ``z = 0``.

Needs the optional ``cad`` extra (``uv sync --extra cad``).
"""

from __future__ import annotations

import math

from build123d import (
    Axis,
    Circle,
    Ellipse,
    Polygon,
    Pos,
    Rectangle,
    RectangleRounded,
    Rot,
    Sketch,
    Solid,
    Vector,
    extrude,
)

from acequias.cad.markers import VARIETAL_INITIALS, _check_range
from acequias.cad.roulette_dims import (
    BASE_FLOOR,
    BOSS_DIAMETER,
    BOSS_HEIGHT,
    BOSS_HOLE_DIAMETER,
    DEFAULT_END_PLAY,
    DEFAULT_HUB_CLEARANCE,
    DEFAULT_PIN_FIT,
    DEFAULT_POINTER_LENGTH,
    DEFAULT_POINTER_THICKNESS,
    DEFAULT_ROULETTE_DIAMETER,
    DEFAULT_WEDGE_CLEARANCE,
    DEFAULT_WEDGE_THICKNESS,
    HUB_CONE_BASE_RADIUS,
    HUB_CONE_HEIGHT,
    HUB_CONE_TIP_RADIUS,
    HUB_DIAMETER,
    MAX_POINTER_LENGTH,
    MAX_ROULETTE_DIAMETER,
    MIN_POINTER_LENGTH,
    MIN_ROULETTE_DIAMETER,
    PIN_CAP_DIAMETER,
    PIN_CAP_HEIGHT,
    PIN_DIAMETER,
    PIN_HOLE_FLOOR,
    PIN_TIP_CHAMFER,
    POCKET_DEPTH,
    POINTER_LENGTH_SHARE,
    POINTER_STYLES,
    RIDGE_WIDTH,
    SECTOR_ANGLE,
    SECTOR_COUNT,
    SECTOR_LAYOUT,
    VARIETAL_COLOR,
    BASE_COLOR,
    WEDGE_INITIALS_DEPTH,
    pin_shaft_length,
    pocket_radii,
    wedge_outline,
)
from acequias.cad.text import text_faces
from acequias.cad.tokens import _check_size, _single_solid
from acequias.model import Varietal

_OVERSHOOT = 1.0
"""How far in mm a cutting tool pokes past the face it cuts."""

_TEXT_RADIUS_SHARE = 0.62
"""The initials sit this share of the way out from the wedge's inner to outer edge."""

_FONT_SHARE = 0.5
"""Em size of the initials over the wedge's width at their radius."""

MAX_FIT = 2.0
"""The largest clearance, fit, or end play in mm."""


# --- Sectors -------------------------------------------------------------------


def _sector(inner: float, outer: float, offset: float) -> Sketch:
    """A sector centered on ``+y``: its straight edges ``offset`` inside the
    sector's edges (parallel to them), a straight inner edge ``inner`` from
    the center (across the sector), and an outer arc of radius ``outer``.

    The inner edge is straight, not an arc, so the pockets share no curved
    face: OpenCASCADE meshed the shared arc face with gaps."""
    half = math.radians(SECTOR_ANGLE / 2)

    def left(y: float) -> tuple[float, float]:
        # The point of the left edge at height y: offset along the inward
        # normal, then out along the sector's edge.
        t = (y - offset * math.sin(half)) / math.cos(half)
        return offset * math.cos(half) - t * math.sin(half), y

    near, far = left(inner), left(2 * outer)
    wedge = Polygon(near, (-near[0], inner), (-far[0], far[1]), far, align=None)
    return Circle(outer) & wedge


def _sector_rotation(index: int) -> Rot:
    """The rotation that takes a sector on ``+y`` to sector ``index`` (clockwise)."""
    return Rot(0, 0, -SECTOR_ANGLE * index)


# --- Base ----------------------------------------------------------------------


def roulette_base(
    wheel_diameter: float = DEFAULT_ROULETTE_DIAMETER, pin_fit: float = DEFAULT_PIN_FIT
) -> Solid:
    """The black base, ``wheel_diameter`` across, as printed, sizes in mm.

    A disc ``BASE_FLOOR + POCKET_DEPTH`` thick with ``SECTOR_COUNT`` pockets
    ``POCKET_DEPTH`` deep, between ``pocket_radii(wheel_diameter)``, separated by
    ridges ``RIDGE_WIDTH`` wide and closed by a rim. A boss
    ``BOSS_DIAMETER`` across stands ``BOSS_HEIGHT`` over it, with a hole
    ``BOSS_HOLE_DIAMETER + pin_fit`` across down to ``PIN_HOLE_FLOOR`` over the bed.

    Raises ``ValueError`` naming the parameter for a size that is not finite
    or not above 0, a diameter outside ``MIN_ROULETTE_DIAMETER``..
    ``MAX_ROULETTE_DIAMETER``, or a fit outside 0 to ``MAX_FIT``.
    """
    _check_diameter(wheel_diameter)
    _check_fit("pin_fit", pin_fit)
    top = BASE_FLOOR + POCKET_DEPTH
    inner, outer = pocket_radii(wheel_diameter)
    disc = Solid.make_cylinder(wheel_diameter / 2, top)
    boss = Pos(0, 0, top) * Solid.make_cylinder(BOSS_DIAMETER / 2, BOSS_HEIGHT)
    pocket = Pos(0, 0, BASE_FLOOR) * extrude(
        _sector(inner, outer, RIDGE_WIDTH / 2), POCKET_DEPTH + _OVERSHOOT
    )
    pockets = [_sector_rotation(k) * pocket for k in range(SECTOR_COUNT)]
    hole = Pos(0, 0, PIN_HOLE_FLOOR) * Solid.make_cylinder(
        (BOSS_HOLE_DIAMETER + pin_fit) / 2, top + BOSS_HEIGHT
    )
    return _single_solid(disc.fuse(boss).cut(*pockets, hole).clean(), "roulette_base")


# --- Wedges --------------------------------------------------------------------


def _wedge_on_axis(varietal: Varietal, diameter: float, clearance: float, thickness: float) -> Solid:
    """The wedge of ``varietal`` as it sits in sector 0 (on ``+y``), bottom on ``z = 0``."""
    inner, outer, offset = wedge_outline(diameter, clearance)
    plate = extrude(_sector(inner, outer, offset), thickness)
    radius = inner + _TEXT_RADIUS_SHARE * (outer - inner)
    half = math.radians(SECTOR_ANGLE / 2)
    width = 2 * (radius * math.tan(half) - offset / math.cos(half))
    faces = text_faces(VARIETAL_INITIALS[varietal], _FONT_SHARE * width)
    # Letters stand radially: bottoms toward the center, tops toward the rim,
    # read from outside the rim. Only moved, never turned or mirrored.
    # Debossed: cut from WEDGE_INITIALS_DEPTH under the top up past it.
    placed = [Pos(0, radius, thickness - WEDGE_INITIALS_DEPTH) * face for face in faces]
    letters = extrude(placed, WEDGE_INITIALS_DEPTH + 1.0)
    return _single_solid(plate.cut(letters).clean(), "roulette_wedge")


def roulette_wedge(
    varietal: Varietal,
    wheel_diameter: float = DEFAULT_ROULETTE_DIAMETER,
    clearance: float = DEFAULT_WEDGE_CLEARANCE,
    thickness: float = DEFAULT_WEDGE_THICKNESS,
) -> Solid:
    """The wedge of ``varietal`` for a base ``wheel_diameter`` across, as printed, in mm.

    The pocket's outline shrunk by ``clearance`` on every side,
    ``thickness`` thick, with the varietal's initials (``VARIETAL_INITIALS``,
    the bundled font) debossed ``WEDGE_INITIALS_DEPTH`` into its top, their tops toward
    the wide end (the rim), never mirrored. Its axis runs
    along ``y``, the wide end at ``+y``; the bounding box is ``wedge_box``.

    Raises ``ValueError`` naming the parameter for a varietal that is not a
    ``Varietal``, a size that is not finite or not above 0, a diameter
    outside the allowed range, a clearance outside 0 to ``MAX_FIT``, or a thickness
    that leaves under 0.8 mm below the initials or is over ``POCKET_DEPTH``.
    """
    if not isinstance(varietal, Varietal):
        raise ValueError(f"varietal must be a Varietal, got {varietal!r}")
    _check_diameter(wheel_diameter)
    _check_fit("clearance", clearance)
    _check_size("thickness", thickness)
    _check_range("thickness", thickness, WEDGE_INITIALS_DEPTH + 0.8, POCKET_DEPTH)
    return _centered(_wedge_on_axis(varietal, wheel_diameter, clearance, thickness))


# --- Pointer -------------------------------------------------------------------


def _cluster_profile(length: float) -> Sketch:
    """(a) A grape cluster pointing at ``+x`` (rows of 1, 2, 3, 4 grapes), a bar,
    and a three-lobed vine leaf as the tail; tail at ``x = 0``, tip at ``length``."""
    s = length / DEFAULT_POINTER_LENGTH
    r, pitch, spacing = 5.0 * s, 8.0 * s, 9.0 * s
    grapes = Sketch()
    for row in range(4):
        x = length - r - row * pitch
        for i in range(row + 1):
            grapes += Pos(x, (i - row / 2) * spacing) * Circle(r)
    stem_x = 30.0 * s  # where the leaf's lobes meet
    top_row = length - r - 3 * pitch
    bar = Pos((stem_x + top_row) / 2, 0) * Rectangle(top_row - stem_x, 6.0 * s)
    leaf = Pos(15.0 * s, 0) * Ellipse(15.0 * s, 8.0 * s)
    for sign in (1, -1):
        angle = math.radians(50)
        center = (stem_x - 11.0 * s * math.cos(angle), sign * 11.0 * s * math.sin(angle))
        leaf += Pos(*center) * Rot(0, 0, sign * -50) * Ellipse(11.0 * s, 6.0 * s)
    return grapes + bar + leaf


def _bottle_profile(length: float) -> Sketch:
    """(b) A slim wine bottle, neck pointing at ``+x``, with a label window
    through the body that moves its center of mass toward the middle."""
    s = length / DEFAULT_POINTER_LENGTH
    body_end, shoulder_end, lip = 80.0 * s, 96.0 * s, 4.0 * s
    body_w, neck_w = 22.0 * s, 8.0 * s
    body = Pos(body_end / 2, 0) * RectangleRounded(body_end, body_w, 3.0 * s)
    body += Pos(body_end - 3.0 * s, 0) * Rectangle(6.0 * s, body_w)  # square the shoulder end
    shoulder = Polygon(
        (body_end, -body_w / 2), (shoulder_end, -neck_w / 2),
        (shoulder_end, neck_w / 2), (body_end, body_w / 2), align=None,
    )
    neck_len = length - lip - shoulder_end
    neck = Pos(shoulder_end + neck_len / 2, 0) * Rectangle(neck_len + 0.5 * s, neck_w)
    lip_ring = Pos(length - lip / 2, 0) * Rectangle(lip, neck_w + 2.0 * s)
    window = Pos(30.0 * s, 0) * RectangleRounded(40.0 * s, 13.0 * s, 3.0 * s)
    return body + shoulder + neck + lip_ring - window


def _arrow_profile(length: float) -> Sketch:
    """(c) A plain arrow pointing at ``+x`` with a pointed leaf as the tail."""
    s = length / DEFAULT_POINTER_LENGTH
    head_len, head_w = 24.0 * s, 20.0 * s
    leaf_len, leaf_w = 36.0 * s, 16.0 * s
    head = Polygon(
        (length - head_len, -head_w / 2), (length, 0), (length - head_len, head_w / 2), align=None
    )
    bar_start, bar_end = leaf_len - 6.0 * s, length - head_len + 1.0 * s
    bar = Pos((bar_start + bar_end) / 2, 0) * Rectangle(bar_end - bar_start, 6.0 * s)
    # A lens: two circles through the leaf's two points, overlapping ``leaf_w``.
    half = leaf_len / 2
    radius = (half**2 + (leaf_w / 2) ** 2) / leaf_w
    leaf = (Pos(half, radius - leaf_w / 2) * Circle(radius)) & (
        Pos(half, -(radius - leaf_w / 2)) * Circle(radius)
    )
    midrib = Pos(half + 2.0 * s, 0) * Rectangle(leaf_len - 8.0 * s, 1.2 * s)
    return head + bar + (leaf - midrib)


_PROFILES = {"cluster": _cluster_profile, "bottle": _bottle_profile, "arrow": _arrow_profile}


def _centroid(sketch: Sketch) -> Vector:
    faces = sketch.faces()
    area = sum(face.area for face in faces)
    return sum((face.center() * face.area for face in faces), Vector()) / area


def _pointer_at_hub(style: str, length: float, thickness: float, hub_clearance: float) -> Solid:
    """The pointer with its hub's axis on ``x = y = 0``, the tip toward ``+x``.

    The hub sits at the center of mass of the whole plate, hub ring and hole
    included: since the hub is round, moving it to the center of mass of the
    plate built around it converges in a few steps.
    """
    profile = _PROFILES[style](POINTER_LENGTH_SHARE[style] * length)
    hub_x = _centroid(profile).X
    for _ in range(30):
        plate = profile + Pos(hub_x, 0) * Circle(HUB_DIAMETER / 2)
        plate -= Pos(hub_x, 0) * Circle((PIN_DIAMETER + hub_clearance) / 2)
        new_x = _centroid(plate).X
        if abs(new_x - hub_x) < 1e-6:
            break
        hub_x = new_x
    hole = (PIN_DIAMETER + hub_clearance) / 2
    cone = Pos(hub_x, 0, thickness) * Solid.make_cone(
        HUB_CONE_BASE_RADIUS, HUB_CONE_TIP_RADIUS, HUB_CONE_HEIGHT
    )
    bore = Pos(hub_x, 0, thickness - _OVERSHOOT) * Solid.make_cylinder(
        hole, HUB_CONE_HEIGHT + 2 * _OVERSHOOT
    )
    solid = extrude(plate, thickness).fuse(cone).cut(bore).clean()
    return _single_solid(solid, "roulette_pointer").translate((-hub_x, 0, 0))


def roulette_pointer(
    style: str = "cluster",
    length: float = DEFAULT_POINTER_LENGTH,
    thickness: float = DEFAULT_POINTER_THICKNESS,
    hub_clearance: float = DEFAULT_HUB_CLEARANCE,
) -> Solid:
    """The pointer in ``style`` (``POINTER_STYLES``), as printed, sizes in mm.

    A flat plate ``thickness`` thick, ``POINTER_LENGTH_SHARE[style] * length``
    long along ``x`` (tip at ``+x``; the bottle is shorter, so with its hub at
    the center of mass no part passes the rim) and ``POINTER_WIDTH_RATIO[style]``
    times that wide, with a hub ring
    ``HUB_DIAMETER`` across around a hole ``PIN_DIAMETER + hub_clearance``
    across, placed at the plate's center of mass. On the hub's top stands a
    bearing cone ``HUB_CONE_HEIGHT`` tall, from ``HUB_CONE_BASE_RADIUS`` at the
    plate to ``HUB_CONE_TIP_RADIUS``, the hole through it: it narrows upward,
    so it prints without supports, and on the table (flipped) the pointer
    rests on the boss only by that narrow ring. Centered by its bounding
    box; ``pointer_hub_offset`` gives where the hub ends up.

    Raises ``ValueError`` naming the parameter for an unknown style, a size
    that is not finite or not above 0, a length outside
    ``MIN_POINTER_LENGTH``..``MAX_POINTER_LENGTH``, a thickness outside 2 to
    6 mm, or a clearance outside 0 to ``MAX_FIT``.
    """
    _check_pointer(style, length, thickness, hub_clearance)
    return _centered(_pointer_at_hub(style, length, thickness, hub_clearance))


def pointer_hub_offset(
    style: str,
    length: float = DEFAULT_POINTER_LENGTH,
    thickness: float = DEFAULT_POINTER_THICKNESS,
    hub_clearance: float = DEFAULT_HUB_CLEARANCE,
) -> float:
    """Where in ``x`` (mm) the hub's axis lies on ``roulette_pointer(style, ...)``."""
    _check_pointer(style, length, thickness, hub_clearance)
    box = _pointer_at_hub(style, length, thickness, hub_clearance).bounding_box()
    return -box.center().X


# --- Pin -----------------------------------------------------------------------


def roulette_pin(
    pointer_thickness: float = DEFAULT_POINTER_THICKNESS, end_play: float = DEFAULT_END_PLAY
) -> Solid:
    """The pivot pin, as printed: cap down, shaft up, sizes in mm.

    A cap ``PIN_CAP_DIAMETER`` across and ``PIN_CAP_HEIGHT`` thick, and a
    shaft ``PIN_DIAMETER`` across, ``pin_shaft_length(pointer_thickness,
    end_play)`` long, with a ``PIN_TIP_CHAMFER`` tip. Through the hub, its
    cone, and into the ``BOSS_HOLE_DIAMETER + pin_fit`` boss hole by hand (a drop
    of glue fixes it), it leaves the pointer ``end_play`` to spin; the cap, wider than the
    hub's hole, keeps it from lifting off.

    Raises ``ValueError`` naming the parameter for a size that is not finite
    or not above 0, a pointer thickness outside 2 to 6 mm, or an end play
    outside 0 to ``MAX_FIT``.
    """
    _check_size("pointer_thickness", pointer_thickness)
    _check_range("pointer_thickness", pointer_thickness, 2.0, 6.0)
    _check_fit("end_play", end_play)
    shaft = pin_shaft_length(pointer_thickness, end_play)
    radius = PIN_DIAMETER / 2
    cap = Solid.make_cylinder(PIN_CAP_DIAMETER / 2, PIN_CAP_HEIGHT)
    straight = Pos(0, 0, PIN_CAP_HEIGHT) * Solid.make_cylinder(radius, shaft - PIN_TIP_CHAMFER)
    tip = Pos(0, 0, PIN_CAP_HEIGHT + shaft - PIN_TIP_CHAMFER) * Solid.make_cone(
        radius, radius - PIN_TIP_CHAMFER, PIN_TIP_CHAMFER
    )
    return _single_solid(cap.fuse(straight, tip).clean(), "roulette_pin")


# --- Assembly ------------------------------------------------------------------


def roulette_assembly(style: str = "cluster", angle: float = 0.0) -> list[tuple[str, Solid, str]]:
    """Every part of a default roulette as it sits on the table.

    ``(name, solid, color)`` for the base, a wedge on each pocket floor
    (``SECTOR_LAYOUT``), the pointer flipped (cone down) resting on the boss
    by its cone's narrow ring, its tip turned ``angle`` degrees clockwise from
    north, and the pin, cap up, through the hub, its cap ``DEFAULT_END_PLAY``
    over the pointer. Colors are the print colors (``VARIETAL_COLOR``, ``BASE_COLOR``).
    """
    if style not in POINTER_STYLES:
        _check_pointer(style, DEFAULT_POINTER_LENGTH, DEFAULT_POINTER_THICKNESS, DEFAULT_HUB_CLEARANCE)
    parts: list[tuple[str, Solid, str]] = [("base", roulette_base(), BASE_COLOR)]
    wedges: dict[Varietal, Solid] = {}
    for k, varietal in enumerate(SECTOR_LAYOUT):
        if varietal not in wedges:
            wedges[varietal] = _wedge_on_axis(
                varietal, DEFAULT_ROULETTE_DIAMETER, DEFAULT_WEDGE_CLEARANCE, DEFAULT_WEDGE_THICKNESS
            )
        placed = Pos(0, 0, BASE_FLOOR) * _sector_rotation(k) * wedges[varietal]
        parts.append((f"wedge_{k:02d}_{VARIETAL_INITIALS[varietal]}", placed, VARIETAL_COLOR[varietal]))
    boss_top = BASE_FLOOR + POCKET_DEPTH + BOSS_HEIGHT
    pointer = _pointer_at_hub(
        style, DEFAULT_POINTER_LENGTH, DEFAULT_POINTER_THICKNESS, DEFAULT_HUB_CLEARANCE
    )
    # Flipped about x (the tip stays at +x): the cone's narrow end on the boss.
    pointer_top = boss_top + HUB_CONE_HEIGHT + DEFAULT_POINTER_THICKNESS
    flipped = Pos(0, 0, pointer_top) * pointer.rotate(Axis.X, 180)
    parts.append(("pointer", Rot(0, 0, 90 - angle) * flipped, BASE_COLOR))
    # Pin flipped cap up, its cap end_play over the pointer.
    cap_bottom = pointer_top + DEFAULT_END_PLAY
    pin = Pos(0, 0, cap_bottom + PIN_CAP_HEIGHT) * roulette_pin().rotate(Axis.X, 180)
    parts.append(("pin", pin, BASE_COLOR))
    return parts


# --- Checks and helpers --------------------------------------------------------


def _centered(solid: Solid) -> Solid:
    box = solid.bounding_box()
    return solid.translate((-box.center().X, -box.center().Y, -box.min.Z))


def _check_diameter(wheel_diameter: float) -> None:
    _check_size("wheel_diameter", wheel_diameter)
    _check_range("wheel_diameter", wheel_diameter, MIN_ROULETTE_DIAMETER, MAX_ROULETTE_DIAMETER)


def _check_fit(name: str, value: float) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number, got {value!r}")
    if not 0 <= value <= MAX_FIT:
        raise ValueError(f"{name} must be 0 to {MAX_FIT:g} mm, got {value!r}")


def _check_pointer(style: str, length: float, thickness: float, hub_clearance: float) -> None:
    if style not in POINTER_STYLES:
        allowed = ", ".join(f'"{name}"' for name in POINTER_STYLES)
        raise ValueError(f"style must be one of {allowed}, got {style!r}")
    _check_size("length", length)
    _check_range("length", length, MIN_POINTER_LENGTH, MAX_POINTER_LENGTH)
    _check_size("thickness", thickness)
    _check_range("thickness", thickness, 2.0, 6.0)
    _check_fit("hub_clearance", hub_clearance)
