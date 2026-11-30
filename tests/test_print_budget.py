"""scripts/print_budget.py (#226): the usage peaks, the grams model, and the set list."""

from __future__ import annotations

import importlib
import sys
from collections import Counter
from pathlib import Path

import pytest

from acequias.model import Mode
from acequias.sim import SimRules, game_seed, play_one

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
pb = importlib.import_module("print_budget")


@pytest.fixture(scope="module")
def record():
    return play_one(SimRules(Mode.FLASH, 2, ("greedy", "greedy")), game_seed(pb.SEED, 0))


def test_peaks_count_what_is_on_the_board(record):
    final = record.final
    got = pb.peaks(final)
    pegs = Counter(c.owner for c in final.board.canals) + Counter(v.owner for v in final.board.planted)
    assert got["canals"] == len(final.board.canals)
    assert got["pegs_table"] == len(final.board.canals) + len(final.board.planted)
    assert got["pegs_player"] == max(pegs.values())
    assert got["debt_table"] == sum(p.debt for p in final.players)
    assert got["clusters"] == len(final.board.planted)
    assert got["bodegas"] == len(final.board.bodegas)
    assert got["canals_out"] >= got["canals"]
    assert set(got) == set(pb.METRICS)


def test_usage_is_at_least_the_final_state(record):
    peak = pb.usage(record)
    final = pb.peaks(record.final)
    assert all(peak[k] >= final[k] for k in pb.METRICS)
    # Nothing takes a canal or a vineyard off the board, so their peak is the final count.
    assert peak["canals"] == final["canals"]
    assert peak["clusters"] == final["clusters"]
    assert peak["bodegas"] <= 2


def test_quantile_and_exceed_share():
    values = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    assert pb.quantile(values, 0.9) == 9
    assert pb.quantile(values, 1.0) == 10
    assert pb.quantile(values, 0.0) == 1
    assert pb.exceed_share(values, 8) == pytest.approx(0.2)
    assert pb.exceed_share(values, 10) == 0
    with pytest.raises(ValueError):
        pb.quantile([], 0.5)


def test_summarize():
    games = [{k: v for k in pb.METRICS} for v in (1, 2, 3, 10)]
    s = pb.summarize(games)
    assert s["canals"] == {"mean": 4.0, "p95": 10, "p99": 10, "p999": 10, "max": 10}


def test_grams_of_shell_and_infill():
    # A thin piece is all shell: solid.
    assert pb.grams_of(1000.0, 5000.0) == pytest.approx(1000 * pb.PLA_DENSITY / 1000)
    # 2000 mm3 with 1000 mm2 of surface: 800 mm3 of shell, 1200 mm3 at 15%.
    assert pb.grams_of(2000.0, 1000.0) == pytest.approx((800 + 0.15 * 1200) * 1.24 / 1000)
    assert pb.grams_of(2000.0, 1000.0, infill=1.0) == pytest.approx(2000 * 1.24 / 1000)
    with pytest.raises(ValueError):
        pb.grams_of(-1.0, 1.0)


def test_chunk_round_trip_and_key(tmp_path):
    key = pb.chunk_key(Mode.FLASH, 2, "greedy", 0, 2, "abc")
    path = tmp_path / "c" / "00000-00002.json"
    games = [{"canals": 3}, {"canals": 4}]
    pb.save_chunk(path, key, games)
    assert pb.load_chunk(path, key) == games
    assert pb.load_chunk(path, {**key, "source": "other"}) is None
    assert pb.load_chunk(tmp_path / "missing.json", key) is None


def test_run_chunk_matches_play_one(record):
    got = pb.run_chunk(Mode.FLASH, 2, "greedy", 0, 1)
    assert got == [pb.usage(record)]


def test_set_entries_hold_the_5_player_set():
    count = Counter()
    for e in pb.set_entries():
        count[e["piece"]["type"]] += e["count"]
    assert count["canal"] == 80
    assert count["owner_token"] == 28 * 5
    assert count["bodega_token"] == 5
    assert count["floodgate"] == 20
    assert count["debt_token"] == 48
    assert count["vineyard_cluster"] == 20
    assert count["roulette_wedge"] == 14
    assert count["river_segment"] == count["river_inlay"] == 4
    assert set(count) <= set(pb.TIME_CLASS)
