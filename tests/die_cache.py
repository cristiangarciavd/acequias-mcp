"""Built die parts shared by the die tests (#288).

``test_cad_fold_die.py`` and ``test_die_variants.py`` build the same nets and
tiles; each build with the same arguments runs once per pytest run:

- ``net``, ``tiles`` and ``inlays`` cache ``action_die_net``,
  ``assembled_tiles`` and ``action_die_inlays`` by their arguments
- the first call also caches the steps every one of them repeats inside
  ``acequias.cad.fold_die`` (``_tiles``, ``_template``, ``_snap_tile``,
  ``_icon_body``), so the net, the assembled tiles and the inlays of one
  die share one set of tiles. They are pure functions of their arguments:
  the parts come out the same, built once

Callers must not change what they get (build123d's ``rotate``, ``moved``,
``&``, ``-`` and ``+`` all return new shapes).
"""

from __future__ import annotations

from functools import lru_cache

_STEPS = ("_tiles", "_template", "_snap_tile", "_icon_body")


@lru_cache(maxsize=None)
def _fold_die():
    from acequias.cad import fold_die

    for name in _STEPS:
        setattr(fold_die, name, lru_cache(maxsize=None)(getattr(fold_die, name)))
    return fold_die


def _key(kwargs: dict) -> tuple:
    return tuple(sorted(kwargs.items()))


@lru_cache(maxsize=None)
def _net(part: str, items: tuple):
    return _fold_die().action_die_net(part, **dict(items))


@lru_cache(maxsize=None)
def _tiles(part: str, items: tuple):
    return _fold_die().assembled_tiles(part, **dict(items))


@lru_cache(maxsize=None)
def _inlays(items: tuple):
    return _fold_die().action_die_inlays(**dict(items))


def net(part: str = "inlay", **kwargs):
    """``action_die_net(part, **kwargs)``, built once per run."""
    return _net(part, _key(kwargs))


def tiles(part: str = "inlay", **kwargs):
    """``assembled_tiles(part, **kwargs)``, built once per run."""
    return _tiles(part, _key(kwargs))


def inlays(**kwargs):
    """``action_die_inlays(**kwargs)``, built once per run."""
    return _inlays(_key(kwargs))
