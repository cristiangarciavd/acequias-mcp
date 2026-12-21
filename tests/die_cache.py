"""Built die parts shared by the die tests (#288).

``test_cad_fold_die.py`` and ``test_die_variants.py`` build the same nets and
tiles; each build with the same arguments runs once per pytest run:

- ``net``, ``tiles`` and ``inlays`` cache ``action_die_net``,
  ``assembled_tiles`` and ``action_die_inlays`` by their arguments
- ``steps_cached()`` caches the steps every one of them repeats inside
  ``acequias.cad.fold_die`` (``_tiles``, ``_template``, ``_snap_tile``,
  ``_icon_body``), so the net, the assembled tiles and the inlays of one
  die share one set of tiles. They are pure functions of their arguments:
  the parts come out the same, built once. Each die test module turns it on
  with a module-scoped fixture; on leaving, the originals are put back, so
  other test files see the real ``fold_die``. The caches live on between
  the two die modules

Callers must not change what they get (build123d's ``rotate``, ``moved``,
``&``, ``-`` and ``+`` all return new shapes).
"""

from __future__ import annotations

from contextlib import contextmanager
from functools import lru_cache

_STEPS = ("_tiles", "_template", "_snap_tile", "_icon_body")


@lru_cache(maxsize=None)
def _cached_steps() -> tuple[dict, dict]:
    """``(originals, cached)``: the ``fold_die`` steps and their cached
    versions, made once per run."""
    from acequias.cad import fold_die

    originals = {name: getattr(fold_die, name) for name in _STEPS}
    return originals, {name: lru_cache(maxsize=None)(f) for name, f in originals.items()}


@contextmanager
def steps_cached():
    """Within the block, ``fold_die``'s build steps are the cached ones."""
    from acequias.cad import fold_die

    originals, cached = _cached_steps()
    for name, step in cached.items():
        setattr(fold_die, name, step)
    try:
        yield
    finally:
        for name, step in originals.items():
            setattr(fold_die, name, step)


def _fold_die():
    from acequias.cad import fold_die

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
