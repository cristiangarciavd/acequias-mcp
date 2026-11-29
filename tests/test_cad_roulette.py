"""Rules v3 pieces part B (#201): the printed roulette (base, wedges, pointer, pin)."""

import importlib.util
import math
from collections import Counter

import pytest

from acequias.cad.footprints import piece_footprint
from acequias.cad.piece_set import CLUSTER_COLORS
from acequias.cad.roulette_dims import (
    BASE_FLOOR,
    BOSS_HEIGHT,
    BOSS_HOLE_DIAMETER,
    DEFAULT_END_PLAY,
    DEFAULT_HUB_CLEARANCE,
    DEFAULT_PIN_FIT,
    DEFAULT_ROULETTE_DIAMETER,
    HUB_CONE_BASE_RADIUS,
    HUB_CONE_HEIGHT,
    HUB_CONE_TIP_RADIUS,
    HUB_DIAMETER,
    PIN_CAP_DIAMETER,
    PIN_DIAMETER,
    PIN_TIP_CHAMFER,
    POCKET_DEPTH,
    POINTER_LENGTH_SHARE,
    POINTER_STYLES,
    SECTOR_COUNT,
    SECTOR_LAYOUT,
    VARIETAL_COLOR,
    WEDGE_INITIALS_DEPTH,
    pin_shaft_length,
    roulette_entries,
    spread_sectors,
)
from acequias.config import ROULETTE_SECTORS, V3_ROULETTE_SECTORS
from acequias.model import Varietal
from acequias.plate import CircleFootprint, RectFootprint
from server.schemas import PlateEntryJSON

CAD_REASON = "needs the optional 'cad' extra (build123d, trimesh): uv sync --extra cad"
cad = pytest.mark.skipif(
    not all(importlib.util.find_spec(name) for name in ("build123d", "trimesh")), reason=CAD_REASON
)


def _colors(layout):
    return [VARIETAL_COLOR[v] for v in layout]


def _neighbours_match(colors):
    return [k for k in range(len(colors)) if colors[k] == colors[k - 1]]


# --- Layout and counts (no CAD) -------------------------------------------------


def test_layout_holds_the_config_sectors():
    # The printed wheel is the Rules v3 one (#208: Merlot rare, Bonarda common).
    assert len(SECTOR_LAYOUT) == SECTOR_COUNT == len(V3_ROULETTE_SECTORS) == 14
    assert Counter(SECTOR_LAYOUT) == Counter(V3_ROULETTE_SECTORS)
    assert Counter(SECTOR_LAYOUT)[Varietal.MERLOT] == 1
    assert Counter(SECTOR_LAYOUT)[Varietal.BONARDA] == 2


def test_layout_colors_violet_red_green_with_no_matching_neighbours():
    colors = _colors(SECTOR_LAYOUT)
    assert Counter(colors) == {"violet": 6, "red": 4, "fluorescent_green": 4}
    assert _neighbours_match(colors) == []


def test_same_varietal_never_sits_next_to_itself():
    for k, varietal in enumerate(SECTOR_LAYOUT):
        assert SECTOR_LAYOUT[k - 1] != varietal


def test_layout_follows_a_change_to_the_config_sectors():
    # The v2 sectors (rare Bonarda, two Merlot) spread as well.
    sectors = list(ROULETTE_SECTORS)
    layout = spread_sectors(sectors)
    assert Counter(layout) == Counter(sectors)
    colors = _colors(layout)
    assert Counter(colors) == {"violet": 5, "red": 5, "fluorescent_green": 4}
    assert _neighbours_match(colors) == []


def test_spread_falls_back_to_a_search_and_rejects_unknown_colors():
    # Two colors 7 / 7: the places alone could match; the result must alternate.
    sectors = [Varietal.MALBEC] * 7 + [Varietal.MERLOT] * 7
    assert _neighbours_match(_colors(spread_sectors(sectors))) == []
    with pytest.raises(ValueError, match="print color"):
        spread_sectors([Varietal.MALBEC, "x"])


def test_entries_give_one_plate_group_per_wedge_color():
    entries = roulette_entries()
    for entry in entries:
        PlateEntryJSON.model_validate(entry)
    wedges = Counter()
    for entry in entries:
        if entry["piece"]["type"] == "roulette_wedge":
            wedges[entry["color"]] += entry["count"]
    assert wedges == Counter(_colors(SECTOR_LAYOUT))
    others = [(e["piece"]["type"], e["count"], e["color"]) for e in entries[:3]]
    assert others == [
        ("roulette_base", 1, "black"), ("roulette_pointer", 1, "black"), ("roulette_pin", 1, "black")
    ]
    assert set(wedges) == set(CLUSTER_COLORS)


def test_footprints():
    assert piece_footprint("roulette_base", wheel_diameter=160.0) == CircleFootprint(160.0)
    assert piece_footprint("roulette_pin") == CircleFootprint(PIN_CAP_DIAMETER)
    pointer = piece_footprint("roulette_pointer", "bottle", length=150.0)
    assert isinstance(pointer, RectFootprint)
    assert (pointer.width, pointer.depth) == (pytest.approx(135.0), pytest.approx(19.8))
    with pytest.raises(ValueError, match="style"):
        piece_footprint("roulette_pointer", "spoon", length=150.0)


def test_pin_reaches_into_the_boss():
    shaft = pin_shaft_length(3.0, DEFAULT_END_PLAY)
    assert shaft == pytest.approx(3.0 + 1.5 + 0.8 + BASE_FLOOR + POCKET_DEPTH + BOSS_HEIGHT - 1.0 - 0.5)


def test_pin_pointer_and_cone_sizes_from_test_print_3():
    """#243: the base stays as printed (4.1 mm hole); a thinner pin goes in by
    hand, the hub hole leaves 0.4 mm per side, and a cone carries the pointer."""
    assert BOSS_HOLE_DIAMETER + DEFAULT_PIN_FIT == pytest.approx(4.1)
    assert PIN_DIAMETER == pytest.approx(3.7)
    assert PIN_TIP_CHAMFER == pytest.approx(0.5)
    assert DEFAULT_HUB_CLEARANCE == pytest.approx(0.8)
    assert DEFAULT_END_PLAY == pytest.approx(0.8)
    hub_hole = (PIN_DIAMETER + DEFAULT_HUB_CLEARANCE) / 2
    assert hub_hole < HUB_CONE_TIP_RADIUS < HUB_CONE_BASE_RADIUS < HUB_DIAMETER / 2
    assert HUB_CONE_HEIGHT == pytest.approx(1.5)


# --- CAD ----------------------------------------------------------------------


@cad
def test_base_is_160_mm_with_pockets_ridges_and_a_pin_hole():
    from build123d import Vector

    from acequias.cad.roulette import roulette_base

    base = roulette_base()
    size = base.bounding_box().size
    assert (size.X, size.Y) == (pytest.approx(160.0), pytest.approx(160.0))
    assert size.Z == pytest.approx(BASE_FLOOR + POCKET_DEPTH + BOSS_HEIGHT)
    top = BASE_FLOOR + POCKET_DEPTH
    for k in range(SECTOR_COUNT):
        angle = math.radians(90 - k * 360 / SECTOR_COUNT)
        middle = Vector(50 * math.cos(angle), 50 * math.sin(angle), 0)
        assert base.is_inside(middle + Vector(0, 0, BASE_FLOOR - 0.5))  # pocket floor
        assert not base.is_inside(middle + Vector(0, 0, top - 0.5))  # pocket
        edge = math.radians(90 - (k + 0.5) * 360 / SECTOR_COUNT)
        ridge = Vector(50 * math.cos(edge), 50 * math.sin(edge), top - 0.5)
        assert base.is_inside(ridge)
    assert not base.is_inside(Vector(0, 0, top))  # pin hole
    assert base.is_inside(Vector(0, 0, 0.5))  # floor under the hole
    assert base.is_inside(Vector(PIN_DIAMETER / 2 + 1, 0, top + 1))  # boss
    # The hole is 4.1 mm across, as test print 3 printed it (#243).
    assert not base.is_inside(Vector(2.04, 0, top + 1))
    assert base.is_inside(Vector(2.1, 0, top + 1))


@cad
def test_wedges_sit_in_their_pockets_and_the_pointer_and_pin_clear_everything():
    from acequias.cad.roulette import roulette_assembly

    parts = {name: solid for name, solid, _ in roulette_assembly("cluster")}
    base = parts.pop("base")
    pointer, pin = parts.pop("pointer"), parts.pop("pin")
    assert len(parts) == SECTOR_COUNT
    letters_top = BASE_FLOOR + 1.6  # debossed: nothing over the wedge's top
    for name, wedge in parts.items():
        assert base.intersect(wedge) is None or base.intersect(wedge).volume < 1e-3, name
        assert wedge.bounding_box().max.Z == pytest.approx(letters_top, abs=1e-3)
    boss_top = BASE_FLOOR + POCKET_DEPTH + BOSS_HEIGHT
    assert pointer.bounding_box().min.Z == pytest.approx(boss_top)
    assert boss_top - letters_top >= 2.0
    for other in (base, pin):
        common = pointer.intersect(other)
        assert common is None or common.volume < 1e-3
    common = base.intersect(pin)
    assert common is None or common.volume < 1e-3
    # The pointer touches the base only by its cone's narrow ring (#243): its
    # lowest face is that ring, the plate stands the cone's height over the boss.
    lowest = [f for f in pointer.faces() if all(abs(v.Z - boss_top) < 1e-6 for v in f.vertices())]
    assert len(lowest) == 1
    hub_hole = (PIN_DIAMETER + DEFAULT_HUB_CLEARANCE) / 2
    assert lowest[0].area == pytest.approx(math.pi * (HUB_CONE_TIP_RADIUS**2 - hub_hole**2), rel=1e-3)
    beside = [f for f in pointer.faces() if f.center().Z < boss_top + HUB_CONE_HEIGHT - 1e-6]
    assert all(math.hypot(f.center().X, f.center().Y) <= HUB_CONE_BASE_RADIUS for f in beside)
    # The cap lies end_play over the pointer and is wider than the hub's hole.
    cap_bottom = pin.bounding_box().max.Z - 1.6
    assert cap_bottom - pointer.bounding_box().max.Z == pytest.approx(DEFAULT_END_PLAY)
    assert PIN_CAP_DIAMETER > PIN_DIAMETER + DEFAULT_HUB_CLEARANCE + 2
    # The pin's tip reaches into the boss hole without touching its floor.
    assert 1.0 < pin.bounding_box().min.Z < BASE_FLOOR + POCKET_DEPTH


@cad
@pytest.mark.parametrize("varietal", list(dict.fromkeys(SECTOR_LAYOUT)))
def test_wedge_initials_are_debossed_and_nothing_rises_over_the_top(varietal):
    """#232: the pointer must never catch on the initials."""
    from acequias.cad.markers import VARIETAL_INITIALS
    from acequias.cad.roulette import roulette_wedge
    from acequias.cad.roulette_dims import wedge_box

    wedge = roulette_wedge(varietal)
    box = wedge.bounding_box()
    width, depth = wedge_box(DEFAULT_ROULETTE_DIAMETER, 0.2)
    assert (box.size.X, box.size.Y) == (pytest.approx(width), pytest.approx(depth))
    assert box.min.Z == pytest.approx(0, abs=1e-6)
    assert box.max.Z == pytest.approx(1.6, abs=1e-6)
    assert all(v.Z <= 1.6 + 1e-6 for v in wedge.vertices())
    floors = [f for f in wedge.faces() if abs(f.center().Z - (1.6 - WEDGE_INITIALS_DEPTH)) < 1e-6]
    assert floors, VARIETAL_INITIALS[varietal]
    assert 0.4 <= WEDGE_INITIALS_DEPTH <= 0.6
    plate_top = [f for f in wedge.faces() if abs(f.center().Z - 1.6) < 1e-6 and f.area > 100]
    assert len(plate_top) == 1  # the letters sit inside the top face, not across its edge


@cad
@pytest.mark.parametrize("varietal", [Varietal.TORRONTES, Varietal.MALBEC])
def test_initials_stand_radially_and_are_not_mirrored(varietal):
    """On sector 0 (``+y``) the letters must read left to right along ``+x``
    with their tops toward the rim (``+y``): the capital comes first (left),
    is taller than the lowercase "o", and shares its baseline (bottom)."""
    from acequias.cad.roulette import _wedge_on_axis

    wedge = _wedge_on_axis(varietal, DEFAULT_ROULETTE_DIAMETER, 0.2, 1.6)
    floor = 1.6 - WEDGE_INITIALS_DEPTH
    letters = sorted(
        (f.bounding_box() for f in wedge.faces() if abs(f.center().Z - floor) < 1e-6),
        key=lambda box: box.min.X,
    )
    assert len(letters) == 2
    capital, small = letters
    assert capital.max.X <= small.min.X + 0.5  # capital on the left: not mirrored
    assert capital.max.Y > small.max.Y + 0.5  # capital taller, tops toward the rim
    if varietal is Varietal.TORRONTES:  # "T" and "o" share the baseline
        assert capital.min.Y == pytest.approx(small.min.Y, abs=0.3)


@cad
@pytest.mark.parametrize("style", POINTER_STYLES)
def test_pointer_hub_is_at_its_center_of_mass(style):
    from build123d import CenterOf, Vector

    from acequias.cad.roulette import pointer_hub_offset, roulette_pointer

    pointer = roulette_pointer(style)
    hub = pointer_hub_offset(style)
    com = pointer.center(CenterOf.MASS)
    assert math.hypot(com.X - hub, com.Y) < 0.5
    box = pointer.bounding_box()
    assert box.size.X == pytest.approx(150.0 * POINTER_LENGTH_SHARE[style])
    assert 0.8 * DEFAULT_ROULETTE_DIAMETER < box.size.X < DEFAULT_ROULETTE_DIAMETER
    # The tip reaches the wedges, and no part passes the rim (80 mm).
    tip, tail = box.max.X - hub, hub - box.min.X
    radius = DEFAULT_ROULETTE_DIAMETER / 2
    assert radius - 10 < tip < radius
    assert tail < radius
    if style == "bottle":
        assert max(tip, tail) <= 76.0
    # The hub's hole is free around the pin, through the plate and the cone.
    hole = (PIN_DIAMETER + DEFAULT_HUB_CLEARANCE) / 2
    for z in (1.5, 3.0 + HUB_CONE_HEIGHT - 0.1):
        assert not pointer.is_inside(Vector(hub + hole - 0.05, 0, z))
    assert pointer.is_inside(Vector(hub + 5, 0, 1.5))
    # Printed plate down, the cone on top narrowing upward: no overhang.
    assert box.size.Z == pytest.approx(3.0 + HUB_CONE_HEIGHT)
    assert pointer.is_inside(Vector(hub + HUB_CONE_BASE_RADIUS - 0.1, 0, 3.05))
    assert pointer.is_inside(Vector(hub + HUB_CONE_TIP_RADIUS - 0.1, 0, 4.45))
    assert not pointer.is_inside(Vector(hub + HUB_CONE_TIP_RADIUS + 0.1, 0, 4.45))


@cad
def test_pin_is_capped_and_printable_cap_down():
    from acequias.cad.roulette import roulette_pin

    pin = roulette_pin()
    box = pin.bounding_box()
    assert (box.size.X, box.size.Y) == (pytest.approx(PIN_CAP_DIAMETER), pytest.approx(PIN_CAP_DIAMETER))
    assert box.size.Z == pytest.approx(1.6 + pin_shaft_length(3.0, DEFAULT_END_PLAY))


@cad
@pytest.mark.parametrize(
    "call, name",
    [
        (("roulette_base", {"wheel_diameter": 100}), "wheel_diameter"),
        (("roulette_base", {"pin_fit": -0.1}), "pin_fit"),
        (("roulette_wedge", {"varietal": "x"}), "varietal"),
        (("roulette_wedge", {"varietal": Varietal.MALBEC, "thickness": 2.5}), "thickness"),
        (("roulette_wedge", {"varietal": Varietal.MALBEC, "clearance": 3}), "clearance"),
        (("roulette_pointer", {"style": "spoon"}), "style"),
        (("roulette_pointer", {"style": "arrow", "length": 100}), "length"),
        (("roulette_pointer", {"style": "arrow", "hub_clearance": math.inf}), "hub_clearance"),
        (("roulette_pin", {"pointer_thickness": 1}), "pointer_thickness"),
        (("roulette_pin", {"end_play": 2.5}), "end_play"),
    ],
)
def test_bad_values_are_rejected(call, name):
    from acequias.cad import roulette

    generator, kwargs = call
    with pytest.raises(ValueError, match=name):
        getattr(roulette, generator)(**kwargs)


@cad
def test_registry_builds_the_roulette():
    from acequias.cad.pieces import PIECE_TYPES, build_piece

    assert {"roulette_base", "roulette_wedge", "roulette_pointer", "roulette_pin"} <= set(PIECE_TYPES)
    with pytest.raises(ValueError, match="needs its variant"):
        build_piece("roulette_pointer")
    with pytest.raises(ValueError, match="no variant"):
        build_piece("roulette_pin", "x")
    assert build_piece("roulette_wedge", Varietal.TORRONTES).volume > 0
