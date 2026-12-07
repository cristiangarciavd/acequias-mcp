"""The Rules v3 presets ``NORMAL_V3`` / ``FLASH_V3`` (#182), the default since #192, as Rules v3.1
since #280; ``RULES_V30`` keeps Rules v3.0."""

from __future__ import annotations

import pytest

from acequias.config import (
    FLASH_V2,
    FLASH,
    FLASH_V3,
    NORMAL,
    NORMAL_V2,
    NORMAL_V3,
    RULES_V2,
    RULES_V3,
    RULES_V30,
    OWNER_PEGS,
    V3_BAG_MAX,
    V3_BAG_PER_PLAYER,
    BodegaPlacement,
    BoardShape,
    EndCondition,
    PlantingRules,
    preset,
    with_overrides,
)
from acequias.model import Mode
from acequias.sim import SimRules, _preset, play_one
from test_split_scoring import _tune

tune = _tune()

SUPPLY = {Mode.NORMAL: {2: 1, 3: 1, 4: 1.25, 5: 1.25}, Mode.FLASH: {2: 1, 3: 1}}
"""The Rules v3.0 supply multipliers the owner approved on #182."""
PIECES = 20
"""Rules v3.1 (#280): all 20 clusters at every player count."""
TARGET = {Mode.NORMAL: {2: 50, 3: 50, 4: 55, 5: 40}, Mode.FLASH: {2: 30, 3: 35}}
"""The score targets the owner approved on #182."""
GAMES = [(mode, n) for mode in Mode for n in TARGET[mode]]


def test_shipped_presets_are_rules_v3_and_v2_is_kept():
    assert preset(Mode.NORMAL) is NORMAL is NORMAL_V3 and preset(Mode.FLASH) is FLASH is FLASH_V3
    assert RULES_V3 == {Mode.NORMAL: NORMAL_V3, Mode.FLASH: FLASH_V3}
    assert RULES_V2 == {Mode.NORMAL: NORMAL_V2, Mode.FLASH: FLASH_V2}
    for p in (NORMAL_V2, FLASH_V2):
        assert p.planting is PlantingRules.HEXES and p.triggers == () and not p.vineyard_supply


@pytest.mark.parametrize(("mode", "n"), GAMES)
def test_v3_preset_values(mode, n):
    p = RULES_V3[mode]
    assert p.max_spins == 2 and p.owner_pegs == OWNER_PEGS == 22 and p.floodgate_escalating
    assert p.floodgate_supply == 14
    assert p.end_conditions == (EndCondition.PLANTED_ROUND, EndCondition.SCORE_TARGET, EndCondition.SUPPLY_EMPTY,
                                EndCondition.DEAD_ROUND_IDLE)
    assert p.end_condition is EndCondition.ROUNDS and p.finish_round
    assert p.bodega_placement is BodegaPlacement.NEW_SPOT and p.bodega_building
    assert p.planting is PlantingRules.VERTICES and p.board_shape is BoardShape.RIVER_STRIP
    assert p.vineyard_supply[n] == 1.25
    assert sum(p.supply_for(n).values()) == PIECES
    assert p.target_for(n) == TARGET[mode][n]
    assert p.round_cap(n) == 2 * p.rounds_for(n)


def test_flash_v3_rejects_4_and_5_players():
    for n in (4, 5):
        with pytest.raises(ValueError, match="flash mode is for 2 to 3 players"):
            FLASH_V3.check_players(n)
    assert NORMAL_V3.player_counts == (2, 3, 4, 5)


@pytest.mark.parametrize("mode", list(Mode))
def test_v3_presets_match_the_tuned_setup(mode):
    """One source of truth: the presets are ``tune.py``'s ``v3_best_base`` with sweep ``v3end4``'s
    combined end at the approved supply and targets, each a value the sweep tried, and sweep
    ``v3river``'s row E (#224)."""
    for n, m in SUPPLY[mode].items():
        assert m in tune.V3END4_SUPPLY
        levels = tune.V3END4_TARGETS[n] if mode is Mode.NORMAL else tune.V3END4_FLASH_TARGETS
        assert TARGET[mode][n] in levels
    river = dict(tune.V3RIVER_ROWS)["E"]  # #224: sweep v3river's row E
    row = {"vineyard_supply": SUPPLY[mode], "score_target": TARGET[mode], "max_spins": tune.V3END4_SPINS,
           "river_rows": {n: river[n - 2] for n in SUPPLY[mode]},
           "bag_size": {n: min(V3_BAG_PER_PLAYER * n, V3_BAG_MAX) for n in SUPPLY[mode]}}  # #248
    tuned = with_overrides(preset(mode), **{**tune.V1_OVERRIDES[mode], **tune.v3end2_base(mode), **row})
    assert tuned == RULES_V30[mode]
    # #280: Rules v3.1 is sweep v31's package row
    # #280: Rules v3.1 is sweep v31's package row plus the 14-floodgate supply (added after the sweep)
    assert with_overrides(RULES_V30[mode], **tune.v31_package(mode), floodgate_supply=14) == RULES_V3[mode]


@pytest.mark.parametrize(("mode", "n"), GAMES)
def test_one_v3_game_ends_by_a_trigger(mode, n):
    overrides = tune.diff_from(preset(mode), RULES_V3[mode])
    rules = SimRules(mode, n, ("score_aware",) * n, overrides)
    assert _preset(rules) == RULES_V3[mode]
    # 182 hits the round cap at Normal 2p since #213, 183 at Flash 3p since #194
    final = play_one(rules, 184).final
    assert final.end_trigger in RULES_V3[mode].end_conditions
    assert final.round <= RULES_V3[mode].round_cap(n) + 1  # the round played out after a trigger


def test_v3_roulette_makes_merlot_rare_and_v2_keeps_bonarda():
    """#208: under Rules v3 Merlot and Cabernet Franc have 1 sector and 9 points, Bonarda 2 and 6;
    the supply follows the sectors. Rules v2 keeps rare Bonarda (``ROULETTE_SECTORS``)."""
    from acequias.config import ROULETTE_SECTORS, SHIPPED_POINTS, V3_ROULETTE_SECTORS
    from acequias.model import Varietal as V

    for p in RULES_V3.values():
        assert p.roulette == V3_ROULETTE_SECTORS
        assert p.roulette.count(V.MERLOT) == p.roulette.count(V.CABERNET_FRANC) == 1
        assert all(p.roulette.count(v) == 2 for v in V if v not in (V.MERLOT, V.CABERNET_FRANC))
        assert p.varietal_points[V.MERLOT] == 9 and p.varietal_points[V.BONARDA] == 6
        assert p.supply_for(2)[V.MERLOT] == 1 and p.supply_for(2)[V.BONARDA] == 3
    assert RULES_V30[Mode.NORMAL].supply_for(2)[V.BONARDA] == 2
    for p in RULES_V2.values():
        assert p.roulette == ROULETTE_SECTORS and p.varietal_points == SHIPPED_POINTS
        assert p.roulette.count(V.BONARDA) == 1 and p.roulette.count(V.MERLOT) == 2
