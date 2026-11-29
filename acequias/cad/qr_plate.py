"""The QR plate: a printed QR code to the online rulebook, glued inside the box.

``qr_plate_parts(language)`` gives two bodies in the same frame for a
two-color print (test print 3, #232): the white base plate and the black QR
modules raised on it. Load both STLs as parts of one object and give each its
filament. ``qr_plate(language)`` is the two fused, for checks and the box.
There is no text: the code alone, so nothing competes with it for the scan.

The QR matrices are stored as text in ``acequias/cad/data/qr_<language>.txt``
(one row per line, ``1`` dark, ``0`` light, the 4-module quiet zone
included, ``#`` lines are comments). They were made once with ``uvx segno``
(not a project dependency); each file's header holds the exact command.

CAD frame (as in ``acequias.cad.hex_tile``): ``x`` east, ``y`` north, ``z``
up, in mm. The plate is centered at ``x = y = 0`` with its bottom face on
``z = 0``.

Needs the optional ``cad`` extra (``uv sync --extra cad``).
"""

from __future__ import annotations

from importlib.resources import files

from build123d import Compound, Face, Pos, Solid, extrude

from acequias.cad.tokens import _check_size, _single_solid

QR_LANGUAGES: tuple[str, ...] = ("reglas", "rules")
"""The plate variants: the Spanish and the English rulebook."""

QR_URLS: dict[str, str] = {
    "reglas": "https://cristiangarciavd.github.io/acequias-mcp/reglas/",
    "rules": "https://cristiangarciavd.github.io/acequias-mcp/rules/",
}
"""The URL each stored matrix encodes."""

QUIET_ZONE = 4
"""Light modules around the code, included in the stored matrix."""

DEFAULT_QR_SIZE = 45.0
"""Side in mm of the square plate, which is the code with its quiet zone."""

DEFAULT_QR_BASE_HEIGHT = 1.0
"""Thickness in mm of the plate under the modules."""

DEFAULT_QR_MODULE_HEIGHT = 0.6
"""How far in mm the dark modules rise above the plate."""

MIN_MODULE = 1.0
"""Smallest QR module in mm, so a phone reads the printed code."""

MIN_WALL = 0.8
"""Thinnest wall in mm (two 0.4 mm nozzle widths): the plate under the modules."""

MIN_RAISE = 0.4
"""Lowest module height in mm: two 0.2 mm layers of the second color."""

_GROW = 0.01
"""Each raised square grows this much on every side, so squares that touch
only at a corner overlap and the mesh stays manifold."""

def qr_matrix(language: str) -> list[list[bool]]:
    """The stored QR matrix for ``language``, top row first, ``True`` dark.

    Raises ``ValueError`` for an unknown language.
    """
    _check_language(language)
    text = (files("acequias.cad") / "data" / f"qr_{language}.txt").read_text(encoding="ascii")
    rows = [line.strip() for line in text.splitlines()]
    return [[cell == "1" for cell in row] for row in rows if row and not row.startswith("#")]


def qr_plate_parts(
    language: str,
    size: float = DEFAULT_QR_SIZE,
    base_height: float = DEFAULT_QR_BASE_HEIGHT,
    module_height: float = DEFAULT_QR_MODULE_HEIGHT,
) -> tuple[Solid, Solid | Compound]:
    """The QR plate for ``language`` as ``(base, code)``, all sizes in mm.

    ``base`` is a ``size`` x ``size`` x ``base_height`` plate, bottom on
    ``z = 0``. ``code`` is the dark modules, from ``z = base_height`` up
    ``module_height``, in the same frame, so the two do not overlap. The
    code with its quiet zone fills the plate, so each module is ``size``
    divided by the matrix side. ``code`` is a compound: the modules are
    separate islands.

    Raises ``ValueError`` naming the parameter for an unknown ``language``,
    a size that is not finite or not above 0, a module under ``MIN_MODULE``,
    a ``base_height`` under ``MIN_WALL``, or a ``module_height`` under
    ``MIN_RAISE``.
    """
    matrix = qr_matrix(language)
    for name, value in (
        ("size", size),
        ("base_height", base_height),
        ("module_height", module_height),
    ):
        _check_size(name, value)
    count = len(matrix)
    module = size / count
    if module < MIN_MODULE:
        raise ValueError(
            f"size must be >= {count * MIN_MODULE:g} mm for {MIN_MODULE} mm modules "
            f"({count} modules across), got {size!r}"
        )
    if base_height < MIN_WALL:
        raise ValueError(f"base_height must be >= {MIN_WALL} mm, got {base_height!r}")
    if module_height < MIN_RAISE:
        raise ValueError(f"module_height must be >= {MIN_RAISE} mm, got {module_height!r}")
    top = size / 2

    squares: list[tuple[float, float, float, float]] = []  # x0, y0, width, height
    for i, row in enumerate(matrix):
        for j, length in _runs(row):
            squares.append((-size / 2 + j * module, top - (i + 1) * module, length * module, module))

    base = Pos(-size / 2, -size / 2, 0) * Solid.make_box(size, size, base_height)
    # Union the squares in 2D first (much faster than fusing hundreds of
    # boxes), then extrude them on top of the base.
    faces = [
        Pos(x0 - _GROW, y0 - _GROW, 0)
        * Face.make_rect(width + 2 * _GROW, height + 2 * _GROW).translate(
            (width / 2 + _GROW, height / 2 + _GROW, 0)
        )
        for x0, y0, width, height in squares
    ]
    outline = faces[0].fuse(*faces[1:]).clean()
    code = Pos(0, 0, base_height) * extrude(outline, module_height)
    return base, code


def qr_plate(
    language: str,
    size: float = DEFAULT_QR_SIZE,
    base_height: float = DEFAULT_QR_BASE_HEIGHT,
    module_height: float = DEFAULT_QR_MODULE_HEIGHT,
) -> Solid:
    """``qr_plate_parts`` fused into one solid: the plate with the modules raised.

    The plate is ``size`` x ``size`` and ``base_height + module_height``
    high. Same errors as ``qr_plate_parts``.
    """
    base, code = qr_plate_parts(language, size, base_height, module_height)
    return _single_solid(base.fuse(code).clean(), "qr_plate")


def _runs(row: list[bool]) -> list[tuple[int, int]]:
    """The ``(start, length)`` of each run of ``True`` cells in ``row``."""
    runs: list[tuple[int, int]] = []
    start = None
    for j, cell in enumerate([*row, False]):
        if cell and start is None:
            start = j
        elif not cell and start is not None:
            runs.append((start, j - start))
            start = None
    return runs


def _check_language(language: object) -> None:
    if language not in QR_LANGUAGES:
        allowed = ", ".join(f'"{name}"' for name in QR_LANGUAGES)
        raise ValueError(f"language must be one of {allowed}, got {language!r}")
