"""Opt-in dead-round ends and the per-player floodgate cap (#269)."""

import dataclasses

import pytest

from acequias.config import NORMAL, FLASH, EndCondition, with_overrides
from acequias.game import act, fired_trigger, game_over
from acequias.model import ActionsLeft, DieFace, Direction, Player
from acequias.scoring import calculate_score
from acequias.sim import SimRules, play_one
from acequias.turn import IllegalAction, Pass, PlaceFloodgate, Plant, RollActionDie, apply, legal_actions
from server.schemas import overrides_from_json
from test_end_supply import ALL_PIECES, M, S, filled, state, without
from test_v3_turn import C, EAST_OF_C, NORTH_OF_B, V3, Rigged

ALL = EndCondition.DEAD_ROUND_ALL
STALL = EndCondition.DEAD_ROUND_STALL
DEAD_ROUNDS = (ALL, STALL)


def dead_preset(trigger, spins=1):
    return with_overrides(V3, vineyard_supply={n: 1 for n in V3.player_counts}, max_spins=spins,
                          end_conditions=(EndCondition.SUPPLY_EMPTY, trigger))


def last_turn(preset, planted, dead_p1):
    """Round 1's last turn (p2's, after p1's turn): p1 lost it if ``dead_p1``; p2 has rolled."""
    return state(planted, preset=preset, left=ActionsLeft(1, 1), dead=(int(dead_p1), 0), current="p2")


ONE_M = filled(without(ALL_PIECES, M))
"""The whole supply on the board but one Malbec."""
TWO_M = filled(without(ALL_PIECES, M, M))


# --- (a) every player lost the same round ------------------------------------------


def test_dead_round_all_fires_when_every_player_lost_the_round():
    after = act(last_turn(dead_preset(ALL), ONE_M, True), "p2", Plant(NORTH_OF_B), Rigged(S))
    assert after.end_trigger is ALL and after.end_triggered == 1
    assert game_over(after) and after.round == 1
    assert calculate_score(after)  # the normal final scoring


def test_dead_round_all_needs_every_player():
    after = act(last_turn(dead_preset(ALL), ONE_M, True), "p2", Pass(), Rigged())
    assert after.end_triggered is None and not game_over(after) and after.round == 2


def test_dead_round_all_is_checked_only_at_the_end_of_a_round():
    # p1 (first in round 1) loses; p2's dead turn is from an earlier round: no end mid-round.
    s = state(ONE_M, preset=dead_preset(ALL), left=ActionsLeft(1, 1), dead=(0, 1))
    after = act(s, "p1", Plant(EAST_OF_C), Rigged(S))
    assert after.player("p1").dead_turns == 1 and after.end_triggered is None
    assert fired_trigger(after) is None and fired_trigger(after, round_end=True) is ALL


# --- (b) nobody planted or resowed and someone lost ----------------------------------


def test_dead_round_stall_fires_when_nobody_planted_and_one_lost():
    after = act(last_turn(dead_preset(STALL), ONE_M, True), "p2", Pass(), Rigged())
    assert after.end_trigger is STALL and game_over(after) and after.round == 1


def test_dead_round_stall_needs_a_lost_turn():
    after = act(last_turn(dead_preset(STALL), ONE_M, False), "p2", Pass(), Rigged())
    assert after.end_triggered is None and after.round == 2


def test_dead_round_stall_does_not_fire_after_a_plant():
    after = act(last_turn(dead_preset(STALL), TWO_M, True), "p2", Plant(NORTH_OF_B), Rigged(M))
    assert after.end_triggered is None and after.round == 2
    assert not after.round_grew  # reset for the new round


def test_round_grew_carries_over_turns_of_the_round():
    s = state(TWO_M, preset=dead_preset(STALL), left=ActionsLeft(1, 1))
    planted = act(s, "p1", Plant(EAST_OF_C), Rigged(M))
    assert planted.round_grew and planted.current_player == "p2"
    # p2 loses its turn, but p1 planted this round: no stall.
    rolled = act(planted, "p2", RollActionDie(), Rigged(DieFace.GOOD_SEASON))
    end = act(rolled, "p2", Pass(), Rigged())
    assert end.end_triggered is None and end.round == 2


def test_round_grew_is_kept_only_under_the_stall_trigger():
    s = state(TWO_M, preset=dead_preset(ALL), left=ActionsLeft(1, 1))
    assert not act(s, "p1", Plant(EAST_OF_C), Rigged(M)).round_grew


# --- Supply runs out mid-round ---------------------------------------------------


@pytest.mark.parametrize("trigger", DEAD_ROUNDS)
def test_a_round_cut_short_by_the_supply_scores_normally(trigger):
    s = state(ONE_M, preset=dead_preset(trigger), left=ActionsLeft(1, 1))
    after = act(s, "p1", Plant(EAST_OF_C), Rigged(M))  # the last piece
    assert after.end_trigger is EndCondition.SUPPLY_EMPTY and not game_over(after)
    end = act(after, "p2", RollActionDie(), Rigged(DieFace.DROUGHT))
    assert game_over(end) and end.end_trigger is EndCondition.SUPPLY_EMPTY and end.round == 2
    scores = calculate_score(end)
    assert scores == calculate_score(dataclasses.replace(end, end_trigger=None, end_triggered=None))


# --- Off by default -----------------------------------------------------------------


def test_shipped_presets_have_no_dead_round_or_floodgate_cap():
    for p in (NORMAL, FLASH):
        assert not set(p.triggers) & set(DEAD_ROUNDS)
        assert p.floodgates_per_player is None


@pytest.mark.parametrize("seed", range(4))
def test_the_default_preset_never_fires_a_dead_round(seed):
    record = play_one(SimRules(NORMAL.mode, 3, ("greedy",) * 3), seed)
    assert record.final.end_trigger not in DEAD_ROUNDS
    assert not record.final.round_grew
    assert record.final.preset.floodgates_per_player is None  # no cap (#280 counts floodgates to price them)


@pytest.mark.parametrize("trigger", DEAD_ROUNDS)
def test_a_game_with_a_dead_round_trigger_plays_to_the_end(trigger):
    ends = (EndCondition.SUPPLY_EMPTY, EndCondition.SCORE_TARGET, trigger)
    record = play_one(SimRules(NORMAL.mode, 3, ("greedy",) * 3, {"end_conditions": ends}), 1)
    assert game_over(record.final) and record.final.end_trigger is not None


def test_dead_round_triggers_need_a_supply():
    with pytest.raises(ValueError, match="needs vineyard_supply"):
        with_overrides(V3, end_conditions=(ALL,))


def test_dead_round_names_in_the_overrides_json():
    changes = overrides_from_json({"end_conditions": ["supply_empty", "dead_round_all", "dead_round_stall"],
                                   "floodgates_per_player": 2})
    assert changes["end_conditions"] == (EndCondition.SUPPLY_EMPTY, ALL, STALL)
    assert with_overrides(NORMAL, **changes).floodgates_per_player == 2


# --- Floodgate cap ---------------------------------------------------------------


def capped(cap, placed=0):
    s = state(preset=with_overrides(V3, floodgates_per_player=cap))
    return dataclasses.replace(s, players=(Player("p1", 1, floodgates=placed), Player("p2", 2)))


def test_the_floodgate_cap_counts_placements():
    s = apply(capped(1), "p1", RollActionDie(), Rigged(DieFace.FLOODGATE))
    assert s.pending_face is DieFace.FLOODGATE
    after = apply(s, "p1", PlaceFloodgate(C, Direction.E), Rigged())
    assert after.player("p1").floodgates == 1 and after.player("p2").floodgates == 0


def test_a_player_at_the_cap_has_no_floodgate_use():
    s = apply(capped(1, placed=1), "p1", RollActionDie(), Rigged(DieFace.FLOODGATE))
    assert s.pending_face is None and s.actions_left == ActionsLeft(1, 1)
    assert not any(isinstance(a, PlaceFloodgate) for a in legal_actions(s, "p1"))
    forced = dataclasses.replace(s, pending_face=DieFace.FLOODGATE)
    with pytest.raises(IllegalAction, match="floodgates"):
        apply(forced, "p1", PlaceFloodgate(C, Direction.E), Rigged())


def test_no_cap_counts_nothing():
    s = apply(state(), "p1", RollActionDie(), Rigged(DieFace.FLOODGATE))
    after = apply(s, "p1", PlaceFloodgate(C, Direction.E), Rigged())
    assert after.player("p1").floodgates == 0


def test_the_floodgate_cap_needs_vertex_planting_and_is_not_negative():
    with pytest.raises(ValueError, match="negative"):
        with_overrides(V3, floodgates_per_player=-1)
