"""The `simulate_game` tool (many bot games and their balance statistics) and
`replay_game` (one of those games, turn by turn).

`simulate_game` only checks input, builds `SimRules`, calls
`acequias.sim.simulate_game(rules, games, seed).to_json()`, and returns that
JSON unchanged. Statistics come only from `acequias.sim`, and every value
check from `SimRules`, `policy`, and `Preset`. `replay_game` takes the same
inputs (the same annotated types), calls `acequias.sim.play_one`, and turns
its `GameRecord` into the shared JSON of `server.schemas`. `server.app`
registers both.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from acequias.bots import POLICIES
from acequias.config import preset as shipped_preset
from acequias.config import with_overrides
from acequias.model import MAX_PLAYERS, MIN_PLAYERS
from acequias.render import board_svg
from acequias.sim import SimRules, play_one
from acequias.sim import game_seed as seed_of_game
from acequias.sim import simulate_game as run_simulation
from server.schemas import (
    MODE_PLAYERS,
    BoardStateJSON,
    ModeName,
    PlayerJSON,
    PresetJSON,
    PresetOverridesJSON,
    ScoreJSON,
    TurnJSON,
    VarietalName,
    board_state_to_json,
    mode_from_json,
    mode_to_json,
    overrides_from_json,
    player_to_json,
    score_to_json,
    turn_to_json,
)
from server.tools.board import MAX_SEED, pick_seed

# The most games one call plays. It keeps one call well inside the client's
# timeout; #43 raises it (progress updates, parallel games). Planned as 1,000,
# but a 5-player Normal game of greedy bots takes about 2 s on the dev
# machine, so 1,000 games would take over 30 minutes; 10 games fit in 30 s.
MAX_GAMES = 10
# Planned as 100; it cannot be above MAX_GAMES.
DEFAULT_GAMES = min(100, MAX_GAMES)
DEFAULT_POLICY = "greedy"

# Built from `POLICIES` at import time, so a policy added there is listed here.
PolicyName = Literal[tuple(POLICIES)]  # type: ignore[valid-type]

ActionName = Literal[
    "canal", "floodgate", "bribe", "pass", "die", "release", "resow", "decline", "plant", "move",
    "bodega",
]
DieFaceName = Literal["floodgate", "release", "resow", "move", "good_season", "drought"]
ScoreTermName = Literal[
    "vineyards", "bodega", "rights_paid", "rights_collected", "debt", "season", "drought", "total"
]


class SpreadJSON(BaseModel):
    """A mean and its population standard deviation."""

    model_config = ConfigDict(extra="forbid")

    mean: float = Field(description="The mean.")
    stdev: float = Field(description="The population standard deviation.")


class SimResultJSON(BaseModel):
    """What `simulate_game` returns: `SimResult.to_json()` of `acequias.sim`, unchanged."""

    model_config = ConfigDict(extra="forbid")

    mode: ModeName = Field(description="The mode simulated.")
    players: int = Field(description="The player count P.")
    policies: list[str] = Field(description="The policy of each seat, seat 1 first.")
    n: int = Field(description="The number of games played.")
    seed: int = Field(description="The run seed; pass it again to get the same result.")
    preset: PresetJSON = Field(description="Every preset value used, after overrides.")
    win_rate_by_position: list[float] = Field(
        description=(
            "Entry j-1: win credit of the player in turn position j (position 1 starts "
            "round 1) / n. A shared win gives each winner 1/k. Adds up to 1."
        )
    )
    win_rate_by_seat: list[float] = Field(
        description="Entry s-1: win credit of the seat-s player / n. Adds up to 1."
    )
    win_rate_by_policy: dict[str, float] = Field(
        description="Policy name: win credit of the seats with that policy / n. Adds up to 1."
    )
    turn_order_advantage: float = Field(
        description="max over positions of |win rate - 1/P| * P; 0.10 means 10% off the fair share."
    )
    shared_win_rate: float = Field(description="Share of games with more than one winner.")
    score_terms: dict[ScoreTermName, SpreadJSON] = Field(
        description="Mean and stdev of each score term over all player-games."
    )
    mean_total_by_position: list[float] = Field(
        description="Entry j-1: mean total score of position-j players."
    )
    winning_score: SpreadJSON = Field(description="Mean and stdev of each game's highest total.")
    turns_per_game: float = Field(
        description=(
            "Mean number of log records per game: rounds * P, plus one per action die roll "
            "(a die turn is the roll and its resolution)."
        )
    )
    actions_per_game: dict[ActionName, float] = Field(
        description=(
            "Mean number of each action per game; they add up to turns_per_game. Under "
            'action_die rules "die" counts rolls, "release", "resow" and "decline" the '
            'resolutions, and a die floodgate counts as "floodgate". Under Rules v3 (planting '
            '"vertices", the shipped game) "plant" counts plantings and "move" the resow face\'s moves.'
        )
    )
    games_with_bribe: float = Field(description="Share of games with at least one bribe.")
    games_with_floodgate: float = Field(description="Share of games with at least one floodgate.")
    win_rate_bribers: float | None = Field(
        description="Mean win credit of player-games with a bribe; null if there are none."
    )
    win_rate_non_bribers: float | None = Field(
        description="Mean win credit of player-games without a bribe; null if there are none."
    )
    bodega_rate: float = Field(description="Share of player-games with a bodega bonus.")
    winner_varietal_rate: dict[VarietalName, float] = Field(
        description="Varietal: share of games where a winner watered a vineyard of it."
    )
    games_with_die: float = Field(
        description="Share of games with at least one action die roll (action_die rules)."
    )
    die_faces_per_game: dict[DieFaceName, float] = Field(
        description="Die face: mean number of rolls per game that showed it."
    )
    die_use_rate: float | None = Field(
        description="Share of action die rolls resolved with a use, not declined; null with no rolls."
    )


# --- Inputs shared by simulate_game and replay_game ---------------------------

ModeInput = Annotated[
    ModeName,
    Field(description='Game mode: "normal" (full game) or "flash" (short game).'),
]
PlayersInput = Annotated[
    int,
    Field(
        strict=True,
        ge=MIN_PLAYERS,
        le=MAX_PLAYERS,
        description=(
            f"Number of players, {MIN_PLAYERS} to {MAX_PLAYERS}; by mode: {MODE_PLAYERS} "
            "(overrides.rounds can change the counts)."
        ),
    ),
]
RunSeed = Annotated[int, Field(strict=True, ge=0, le=MAX_SEED)]
PoliciesInput = Annotated[
    list[PolicyName] | None,
    Field(
        description=(
            "Optional bot policy per seat, seat 1 first; its length must equal players. "
            f'Default: "{DEFAULT_POLICY}" in every seat.'
        ),
    ),
]
OverridesInput = Annotated[
    PresetOverridesJSON,
    Field(
        description=(
            "Optional preset values to replace (default: none, the mode's shipped Rules v3 "
            "preset), in the shape of simulate_game's preset without mode, so a preset from one "
            "result can be passed back."
        ),
    ),
]


def sim_rules(
    mode: str, players: int, policies: list[str] | None, overrides: PresetOverridesJSON
) -> SimRules:
    """The `SimRules` for the shared inputs; `policies` None means the default in every seat."""
    if policies is None:
        policies = [DEFAULT_POLICY] * players
    return SimRules(
        mode=mode_from_json(mode),
        players=players,
        policies=tuple(policies),
        overrides=overrides_from_json(overrides),
    )


def simulate_game(
    mode: ModeInput,
    players: PlayersInput,
    games: Annotated[
        int,
        Field(
            strict=True,
            ge=1,
            le=MAX_GAMES,
            description=f"Number of games to play, 1 to {MAX_GAMES}. Default {DEFAULT_GAMES}.",
        ),
    ] = DEFAULT_GAMES,
    seed: Annotated[
        RunSeed | None,
        Field(
            description=(
                "Optional run seed, 0 to 2^53 - 1. The same input and seed always give the "
                "same result. Omit it and the server picks one and returns it."
            ),
        ),
    ] = None,
    policies: PoliciesInput = None,
    overrides: OverridesInput = {},  # noqa: B006 - never mutated; overrides_from_json copies it
) -> SimResultJSON:
    """Simulate many Acequias games between bots and return balance statistics.

    Plays `games` complete games of one mode with the bot policies given
    (default all "greedy") and the mode's shipped preset (Rules v3: the river
    strip, vertex planting, the optional bribe, and the combined end) with any `overrides`, and
    returns win rates by turn position, seat, and policy, the turn-order
    advantage, score spreads, action counts, and the inputs used (including
    every preset value and the seed). The same input and seed always give the
    same result.
    """
    if seed is None:
        seed = pick_seed()
    rules = sim_rules(mode, players, policies, overrides)
    return SimResultJSON.model_validate(run_simulation(rules, games, seed).to_json())


# --- replay_game ---------------------------------------------------------------

# `acequias.sim.game_seed` gives 63-bit seeds.
MAX_GAME_SEED = 2**63 - 1


class ReplayResultJSON(BaseModel):
    """What `replay_game` returns: one game's inputs, turn log, final board, and scores."""

    model_config = ConfigDict(extra="forbid", strict=True)

    mode: ModeName = Field(description="The mode played.")
    players: int = Field(description="The player count P.")
    policies: list[str] = Field(description="The policy of each seat, seat 1 first.")
    seed: int | None = Field(
        default=None, exclude_if=lambda value: value is None,
        description="The run seed given; left out when game_seed was given instead.",
    )
    i: int | None = Field(
        default=None, exclude_if=lambda value: value is None,
        description="The game index given with seed; left out when game_seed was given instead.",
    )
    game_seed: int = Field(description="The game's own seed; pass it again to replay the game.")
    log: list[TurnJSON] = Field(
        description=(
            "Every log record in order: round, acting player, action and its details, and the "
            'face rolled on a "die" record.'
        )
    )
    board: BoardStateJSON = Field(
        description="The final board, in the input shapes of calculate_score."
    )
    final_players: list[PlayerJSON] = Field(
        description="The players at the end, in seat order, as calculate_score takes them."
    )
    scores: list[ScoreJSON] = Field(
        description="One final score per player, in seat order, as calculate_score returns them."
    )
    winners: list[str] = Field(
        description="Winning player ids in seat order; more than one only on a shared win."
    )
    svg: str | None = Field(
        default=None, exclude_if=lambda value: value is None,
        description="The final board picture as an SVG string; given only when svg is true.",
    )


def replay_game(
    mode: ModeInput,
    players: PlayersInput,
    seed: Annotated[
        RunSeed | None,
        Field(
            description=(
                "The run seed of a simulate_game result, 0 to 2^53 - 1; give it with i, "
                "or give game_seed instead."
            ),
        ),
    ] = None,
    i: Annotated[
        Annotated[int, Field(strict=True, ge=0, le=MAX_SEED)] | None,
        Field(description="With seed: the index of the game in the run, 0 or more."),
    ] = None,
    game_seed: Annotated[
        Annotated[int, Field(strict=True, ge=0, le=MAX_GAME_SEED)] | None,
        Field(
            description=(
                "The game's own seed, 0 to 2^63 - 1, instead of seed and i (as a replay "
                "result returns it)."
            ),
        ),
    ] = None,
    policies: PoliciesInput = None,
    overrides: OverridesInput = {},  # noqa: B006 - never mutated; overrides_from_json copies it
    svg: Annotated[
        bool,
        Field(strict=True, description="Also return the final board as an SVG picture. Default false."),
    ] = False,
) -> ReplayResultJSON:
    """Replay one simulated Acequias game and return its turn log, final board, and scores.

    Takes the inputs of simulate_game plus either its run seed and a game
    index i (game i of that run: its scores and winners equal the run's game
    i) or the game's own game_seed. With no overrides it plays the shipped
    Rules v3 preset. Returns the game seed, every turn in order (round,
    player, action, and the die face rolled), the final board and players in
    calculate_score's input shapes, the scores and winners, and with svg true
    a picture of the final board.
    """
    if game_seed is not None:
        if seed is not None or i is not None:
            raise ValueError("give seed and i, or game_seed, not both")
        where = f"game seed {game_seed}"
        played_seed = game_seed
    else:
        if seed is None or i is None:
            missing = "seed" if seed is None else "i"
            raise ValueError(f"{missing} is missing: give seed and i, or game_seed")
        played_seed = seed_of_game(seed, i)
        where = f"game {i} (game seed {played_seed})"
    rules = sim_rules(mode, players, policies, overrides)
    # The preset checks `acequias.sim` runs before any game, so their errors keep
    # their own message; only a game that cannot be set up names the game.
    with_overrides(shipped_preset(rules.mode), **rules.overrides).check_players(players)
    try:
        record = play_one(rules, played_seed)
    except ValueError as error:
        raise ValueError(f"{where} cannot be set up: {error}") from error
    final = record.final
    picture = board_svg(final.board, [p.id for p in final.players]) if svg else None
    return ReplayResultJSON.model_validate(
        {
            "mode": mode_to_json(final.mode),
            "players": players,
            "policies": list(rules.policies),
            "seed": seed,
            "i": i,
            "game_seed": record.game_seed,
            "log": [turn_to_json(turn) for turn in record.log],
            "board": board_state_to_json(final.board),
            "final_players": [player_to_json(p) for p in final.players],
            "scores": [score_to_json(score) for score in record.scores.values()],
            "winners": list(record.winners),
            "svg": picture,
        }
    )
