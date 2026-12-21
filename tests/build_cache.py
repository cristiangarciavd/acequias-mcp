"""CAD builds shared between tests (#288).

``cached_builds(targets)`` swaps pure CAD builders for cached versions for
the length of a ``with`` block, and puts the originals back after it. A test
module turns it on with a module-scoped autouse fixture, so other test
files see the real functions. The caches live for the whole pytest run: a
builder called with the same arguments (defaults filled in) in two modules
is built once.

A target is ``(module, name)`` for a module function, or
``(module, "GENERATORS", key)`` for an entry of
``acequias.cad.pieces.GENERATORS`` (``build_piece``'s table).

Callers must not change what they get: build123d's ``moved``, ``rotate``,
``&``, ``-`` and ``+`` all return new shapes.
"""

from __future__ import annotations

import functools
import importlib
import inspect
from contextlib import contextmanager

_CACHED: dict[int, tuple] = {}
"""``id(original)`` -> ``(original, its cached version)``, made once per run."""


def cached(func):
    """``func`` with its results kept for the run, by its arguments (defaults
    filled in); one cached version per function, shared by every caller."""
    key = id(func)
    if key not in _CACHED:
        signature = inspect.signature(func)
        results: dict = {}

        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            bound = signature.bind(*args, **kwargs)
            bound.apply_defaults()
            try:
                k = tuple(bound.arguments.items())
                hash(k)
            except TypeError:  # an unhashable argument: build it
                return func(*args, **kwargs)
            if k not in results:
                results[k] = func(*args, **kwargs)
            return results[k]

        _CACHED[key] = (func, wrapper)  # keeps func alive, so its id stays unique
    return _CACHED[key][1]


@contextmanager
def cached_builds(targets):
    """Within the block, every target is its cached version."""
    restore = []
    try:
        for module_name, name, *entry in targets:
            module = importlib.import_module(module_name)
            if entry:
                table = getattr(module, name)
                original = table[entry[0]]
                table[entry[0]] = (cached(original[0]), *original[1:])
                restore.append((table.__setitem__, entry[0], original))
            else:
                original = getattr(module, name)
                setattr(module, name, cached(original))
                restore.append((functools.partial(setattr, module), name, original))
        yield
    finally:
        for put, name, original in reversed(restore):
            put(name, original)


def generator_targets() -> list[tuple[str, str, str]]:
    """Every entry of ``acequias.cad.pieces.GENERATORS`` (``build_piece``)."""
    from acequias.cad.pieces import GENERATORS

    return [("acequias.cad.pieces", "GENERATORS", key) for key in GENERATORS]


@contextmanager
def cached_builds_if(cad: bool, targets):
    """``cached_builds(targets())`` when ``cad`` (the cad extra is installed), else nothing."""
    if not cad:
        yield
        return
    with cached_builds(targets()):
        yield
