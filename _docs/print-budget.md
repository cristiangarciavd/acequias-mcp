# Print budget

Filament, print time and real use of every piece type in a full 5-player Rules v3 set, and where pieces could be cut (#226). Nothing here changes what ships: the owner decides.

Everything comes from `scripts/print_budget.py` (raw output in `output/print-budget/`, ignored by git):

```
uv run python scripts/print_budget.py --grams    # CAD volumes -> grams and time (cad extra)
uv run python scripts/print_budget.py --usage    # 2000 games per configuration, resumable
uv run python scripts/print_budget.py --summary  # the usage tables from the saved chunks
```

## Grams and time per piece type

Grams come from each piece's CAD solid (`build_piece` at its default sizes), not from a slicer. Assumptions:

- The plate settings of test print 1 ([`test-print-1.md`](test-print-1.md#owner-setup)): Bambu Lab A1, 0.4 mm nozzle, PLA, 0.2 mm layers, 2 walls, 15% Grid infill, no supports
- PLA at 1.24 g/cm³
- A piece prints as a solid shell 0.8 mm thick over its whole surface (2 walls of ~0.42 mm, 3 bottom and ~5 top layers; at most the whole volume) and the rest at 15%: `grams = 1.24 × (shell + 0.15 × (V − shell))`, with `shell = min(V, A × 0.8 mm)`. Thin pieces (box, wedges, die, tokens) come out solid
- Time is grams times a rate per piece class, plus 6 min of printer prep per plate (22 plates, laid out as `build_plate` does: one color per plate). `bulk` 2.0 min/g (hexes, river, roulette, box, QR), `detail` 3.6 min/g (die, clusters, bodegas, debt tokens, floodgates, pin), `tiny` 5.3 min/g (owner pegs). Each rate comes from one real plate below
- No purge or prime tower: the two-color pieces (river inlays, die icons, QR modules) are counted as separate single-color prints

Calibration against the owner's real prints:

| Plate | Estimate | Real | Error |
| --- | ---: | ---: | ---: |
| Test print 1, plate 1: 14 hexes (sets the 0.8 mm shell) | 27.2 g | 27.19 g, 55.5 min (sets `bulk`) | 0% |
| Print 3, plate C: river base, its inlay, 2 canals | 27.5 g, ~61 min | 28 g, 1 h 10 min with bed calibration | −2% g, −13% time |
| Print 3, plate A: 3 die nets, 2 prototypes (sets `detail`) | 23.7 g, ~91 min | 22 g, 1 h 26 min | +8% g, +6% time |
| Test print 1, plate 3: 8 owner tokens, 2 grape clusters (sets `tiny`) | - | 2.11 g, 11 min 17 s | - |

The grams are within about 10% of the scale. Time is rougher, about ±15%. Slice the full set to confirm both.

Full 5-player set:

| Piece type | Count | g each | Grams | Share | Time (h) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Box base | 1 | 204.0 | 204.0 | 32.0% | 6.80 |
| Canal hexes (35/18/13/5/5/4 by shape) | 80 | 1.96 | 157.1 | 24.7% | 5.24 |
| Box lid | 1 | 71.4 | 71.4 | 11.2% | 2.38 |
| River segments (base, +3, +4, +5) | 4 | 12.8 | 51.2 | 8.0% | 1.71 |
| Roulette base | 1 | 48.7 | 48.6 | 7.6% | 1.62 |
| Roulette wedges | 14 | 2.21 | 30.9 | 4.8% | 1.03 |
| Vineyard clusters | 20 | 0.77 | 15.5 | 2.4% | 0.93 |
| Debt tokens (20/15/8/5) | 48 | 0.27 | 13.0 | 2.0% | 0.78 |
| Owner pegs (28 per player) | 140 | 0.08 | 11.2 | 1.8% | 0.99 |
| River inlays | 4 | 2.08 | 8.3 | 1.3% | 0.28 |
| Action die (net + icon inlays) | 2 | 3.35 | 6.7 | 1.1% | 0.40 |
| QR plates | 2 | 3.03 | 6.1 | 1.0% | 0.20 |
| Roulette pointer | 1 | 5.62 | 5.6 | 0.9% | 0.19 |
| Floodgates | 20 | 0.19 | 3.7 | 0.6% | 0.22 |
| Bodegas | 5 | 0.71 | 3.6 | 0.6% | 0.21 |
| Roulette pin | 1 | 0.30 | 0.3 | 0.0% | 0.02 |
| **Total** | 344 | | **~640 g** | 100% | **~23 h + 2.2 h prep** |

The box alone is 43% of the filament, and the canals are another quarter.

## Real use per piece type

The setup: 2000 games per configuration, Rules v3 Normal with 2 to 5 players and Flash with 2 to 3, each with two seatings: `score_aware` (the Rules v3 tuning seating) and `mixed` (saboteur and greedy bots in turn, the seating with the most floodgates and bribes). That makes 24,000 games, seed 226. Each game is replayed move by move, and the most of each piece in play at any moment is recorded.

The table gives the most at once in any game, the 99th percentile of games in brackets, and the worst configuration:

| Piece type | In the set | Most in play (p99) | Worst configuration | Games over a smaller set |
| --- | ---: | ---: | --- | --- |
| Canals out of the bag (board + market) | 80 | 45 (29) | Normal 4p, score_aware | 1 of 24,000 over 35 or 40; none over 45 |
| Canals on the board | 80 | 41 (25) | Normal 4p, score_aware | - |
| Floodgates on the board | 20 | 11 (8) | Normal 4-5p | 3 over 10; none over 11 |
| Owner pegs, one player | 28 | 19 (17) | Normal 2p, score_aware | 2 over 18; none over 19 |
| Owner pegs, whole table | 140 | 61 (45) | Normal 4p | - |
| Debt, one player | - | 20 (14) | Normal 3p, mixed | 1 over 18 |
| Debt, whole table (value) | 140 | 50 (32) | Normal 5p, mixed | 9 over 40; none over 50 |
| Vineyard clusters | 20 | 20 (20) | Normal 4-5p (the supply) | every 4-5p game uses the full supply |
| Clusters of one varietal | 3 | 3 | Normal 4-5p | - |
| Bodegas | 1 per player | 1 per player | every count | on average 60 to 87% of the players build theirs |

Other notes:

- The games end on the shared vineyard supply long before the bag runs low. At 5 players at most 33 of the 80 canals ever leave the bag
- Clusters and bodegas are used in full, so cutting them would change the game
- Floodgate use agrees with #217 (at most 9 at once in 150 games), now at 11 in 24,000

## Proposals

Each proposal gives the grams saved (share of the ~640 g set), the time saved, and what it costs in play. "Runs out" counts the simulated games that would have hit the smaller count.

| # | Proposal | Saves | Play cost |
| --- | --- | --- | --- |
| 1 | **No printed box** (a cardboard box or a cloth bag) | 275 g (43%), 9.2 h, 2 plates | None. Presentation only |
| 1b | Or a thinner box: walls and floor 0.8 mm (now 1.2), lid wall 0.8 mm | 73 g (11.5%), 2.4 h | None. The box is less stiff (0.8 mm is the minimum wall) |
| 2 | **48 canal hexes instead of 80** (same mix, 21/11/8/3/3/2). The bag stays 16 per player up to 3 players (48), and at 4 and 5 it holds all 48 | 63 g (9.9%), 2.1 h | Runs out in 0 of 24,000 games (at most 45 ever leave the bag). It is a rule change at 4-5 players (the bag size), with the same mix and no other effect. The box needs 5 hex stacks, not 8 |
| 3 | **Smaller roulette**: Ø140 mm (now 160) with 1.3 mm wedges (now 1.6) | 23 g (3.6%), 0.8 h | Not applicable: the owner declared the roulette base and wedges final after test print 3 and will not reprint them |
| 4 | Infill 10% (now 15%) | 8 g (1.3%) | None. Slightly weaker top surfaces on hexes and the river |
| 5 | Half the debt tokens: 10 × 1, 8 × 2, 4 × 5, 3 × 10 (76 debt) | 6 g (1%), 0.4 h | Runs out in 0 games (at most 50 debt on the table). Players make change |
| 6 | 20 owner pegs per player (now 28) | 3.2 g (0.5%), 0.3 h | Runs out in 0 games (at most 19), with 1 spare per player left for the 2-player maximum |
| 7 | 12 floodgates (now 20) | 1.5 g (0.2%), 0.1 h | Runs out in 0 games (at most 11), with 1 spare |

Canals and river segments are kept unless the numbers show a clear excess. The canals do show one: 80 in the set against 45 at most out of the bag. The river segments are all used at 5 players, so they stay.

Proposals 1 (or 1b) and 2 save 338 g (53%) with no printed box, or 136 g (21%) with the thinner box (proposal 3 does not apply). Proposals 5 to 7 save little filament (11 g in all), but they shorten the fiddly small-piece plates and the sorting, and leave less to lose. If the counts are cut, keep a spare or two of each.
