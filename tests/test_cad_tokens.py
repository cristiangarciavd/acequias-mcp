import math
import subprocess
import sys
import textwrap

import pytest

CAD_REASON = "needs the optional 'cad' extra (build123d, trimesh): uv sync --extra cad"
pytest.importorskip("build123d", reason=CAD_REASON)
trimesh = pytest.importorskip("trimesh", reason=CAD_REASON)

import numpy as np  # noqa: E402
from build123d import Axis, GeomType, Solid  # noqa: E402
from OCP.BRepAdaptor import BRepAdaptor_Surface  # noqa: E402

from acequias.cad.hex_tile import export_stl, hex_tile  # noqa: E402
from acequias.cad.tokens import (  # noqa: E402
    MIN_GRAPE_DIAMETER,
    MIN_GRAPE_TIERS,
    VALUE_DEPTH,
    VALUE_FONT_RATIO,
    debt_token,
    grape_cluster,
    grape_radius,
)

# (name, builder, footprint diameter, height, z tolerance of the bbox)
PIECES = {
    "grape": (lambda: grape_cluster(), 14.0, 15.0, 0.05),
    "debt1": (lambda: debt_token(1), 10.0, 2.0, 0.01),
    "debt2": (lambda: debt_token(2), 12.0, 2.0, 0.01),
    "debt5": (lambda: debt_token(5), 14.0, 2.0, 0.01),
    "debt10": (lambda: debt_token(10), 16.0, 2.0, 0.01),
}
DEBT_VALUES = (1, 2, 5, 10)
# Diameter in mm of each value's token (#225).
DEBT_SIZES = {1: 10.0, 2: 12.0, 5: 14.0, 10: 16.0}
# Other grape sizes across the allowed range: the smallest base and height,
# the tallest for the smallest base, a wide one, exactly 1.5 x the base.
GRAPE_SIZES = [(8, 6), (8, 12), (20, 10), (10, 15)]
GAME_MODULES = (
    "acequias.hex",
    "acequias.model",
    "acequias.config",
    "acequias.flow",
    "acequias.board",
    "acequias.assembly",
    "acequias.scoring",
)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """Each piece's solid and its STL reloaded with trimesh, built once."""
    folder = tmp_path_factory.mktemp("tokens")
    out = {}
    for name, (build, *_rest) in PIECES.items():
        solid = build()
        mesh = trimesh.load_mesh(export_stl(solid, folder / f"{name}.stl"))
        out[name] = (solid, mesh)
    return out


@pytest.fixture(scope="module")
def grape_sizes(tmp_path_factory):
    """A function giving the solid and reloaded STL of a grape size, cached."""
    folder = tmp_path_factory.mktemp("grapes")
    cache = {}

    def get(size):
        if size not in cache:
            solid = grape_cluster(*size)
            path = folder / f"grape_{size[0]}x{size[1]}.stl"
            cache[size] = (solid, trimesh.load_mesh(export_stl(solid, path)))
        return cache[size]

    return get


def _check_printable(mesh, footprint):
    """The shared mesh checks: one watertight body, no supports, footprint."""
    assert mesh.is_watertight
    assert len(mesh.split(only_watertight=False)) == 1
    down = mesh.face_normals[:, 2] < -0.71
    assert down.any()
    down_z = mesh.vertices[mesh.faces[down]][..., 2]
    assert np.abs(down_z).max() <= 0.001
    rho = np.hypot(mesh.vertices[:, 0], mesh.vertices[:, 1])
    assert rho.max() <= footprint / 2 + 0.01


def _check_bbox(mesh, footprint, height, z_tol):
    (x0, y0, z0), (x1, y1, z1) = mesh.bounds
    assert x1 - x0 == pytest.approx(footprint, abs=0.05)
    assert y1 - y0 == pytest.approx(footprint, abs=0.05)
    assert z1 - z0 == pytest.approx(height, abs=z_tol)
    assert z0 == pytest.approx(0.0, abs=1e-6)
    assert (x0 + x1) / 2 == pytest.approx(0.0, abs=0.05)
    assert (y0 + y1) / 2 == pytest.approx(0.0, abs=0.05)


# Frame and shared checks


@pytest.mark.parametrize("name", PIECES)
def test_piece_is_one_valid_solid(built, name):
    solid, _ = built[name]
    assert isinstance(solid, Solid)
    assert solid.is_valid


@pytest.mark.parametrize("name", PIECES)
def test_stl_is_one_watertight_body_without_supports_inside_footprint(built, name):
    _, footprint, _, _ = PIECES[name]
    _check_printable(built[name][1], footprint)


@pytest.mark.parametrize("name", PIECES)
def test_bounding_box_is_centered_on_z_zero(built, name):
    _, footprint, height, z_tol = PIECES[name]
    _check_bbox(built[name][1], footprint, height, z_tol)


@pytest.mark.parametrize("size", GRAPE_SIZES)
def test_grape_cluster_other_sizes_print(grape_sizes, size):
    base_diameter, height = size
    mesh = grape_sizes(size)[1]
    _check_printable(mesh, base_diameter)
    _check_bbox(mesh, base_diameter, height, 0.05)


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf, 0, -1])
@pytest.mark.parametrize(
    ("build", "name"),
    [
        (lambda v: grape_cluster(base_diameter=v), "base_diameter"),
        (lambda v: grape_cluster(height=v), "height"),
        (lambda v: debt_token(1, diameter=v), "diameter"),
        (lambda v: debt_token(10, diameter=v), "diameter"),
        (lambda v: debt_token(1, thickness=v), "thickness"),
        (lambda v: debt_token(10, thickness=v), "thickness"),
    ],
)
def test_sizes_not_finite_or_not_positive_raise_naming_them(build, name, value):
    with pytest.raises(ValueError, match=name):
        build(value)


# Grape cluster


def _spheres(solid):
    """(x, y, z, radius) of every distinct grape sphere."""
    found = {}
    for face in solid.faces():
        if face.geom_type != GeomType.SPHERE:
            continue
        sphere = BRepAdaptor_Surface(face.wrapped).Sphere()
        c = sphere.Location()
        key = (round(c.X(), 3), round(c.Y(), 3), round(c.Z(), 3))
        found[key] = sphere.Radius()
    return [(*k, r) for k, r in found.items()]


def test_grapes_are_at_least_2_mm_across():
    assert MIN_GRAPE_DIAMETER == 2.0
    for size in [(14, 15), (8, 6), (8, 12), (100, 6), (8, 8)]:
        assert 2 * grape_radius(*size) >= MIN_GRAPE_DIAMETER


def test_every_grape_sphere_is_at_least_2_mm(built):
    spheres = _spheres(built["grape"][0])
    assert len(spheres) > 10
    for *_center, radius in spheres:
        assert 2 * radius >= MIN_GRAPE_DIAMETER


@pytest.mark.parametrize("size", [None] + GRAPE_SIZES)
def test_grapes_stack_in_tiers_widest_at_the_bottom(built, grape_sizes, size):
    solid = built["grape"][0] if size is None else grape_sizes(size)[0]
    centers = _spheres(solid)
    tiers = {}
    for x, y, z, r in centers:
        tiers.setdefault(round(z, 2), []).append(math.hypot(x, y) + r)
    assert len(tiers) >= MIN_GRAPE_TIERS
    widths = [max(tiers[z]) for z in sorted(tiers)]
    assert widths == sorted(widths, reverse=True)
    assert widths[0] > widths[1]
    # A ring of several grapes at the bottom, a single grape on top.
    assert len(tiers[min(tiers)]) > 1
    assert len(tiers[max(tiers)]) == 1


def test_bottom_faces_form_a_full_disc(built):
    mesh = built["grape"][1]
    on_plate = np.all(np.abs(mesh.vertices[mesh.faces][..., 2]) <= 0.001, axis=1)
    area = mesh.area_faces[on_plate].sum()
    assert area == pytest.approx(math.pi * 7.0**2, rel=0.01)


def test_center_of_mass_is_over_the_base(built):
    x, y, _ = built["grape"][1].center_mass
    assert abs(x) <= 14 / 4
    assert abs(y) <= 14 / 4


def test_base_fits_on_a_vineyard_tile_with_1_mm_to_spare(built):
    tile = hex_tile(16, 4, 0.2)
    top = tile.faces().sort_by(Axis.Z)[-1]
    corners = [(v.X, v.Y) for v in top.vertices()]
    base_radius = built["grape"][0].bounding_box().size.X / 2
    assert base_radius == pytest.approx(7.0, abs=0.05)
    inscribed = math.sqrt(3) / 2 * (16 - 2 * 0.2 / math.sqrt(3))
    assert inscribed == pytest.approx(13.65, abs=0.01)
    # Distance from the center to each edge line of the tile's outline.
    for i, (ax, ay) in enumerate(corners):
        bx, by = corners[(i + 1) % len(corners)]
        distance = abs(ax * by - ay * bx) / math.hypot(bx - ax, by - ay)
        assert distance == pytest.approx(inscribed, abs=0.01)
        assert distance - base_radius >= 1.0


@pytest.mark.parametrize(
    ("kwargs", "name"),
    [
        ({"base_diameter": 10, "height": 15.01}, "height"),
        ({"base_diameter": 14, "height": 21.01}, "height"),
        ({"base_diameter": 7.99}, "base_diameter"),
        ({"base_diameter": 4}, "base_diameter"),
        ({"height": 5.99}, "height"),
        ({"height": 1}, "height"),
    ],
)
def test_grape_cluster_limits_raise_naming_the_parameter(kwargs, name):
    with pytest.raises(ValueError, match=name):
        grape_cluster(**kwargs)


# Debt token


def test_debt_constants():
    from acequias.cad import tokens

    assert tokens.DEBT_VALUES == DEBT_VALUES
    assert VALUE_DEPTH == 1.0
    assert VALUE_FONT_RATIO == 0.6
    assert tokens.MIN_DEBT_THICKNESS == pytest.approx(1.8)
    assert tokens.MIN_DEBT_DIAMETER == 9.0
    assert tokens.DEBT_DIAMETERS == DEBT_SIZES
    assert min(DEBT_SIZES.values()) >= tokens.MIN_DEBT_DIAMETER


@pytest.mark.parametrize("value", DEBT_VALUES)
def test_each_value_has_its_own_diameter(built, value):
    box = built[f"debt{value}"][0].bounding_box()
    assert box.size.X == pytest.approx(DEBT_SIZES[value], abs=0.01)
    assert box.size.Y == pytest.approx(DEBT_SIZES[value], abs=0.01)
    # An explicit diameter still wins.
    assert debt_token(value, diameter=12.0).bounding_box().size.X == pytest.approx(12.0, abs=0.01)


def _digit_area(value, diameter):
    from acequias.cad.text import text_faces

    return sum(face.area for face in text_faces(str(value), VALUE_FONT_RATIO * diameter))


@pytest.mark.parametrize("value", DEBT_VALUES)
def test_volume_is_disc_minus_the_debossed_value(built, value):
    radius = DEBT_SIZES[value] / 2
    disc = math.pi * radius**2 * 2.0
    formula = disc - _digit_area(value, DEBT_SIZES[value]) * VALUE_DEPTH
    solid, mesh = built[f"debt{value}"]
    assert solid.volume == pytest.approx(formula, rel=0.002)
    assert mesh.volume == pytest.approx(formula, rel=0.005)
    assert disc - solid.volume > 2.0  # the value is cut, not just drawn


@pytest.mark.parametrize("value", DEBT_VALUES)
def test_value_is_debossed_with_a_solid_floor_and_rim(built, value):
    from acequias.cad.text import text_faces

    solid = built[f"debt{value}"][0]
    radius = DEBT_SIZES[value] / 2
    grid = [(-4.0 + 0.25 * i, -4.0 + 0.25 * j) for i in range(33) for j in range(33)]
    grid = [(x, y) for x, y in grid if math.hypot(x, y) < radius - 0.5]  # on the disc
    cut = [(x, y) for x, y in grid if not solid.is_inside((x, y, 2.0 - VALUE_DEPTH / 2))]
    assert len(cut) >= 10
    for x, y in cut:
        assert solid.is_inside((x, y, 2.0 - VALUE_DEPTH - 0.1)), (x, y)
    # The digits scale with the token and stay inside a full-height rim of at
    # least MIN_WALL.
    faces = text_faces(str(value), VALUE_FONT_RATIO * DEBT_SIZES[value])
    assert max(math.hypot(v.X, v.Y) for f in faces for v in f.vertices()) < radius - 0.8
    for angle in range(0, 360, 30):
        a = math.radians(angle)
        assert solid.is_inside(((radius - 0.4) * math.cos(a), (radius - 0.4) * math.sin(a), 1.9))


def test_values_differ_in_shape(built):
    volumes = [built[f"debt{v}"][0].volume for v in DEBT_VALUES]
    assert len({round(v, 1) for v in volumes}) == len(DEBT_VALUES)


@pytest.mark.parametrize("value", [0, 3, 6, 20, -1, 1.0, "1", True, None, 5.0, 10.0])
def test_value_must_be_int_1_2_5_or_10(value):
    with pytest.raises(ValueError, match="value"):
        debt_token(value)


@pytest.mark.parametrize("value", [1, 10])
@pytest.mark.parametrize(
    ("kwargs", "name", "ok"),
    [
        ({"diameter": 8.99}, "diameter", False),
        ({"diameter": 9.01}, "diameter", True),
        ({"thickness": 1.79}, "thickness", False),
        ({"thickness": 1.81}, "thickness", True),
    ],
)
def test_debt_token_size_limits(value, kwargs, name, ok):
    if ok:
        solid = debt_token(value, **kwargs)
        assert solid.is_valid
    else:
        with pytest.raises(ValueError, match=name):
            debt_token(value, **kwargs)


def test_debt_token_other_size_prints(tmp_path):
    mesh = trimesh.load_mesh(export_stl(debt_token(10, 20, 3), tmp_path / "d.stl"))
    _check_printable(mesh, 20)
    _check_bbox(mesh, 20, 3, 0.01)


# Imports


def test_game_and_server_do_not_load_tokens():
    code = f"""
        import sys
        for name in {GAME_MODULES!r} + ("server", "server.app", "acequias.cad"):
            __import__(name)
        print("acequias.cad.tokens" in sys.modules)
    """
    result = subprocess.run(
        [sys.executable, "-c", textwrap.dedent(code)],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "False"
