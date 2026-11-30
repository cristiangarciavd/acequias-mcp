# Roadmap

One milestone per phase, worked in order; 4 to 6 weeks at under 1 hour per day. Milestones 1 to 5 are the MVP; milestone 6 holds everything after it.

1. **Game logic:** hex model, board generation with modes, scoring with bodega bonus and bribe debt.
2. **MCP server:** expose those tools with FastMCP and test them from Claude.
3. **Simulation:** bots and `simulate_game` to tune points, rounds, market, dice, and both modes.
4. **build123d pieces:** `generate_piece_stl` for plain functional pieces: terrain hexes, the six canal shapes, floodgates, and tokens.
5. **Plate and printing:** `build_plate`, 3MF plates, and the first print on the A1.
6. **After the MVP (lower priority):** decorative relief, variants, and extras; started only once milestones 1 to 5 are closed.

## MVP

The MVP is a **playable, printable Acequias set** for 2 to 5 players, in Normal and Flash, run from Claude through the 5 MCP tools, with rules balanced by simulation.

It is done when:

- [x] All 5 MCP tools work from Claude: `generate_board`, `calculate_score`, `simulate_game`, `generate_piece_stl`, `build_plate`
- [x] The full rules above play end to end in the engine, in both modes, with bots
- [x] Turn-order advantage is at most 10% in both modes, and the tuned values are recorded here: met by the shipped Rules v3 in all 6 configurations, at most 0.06 at 4000 games (see [Tuning results](#tuning-results)); Rules v2 met it in 10 of 16 (#103, #104)
- [x] Every piece needed to play (terrain hexes, six canal shapes, floodgates, owner tokens, grape clusters, debt tokens) is generated as a closed STL and laid out on A1 plates as 3MF
- [x] The first test print passes its fit check (#34)
- [x] CI runs the whole suite on every pull request (#44)

**In the MVP** (milestones 1–5): #3–#15, #17–#22, #28–#31, #33, #34, #44, #45.

**After the MVP** (milestone 6, lower priority), each with its own issue:

| Area | Issues |
| --- | --- |
| Looks | Height-map relief #16, real elevation relief #32, Blender shapes #36 |
| Rule variants | Drought #23 and its marker #40, Flash race end #35 |
| Rules v2 (#114) | Varietal roulette #85, floodgate plate with grip #109, more plots and grape-cluster cap #110, larger score scale #111, action die #112, shipped values #126 (done), their pieces #113 |
| Balance | Re-check with smarter bots #103 (done), seat compensation #104 |
| Tooling | STEP/3MF per piece #37, board picture #39, faster simulation #43 (done), lookahead bot #42 (done), score-aware bot #67 (done) |
| Product | Full game-set piece list #38, rulebook, packaging, and cost #41 |

MVP pieces are plain and functional; the decorative layer below comes after the MVP.

## Quality criteria

- [x] Each tool has unit tests with pytest
- [x] Every generated board has at least one reachable vineyard per player
- [x] Turn-order advantage is at most 10%, in Normal and in Flash separately: the shipped Rules v3 is at most 0.06 in every count at 4000 games (Normal 2–5p, Flash 2–3p; [results](tuning-results.md#rules-v3-final-balance-at-4000-games-2026-11-29-and-2026-11-30)). Before it, with Rules v2 and `score_aware` bots, met at Normal 2–4p and Flash 2–3p; Normal 5p is 0.114 ± 0.049, accepted by the owner as within the margin (#103). Flash is limited to 2–3 players because 4–5p failed (follow-up #104)
- [ ] A Normal game takes about 45–60 min and a Flash game 10–20 min, estimated at 1 minute per turn: met by Rules v2 at every player count except 2-player Normal, which takes about 20 min by the owner's choice (more rounds would only add passes). Rules v3 is tuned to the turn targets of #181 instead (`V3END2_TURN_TARGETS`), and every count meets them: about 17 / 20 / 28 / 28 min for Normal 2–5p and 11 / 17 min for Flash 2–3p at 35 s per turn
- [x] Each STL is a closed solid and fits with the other pieces

## Tuning results

The shipped game is Rules v3 (#149, shipped in #192); its values were tuned from #160 to #224 and are listed in [Rules v3 in the engine](architecture.md#rules-v3-in-the-engine) (Presets). Final balance, sweep `v3held`, `score_aware`, 4000 games per count, seed 213001, on the set trimmed in #248 ([full table](tuning-results.md#rules-v3-final-balance-at-4000-games-2026-11-29-and-2026-11-30)):

| Mode | Players | Advantage ± 95% | Turns |
| --- | --- | --- | --- |
| Normal | 2 | 0.022 ± 0.031 | 29.1 |
| Normal | 3 | 0.012 ± 0.044 | 34.8 |
| Normal | 4 | 0.046 ± 0.054 | 47.2 |
| Normal | 5 | 0.059 ± 0.062 | 47.8 |
| Flash | 2 | 0.025 ± 0.031 | 19.0 |
| Flash | 3 | 0.023 ± 0.044 | 29.3 |

The Rules v2 values were tuned in #103 with `scripts/tune.py`, on top of the rounds and board of #20; the full report, with the method, every sweep, and the owner's decisions, is [`_docs/tuning-results.md`](tuning-results.md). The owner approved candidate B (phases C to F): the constructive die at cost 1, a season roll every 3 rounds (Normal) or 2 (Flash) that applies only season faces, scale 3 with rare +1, multiple bodegas, and Normal's board at 18 hexes per player. Final validation (phase D re-run), seed 103002, 2,000 / 3,200 / 4,800 / 6,400 games for 2 / 3 / 4 / 5 players with `score_aware` and `greedy` (95% margin at most ±0.05), 500 with `lookahead` (±0.09 / 0.12 / 0.15 / 0.18):

| Mode | Players | Advantage (score_aware / greedy / lookahead) |
| --- | --- | --- |
| Normal | 2 | 0.022 / 0.024 / 0.032 |
| Normal | 3 | 0.011 / 0.061 / 0.284 |
| Normal | 4 | 0.054 / 0.107 / 0.177 |
| Normal | 5 | 0.114 / 0.106 / 0.107 |
| Flash | 2 | 0.026 / 0.016 / 0.160 |
| Flash | 3 | 0.081 / 0.063 / 0.114 |

Winning scores run 5.3–9.3 in Normal and 4.1–7.1 in Flash; about a third to a half of the games still end in a shared win. Flash with 4 or 5 players stayed at 0.14–0.38 with every bot and every fix tried (5 rounds, a seat bonus, a tiebreak), so Flash ships for 2 or 3 players only. Normal 5p (0.114 ± 0.049) is accepted as within the margin.

The Rules v1 values were tuned in #20. Final validation, seed 20002, 2,000 / 3,200 / 4,800 / 6,400 games for 2 / 3 / 4 / 5 players (95% margin on the advantage at most ±0.05). Seatings: all `greedy` bots, or `saboteur` and `greedy` alternating (mixed). Minutes assume 1 minute per turn.

| Mode | Players | Advantage (greedy / mixed) | Turns (minutes) | Average winning score (greedy / mixed) |
| --- | --- | --- | --- | --- |
| Normal | 2 | 0.02 / 0.01 | 20 | 0.75 / 0.53 |
| Normal | 3 | 0.07 / 0.01 | 45 | 1.14 / 0.41 |
| Normal | 4 | **0.12** / 0.03 | 48 | 1.25 / 0.30 |
| Normal | 5 | **0.15** / 0.05 | 50 | 1.59 / 0.35 |
| Flash | 2 | 0.00 / 0.01 | 12 | 0.70 / 0.47 |
| Flash | 3 | **0.12** / 0.01 | 18 | 0.98 / 0.34 |
| Flash | 4 | **0.18** / 0.07 | 16 | 1.58 / 0.51 |
| Flash | 5 | **0.29** / **0.15** | 20 | 2.06 / 0.60 |

Bold marks a miss of the 0.10 target. With these one-move-ahead bots scores were very low and about half of the games (more with saboteurs) ended in a shared win, which led to Rules v2 and its re-tuning in #103.

## Tuning sweeps

`uv run python scripts/tune.py` runs #20's final validation, `--sweep <name>` one sweep, `--candidate <sweep> <label>` the final validation of one candidate (e.g. `--candidate shipped "shipped (Rules v2)"` for the shipped presets), and `--list` lists them (see [Tuning results](#tuning-results)). A player count a candidate's preset is not for is skipped with a note on stderr, and with `--players` it is an argument error. Games run in chunks on `--workers` processes (default 3) at below-normal priority, with progress and an ETA on stderr. Each finished chunk is saved under `output/tune-checkpoints/` (`--checkpoint-dir`), so running the same command again resumes a stopped run; `--fresh` ignores the saved chunks. Neither the worker count nor the chunk size changes any number.

`scripts/tune.py --sweep b3b` compares the constructive die at cost 1 and 2 with a season roll every 2, 3 or 4 rounds (Normal) or 2 (Flash), against no die. `--sweep b5` does the same on B4's best board (Normal: 2 plots, 18 hexes/player, distance 4; Flash: its default board) with a season roll every 3 or 4 rounds (Normal) or 2 or 3 (Flash). `--multiple-bodegas` turns on [multiple bodegas](rules-history.md#bodega-bonus) in every b5 candidate (for #103 phase D), and `--season-global-only` turns off `season_roll_personal_faces` in every b5 candidate (combinable with `--multiple-bodegas`). The shipped presets are its candidate "constructive die, cost 1, season roll every 3" (Normal) and "... every 2" (Flash) with `--scale 3 --rare-bonus 1 --multiple-bodegas --season-global-only`, with Flash limited to 2-3 players; `--sweep shipped` runs the shipped presets themselves. Every sweep is defined against the Rules v1 presets, so the commands in the tuning report still play the same games.

Rules v3: `scripts/tune.py --sweep strip` (river hexes per segment x bag size) `--sweep v3` (one value at a time around a strip base: rounds, die cost, vineyard points, bodega points, the move die, river hexes, bag size; `--v3-river-hexes`, `--v3-bag-per-player` set the base) and `--sweep v3split` (#160: split scoring at 6 / 9; `vertex_needs_three_canals` off / on x the move die / the old die, each around a base of 5 river hexes per segment and a bag of 16 per player, one value at a time: bag 20 and 24, 6 river hexes per segment, bodega 3 / 6 / 9, rounds -2 / +2) play score_aware seats and report plants, canals and passes per game, planted vineyards per player, the bodega rate, die rolls and uses per face (move included), and floodgates placed per game and the most on the board at once (mean / max, to size the physical floodgate supply). `--sweep v3blends` (#166) compares, around the v3split base with the move die, the current bodega bonus, cortes `each_once` and `disjoint` (bodega bonus off), and `each_once` cortes plus the bodega building, each with its points x0.5 / x1 / x1.5 (the building also at 15, and each building row with 2 reds and 2 or 1 whites), and adds corte and building points per player, bodegas built per game, the share of players who meet the requirement, the mean round they first meet it, the share who build, and how often each corte scores. It runs with the round count end condition. `--sweep v3bribe` (#168) plays `bribe_optional` off / on x bribe 1 / 2 / 3 / 4 / 6 around the best #160/#166 setup (`v3_best_base` in `tune.py`: 5 river hexes per segment, bag 16 per player, any-vertex planting, the move die, `each_once` cortes with the bodega bonus off, and the bodega building at 12 points, 2 reds + 1 white, on a new spot) and adds floodgates placed / released per game, the share of floodgate and release rolls used, the mean score swing of a floodgate use, and the mean debt. `--sweep v3end` (#163) plays, around `v3_best_base`, the seat bias diagnosis (seats rotated or shuffled per game, an unlimited bag) and each end condition (`bag_empty`, `vineyards_out`, `score_target` at #160's winning scores x1 / x1.5 / x2) with `finish_round` on and off, and reports the advantage, win rates by position and by seat, length, shared wins, bodega rate, the share of games the round cap ended, which rows bring the advantage under 0.2, and a per-round score trace by position. `--summary PATH` (#179) also writes a short fixed-format summary of each sweep to PATH (one row per candidate: the advantage with pass / FAIL against 0.10, the winning score, turns with pass / FAIL against the target length, and a few figures per sweep), leaving stdout unchanged.

## Open questions

Provisional defaults let work start; the simulation (or CAD, for physical values) settles them. The game values were settled in #20 and, for Rules v2, in #103 ([results](#tuning-results)); the list below is those Rules v1 / v2 answers. The Rules v3 values (river rows, bag, supply, score targets, bribe, cortes, bodega) were settled from #160 to #224 and are in [Rules v3 in the engine](architecture.md#rules-v3-in-the-engine); the printed set sizes in #217 and #248 ([print budget](print-budget.md)).

- [x] Normal rounds: 10 / 15 / 12 / 10 for 2 / 3 / 4 / 5 players (#20)
- [x] Flash rounds: 6 / 6 for 2 / 3 players; Flash is for 2 or 3 players only (#20, #103)
- [x] Hexes per player: Normal 18 (#103), Flash 14 (#20)
- [x] Bag mix: straight 44% · gentle curve 22% · sharp curve 17% · symmetric Y 6% · T branch 6% · claw 5%, no floodgates (they come from the action die), sized to board capacity (#103)
- [x] Vineyards per player: 2, both modes; no grape-cluster cap (#103)
- [x] Stone hexes: 10% of the non-river hexes (kept)
- [x] Vineyard distance from the river: 4 hexes (3 canals) in both modes
- [x] Score scale: 3, with a rare bonus of +1: varietals 6, Bonarda and Cabernet Franc 7; water rights 3 (#103)
- [x] Action die: the constructive die (floodgate, release, resow x2, good season, drought) at cost 1; good season +6, drought −3 (#103)
- [x] Season roll: every 3 rounds in Normal, every 2 in Flash; season faces only (#103, #138)
- [x] Bodega bonus: +6 Normal, +3 Flash, once per bodega (multiple bodegas) (#103, #135)
- [x] Hex side: 16 mm, settled by test print 1 (#34, D1); the 18 mm fallback is not needed
- [ ] Flash race-end variant: evaluate in the simulation before committing (see [Variants](rules-history.md#variants-under-evaluation))
