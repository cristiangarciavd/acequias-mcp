"""Sweep ``v31`` of scripts/tune.py (#280): rows, the shipped base, the table and the decision.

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
    (sweep,) = [s for s in tune.SWEEPS if s.name == tune.V31_NAME]
    return sweep


def test_v31_rows_are_the_shipped_rules_and_the_package():
    sweep = _sweep()
    assert sweep.seed == 280_001 and sweep.seatings == ("score_aware",)
    jobs = tune.sweep_jobs(sweep, list(Mode), 10)
    assert len(jobs) == 2 * 6
    for job in jobs:
        p = _preset(tune.rules_of(job))
        shipped = RULES_V3[job.mode]
        if job.label == "shipped":
            assert p == shipped
            continue
        assert job.label == "package"
        assert p.end_conditions == (EndCondition.PLANTED_ROUND, EndCondition.SCORE_TARGET,
                                    EndCondition.SUPPLY_EMPTY, EndCondition.DEAD_ROUND_IDLE)
        assert sum(p.supply_for(job.players).values()) == 20
        assert (p.max_spins, p.owner_pegs, p.floodgate_escalating) == (2, OWNER_PEGS, True)
        assert p.floodgates_per_player is None and p.score_target == shipped.score_target


def test_v31_table_has_its_columns_and_a_decision():
    jobs = tune.sweep_jobs(_sweep(), [Mode.FLASH], 2, [2])
    rows = [(job, tune.Outcome("ok", data=tune.job_data(job, tune.run_chunk(job, 0, job.n).records)))
            for job in jobs]
    for job, outcome in rows:
        v = outcome.data["v31_stats"]
        assert abs(sum(v["ended"].values()) - 1) < 1e-9 and 0 <= v["flipped"] <= 1
        assert v["gate_debt"]["max"] <= v["gate_debt_max"]
        assert len(_cells(tune.v31_row(job, outcome))) == tune.V31_COLUMNS
    report = tune.v31_report(rows)
    assert any(line.startswith("- Decision") and ("PASS" in line or "FAIL" in line) for line in report)
    assert "INCOMPLETE" in tune.v31_report([(rows[1][0], tune.Outcome("failed", error="x"))])[1]


def test_floodgate_debt_follows_the_escalating_cost():
    package = [j for j in tune.sweep_jobs(_sweep(), [Mode.NORMAL], 3, [2]) if j.label == "package"][0]
    for record in tune.run_chunk(package, 0, package.n).records:
        paid = tune.floodgate_debt(record)
        for p in record.final.players:
            n = p.floodgates
            assert paid[p.id] >= sum(min(k, 3) for k in range(1, n + 1))
