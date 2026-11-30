"""How many of the Rules v3 markers a set holds, and in which color.

- 20 vineyard clusters: 3 of each common varietal, 1 Merlot and 1 Cabernet
  Franc (the rare ones, #208), printed in the color of their roulette sector
  (``CLUSTER_COLORS``: violet, red, fluorescent green)
- per player, in the player's color: ``OWNER_PEGS_PER_PLAYER`` owner pegs
  (``owner_token``, spares included) and ``BODEGAS_PER_PLAYER`` bodega
- shared (#217): ``FLOODGATES_IN_SET`` floodgates and ``DEBT_TOKENS_IN_SET``
  debt tokens by value (players make change freely)

``cluster_entries()``, ``player_entries(color)`` and
``shared_entries(color)`` give those counts as
``build_plate`` entries (``{"piece": ..., "count": ..., "color": ...}``),
pieces at their default sizes. Like ``acequias.cad.footprints`` this module
imports no CAD, so it runs without the ``cad`` extra.
"""

from __future__ import annotations

from typing import Any

from acequias.model import Varietal

CLUSTER_COLORS: dict[str, tuple[Varietal, ...]] = {
    "violet": (Varietal.MALBEC, Varietal.SYRAH, Varietal.BONARDA),
    "red": (Varietal.CABERNET_SAUVIGNON, Varietal.MERLOT, Varietal.CABERNET_FRANC),
    "fluorescent_green": (Varietal.TORRONTES, Varietal.CHARDONNAY),
}
"""The print color of each varietal's clusters (the roulette's sector colors)."""

CLUSTERS_PER_VARIETAL: dict[Varietal, int] = {
    Varietal.MALBEC: 3,
    Varietal.SYRAH: 3,
    Varietal.BONARDA: 3,
    Varietal.CABERNET_SAUVIGNON: 3,
    Varietal.MERLOT: 1,
    Varietal.CABERNET_FRANC: 1,
    Varietal.TORRONTES: 3,
    Varietal.CHARDONNAY: 3,
}
"""Vineyard clusters in a set, per varietal: 20 in all."""

OWNER_PEGS_PER_PLAYER = 22
"""Owner pegs per player (#248): a simulated player never had more than 19 out;
the rest are spares for lost pegs."""

BODEGAS_PER_PLAYER = 1
"""Bodega tokens per player."""

FLOODGATES_IN_SET = 14
"""Floodgates in a set (#248): 24,000 simulated games (#226) saw at most 11 on
the board at once; the rest are spares for lost pieces."""

DEBT_TOKENS_IN_SET: dict[int, int] = {1: 15, 2: 10, 5: 6, 10: 4}
"""Debt tokens in a set by value (#248): 105 debt in all, for a simulated
maximum (#226) of 20 for one player and 50 on the table; players make change freely."""

DEBT_DIAMETERS: dict[int, float] = {1: 10.0, 2: 12.0, 5: 14.0, 10: 16.0}
"""Diameter in mm of a debt token by value (#225): a larger value is a larger
coin, so the values tell apart at a glance."""


def cluster_entries() -> list[dict[str, Any]]:
    """The ``build_plate`` entries for every vineyard cluster of a set, by color."""
    return [
        {
            "piece": {"type": "vineyard_cluster", "varietal": varietal.name.lower()},
            "count": CLUSTERS_PER_VARIETAL[varietal],
            "color": color,
        }
        for color, varietals in CLUSTER_COLORS.items()
        for varietal in varietals
    ]


def player_entries(color: str) -> list[dict[str, Any]]:
    """The ``build_plate`` entries for one player's owner pegs and bodega in ``color``."""
    return [
        {"piece": {"type": "owner_token"}, "count": OWNER_PEGS_PER_PLAYER, "color": color},
        {"piece": {"type": "bodega_token"}, "count": BODEGAS_PER_PLAYER, "color": color},
    ]


def shared_entries(color: str) -> list[dict[str, Any]]:
    """The ``build_plate`` entries for the set's floodgates and debt tokens in ``color``."""
    return [
        {"piece": {"type": "floodgate"}, "count": FLOODGATES_IN_SET, "color": color},
        *(
            {"piece": {"type": "debt_token", "value": value}, "count": count, "color": color}
            for value, count in DEBT_TOKENS_IN_SET.items()
        ),
    ]
