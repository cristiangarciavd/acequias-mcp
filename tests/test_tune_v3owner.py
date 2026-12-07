"""Sweep ``v3owner`` of scripts/tune.py (#276): rows, the shipped base, and the table.

No real sweep: a few 2-game Flash jobs run in process.
"""

from __future__ import annotations

from acequias.config import OWNER_PEGS, RULES_V30 as RULES_V3, EndCondition
from acequias.model import Mode
from acequias.sim import _preset
from test_split_scoring import _tune

tune = _tune()


def _cells(row: str) -> list[str]:
    return [c.strip() for c in row.strip().strip("|").split("|")]


def _sweep():
    (sweep,) = [s for s in tune.SWEEPS if s.name == tune.V3OWNER_NAME]
    return sweep


def test_v3owner_rows_are_the_shipped_rules_and_the_package_grid():
    sweep = _sweep()
    assert sweep.seed == 276_001 and sweep.seatings == ("score_aware",)
    jobs = tune.sweep_jobs(sweep, list(Mode), 10)
    assert len(jobs) == 4 * 9 + 2 * 9  # shipped + 2 ends x 2 spins x 2 caps
    for job in jobs:
        p = _preset(tune.rules_of(job))
        shipped = RULES_V3[job.mode]
        if job.label == "shipped":
            assert p == shipped or (p.end_conditions, p.owner_pegs) == (shipped.end_conditions, None)
            continue
        assert p.owner_pegs == OWNER_PEGS and p.end_conditions[1:] == (
            EndCondition.SCORE_TARGET, EndCondition.DEAD_ROUND_STALL)
        assert p.end_conditions[0] is (EndCondition.PLANTED_ROUND if " a," in job.label else EndCondition.PLANTED_NOW)
        assert sum(p.supply_for(job.players).values()) == 20
        assert p.score_target == shipped.score_target
        assert p.max_spins in (2, 3) and p.floodgates_per_player in (None, 1)


def test_v3owner_table_has_its_columns():
    sweep = _sweep()
    jobs = tune.sweep_jobs(sweep, [Mode.FLASH], 2, [2])[:3]
    outcomes = [tune.Outcome("ok", data=tune.job_data(job, tune.run_chunk(job, 0, job.n).records)) for job in jobs]
    for job, outcome in zip(jobs, outcomes):
        o = outcome.data["owner_stats"]
        assert abs(sum(o["ended"].values()) - 1) < 1e-9
        assert 0 <= o["pegs_over_turns"] <= 1 and o["pegs"]["max"] >= o["pegs"]["min"]
        assert len(_cells(tune.owner_row(job, outcome))) == tune.OWNER_COLUMNS
    assert len(tune.owner_report(list(zip(jobs, outcomes)))) == 3


def test_peg_need_replays_games_over_the_pegs():
    sweep = _sweep()
    (job,) = [j for j in tune.sweep_jobs(sweep, [Mode.FLASH], 1, [2]) if j.label == "shipped"]
    (record,) = tune.run_chunk(job, 0, 1).records
    most, turns, over = tune.peg_need(record)
    assert turns > 0 and over == 0 and most <= OWNER_PEGS
    saved = tune.OWNER_PEGS
    try:
        tune.OWNER_PEGS = 0
        _, turns0, over0 = tune.peg_need(record)
        assert turns0 == turns and 0 < over0 <= turns
    finally:
        tune.OWNER_PEGS = saved
