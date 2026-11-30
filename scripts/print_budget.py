"""Print budget of a full 5-player set (#226): grams and time per piece type, and real usage.

Usage (from the repo root):

    uv run python scripts/print_budget.py --grams          # CAD volumes -> grams and time (cad extra)
    uv run python scripts/print_budget.py --usage          # simulate, resumable (Ctrl+C, run again)
    uv run python scripts/print_budget.py --summary        # the usage tables from the saved chunks
    uv run python scripts/print_budget.py --usage --games 20 --workers 2   # a quick check

**Usage.** For each configuration (Rules v3 Normal 2-5 players, Flash 2-3; seatings
``score_aware`` and ``mixed``, see ``tune.policies``) it plays ``--games`` games with
``acequias.sim.play_one`` and replays each one with ``act``, recording the most of every piece
type in play at once (``usage``): canals on the board and out of the bag (on the board
and in the market), floodgates on the board, owner pegs
(one per canal and per planted vineyard of a player), debt, vineyard clusters (in all and of
one varietal) and bodegas. Chunks of ``CHUNK_GAMES`` games run in a pool of ``--workers``
spawned processes at below-normal priority (``tune.make_pool``) and are saved as JSON in
``OUT_DIR`` (``output/`` is ignored by git); a chunk whose key (mode, players, seating, seed,
games, ``tune.source_fingerprint``) matches is loaded, not replayed.

**Grams.** ``--grams`` builds one piece of each type with ``build_piece`` and estimates its
filament from the solid's volume ``V`` and surface area ``A`` at the plate settings (2 walls,
15% infill): a shell ``SHELL_MM`` thick printed solid (``min(V, A * SHELL_MM)``) and the rest
at ``INFILL``, times ``PLA_DENSITY``; time is grams times the minutes per gram of the piece's
class (``TIME_CLASS``, calibrated on the owner's real plates, ``CALIBRATION``) plus
``PREP_MINUTES`` per plate (plates counted with ``acequias.plate.layout_plates``).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from collections import Counter
from collections.abc import Iterable, Mapping
from concurrent.futures import FIRST_COMPLETED, wait
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tune  # noqa: E402 - the runner's priority, pool, and seatings

from acequias.game import act, game_rngs  # noqa: E402
from acequias.model import GameState, Mode  # noqa: E402
from acequias.sim import GameRecord, SimRules, game_seed, play_one  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "output" / "print-budget"
"""Saved chunks (``<config>/<start>-<stop>.json``), ``usage.json`` and ``grams.json``."""
CHUNK_GAMES = 50
"""Games per chunk: the unit of work of a worker and of a checkpoint file."""
FORMAT = 1
"""Part of every chunk key: bump it when ``usage`` changes."""
SEED = 226
"""The run seed: game ``i`` of a configuration is ``play_one(rules, game_seed(SEED, i))``."""
GAMES = 2000
"""Games per configuration by default."""
WORKERS = 4
"""Worker processes by default."""
CONFIGS: tuple[tuple[Mode, int], ...] = (
    (Mode.NORMAL, 2), (Mode.NORMAL, 3), (Mode.NORMAL, 4), (Mode.NORMAL, 5),
    (Mode.FLASH, 2), (Mode.FLASH, 3),
)
"""The shipped Rules v3 mode and player counts."""
SEATINGS = ("score_aware", "mixed")
"""``score_aware`` (the Rules v3 tuning seating) and ``mixed`` (saboteurs: most floodgates, debt)."""
METRICS = (
    "canals", "canals_out", "floodgates", "pegs_player", "pegs_table", "debt_player", "debt_table",
    "clusters", "varietal_max", "bodegas",
)
"""The keys of ``usage``: each the most at any moment of one game."""


# --- Usage ---------------------------------------------------------------------


def peaks(state: GameState) -> dict[str, int]:
    """What ``state`` has in play: each ``METRICS`` value at this moment."""
    board = state.board
    pegs = Counter(c.owner for c in board.canals) + Counter(v.owner for v in board.planted)
    varietals = Counter(v.varietal for v in board.planted)
    return {
        "canals": len(board.canals),
        "canals_out": state.preset.bag_size[len(state.players)] - len(state.bag),
        "floodgates": len(board.floodgates),
        "pegs_player": max(pegs.values(), default=0),
        "pegs_table": sum(pegs.values()),
        "debt_player": max((p.debt for p in state.players), default=0),
        "debt_table": sum(p.debt for p in state.players),
        "clusters": len(board.planted),
        "varietal_max": max(varietals.values(), default=0),
        "bodegas": len(board.bodegas),
    }


def usage(record: GameRecord) -> dict[str, int]:
    """The most of each ``METRICS`` in play at any moment of ``record``'s game, replayed with ``act``."""
    state = record.start
    best = peaks(state)
    dice = game_rngs(record.game_seed)[0]
    for r in record.log:
        state = act(state, r.player, r.action, dice)
        for key, value in peaks(state).items():
            if value > best[key]:
                best[key] = value
    if state != record.final:
        raise RuntimeError(f"replay of game seed {record.game_seed} did not reach its final state")
    return best


def exceed_share(values: Iterable[int], count: int) -> float:
    """Share of games whose value is above ``count`` (a set of ``count`` would run out)."""
    values = list(values)
    return sum(v > count for v in values) / len(values)


def quantile(values: Iterable[int], q: float) -> int:
    """The smallest value that at least a share ``q`` of the games stay at or under."""
    ordered = sorted(values)
    if not ordered:
        raise ValueError("no values")
    return ordered[max(0, math.ceil(q * len(ordered)) - 1)]


def summarize(games: list[dict[str, int]]) -> dict[str, dict[str, float]]:
    """For each metric: mean, p95, p99, p99.9 and max over ``games``."""
    out: dict[str, dict[str, float]] = {}
    for key in METRICS:
        values = [g[key] for g in games]
        out[key] = {
            "mean": round(sum(values) / len(values), 2),
            "p95": quantile(values, 0.95),
            "p99": quantile(values, 0.99),
            "p999": quantile(values, 0.999),
            "max": max(values),
        }
    return out


# --- Runner --------------------------------------------------------------------


def config_name(mode: Mode, players: int, seating: str) -> str:
    return f"{mode.value}-{players}p-{seating}"


def chunk_key(mode: Mode, players: int, seating: str, start: int, stop: int, source: str) -> dict:
    return {"format": FORMAT, "mode": mode.value, "players": players, "seating": seating,
            "seed": SEED, "start": start, "stop": stop, "source": source}


def run_chunk(mode: Mode, players: int, seating: str, start: int, stop: int) -> list[dict[str, int]]:
    """The ``usage`` of games ``start`` to ``stop - 1`` of one configuration (in a worker)."""
    rules = SimRules(mode, players, tune.policies(seating, players))
    return [usage(play_one(rules, game_seed(SEED, i))) for i in range(start, stop)]


def load_chunk(path: Path, key: dict) -> list[dict[str, int]] | None:
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    return data["games"] if data.get("key") == key else None


def save_chunk(path: Path, key: dict, games: list[dict[str, int]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"key": key, "games": games}))
    tmp.replace(path)


def run_usage(games: int, workers: int, out: Path) -> dict[str, list[dict[str, int]]]:
    """Play (or load) every configuration's games; return each one's ``usage`` list in game order."""
    warning = tune.lower_priority()
    if warning:
        print(f"{warning}; running at normal priority", file=sys.stderr)
    source = tune.source_fingerprint()
    todo: list[tuple] = []
    results: dict[tuple[str, int], list[dict[str, int]]] = {}
    for mode, players in CONFIGS:
        for seating in SEATINGS:
            name = config_name(mode, players, seating)
            for start, stop in tune.chunks(games, CHUNK_GAMES):
                key = chunk_key(mode, players, seating, start, stop, source)
                path = out / name / f"{start:05d}-{stop:05d}.json"
                loaded = load_chunk(path, key)
                if loaded is None:
                    todo.append((name, start, stop, key, path, (mode, players, seating, start, stop)))
                else:
                    results[(name, start)] = loaded
    total = len(todo)
    print(f"{len(results)} chunks loaded, {total} to play", file=sys.stderr, flush=True)
    began = time.monotonic()
    if todo:
        pool = tune.make_pool(workers)
        try:
            pending = {pool.submit(run_chunk, *job[5]): job for job in todo}
            done = 0
            while pending:
                finished, _ = wait(pending, timeout=tune.POLL_SECONDS, return_when=FIRST_COMPLETED)
                for future in finished:
                    name, start, _, key, path, _ = pending.pop(future)
                    games_done = future.result()
                    save_chunk(path, key, games_done)
                    results[(name, start)] = games_done
                    done += 1
                    elapsed = time.monotonic() - began
                    eta = elapsed / done * (total - done)
                    print(f"{done}/{total} chunks, {elapsed / 60:.1f} min, ETA {eta / 60:.1f} min",
                          file=sys.stderr, flush=True)
        finally:
            tune._stop(pool)
    by_config: dict[str, list[dict[str, int]]] = {}
    for (name, start) in sorted(results):
        by_config.setdefault(name, []).extend(results[(name, start)])
    return by_config


def load_all(out: Path) -> dict[str, list[dict[str, int]]]:
    """Every saved chunk, by configuration, in game order (whatever its key)."""
    by_config: dict[str, list[dict[str, int]]] = {}
    for folder in sorted(p for p in out.iterdir() if p.is_dir()):
        for path in sorted(folder.glob("*.json")):
            by_config.setdefault(folder.name, []).extend(json.loads(path.read_text())["games"])
    return by_config


def report_usage(by_config: Mapping[str, list[dict[str, int]]], out: Path) -> None:
    summary = {name: {"games": len(g), **summarize(g)} for name, g in by_config.items()}
    (out / "usage.json").write_text(json.dumps(summary, indent=1))
    print("| Config | Games | " + " | ".join(METRICS) + " |")
    print("| --- | ---: | " + " | ".join("---:" for _ in METRICS) + " |")
    for name, s in summary.items():
        cells = [f"{s[k]['p99']} / {s[k]['max']}" for k in METRICS]
        print(f"| {name} | {s['games']} | " + " | ".join(cells) + " |")
    print("\n(p99 / max per game)")
    every = [g for games in by_config.values() for g in games]
    for key, counts in (("floodgates", range(6, 21)), ("pegs_player", range(14, 29)),
                        ("debt_table", range(30, 141, 10)), ("debt_player", range(10, 41, 5))):
        cells = []
        for name, games in by_config.items():
            cells.append(name + ": " + ", ".join(
                f"{c}:{exceed_share([g[key] for g in games], c):.2%}" for c in counts
                if exceed_share([g[key] for g in games], c) > 0))
        print(f"\nrun-out share for {key} (set count: share of games above it):")
        print("\n".join(cells))
    print(f"\nall configs together: {len(every)} games")


# --- Grams ---------------------------------------------------------------------

PLA_DENSITY = 1.24
"""g/cm3 of PLA."""
INFILL = 0.15
"""The plate settings' sparse infill (15% Grid)."""
SHELL_MM = 0.8
"""Mean solid shell thickness in mm: 2 walls of ~0.42 mm, 3 bottom (0.6 mm) and about 5 top
layers (1.0 mm) of 0.2 mm; calibrated on test print 1's plate of 14 hexes (1.94 g each)."""
PREP_MINUTES = 6.0
"""Printer prep per plate (bed leveling and the rest; test print 1)."""
MIN_PER_GRAM = {"bulk": 2.0, "detail": 3.6, "tiny": 5.3}
"""Minutes per gram of filament by piece class: ``bulk`` from test print 1 plate 1 (14 hexes,
55.5 min, 27.19 g), ``detail`` from print 3 plate A (fold die, 86 min - prep, 22 g) and ``tiny``
from test print 1 plate 3 (8 owner tokens, 2 grape clusters, 11.3 min, 2.11 g)."""
TIME_CLASS = {
    "canal": "bulk", "terrain": "bulk", "river_segment": "bulk", "river_inlay": "bulk",
    "roulette_base": "bulk", "roulette_wedge": "bulk", "roulette_pointer": "bulk",
    "qr_plate": "bulk", "box_base": "bulk", "box_lid": "bulk",
    "action_die_net": "detail", "vineyard_cluster": "detail", "bodega_token": "detail",
    "debt_token": "detail", "floodgate": "detail", "roulette_pin": "detail", "grape_cluster": "tiny",
    "owner_token": "tiny",
}
"""The time class of each piece type."""
CALIBRATION: tuple[tuple[str, list[tuple[dict, int]], float, float], ...] = (
    ("test print 1 plate 1: 14 hexes", [({"type": "terrain", "terrain": "empty"}, 14)], 27.19, 55.5),
    ("print 3 plate C: river base + inlay + 2 canals",
     [({"type": "river_segment", "players": 2}, 1), ({"type": "river_inlay", "players": 2}, 1),
      ({"type": "canal", "kind": "straight"}, 1), ({"type": "canal", "kind": "gentle_curve"}, 1)],
     28.0, 70.0),
    ("print 3 plate A: 3 die nets + 2 prototypes",
     [({"type": "action_die_net", "part": "inlay"}, 3), ({"type": "action_die_net", "part": "prototype"}, 2)],
     22.0, 86.0),
)
"""The owner's real plates: (name, pieces, grams, minutes); plate C and A minutes include prep."""


def grams_of(volume_mm3: float, area_mm2: float, shell_mm: float = SHELL_MM,
             infill: float = INFILL, density: float = PLA_DENSITY) -> float:
    """Filament grams of a solid of ``volume_mm3`` and surface ``area_mm2``: a shell
    ``shell_mm`` thick printed solid (at most the whole volume), the rest at ``infill``."""
    if volume_mm3 < 0 or area_mm2 < 0:
        raise ValueError("volume and area cannot be negative")
    shell = min(volume_mm3, area_mm2 * shell_mm)
    return (shell + infill * (volume_mm3 - shell)) * density / 1000


def set_entries() -> list[dict[str, Any]]:
    """Every piece of a full 5-player set as ``build_plate`` entries, by print color."""
    from acequias.cad.piece_set import cluster_entries, player_entries, shared_entries
    from acequias.cad.roulette_dims import roulette_entries
    from acequias.config import NORMAL
    from acequias.setup import bag_counts

    canals = bag_counts(NORMAL.bag_size[5], NORMAL)
    entries: list[dict[str, Any]] = [
        {"piece": {"type": "canal", "kind": kind.name.lower()}, "count": n, "color": "neutral"}
        for kind, n in canals.items() if n
    ]
    for players in (2, 3, 4, 5):
        entries.append({"piece": {"type": "river_segment", "players": players}, "count": 1, "color": "brown"})
        entries.append({"piece": {"type": "river_inlay", "players": players}, "count": 1, "color": "light_blue"})
    entries += shared_entries("neutral")
    for k in range(1, 6):
        entries += player_entries(f"player{k}")
    entries += cluster_entries()
    entries += roulette_entries()
    entries += [
        {"piece": {"type": "action_die_net", "part": "inlay"}, "count": 1, "color": "die"},
        {"piece": {"type": "action_die_net", "part": "inlays"}, "count": 1, "color": "die_icons"},
        {"piece": {"type": "qr_plate", "language": "reglas"}, "count": 1, "color": "white"},
        {"piece": {"type": "qr_plate", "language": "rules"}, "count": 1, "color": "white"},
        {"piece": {"type": "box_base"}, "count": 1, "color": "box"},
        {"piece": {"type": "box_lid"}, "count": 1, "color": "box"},
    ]
    return entries


def _parse(piece: dict) -> tuple[str, Any, dict]:
    from server.schemas import PlateEntryJSON, piece_params, piece_variant

    entry = PlateEntryJSON.model_validate_json(json.dumps({"piece": piece, "count": 1, "color": "x"}))
    return entry.piece.type, piece_variant(entry.piece), piece_params(entry.piece)


def measure(piece: dict, cache: dict) -> dict[str, float]:
    """Volume (cm3), area (cm2) and estimated grams of one ``piece`` (``build_piece``)."""
    key = json.dumps(piece, sort_keys=True)
    if key not in cache:
        from acequias.cad.pieces import build_piece

        kind, variant, params = _parse(piece)
        solid = build_piece(kind, variant, **params)
        v, a = solid.volume, solid.area
        cache[key] = {"volume": v / 1000, "area": a / 100, "grams": grams_of(v, a),
                      "solid_grams": v * PLA_DENSITY / 1000}
    return cache[key]


def plate_count(entries: list[dict[str, Any]]) -> dict[str, int]:
    """Plates per print color, laid out as ``build_plate`` does (defaults: A1 bed, 5 mm margin, 3 mm gap)."""
    from acequias.cad.footprints import piece_footprint
    from acequias.plate import Piece, layout_plates

    pieces = []
    for e in entries:
        kind, variant, params = _parse(e["piece"])
        footprint = piece_footprint(kind, variant, **params)
        pieces += [Piece(f"{kind}-{len(pieces) + i}", footprint, e["color"]) for i in range(e["count"])]
    return dict(Counter(p.color_group for p in layout_plates(pieces)))


def report_grams(out: Path) -> None:
    cache: dict = {}
    print("Calibration (estimated vs real):")
    for name, pieces, real_g, real_min in CALIBRATION:
        est = sum(measure(p, cache)["grams"] * n for p, n in pieces)
        solid = sum(measure(p, cache)["solid_grams"] * n for p, n in pieces)
        print(f"- {name}: {est:.1f} g estimated ({solid:.1f} g solid), real {real_g} g, {real_min} min")
    entries = set_entries()
    rows: dict[str, dict[str, float]] = {}
    for e in entries:
        m = measure(e["piece"], cache)
        kind = e["piece"]["type"]
        row = rows.setdefault(kind, {"count": 0, "grams": 0.0, "minutes": 0.0, "volume": 0.0})
        row["count"] += e["count"]
        row["grams"] += m["grams"] * e["count"]
        row["volume"] += m["volume"] * e["count"]
        row["minutes"] += m["grams"] * e["count"] * MIN_PER_GRAM[TIME_CLASS[kind]]
    plates = plate_count(entries)
    total_g = sum(r["grams"] for r in rows.values())
    total_min = sum(r["minutes"] for r in rows.values())
    prep = PREP_MINUTES * sum(plates.values())
    print("\n| Piece type | Count | g each | Grams | Share | Time (h) |")
    print("| --- | ---: | ---: | ---: | ---: | ---: |")
    for kind, r in sorted(rows.items(), key=lambda kv: -kv[1]["grams"]):
        print(f"| {kind} | {r['count']} | {r['grams'] / r['count']:.2f} | {r['grams']:.1f} | "
              f"{r['grams'] / total_g:.1%} | {r['minutes'] / 60:.2f} |")
    print(f"| **total** | {sum(r['count'] for r in rows.values())} | | {total_g:.0f} | 100% | "
          f"{total_min / 60:.1f} + {prep / 60:.1f} prep |")
    print(f"\nplates per color: {plates} ({sum(plates.values())} plates)")
    (out / "grams.json").write_text(json.dumps(
        {"rows": rows, "plates": plates, "pieces": cache, "total_grams": total_g,
         "total_minutes": total_min, "prep_minutes": prep}, indent=1))


# --- Main ----------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--grams", action="store_true", help="grams and time per piece type (cad extra)")
    parser.add_argument("--usage", action="store_true", help="simulate the usage (resumable)")
    parser.add_argument("--summary", action="store_true", help="the usage tables from the saved chunks")
    parser.add_argument("--games", type=int, default=GAMES)
    parser.add_argument("--workers", type=int, default=WORKERS)
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)
    if not (args.grams or args.usage or args.summary):
        parser.error("pass --grams, --usage or --summary")
    args.out.mkdir(parents=True, exist_ok=True)
    if args.grams:
        report_grams(args.out)
    if args.usage:
        report_usage(run_usage(args.games, args.workers, args.out), args.out)
    elif args.summary:
        report_usage(load_all(args.out), args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
