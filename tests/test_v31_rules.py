"""Opt-in Rules v3.1 parts (#280): the escalating floodgate bribe and the owner's dead round."""

import dataclasses

import pytest

from acequias.config import (
    AT_ONCE_ENDS, FLASH, FLOODGATE_COST_CAP, NORMAL, NORMAL_V2, RULES_V30, EndCondition, with_overrides,
)
from acequias.board import planting_spots
from acequias.game import act, game_over
from acequias.model import (
    ActionsLeft, Board, DieFace, Direction, Floodgate, Hex, Mode, PieceKind, PlacedCanal, Player, Terrain, Tile,
)
from acequias.sim import SimRules, _preset_values, play_one
from acequias.turn import (
    DeclineFace, IllegalAction, Pass, PlaceCanal, PlaceFloodgate, Plant, Release, RollActionDie, apply, floodgates_left,
)
from server.schemas import overrides_from_json
from test_end_supply import ALL_PIECES, M, S, filled, without
from test_end_supply import state as supply_state
from test_v3_turn import C, D, EAST_OF_C, NORTH_OF_B, V3, Rigged, board, rolled, state

IDLE = EndCondition.DEAD_ROUND_IDLE
ESCALATING = with_overrides(V3, bribe_optional=True, action_die_cost=2, floodgate_escalating=True)


# --- Flags and defaults -------------------------------------------------------------


def test_rules_v31_ships_the_flags_and_v30_has_neither():
    for p in (NORMAL, FLASH):
        assert p.floodgate_escalating and IDLE in p.triggers
    for p in RULES_V30.values():
        assert not p.floodgate_escalating and IDLE not in p.triggers
    assert IDLE in AT_ONCE_ENDS and FLOODGATE_COST_CAP == 3
    assert "floodgate_escalating" not in _preset_values(RULES_V30[Mode.NORMAL])
    assert _preset_values(NORMAL)["floodgate_escalating"] is True


def test_the_flags_are_checked_and_read_from_json():
    with pytest.raises(ValueError, match="needs bribe_optional"):
        with_overrides(V3, floodgate_escalating=True)
    with pytest.raises(ValueError, match="needs bribe_optional"):
        with_overrides(NORMAL_V2, floodgate_escalating=True)
    with pytest.raises(TypeError, match="floodgate_escalating"):
        with_overrides(NORMAL, floodgate_escalating=1)
    with pytest.raises(ValueError, match="needs vineyard_supply"):
        with_overrides(V3, end_conditions=(IDLE,))
    changes = overrides_from_json({"floodgate_escalating": True, "end_conditions": ["supply_empty", "dead_round_idle"]})
    assert changes["end_conditions"] == (EndCondition.SUPPLY_EMPTY, IDLE)
    assert with_overrides(NORMAL, **changes).floodgate_escalating


# --- Escalating floodgate bribe -------------------------------------------------------


def _turn(s):
    """``s`` with p1 to start a new turn."""
    return dataclasses.replace(s, actions_left=None, pending_face=None, current_player="p1")


def test_placements_cost_1_2_3_3_and_a_removal_costs_1():
    s = state(preset=ESCALATING)
    paid = []
    for _ in range(4):
        before = s.player("p1").debt
        s = apply(rolled(_turn(s), DieFace.FLOODGATE), "p1", PlaceFloodgate(C, Direction.E), Rigged())
        paid.append(s.player("p1").debt - before)
        placed = s.player("p1").floodgates
        before = s.player("p1").debt
        s = apply(rolled(_turn(s), DieFace.RELEASE), "p1", Release(C, Direction.E), Rigged())
        assert s.player("p1").debt - before == 1 and not s.board.floodgates
        assert s.player("p1").floodgates == placed  # a removal does not lower the count
    assert paid == [1, 2, 3, 3]
    assert s.player("p1").floodgates == 4


def test_the_count_is_per_player():
    s = dataclasses.replace(state(preset=ESCALATING), players=(Player("p1", 1), Player("p2", 2, floodgates=5)))
    after = apply(rolled(s, DieFace.FLOODGATE), "p1", PlaceFloodgate(C, Direction.E), Rigged())
    assert after.player("p1").debt == 1 and after.player("p1").floodgates == 1
    assert after.player("p2").floodgates == 5


def test_without_the_flag_every_use_costs_the_bribe():
    s = state(preset=with_overrides(ESCALATING, floodgate_escalating=False))
    after = apply(rolled(s, DieFace.FLOODGATE), "p1", PlaceFloodgate(C, Direction.E), Rigged())
    assert after.player("p1").debt == 2 and after.player("p1").floodgates == 0


@pytest.mark.parametrize("mode", [Mode.NORMAL, Mode.FLASH])
def test_escalating_games_pay_min_n_3_per_placement(mode):
    for seed in range(6):
        r = play_one(SimRules(mode, 2, ("score_aware",) * 2, {"floodgate_escalating": True}), seed)
        for p in r.final.players:
            placed = sum(1 for x in r.log if x.player == p.id and isinstance(x.action, PlaceFloodgate))
            assert p.floodgates == placed
        if any(p.floodgates >= 3 for p in r.final.players):
            return
    pytest.fail("no game placed 3 floodgates")


# --- The owner's dead round -------------------------------------------------------------


def idle(**more):
    return with_overrides(V3, vineyard_supply={n: 1 for n in V3.player_counts}, max_spins=1,
                          end_conditions=(EndCondition.SUPPLY_EMPTY, IDLE), **more)


ONE_M = filled(without(ALL_PIECES, M))
"""The whole supply on the board but one Malbec: a spin on anything else fails."""


def _failed_plant(s, player, vertex):
    s = act(s, player, RollActionDie(), Rigged(DieFace.GOOD_SEASON))
    return act(s, player, Plant(vertex), Rigged(S))


def test_a_round_of_failed_spins_ends_the_game():
    s = _failed_plant(supply_state(ONE_M, preset=idle()), "p1", EAST_OF_C)
    assert s.current_player == "p2" and not s.round_played and s.end_triggered is None
    end = _failed_plant(s, "p2", NORTH_OF_B)
    assert end.end_trigger is IDLE and game_over(end) and end.round == 1


def test_a_drought_lost_turn_keeps_the_round_alive():
    s = act(supply_state(ONE_M, preset=idle()), "p1", RollActionDie(), Rigged(DieFace.DROUGHT))
    assert s.current_player == "p2" and s.round_played
    end = _failed_plant(s, "p2", NORTH_OF_B)
    assert end.end_triggered is None and not game_over(end) and end.round == 2
    assert not end.round_played  # reset for the new round


def test_a_canal_before_the_failed_spin_is_play():
    s = act(supply_state(ONE_M, preset=idle()), "p1", RollActionDie(), Rigged(DieFace.GOOD_SEASON))
    s = act(s, "p1", PlaceCanal(PieceKind.STRAIGHT, D, 0), Rigged())
    s = act(s, "p1", Plant(EAST_OF_C), Rigged(S))
    assert s.player("p1").lost_turns == 1 and s.round_played  # still a lost turn, but played
    end = _failed_plant(s, "p2", NORTH_OF_B)
    assert end.end_triggered is None and end.round == 2


def _passed(s, player):
    s = act(s, player, RollActionDie(), Rigged(DieFace.GOOD_SEASON))
    return act(s, player, Pass(), Rigged())


def test_a_round_where_everyone_passed_ends_the_game():
    s = _passed(supply_state(ONE_M, preset=idle()), "p1")
    assert not s.round_played and s.end_triggered is None
    end = _passed(s, "p2")
    assert end.end_trigger is IDLE and game_over(end) and end.round == 1


def test_a_round_of_passes_and_failed_spins_ends_the_game():
    s = _passed(supply_state(ONE_M, preset=idle()), "p1")
    end = _failed_plant(s, "p2", NORTH_OF_B)
    assert end.end_trigger is IDLE and game_over(end)


def test_a_declined_face_is_not_play():
    s = act(supply_state(ONE_M, preset=idle(bribe_optional=True)), "p1", RollActionDie(), Rigged(DieFace.FLOODGATE))
    s = act(act(s, "p1", DeclineFace(), Rigged()), "p1", Pass(), Rigged())
    assert s.current_player == "p2" and not s.round_played


def test_a_used_face_keeps_the_round_alive():
    s = act(supply_state(ONE_M, preset=idle(bribe_optional=True)), "p1", RollActionDie(), Rigged(DieFace.FLOODGATE))
    s = act(act(s, "p1", PlaceFloodgate(C, Direction.E), Rigged()), "p1", Pass(), Rigged())
    assert s.round_played
    end = _passed(s, "p2")
    assert end.end_triggered is None and end.round == 2


def test_a_round_of_pegless_turns_ends_the_game():
    """1 peg each: p1 holds canals A and C, p2 canal B and the supply's vineyards: no peg left."""
    s = act(supply_state(ONE_M, preset=idle(owner_pegs=1)), "p1", RollActionDie(), Rigged(DieFace.GOOD_SEASON))
    assert s.player("p1").pegless_turns == 1 and s.current_player == "p2"
    end = act(s, "p2", RollActionDie(), Rigged(DieFace.GOOD_SEASON))
    assert end.end_trigger is IDLE and game_over(end)


def test_an_empty_peg_pile_loses_the_turn_and_the_game_goes_on():
    """14 pegs: p2 (canal B and 13 vineyards) has none left; p1 (canals A and C) places a canal."""
    s = act(supply_state(ONE_M, preset=idle(owner_pegs=14)), "p1", RollActionDie(), Rigged(DieFace.GOOD_SEASON))
    s = act(act(s, "p1", PlaceCanal(PieceKind.STRAIGHT, D, 0), Rigged()), "p1", Pass(), Rigged())
    end = act(s, "p2", RollActionDie(), Rigged(DieFace.GOOD_SEASON))
    assert end.player("p2").pegless_turns == 1 and end.player("p2").lost_turns == 1
    assert end.end_triggered is None and not game_over(end) and end.round == 2


def test_the_played_flag_is_kept_only_under_the_idle_trigger():
    s = supply_state(ONE_M, left=ActionsLeft(2, 1))
    after = act(s, "p1", PlaceCanal(PieceKind.STRAIGHT, D, 0), Rigged())
    assert after.actions_left == ActionsLeft(1, 0) and not after.actions_left.played


@pytest.mark.parametrize("players", [2, 4])
def test_a_game_with_the_full_package_plays_to_the_end(players):
    ends = (EndCondition.PLANTED_ROUND, EndCondition.SCORE_TARGET, EndCondition.SUPPLY_EMPTY, IDLE)
    overrides = {"vineyard_supply": {n: 1.25 for n in NORMAL.player_counts}, "max_spins": 2, "owner_pegs": 22,
                 "floodgate_escalating": True, "end_conditions": ends}
    record = play_one(SimRules(Mode.NORMAL, players, ("score_aware",) * players, overrides), 3)
    assert game_over(record.final) and record.final.end_trigger is not None


# --- Floodgate supply (#280) -------------------------------------------------------------


ROW = tuple(Hex(q, 0) for q in range(1, 16))
"""15 straight canals of p1 in a row east of the river: 15 open east edges."""


def _row_state(gates):
    """p1 to roll, with floodgates on the east edges of the first ``gates`` canals of ``ROW``."""
    tiles = (Tile(Hex(0, 0), Terrain.RIVER),) + tuple(Tile(h, Terrain.EMPTY) for h in ROW)
    b = Board(tiles=tiles, canals=tuple(PlacedCanal(h, PieceKind.STRAIGHT, 0, "p1") for h in ROW),
              floodgates=tuple(Floodgate(h, Direction.E) for h in ROW[:gates]), spots=planting_spots(tiles))
    return state(b, preset=with_overrides(ESCALATING, floodgate_supply=14))


def test_14_on_the_board_block_a_placement_and_removing_frees_one():
    s = rolled(_row_state(14), DieFace.FLOODGATE)
    assert floodgates_left(s, s.preset) == 0 and s.pending_face is None and s.actions_left == ActionsLeft(1, 1)
    forced = dataclasses.replace(s, pending_face=DieFace.FLOODGATE)
    with pytest.raises(IllegalAction, match="none is left"):
        apply(forced, "p1", PlaceFloodgate(ROW[14], Direction.E), Rigged())
    removed = apply(rolled(_row_state(14), DieFace.RELEASE), "p1", Release(ROW[0], Direction.E), Rigged())
    assert len(removed.board.floodgates) == 13 and floodgates_left(removed, removed.preset) == 1  # back to the supply
    again = rolled(dataclasses.replace(removed, actions_left=None, pending_face=None), DieFace.FLOODGATE)
    assert again.pending_face is DieFace.FLOODGATE
    placed = apply(again, "p1", PlaceFloodgate(ROW[14], Direction.E), Rigged())
    assert len(placed.board.floodgates) == 14 and floodgates_left(placed, placed.preset) == 0


def test_the_shipped_rules_have_14_floodgates_and_v30_none():
    assert NORMAL.floodgate_supply == FLASH.floodgate_supply == 14
    assert all(p.floodgate_supply is None for p in RULES_V30.values())
    assert overrides_from_json({"floodgate_supply": 3})["floodgate_supply"] == 3
    with pytest.raises(ValueError, match="negative"):
        with_overrides(NORMAL, floodgate_supply=-1)
