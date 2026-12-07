"""``Preset.river_rows`` (#218): the river strip's total length per player count, and sweep
``v3river`` of scripts/tune.py (rows and summary columns; a 2-game Flash job runs in process)."""

from __future__ import annotations

import dataclasses
import math

import pytest

from acequias.board import generate_board, river_strip
from acequias.config import (
    FLASH_V2,
    FLASH_V3,
    NORMAL_V2,
    NORMAL_V3,
    RIVER_SEGMENT_PLAYERS,
    RULES_V3,
    RULES_V30,
    V3_RIVER_ROWS,
    BoardShape,
    with_overrides,
)
from acequias.model import Mode
from acequias.sim import _preset, _preset_values
from server.schemas import overrides_from_json
from test_split_scoring import _tune

tune = _tune()
ROWS = {2: 5, 3: 9, 4: 12, 5: 14}


def _cells(row: str) -> list[str]:
    return [c.strip() for c in row.strip().strip("|").split("|")]


# --- Engine -------------------------------------------------------------------------


def test_default_is_unchanged():
    plain = with_overrides(NORMAL_V3, river_rows={})
    assert plain.river_rows == {}
    for players in (2, 3, 4, 5):
        strip = generate_board(players, 1, Mode.NORMAL, preset=plain).strip
        assert [len(s) for s in strip.segments] == [5] * (players - 1)
        assert strip == river_strip(players, 5)


def test_shipped_presets_use_river_e():
    """#224: row E of sweep ``v3river``, a base of 5 river hexes plus extensions of 3, 2 and 2."""
    assert NORMAL_V3.river_rows == {2: 5, 3: 8, 4: 10, 5: 12} == V3_RIVER_ROWS
    assert FLASH_V3.river_rows == {2: 5, 3: 8}
    assert NORMAL_V2.river_rows == {} and FLASH_V2.river_rows == {}
    assert dict(tune.V3RIVER_ROWS)["E"] == (5, 8, 10, 12)
    for players, segments in ((2, [5]), (3, [3, 5]), (4, [3, 5, 2]), (5, [2, 3, 5, 2])):
        strip = generate_board(players, 1, Mode.NORMAL, preset=NORMAL_V3).strip
        assert [len(s) for s in strip.segments] == segments


@pytest.mark.parametrize("players", [2, 3, 4, 5])
def test_river_rows_set_the_total_and_the_segments(players):
    p = with_overrides(NORMAL_V3, river_rows=ROWS)
    strip = generate_board(players, 1, Mode.NORMAL, preset=p).strip
    sizes = {2: 5, 3: 4, 4: 3, 5: 2}  # ROWS, segment by segment
    used = [n for n in RIVER_SEGMENT_PLAYERS if n <= players]
    assert [len(s) for s in strip.segments] == [sizes[n] for n in used]
    river = strip.river
    assert len(river) == ROWS[players] and [h.r for h in river] == list(range(ROWS[players]))
    assert strip == river_strip(players, 5, ROWS)


def test_overrides_drop_the_shipped_rows_for_a_field_board_or_fewer_counts():
    assert with_overrides(NORMAL_V3, board_shape=BoardShape.FIELD).river_rows == {}
    fewer = with_overrides(NORMAL_V3, rounds={2: 5, 3: 5}, bag_size={2: 32, 3: 48},
                           vineyard_supply={2: 1, 3: 1}, score_target={2: 50, 3: 50})
    assert fewer.river_rows == {2: 5, 3: 8}
    assert with_overrides(NORMAL_V3, river_rows=ROWS).river_rows == ROWS


def test_control_totals_match_the_default_strip():
    control = {2: 5, 3: 10, 4: 15, 5: 20}
    for players in (2, 3, 4, 5):
        assert river_strip(players, 5, control) == river_strip(players, 5)


@pytest.mark.parametrize("rows, message", [
    ({2: 5, 3: 9}, "every player count"),
    ({2: 5, 3: 9, 4: 9, 5: 14}, "grow"),
    ({2: 0, 3: 9, 4: 12, 5: 14}, "river_rows"),
    ({2: 5, 3: 9, 4: 12, 5: 14, 6: 16}, "player counts"),
])
def test_bad_river_rows_raise(rows, message):
    with pytest.raises(ValueError, match=message):
        with_overrides(NORMAL_V3, river_rows=rows)


def test_river_rows_need_the_strip_and_are_read_only():
    with pytest.raises(ValueError, match="river strip"):
        with_overrides(NORMAL_V2, river_rows=ROWS)
    p = with_overrides(NORMAL_V3, river_rows=ROWS)
    with pytest.raises(TypeError):
        p.river_rows[2] = 6
    assert p.board_shape is BoardShape.RIVER_STRIP


def test_river_rows_in_json_and_sim_values():
    assert overrides_from_json({"river_rows": {"2": 5, "3": 9}}) == {"river_rows": {2: 5, 3: 9}}
    assert dict(_preset_values(with_overrides(NORMAL_V3, river_rows=ROWS))["river_rows"]) == ROWS
    assert "river_rows" not in _preset_values(with_overrides(NORMAL_V3, river_rows={}))
    assert dict(_preset_values(NORMAL_V3)["river_rows"]) == V3_RIVER_ROWS


# --- Sweep v3river -------------------------------------------------------------------


def _sweep():
    (sweep,) = [s for s in tune.SWEEPS if s.name == "v3river"]
    return sweep


def test_v3river_rows_build_presets_on_the_shipped_presets():
    sweep = _sweep()
    assert sweep.seed == 218_001 and sweep.seatings == ("score_aware",)
    names = [name for name, _ in tune.V3RIVER_ROWS]
    assert names == ["control", "A", "B", "C", "D", "E"]
    for mode in Mode:
        assert [label for label, _ in sweep.candidates[mode]] == [
            tune.v3river_label(n, t) for n, t in tune.V3RIVER_ROWS]
    jobs = tune.sweep_jobs(sweep, list(Mode), 10)
    assert len(jobs) == 4 * 6 + 2 * 6
    totals = dict(tune.V3RIVER_ROWS)
    for job in jobs:
        p = _preset(tune.rules_of(job))
        assert dataclasses.replace(p, river_rows={}) == dataclasses.replace(RULES_V30[job.mode], river_rows={})  # v3.0, #280
        name = job.label.split(":")[0]
        assert p.river_rows[job.players] == totals[name][job.players - 2]
        assert set(p.river_rows) == set(RULES_V3[job.mode].player_counts)
    assert "v3river" in tune.SWEEP_NAMES


@pytest.fixture(scope="module")
def rows():
    jobs = tune.sweep_jobs(_sweep(), [Mode.FLASH], 2, [3])[:2]
    return [(job, tune.Outcome("ok", data=tune.job_data(job, tune.run_chunk(job, 0, job.n).records)))
            for job in jobs]


def test_v3river_summary_has_the_map_columns(rows):
    families = tune.summary_families(rows)
    assert families == ("v3", "end2", "river")
    header = tune.SUMMARY_COLUMNS + tuple(c for f in families for c in tune.SUMMARY_EXTRAS[f])
    section = "\n".join(tune.summary_section(rows, families))
    assert "| " + " | ".join(header) + " |" in section
    for job, outcome in rows:
        data = outcome.data
        r = data["river_stats"]
        named = dict(zip(header, _cells(tune.summary_row(job, outcome, families))))
        assert len(named) == len(header)
        assert named["Canals / game"] == f"{data['actions_per_game']['canal']:.1f}"
        assert named["Map W x H hexes (max)"].startswith(f"{r['width']:.1f} x {r['height']:.1f} (")
        assert named["Map W x H cm"] == f"{r['width_cm']:.0f} x {r['height_cm']:.0f}"
        assert named["Turns / P"] == f"{data['end2_stats']['turns'] / 3:.1f}"
        assert r["height"] >= _preset(tune.rules_of(job)).river_rows[3]


def test_river_stats_measure_the_bounding_box():
    job = tune.sweep_jobs(_sweep(), [Mode.FLASH], 2, [2])[0]
    records = tune.run_chunk(job, 0, job.n).records
    stats = tune.river_stats(records)
    board = records[0].final.board
    hexes = [t.hex for t in board.tiles] + [c.hex for c in board.canals]
    xs = [h.q + h.r / 2 for h in hexes]
    assert stats["width_max"] >= max(xs) - min(xs) + 1
    side = tune.HEX_ACROSS_FLATS_MM / math.sqrt(3)
    assert stats["width_cm"] == pytest.approx(stats["width"] * 2.77)
    assert stats["height_cm"] == pytest.approx(((stats["height"] - 1) * 1.5 + 2) * side / 10)
    # a lone hex is 2.77 cm wide and 3.2 cm (corner to corner) tall
    assert 2 * side / 10 == pytest.approx(3.2, abs=0.01)
