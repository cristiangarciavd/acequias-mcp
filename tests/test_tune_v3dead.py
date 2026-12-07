"""Sweep ``v3dead`` of scripts/tune.py (#269): rows, the shipped base, and the table.

No real sweep: a few 2-game Flash jobs run in process.
"""

from __future__ import annotations

from acequias.config import RULES_V30 as RULES_V3, EndCondition
from acequias.model import Mode
from acequias.sim import _preset
from test_split_scoring import _tune

tune = _tune()


def _cells(row: str) -> list[str]:
    return [c.strip() for c in row.strip().strip("|").split("|")]


def _sweep():
    (sweep,) = [s for s in tune.SWEEPS if s.name == tune.V3DEAD_NAME]
    return sweep


def test_v3dead_rows_play_the_shipped_presets_but_for_their_change():
    sweep = _sweep()
    assert sweep.seed == 269_001 and sweep.seatings == ("score_aware",)
    jobs = tune.sweep_jobs(sweep, list(Mode), 10)
    assert len(jobs) == 4 * 7 + 2 * 4  # Normal 2p-5p x 7 rows, Flash 2p-3p x 4 rows
    for job in jobs:
        p = _preset(tune.rules_of(job))
        shipped = RULES_V3[job.mode]
        changed = {f for f in ("end_conditions", "max_spins", "action_die_cost", "floodgates_per_player")
                   if getattr(p, f) != getattr(shipped, f)}
        expected = {
            "shipped (dead turns)": set(), "spins 2": {"max_spins"},
            "dead round a": {"end_conditions"}, "dead round b": {"end_conditions"},
            "bribe 3": {"action_die_cost"}, "floodgate cap 1": {"floodgates_per_player"},
            "floodgate cap 2": {"floodgates_per_player"},
        }[job.label]
        assert changed == expected, job.label
        assert p.vineyard_supply == shipped.vineyard_supply and p.score_target == shipped.score_target
    rows = dict(sweep.candidates[Mode.FLASH])
    assert rows["dead round a"]["end_conditions"][-1] is EndCondition.DEAD_ROUND_ALL
    assert rows["dead round b"]["end_conditions"][-1] is EndCondition.DEAD_ROUND_STALL


def test_v3dead_table_has_its_columns(capsys):
    sweep = _sweep()
    jobs = tune.sweep_jobs(sweep, [Mode.FLASH], 2, [2])
    outcomes = [tune.Outcome("ok", data=tune.job_data(job, tune.run_chunk(job, 0, job.n).records)) for job in jobs]
    for job, outcome in zip(jobs, outcomes):
        d = outcome.data["dead_stats"]
        assert sum(d["ended"].values()) == 1
        assert d["turns"]["min"] <= d["turns"]["mean"] <= d["turns"]["max"]
        assert len(_cells(tune.dead_row(job, outcome))) == tune.DEAD_COLUMNS
    assert len(tune.dead_report(list(zip(jobs, outcomes)))) == 4


def test_v3dead_summary_has_the_dead_columns():
    jobs = tune.sweep_jobs(_sweep(), [Mode.FLASH], 2, [2])[:1]
    rows = [(job, tune.Outcome("ok", data=tune.job_data(job, tune.run_chunk(job, 0, job.n).records))) for job in jobs]
    families = tune.summary_families(rows)
    assert families == ("v3", "end2", "river", "dead")  # the shipped base sets river_rows
    section = tune.summary_section(rows, families)
    header, row = section[2], section[4]
    assert "Winner < 0" in header and "Floodgates / game" in header
    assert len(_cells(row)) == len(_cells(header))
