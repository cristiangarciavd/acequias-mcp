"""Opt-in owner rules (#276): the Nth-planted end and finite owner pegs."""

import pytest

from acequias.config import (
    AT_ONCE_ENDS, NORMAL_V2, OWNER_PEGS, PLANTED_END, RULES_V3, RULES_V30, EndCondition, vineyards_planted, with_overrides,
)
from acequias.game import act, game_over
from acequias.model import ActionsLeft, DieFace, Mode
from acequias.sim import SimRules, play_one
from acequias.turn import IllegalAction, PlaceCanal, Plant, RollActionDie, apply, legal_actions, pegs_used
from server.schemas import overrides_from_json
from test_end_supply import ALL_PIECES, M, SUPPLY, filled, state, without
from test_v3_turn import A_AND_B, EAST_OF_C, V3, Rigged

ROUND = EndCondition.PLANTED_ROUND
NOW = EndCondition.PLANTED_NOW


def package(mode, end, pegs=OWNER_PEGS, spins=3):
    counts = RULES_V3[mode].player_counts
    return {"vineyard_supply": {n: 1.25 for n in counts}, "max_spins": spins, "owner_pegs": pegs,
            "end_conditions": (end, EndCondition.SCORE_TARGET, EndCondition.DEAD_ROUND_STALL)}


def game(mode, players, overrides, seed):
    return play_one(SimRules(mode, players, ("score_aware",) * players, overrides), seed)


# --- Flags and defaults -----------------------------------------------------------


def test_rules_v30_has_neither_flag_and_v31_ships_both_end_a_and_pegs():
    for p in RULES_V30.values():
        assert p.owner_pegs is None
        assert not {ROUND, NOW} & set(p.triggers)
    for p in RULES_V3.values():  # #280
        assert p.owner_pegs == OWNER_PEGS and ROUND in p.triggers and NOW not in p.triggers
    assert NOW in AT_ONCE_ENDS and ROUND not in AT_ONCE_ENDS
    assert PLANTED_END == {2: 14, 3: 14, 4: 20, 5: 20} and OWNER_PEGS == 22


def test_owner_pegs_are_checked_and_read_from_json():
    with pytest.raises(ValueError, match="negative"):
        with_overrides(V3, owner_pegs=-1)
    with pytest.raises(ValueError, match="vertex planting"):
        with_overrides(NORMAL_V2, owner_pegs=1)
    changes = overrides_from_json({"owner_pegs": 22, "end_conditions": ["planted_now", "planted_round"]})
    assert changes["end_conditions"] == (NOW, ROUND)
    assert with_overrides(V3, **changes).owner_pegs == 22


# --- Nth-planted end ----------------------------------------------------------------


def test_the_planted_end_counts_vineyards_not_bodegas():
    s = state()
    assert vineyards_planted(s.board, V3) == len(s.board.planted)


@pytest.mark.parametrize("players", [2, 3, 4, 5])
def test_planted_now_ends_right_after_the_nth_plant(players):
    for seed in range(6):
        r = game(Mode.NORMAL, players, package(Mode.NORMAL, NOW), seed)
        if r.final.end_trigger is NOW:
            assert vineyards_planted(r.final.board, r.final.preset) == PLANTED_END[players]
            assert game_over(r.final)
            return
    pytest.fail("no game ended by the planted end")


def test_planted_now_fires_mid_turn():
    """A good season's first plant reaches N: the game ends with an action left unused."""
    preset = with_overrides(SUPPLY, end_conditions=(NOW,))
    s = state(filled(without(ALL_PIECES, M)), preset=preset, left=ActionsLeft(2, 1))
    assert vineyards_planted(s.board, preset) == PLANTED_END[2] - 1
    after = act(s, "p1", Plant(EAST_OF_C), Rigged(M))
    assert after.end_trigger is NOW and after.actions_left is None and game_over(after)


def test_planted_round_plays_the_round_out():
    for seed in range(10):
        r = game(Mode.NORMAL, 3, package(Mode.NORMAL, ROUND), seed)
        if r.final.end_trigger is ROUND:
            assert r.final.round == r.final.end_triggered + 1
            assert vineyards_planted(r.final.board, r.final.preset) >= PLANTED_END[3]
            return
    pytest.fail("no game ended by the planted end")


# --- Owner pegs -----------------------------------------------------------------------


def test_a_player_without_pegs_rolls_and_loses_the_turn():
    """p1 holds canals A and C: 2 pegs, so 2 pegs leave none."""
    s = state(preset=with_overrides(V3, owner_pegs=2))
    assert pegs_used(s.board, "p1") == 2
    after = apply(s, "p1", RollActionDie(), Rigged(DieFace.GOOD_SEASON))
    assert after.actions_left.lost and after.pending_face is None
    assert after.player("p1").pegless_turns == 1 and legal_actions(after, "p1") == ()
    moved = act(s, "p1", RollActionDie(), Rigged(DieFace.FLOODGATE))
    assert moved.current_player == "p2" and moved.player("p1").lost_turns == 1


def test_running_out_of_pegs_mid_turn_blocks_canals_and_plants():
    s = state(preset=with_overrides(V3, owner_pegs=3), left=ActionsLeft(2, 1))
    assert any(isinstance(a, Plant) for a in legal_actions(s, "p1"))
    after = apply(s, "p1", Plant(EAST_OF_C), Rigged(*V3.roulette[:1]))
    assert after.actions_left.actions == 1
    legal = legal_actions(after, "p1")
    assert not any(isinstance(a, (Plant, PlaceCanal)) for a in legal) and legal
    with pytest.raises(IllegalAction, match="owner peg"):
        apply(after, "p1", Plant(A_AND_B), Rigged(*V3.roulette[:1]))


def test_no_pegs_rule_counts_nothing():
    s = apply(state(), "p1", RollActionDie(), Rigged(DieFace.GOOD_SEASON))
    assert not s.actions_left.lost and s.player("p1").pegless_turns == 0


def test_games_with_few_pegs_never_go_over_and_count_pegless_turns():
    overrides = package(Mode.FLASH, NOW, pegs=4)
    lost = 0
    for seed in range(4):
        r = game(Mode.FLASH, 2, overrides, seed)
        assert all(pegs_used(r.final.board, p.id) <= 4 for p in r.final.players)
        assert all(p.pegless_turns <= p.lost_turns for p in r.final.players)
        lost += sum(p.pegless_turns for p in r.final.players)
    assert lost > 0
