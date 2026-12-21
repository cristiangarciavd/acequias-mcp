"""The QR plate (#196, #232): the stored matrices and the two-color plate."""

from importlib.resources import files

import pytest

CAD_REASON = "needs the optional 'cad' extra (build123d, trimesh): uv sync --extra cad"
pytest.importorskip("build123d", reason=CAD_REASON)
trimesh = pytest.importorskip("trimesh", reason=CAD_REASON)

from build_cache import cached  # noqa: E402

from acequias.cad.hex_tile import export_stl  # noqa: E402
from acequias.cad.qr_plate import (  # noqa: E402
    MIN_MODULE,
    QR_LANGUAGES,
    QR_URLS,
    QUIET_ZONE,
    qr_matrix,
    qr_plate,
    qr_plate_parts,
)

VERSION = 4
"""Both URLs (54 and 53 bytes) need QR version 4 at error correction M."""

parts = cached(qr_plate_parts)
"""``qr_plate_parts``, each language built once per run (#288)."""

SIDE = 4 * VERSION + 17 + 2 * QUIET_ZONE
"""Modules across the stored matrix: the version-4 code and its quiet zone."""

FINDER = [
    [1, 1, 1, 1, 1, 1, 1],
    [1, 0, 0, 0, 0, 0, 1],
    [1, 0, 1, 1, 1, 0, 1],
    [1, 0, 1, 1, 1, 0, 1],
    [1, 0, 1, 1, 1, 0, 1],
    [1, 0, 0, 0, 0, 0, 1],
    [1, 1, 1, 1, 1, 1, 1],
]


def _header(language):
    text = (files("acequias.cad") / "data" / f"qr_{language}.txt").read_text(encoding="ascii")
    return [line for line in text.splitlines() if line.startswith("#")]


@pytest.mark.parametrize("language", QR_LANGUAGES)
def test_matrix_is_square_with_the_version_4_module_count(language):
    matrix = qr_matrix(language)
    assert len(matrix) == SIDE == 41
    assert all(len(row) == SIDE for row in matrix)
    # URL length fits version 4 at M (62 bytes) but not version 3 (42 bytes).
    assert 42 < len(QR_URLS[language].encode()) <= 62


@pytest.mark.parametrize("language", QR_LANGUAGES)
def test_matrix_has_its_quiet_zone_and_finder_patterns(language):
    matrix = qr_matrix(language)
    q = QUIET_ZONE
    for i, row in enumerate(matrix):
        for j, dark in enumerate(row):
            if min(i, j) < q or max(i, j) >= SIDE - q:
                assert not dark, (i, j)
    code = SIDE - 2 * q
    for top, left in ((q, q), (q, q + code - 7), (q + code - 7, q)):
        block = [[int(matrix[top + i][left + j]) for j in range(7)] for i in range(7)]
        assert block == FINDER


@pytest.mark.parametrize("language", QR_LANGUAGES)
def test_matrix_file_names_its_url_and_the_segno_command(language):
    header = "\n".join(_header(language))
    url = QR_URLS[language]
    assert url in header
    assert f"uvx segno==1.6.6 --error M --border 4 --output qr_{language}.txt {url}" in header


def test_the_two_matrices_differ():
    assert qr_matrix("reglas") != qr_matrix("rules")


@pytest.mark.parametrize("language", QR_LANGUAGES)
def test_plate_size_module_size_and_watertight_stl(language, tmp_path):
    plate = qr_plate(language)
    box = plate.bounding_box()
    assert (box.size.X, box.size.Y) == pytest.approx((45.0, 45.0), abs=0.01)
    assert box.size.Z == pytest.approx(1.6, abs=0.001)
    assert box.min.Z == pytest.approx(0, abs=1e-6)
    assert box.center().X == pytest.approx(0, abs=0.01)
    assert box.center().Y == pytest.approx(0, abs=0.01)
    assert 45.0 / SIDE >= MIN_MODULE

    # The plate and every raised module, 0.6 mm high; no label.
    module = 45.0 / SIDE
    dark = sum(map(sum, qr_matrix(language)))
    expected = 45.0 * 45.0 * 1.0 + 0.6 * dark * module**2
    assert plate.volume == pytest.approx(expected, rel=0.01)

    mesh = trimesh.load_mesh(export_stl(plate, tmp_path / f"qr_{language}.stl"))
    assert mesh.is_watertight
    assert list(mesh.extents) == pytest.approx([45.0, 45.0, 1.6], abs=0.02)


@pytest.mark.parametrize("language", QR_LANGUAGES)
def test_two_color_parts_share_a_frame_and_do_not_overlap(language, tmp_path):
    base, code = parts(language)
    bb, cb = base.bounding_box(), code.bounding_box()
    assert (bb.size.X, bb.size.Y, bb.size.Z) == pytest.approx((45.0, 45.0, 1.0), abs=0.01)
    assert bb.min.Z == pytest.approx(0, abs=1e-6)
    # The modules sit on the base's top, inside the quiet zone.
    assert cb.min.Z == pytest.approx(1.0, abs=1e-6)
    assert cb.max.Z == pytest.approx(1.6, abs=1e-6)
    inner = 45.0 / SIDE * (SIDE - 2 * QUIET_ZONE)
    assert (cb.size.X, cb.size.Y) == pytest.approx((inner, inner), abs=0.05)
    common = base.intersect(code)
    assert common is None or common.volume < 1e-6
    module = 45.0 / SIDE
    dark = sum(map(sum, qr_matrix(language)))
    # Each square grows _GROW per side so corner-touching squares overlap.
    assert code.volume == pytest.approx(0.6 * dark * module**2, rel=0.03)
    for part, shape in (("base", base), ("code", code)):
        mesh = trimesh.load_mesh(export_stl(shape, tmp_path / f"{language}-{part}.stl"))
        assert mesh.is_watertight, part


@pytest.mark.parametrize("language", QR_LANGUAGES)
def test_the_code_is_every_dark_module_and_nothing_else(language):
    # ``code.is_inside(point)``, with one classifier for every point (#288):
    # build123d's ``is_inside`` loads the shape again for each point.
    from OCP.BRepClass3d import BRepClass3d_SolidClassifier
    from OCP.gp import gp_Pnt
    from OCP.TopAbs import TopAbs_IN

    base, code = parts(language)
    matrix = qr_matrix(language)
    module = 45.0 / SIDE
    classifier = BRepClass3d_SolidClassifier(code.wrapped)
    for i in range(0, SIDE, 3):
        for j in range(0, SIDE, 3):
            x = -22.5 + (j + 0.5) * module
            y = 22.5 - (i + 0.5) * module
            classifier.Perform(gp_Pnt(x, y, 1.3), 1.0e-6)
            inside = classifier.State() == TopAbs_IN or classifier.IsOnAFace()
            assert inside == matrix[i][j], (i, j)


@pytest.mark.parametrize(
    ("kwargs", "name"),
    [
        ({"language": "es"}, "language"),
        ({"language": "rules", "size": 40.0}, "size"),
        ({"language": "rules", "size": float("nan")}, "size"),
        ({"language": "rules", "base_height": 0.7}, "base_height"),
        ({"language": "rules", "module_height": 0.3}, "module_height"),
    ],
)
def test_bad_sizes_raise_naming_the_parameter(kwargs, name):
    with pytest.raises(ValueError, match=name):
        qr_plate(**kwargs)
