"""The `replay_game` MCP tool: one simulated game, turn by turn (#69)."""

import jsonschema
import pytest
from mcp import Client

import acequias.sim
from acequias.model import Mode
from acequias.render import board_svg
from acequias.sim import SimRules, game_seed, play_one
from server.app import app
from server.schemas import overrides_from_json, score_to_json
from server.tools.board import MAX_SEED
from server.tools.simulate import MAX_GAME_SEED

pytestmark = pytest.mark.anyio

BASE = {"mode": "flash", "players": 2, "seed": 3, "i": 0}


@pytest.fixture
def anyio_backend():
    return "asyncio"


def text_of(result):
    return "".join(block.text for block in result.content if block.type == "text")


async def tools(client):
    return {tool.name: tool for tool in (await client.list_tools()).tools}


async def call(client, name="replay_game", **arguments):
    return await client.call_tool(name, arguments)


# --- Listing and schemas ----------------------------------------------------


async def test_shares_simulate_games_input_schemas():
    async with Client(app) as client:
        listed = await tools(client)
    replay, simulate = listed["replay_game"].input_schema, listed["simulate_game"].input_schema
    jsonschema.Draft202012Validator.check_schema(replay)
    assert listed["replay_game"].description.strip()
    properties = replay["properties"]
    assert set(properties) == {
        "mode", "players", "seed", "i", "game_seed", "policies", "overrides", "svg",
    }  # fmt: skip
    assert all(properties[name].get("description") for name in properties)
    for name in ("mode", "players", "policies", "overrides"):
        assert properties[name] == simulate["properties"][name]
    assert replay["required"] == ["mode", "players"]


# --- Output -----------------------------------------------------------------


@pytest.mark.parametrize("i", [0, 2])
async def test_game_i_matches_simulate_game_and_the_schema(i):
    run = {"mode": "normal", "players": 3, "seed": 21}
    async with Client(app) as client:
        schema = (await tools(client))["replay_game"].output_schema
        simulated = await call(client, "simulate_game", **run, games=3)
        result = await call(client, **run, i=i)
    assert not result.is_error, text_of(result)
    data = result.structured_content
    jsonschema.Draft202012Validator.check_schema(schema)
    jsonschema.validate(data, schema)
    assert data["game_seed"] == game_seed(21, i)
    assert (data["seed"], data["i"], data["mode"], data["players"]) == (21, i, "normal", 3)
    assert "svg" not in data

    record = play_one(SimRules(Mode.NORMAL, 3, ("greedy",) * 3), game_seed(21, i))
    assert data["scores"] == [score_to_json(score) for score in record.scores.values()]
    assert data["winners"] == list(record.winners)
    assert len(data["log"]) == len(record.log)
    # The winners' credit adds up to simulate_game's win rates over the run.
    credit = [0.0, 0.0, 0.0]
    for j in range(3):
        rec = play_one(SimRules(Mode.NORMAL, 3, ("greedy",) * 3), game_seed(21, j))
        for winner in rec.winners:
            credit[int(winner[1:]) - 1] += 1 / len(rec.winners) / 3
    assert credit == pytest.approx(simulated.structured_content["win_rate_by_seat"])


async def test_log_board_and_players_have_the_v31_shapes():
    async with Client(app) as client:
        data = (await call(client, **BASE)).structured_content
    record = play_one(SimRules(Mode.FLASH, 2, ("greedy", "greedy")), game_seed(3, 0))
    first = data["log"][0]
    assert first["round"] == 1 and first["action"] == "die" and "face" in first
    assert [t["player"] for t in data["log"]] == [t.player for t in record.log]
    assert all(("face" in t) == (t["action"] == "die") for t in data["log"])
    assert {t["action"] for t in data["log"]} & {"canal", "plant"}
    board = data["board"]
    assert set(board) >= {"hexes", "strip", "canals", "floodgates", "planted", "bodegas"}
    assert len(board["canals"]) == len(record.final.board.canals)
    assert len(board["planted"]) == len(record.final.board.planted)
    assert [p["id"] for p in data["final_players"]] == ["p1", "p2"]


async def test_final_board_scores_the_same_in_calculate_score():
    async with Client(app) as client:
        data = (await call(client, mode="normal", players=3, seed=5, i=1)).structured_content
        board = data["board"]
        scored = await call(
            client, "calculate_score", mode="normal", players=data["final_players"], **board
        )
    assert not scored.is_error, text_of(scored)
    # The seat bonus depends on round 1's start player, which calculate_score fixes at seat 1.
    def drop(scores):
        return [{k: v for k, v in s.items() if k not in ("seat_bonus", "total")} for s in scores]

    assert drop(scored.structured_content["scores"]) == drop(data["scores"])


async def test_game_seed_alone_replays_the_same_game_and_svg_adds_the_picture():
    async with Client(app) as client:
        by_index = (await call(client, **BASE)).structured_content
        gs = by_index["game_seed"]
        by_seed = (
            await call(client, mode="flash", players=2, game_seed=gs, svg=True)
        ).structured_content
    record = play_one(SimRules(Mode.FLASH, 2, ("greedy", "greedy")), gs)
    assert by_seed["svg"] == board_svg(record.final.board, ["p1", "p2"])
    assert by_seed["svg"].startswith("<svg")
    assert "seed" not in by_seed and "i" not in by_seed
    for key in ("game_seed", "log", "board", "scores", "winners", "final_players"):
        assert by_seed[key] == by_index[key]


async def test_policies_and_overrides_are_used():
    overrides = {"score_target": {"2": 10}}
    async with Client(app) as client:
        result = await call(client, **BASE, policies=["score_aware", "greedy"], overrides=overrides)
    assert not result.is_error, text_of(result)
    data = result.structured_content
    assert data["policies"] == ["score_aware", "greedy"]
    rules = SimRules(Mode.FLASH, 2, ("score_aware", "greedy"), overrides_from_json(overrides))
    record = play_one(rules, game_seed(3, 0))
    assert data["winners"] == list(record.winners)


# --- Errors -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"players": 6}, "players"),
        ({"mode": "fast"}, "mode"),
        ({"policies": ["greedy"]}, "policies"),
        ({"policies": ["smart", "greedy"]}, "policies"),
        ({"overrides": {"speed": 3}}, "speed"),
        ({"i": -1}, "i"),
        ({"i": 1.0}, "i"),
        ({"seed": -1}, "seed"),
        ({"seed": 2**53}, "seed"),
        ({"i": None}, "i is missing"),
        ({"seed": None}, "seed is missing"),
        ({"game_seed": 5}, "not both"),
        ({"seed": None, "i": None, "game_seed": -1}, "game_seed"),
        ({"seed": None, "i": None, "game_seed": MAX_GAME_SEED + 1}, "game_seed"),
        ({"seed": None, "i": None, "game_seed": "12"}, "game_seed"),
        ({"svg": "yes"}, "svg"),
    ],
)
async def test_bad_input_is_a_tool_error_naming_the_field(changes, expected):
    arguments = {k: v for k, v in {**BASE, **changes}.items() if v is not None}
    async with Client(app) as client:
        result = await client.call_tool("replay_game", arguments)
        assert result.is_error
        assert expected in text_of(result)
        assert not (await call(client, **BASE)).is_error


async def test_a_preset_error_keeps_its_message():
    overrides = {"river_rows": {"2": 1}}
    async with Client(app) as client:
        result = await call(client, **BASE, overrides=overrides)
        simulated = await call(
            client, "simulate_game", mode="flash", players=2, games=1, seed=3, overrides=overrides
        )
    assert result.is_error and simulated.is_error
    message = "river_rows needs a total for every player count; none for [3]"
    assert message in text_of(result) and message in text_of(simulated)
    assert "cannot be set up" not in text_of(result)


async def test_a_game_that_cannot_be_set_up_names_the_index_and_seed(monkeypatch):
    def no_room(*args, **kwargs):
        raise ValueError("no room for the board")

    monkeypatch.setattr(acequias.sim, "new_game", no_room)
    async with Client(app) as client:
        result = await call(client, **{**BASE, "i": 4})
        simulated = await call(client, "simulate_game", mode="flash", players=2, games=5, seed=3)
        by_seed = await call(client, mode="flash", players=2, game_seed=9)
    assert result.is_error and result.structured_content is None
    expected = f"game 4 (game seed {game_seed(3, 4)}) cannot be set up: no room for the board"
    assert expected in text_of(result)
    assert "game 0 (game seed" in text_of(simulated)
    assert "game seed 9 cannot be set up: no room for the board" in text_of(by_seed)


def test_max_game_seed_covers_every_game_seed():
    assert game_seed(MAX_SEED, 10**6) <= MAX_GAME_SEED
