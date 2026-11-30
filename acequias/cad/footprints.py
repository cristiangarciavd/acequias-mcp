"""The plate footprint of every printable piece, from its sizes.

``piece_footprint(piece_type, variant, **params)`` takes the same arguments
as ``acequias.cad.pieces.build_piece`` and returns the outline the piece
covers on the print plate, for ``acequias.plate.layout_plates``:

- ``"terrain"`` and ``"canal"``: ``HexFootprint(side - 2 * clearance / sqrt(3))``,
  the hex outline shrunk by ``clearance`` on every edge
- ``"floodgate"``: ``RectFootprint(height, thickness)``, the gate lying on
  its side (the inverted-T profile), as it is printed
- ``"owner_token"``: ``CircleFootprint(cap_diameter)``
- ``"grape_cluster"``: ``CircleFootprint(base_diameter)``
- ``"debt_token"``: ``CircleFootprint(diameter)``
- ``"qr_plate"``: ``RectFootprint(size, size)``
- ``"vineyard_cluster"``: ``RectFootprint(base_diameter, 0.75 * base_diameter)``,
  the round cluster cut by its two flat sides (``CLUSTER_FLAT_RATIO``)
- ``"bodega_token"``: ``CircleFootprint(base_diameter)``
- ``"action_die_net"``: the cross net's bounding rectangle (``"prototype"``:
  its 2 tiles), see ``_die_footprint``
- ``"roulette_base"``: ``CircleFootprint(wheel_diameter)``; ``"roulette_pin"``:
  ``CircleFootprint(PIN_CAP_DIAMETER)``
- ``"roulette_wedge"``: ``RectFootprint(*wedge_box(wheel_diameter, clearance))``
- ``"roulette_pointer"``: its own length (``POINTER_LENGTH_SHARE[style] * length``)
  by ``POINTER_WIDTH_RATIO[style]`` times that
- ``"river_segment"``: ``RectFootprint(*segment_size(players, side))``;
  ``"river_inlay"``: ``RectFootprint(*inlay_size(players, side, clearance))``
  (``acequias.cad.river_dims``)
- ``"box_base"``: ``RectFootprint(*box_layout(...).size)`` (its river pocket
  sets it too); ``"box_lid"``: that, at the default river pocket, grown by
  ``lid_fit + wall`` on every side (``acequias.cad.box_dims``)

Unlike ``acequias.cad.pieces`` this module imports neither build123d nor
trimesh, so the layout needs no CAD. It reads only the sizes that set the
outline and fills in no defaults: pass every one of them (a test checks
each footprint against the built solid's bounding box).
"""

from __future__ import annotations

import math
from typing import Any

from acequias.hex import SQRT3
from acequias.cad.box_dims import box_layout, lid_size
from acequias.cad.river_dims import inlay_size, segment_size
from acequias.cad.roulette_dims import (
    PIN_CAP_DIAMETER,
    POINTER_LENGTH_SHARE,
    POINTER_WIDTH_RATIO,
    wedge_box,
)
from acequias.plate import CircleFootprint, Footprint, HexFootprint, RectFootprint

CLUSTER_FLAT_RATIO = 0.75
"""``acequias.cad.markers.CLUSTER_FLAT_RATIO``, repeated so no CAD is imported."""


def piece_footprint(piece_type: str, variant: object = None, **params: Any) -> Footprint:
    """The plate footprint of one piece of ``piece_type`` with sizes ``params`` (mm).

    ``variant`` is accepted so the call matches ``build_piece``; only the
    action die's part, a roulette pointer's style and a river segment's
    player count change a footprint.
    ``params`` may hold sizes the footprint does not use.

    Raises ``ValueError`` for an unknown type, a missing size, or a
    footprint that is not positive (for example a clearance that eats the
    whole hex).
    """
    if piece_type in ("terrain", "canal"):
        side = _size(piece_type, params, "side")
        clearance = _size(piece_type, params, "clearance")
        return HexFootprint(side - 2 * clearance / SQRT3)
    if piece_type == "floodgate":
        # Printed on its side: the T profile, height by thickness.
        return RectFootprint(
            _size(piece_type, params, "height"), _size(piece_type, params, "thickness")
        )
    if piece_type == "owner_token":
        return CircleFootprint(_size(piece_type, params, "cap_diameter"))
    if piece_type == "grape_cluster":
        return CircleFootprint(_size(piece_type, params, "base_diameter"))
    if piece_type == "debt_token":
        return CircleFootprint(_size(piece_type, params, "diameter"))
    if piece_type == "qr_plate":
        size = _size(piece_type, params, "size")
        return RectFootprint(size, size)
    if piece_type == "vineyard_cluster":
        base = _size(piece_type, params, "base_diameter")
        return RectFootprint(base, CLUSTER_FLAT_RATIO * base)
    if piece_type == "bodega_token":
        return CircleFootprint(_size(piece_type, params, "base_diameter"))
    if piece_type == "action_die_net":
        return _die_footprint(piece_type, variant, params)
    if piece_type == "roulette_base":
        return CircleFootprint(_size(piece_type, params, "wheel_diameter"))
    if piece_type == "roulette_pin":
        return CircleFootprint(PIN_CAP_DIAMETER)
    if piece_type == "roulette_wedge":
        diameter = _size(piece_type, params, "wheel_diameter")
        return RectFootprint(*wedge_box(diameter, _size(piece_type, params, "clearance")))
    if piece_type == "roulette_pointer":
        if variant not in POINTER_WIDTH_RATIO:
            raise ValueError(f"the footprint of a roulette_pointer needs its style, got {variant!r}")
        length = POINTER_LENGTH_SHARE[variant] * _size(piece_type, params, "length")
        return RectFootprint(length, POINTER_WIDTH_RATIO[variant] * length)
    if piece_type == "river_segment":
        return RectFootprint(*segment_size(variant, _size(piece_type, params, "side")))
    if piece_type == "river_inlay":
        side = _size(piece_type, params, "side")
        return RectFootprint(*inlay_size(variant, side, _size(piece_type, params, "clearance")))
    if piece_type in ("box_base", "box_lid"):
        sizes = [_size(piece_type, params, name)
                 for name in ("wall", "pocket_clearance", "well_clearance")]
        if piece_type == "box_base":
            river = [_size(piece_type, params, n) for n in ("river_length", "river_width")]
            return RectFootprint(*box_layout(*sizes, river_length=river[0], river_width=river[1]).size)
        return RectFootprint(*lid_size(box_layout(*sizes), _size(piece_type, params, "lid_fit")))
    raise ValueError(f"no footprint for piece type {piece_type!r}")


def _die_footprint(piece_type: str, variant: object, params: dict[str, Any]) -> RectFootprint:
    """The rectangle of the die net (``acequias.cad.fold_die``), from its sizes.

    Tile centers in the net are ``2 * e`` apart, ``e`` the fold line's
    distance from the cube's center along each face; each tile reaches
    ``m`` from its center, the farther of its edge balls and its outer
    corner on the 45 degree edge.
    """
    size = _size(piece_type, params, "size")
    radius = _size(piece_type, params, "edge_radius")
    half_gap = _size(piece_type, params, "fold_gap") / 2
    wall = _size(piece_type, params, "wall")
    ball = _size(piece_type, params, "ball_diameter") / 2
    h = size / 2
    e = h - radius + radius / math.sqrt(2)
    outer = h - radius + radius * math.cos(math.pi / 4 + math.asin(half_gap / radius))
    # The edge balls (fold_die._ball_offsets, BALL_INSET = 0.1 mm).
    u = (half_gap + 0.1) / math.sqrt(2)
    k = 2 * radius - wall - u
    m = max(outer, h - radius - k + math.sqrt(2 * k * k - 2 * u * u) - u + ball)
    if variant == "prototype":
        return RectFootprint(2 * e + 2 * m, 2 * m)
    return RectFootprint(6 * e + 2 * m, 4 * e + 2 * m)


def _size(piece_type: str, params: dict[str, Any], name: str) -> Any:
    if name not in params:
        raise ValueError(f"the footprint of a {piece_type} piece needs {name!r}")
    return params[name]
