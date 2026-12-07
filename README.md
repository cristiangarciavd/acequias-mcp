# Acequias MCP

[![Tests](https://github.com/cristiangarciavd/acequias-mcp/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/cristiangarciavd/acequias-mcp/actions/workflows/tests.yml?query=branch%3Amain)

Acequias is a competitive board game for 2 to 5 players (Flash: 2 or 3) with 3D-printed hex pieces. Players build canals to carry water from the mountains to the vineyards of Mendoza. This repo holds an MCP server that generates balanced boards, scores games, simulates them with bots to tune the rules, and outputs printable STL pieces for a Bambu Lab A1.

> **Status:** the MVP (milestones 1 to 5) is done: the game logic, the MCP server with all 5 tools, the simulation that tuned the rules (#20, [results](_docs/roadmap.md#tuning-results)), every MVP piece as STL, and A1 plates as 3MF, confirmed by the first test print (#34, [report](_docs/test-print-1.md)). After the MVP, the `score_aware` and `lookahead` bots (#67, #42) and a parallel, resumable `scripts/tune.py` (#43) are done. Rules v3 (#149) is the shipped game since #192; its pieces are final after the test prints, the printed set was trimmed in #248, and its balance is confirmed at 4000 games per count (advantage at most 0.06, [results](_docs/tuning-results.md#rules-v3-final-balance-at-4000-games-2026-11-29-and-2026-11-30)). The remaining work is milestone 6, After the MVP. Rules v2 (#114, shipped from #126 until #192) stays in the engine as `NORMAL_V2` / `FLASH_V2` (`RULES_V2`), and the Rules v1 values as `RULES_V1` ([rules history](_docs/rules-history.md)). Progress is tracked in the [GitHub issues](../../issues) and [milestones](../../milestones).

Project goals: practice MCP with a real use case (a portfolio project toward AI Solutions Architect), produce something printable on the Bambu Lab A1 and potentially sellable, and apply QA practices (automated tests, plus simulation to balance the game). No deadline: under 1 hour of work per day.

## The game

Rules v3.1, the shipped game: every turn starts with a roll of the action die (a player with no owner pegs left passes instead), then the player places a canal, plants a vineyard, or passes. Water flows from a river strip on the west through canals whose openings line up. Vineyards are planted on hex vertices next to the player's own watered canals, spun on the varietal roulette (2 spins), and score in thirds for the owners of the watered canals around them. Cortes (blends) and one bodega building add points; the die's debt subtracts them. The game ends after the round in which the 14th vineyard (2-3 players) or the 20th (4-5) is planted, a player's total reaches the score target, or nobody did anything (a dead round). Floodgates cost 1, 2, then 3 each to place (1 to remove), at most 14 on the table. Rules v3.1 (#280). Normal is for 2 to 5 players, Flash for 2 or 3.

- Player rules: [`_docs/rules-v3.md`](_docs/rules-v3.md), and the rulebook site <https://cristiangarciavd.github.io/acequias-mcp/> (Spanish `site/reglas/`, English `site/rules/`)
- Varietals: [`_docs/varietals.md`](_docs/varietals.md)
- Earlier rules (v1, v2) and the variants evaluated: [`_docs/rules-history.md`](_docs/rules-history.md)

## Quick start

```sh
uv sync              # install dependencies (game logic and server)
uv sync --extra cad  # also install build123d and trimesh, for the CAD pieces
uv run pytest        # run the test suite
```

Without the `cad` extra the CAD tests are skipped; CI installs it, so they run there.

### Tuning

`uv run python scripts/tune.py --list` lists the sweeps and candidates; `--sweep <name>` runs one sweep, resumably, on `--workers` processes (default 3) at below-normal priority. Details: [tuning sweeps](_docs/roadmap.md#tuning-sweeps).

### Running the MCP server

`uv run acequias-server` starts the server over stdio. It exposes `generate_board`, `calculate_score`, `simulate_game`, `generate_piece_stl` and `build_plate` (both need the `cad` extra), and `ping`.

Claude Code (replace the path with your checkout):

```sh
claude mcp add acequias -- uv run --directory /path/to/ProyAcequiasMCP acequias-server
```

Claude Desktop and the tool details: [Running the MCP server](_docs/architecture.md#running-the-mcp-server).

## Documents

Read only what the task needs:

| Document | Read it for |
| --- | --- |
| [`_docs/rules-v3.md`](_docs/rules-v3.md) | The current rules (the source for the rulebooks in `site/`) |
| [`_docs/varietals.md`](_docs/varietals.md) | The 8 varietals: print colors, points, sourced facts |
| [`_docs/blends.md`](_docs/blends.md) | The cortes (blends) research |
| [`_docs/action-die.md`](_docs/action-die.md) | What each Rules v3 die face means in Mendoza, and its icon |
| [`_docs/acequias-history.md`](_docs/acequias-history.md) | Why Mendoza has acequias: climate, the Huarpe canals, the 1884 Water Law, the vineyards (research, #259) |
| [`_docs/rules-history.md`](_docs/rules-history.md) | Rules v1 and v2, the variants evaluated; the reference for the v2 presets |
| [`_docs/architecture.md`](_docs/architecture.md) | Code work: MCP tools, hex convention, domain model, config, board, engine, bots, simulation, performance, Board JSON, Rules v3 in the engine, tech stack |
| [`_docs/pieces.md`](_docs/pieces.md) | Physical pieces: geometry profile, plates, printing, CAD pieces |
| [`_docs/print-budget.md`](_docs/print-budget.md) | Filament, weight and print time of a 5-player set by piece type, real usage from simulation, and where to cut |
| [`_docs/roadmap.md`](_docs/roadmap.md) | Roadmap, MVP, quality criteria, tuning results and sweeps, open questions |
| [`_docs/tuning-results.md`](_docs/tuning-results.md) | The full tuning report: #20 (v1), #103 (v2), and the Rules v3 sweeps up to the final 4000-game balance |
| [`_docs/test-print-1.md`](_docs/test-print-1.md) | The first test print report |
| [`_docs/similar-games.md`](_docs/similar-games.md) | Similar games and the novelty of Acequias (research, #170) |
| [`_docs/token-budget.md`](_docs/token-budget.md) | Keeping agent token use low |
| [`_docs/team/`](_docs/team/) | Role instructions for agents (PM, researcher, QA, ...) |
| [`_docs/process.md`](_docs/process.md) | How work is organized |
| [`_docs/task-template.md`](_docs/task-template.md) | The shape every issue follows |
| [`AGENTS.md`](AGENTS.md) | Instructions for coding agents |

The player rulebooks are published at <https://cristiangarciavd.github.io/acequias-mcp/> with a PDF each, built by `.github/workflows/pages.yml`. `_docs/outdated/` holds superseded documents kept for history only; these documents and the GitHub issues replace them.

## Roadmap

One milestone per phase, worked in order. Milestones 1 to 5 are the MVP (done, see [MVP](_docs/roadmap.md#mvp)); milestone 6 holds everything after it.

1. **Game logic:** hex model, board generation with modes, scoring with bodega bonus and bribe debt.
2. **MCP server:** expose those tools with FastMCP and test them from Claude.
3. **Simulation:** bots and `simulate_game` to tune points, rounds, market, dice, and both modes.
4. **build123d pieces:** `generate_piece_stl` for plain functional pieces.
5. **Plate and printing:** `build_plate`, 3MF plates, and the first print on the A1.
6. **After the MVP (lower priority):** decorative relief, variants, and extras.

## License

- Code: [PolyForm Noncommercial 1.0.0](LICENSE), © 2026 Cristian García.
- Game content (rules, rulebooks, 3D models, art): [CC BY-NC-SA 4.0](LICENSE-GAME.md), © 2026 Cristian García.
