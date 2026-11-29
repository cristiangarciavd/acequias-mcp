# Rules history

Rules v1 and v2 and the variants evaluated. The shipped game is Rules v3 (since #192):
its player rules are [`rules-v3.md`](rules-v3.md) and its engine options
[Rules v3 in the engine](architecture.md#rules-v3-in-the-engine). This document is
still the reference for the Rules v2 presets (`NORMAL_V2`, `FLASH_V2`, `RULES_V2`) and
the Rules v1 values (`RULES_V1`), which the engine, the tuning sweeps and the golden
games keep.

## Rules v2

Whoever scores the most points when the harvest ends, after a fixed number of rounds, wins. There are two length modes, **Normal** (2 to 5 players) and **Flash** (2 or 3 players), with the same rules and engine.

### Components

| Component | Detail |
| --- | --- |
| Terrain hexes | River, vineyard, stone, empty |
| Vineyards | Neutral blank plots, planted with one of 8 varietals by the [varietal roulette](#varietal-roulette) when claimed: 6 pts each, 7 for the rarer Bonarda and Cabernet Franc |
| Canal pieces (neutral) | Six shapes: straight, gentle curve, sharp curve, symmetric Y, T branch, claw (see [Water flow](#water-flow)) |
| Floodgates | Small gates that close one opening of a canal piece; they come only from the action die (see [Floodgate](#floodgate)); a set holds 20, spares included |
| Owner tokens | One per placed canal, in each player's color |
| Grape clusters | Mark a claimed vineyard, in each player's color |
| Debt tokens | Track each player's debt from action die rolls; worth 1, 2, 5 or 10, and players make change freely (a set holds 20 × 1, 15 × 2, 8 × 5, 5 × 10) |
| Action die | Six faces: floodgate, release, resow, resow, good season, drought (see [Action die](#action-die); its printed piece is #113) |
| Season die | A marker for the player who makes the next free [season roll](#season-roll) |
| Roulette | 14 sectors that plant a claimed vineyard (see [Varietal roulette](#varietal-roulette); its printed piece is #113) |

### Setup

1. The MCP generates a balanced map for the number of players and the mode. No vineyard is ever next to the river: each needs at least one canal to be watered.
2. The west edge is the river (the mountains); all water flows from there.
3. The bag holds one canal piece per empty hex (the board's canalizable capacity), split by the bag mix (no floodgates: they come from the action die). It is shuffled and four pieces are placed face up: the market. There is no redraw.
4. A start player is chosen; the start player rotates each round. The start player also takes the season die.

### Turn

On your turn you take **one action**:

- **A. Place a canal.** Take a canal from the market (it is refilled from the bag; when the bag is empty the market shrinks). It goes on an empty hex, with your owner token. At least one of its openings must line up with the river or with an opening of any canal already on the board, even a dry one or one closed by a floodgate. Its other openings may face anything: dead ends are allowed.
- **B. Roll the action die.** Add 1 to your debt and resolve the face (see [Action die](#action-die)).
- **Pass**, only when you have nothing you can place. Rolling is never forced.

Every few rounds a free [season roll](#season-roll) comes before the round's first turn.

Rules note: a small board can lock up. Once every canal opening faces another canal, stone, a vineyard, or the board edge, no canal can be placed anywhere, and you may only roll the die or **Pass** for the rest of the game. This follows the rules as written; the round loop still ends at its round count.

### Water flow

- Water enters a canal through an opening that faces the river.
- Water crosses between two neighbouring canals only where **both** have an opening facing each other.
- Inside a piece, water reaches all of its openings.
- A vineyard is watered when a canal carrying water has an opening facing it. Vineyards are **end points**: water does not pass through them.

Canal shapes, by the hex edges they open (pointy-top hexes, so the edges face E, NE, NW, W, SW, SE; rotate a piece to point it any way):

| Shape | Openings at rotation 0 |
| --- | --- |
| Straight | E, W (opposite edges) |
| Gentle curve | E, NW (two edges apart) |
| Sharp curve | E, NE (neighbouring edges) |
| Symmetric Y | E, NW, SW (every other edge) |
| T branch | E, W, NE (a straight line with one side branch) |
| Claw | E, NE, NW (three neighbouring edges) |

### Claims and watering

After **any** action (a placement or a used die face), the acting player claims **every** unclaimed vineyard that is now watered, and spins the [roulette](#varietal-roulette) for each to plant it. A claim is permanent: once your grape cluster is on a vineyard, nobody else can claim it, even if its water is later cut off. But a vineyard only scores if it is **watered** (connected to the river) on the final board. A claimed vineyard that ends dry scores 0 and pays no water rights. Its owner can water it again by reconnecting it, or by releasing the floodgate that blocks it.

With the [grape-cluster cap](#variants-under-evaluation) (a preset option, off in the shipped game), each player has a limited number of grape clusters. The acting player claims the newly watered vineyards in ascending hex order until their clusters run out; the rest stay unclaimed and watered, and the next player who places a piece or uses a die face (not a pass) and still has clusters claims them. Claims are never given up or moved.

### Turn order (_turnos de riego_)

Each round, every player takes one turn in seat order, starting with the start player and wrapping around. The start player moves to the next seat each round, like the real watering turns of Mendoza's acequias, so no seat keeps the turn-order advantage (target: at most 10%).

### Water rights

If the water reaching your vineyard passes through other players' canals, you pay **3 points to each distinct other player** whose canals are on that path (not per canal). Each vineyard pays separately: two of your vineyards fed through the same rival pay that rival 6. Water rights are settled **at the end of the game**, from the final board. The 3 points are the shipped preset value `water_right_points` (Rules v1's 1 point at the score scale of 3, #111).

When a vineyard can be reached by more than one path, the water takes the **cheapest path for the vineyard's owner**:

1. Fewest distinct rival owners on the path (on an unclaimed vineyard, every owner counts as a rival).
2. Tie: the shortest path, counted in canals.
3. Still tied: the path whose hexes, from the river end, come first in hex coordinate order, so scoring is reproducible.

This rewards building your own bypass: a longer route of your own canals stops you paying water rights.

### Floodgate

The attack-and-defense piece. A floodgate is a small gate placed on **one opening** of a canal piece (any player's), and water cannot cross that edge in either direction:

- On a piece's **entrance**, it blocks all the water coming in, so that piece and everything downstream go dry.
- On one **exit**, it blocks only that way onward; the piece's other exits keep flowing.
- On an opening facing the river it closes that intake; on one facing a vineyard it cuts that vineyard off.

A floodgate is placed with the action die's **Floodgate** face, on any open opening of any canal on the board, yours or a rival's. Only one floodgate fits on an edge. Once placed, it can be removed only with the **Release** face; it is never moved.

### Action die

On your turn, instead of placing a piece, you may **roll the action die**: add its fixed cost, **1**, to your public **debt**, then roll. Debt is subtracted from your final score. The die has 6 faces: **Floodgate**, **Release**, 2 x **Resow**, **Good season**, **Drought**.

The first three are personal: resolve the face in the same turn, or decline it.

- **Floodgate:** place a floodgate on any open canal edge (see [Floodgate](#floodgate)).
- **Release:** remove one floodgate from the board, anyone's. It leaves the game for good.
- **Resow:** pick any claimed vineyard, yours or a rival's, watered or dry; spin the [roulette](#varietal-roulette) again and replant it. The same varietal may come out again, and the claim does not change.

A face you cannot use (Release with no floodgate on the board) or do not want is lost, and so is its cost: no refund, no re-roll. As after any action, you then claim every newly watered vineyard (a Release can water some).

The season faces apply at once, to every player, and end the roll:

- **Good season:** every player gains one common vineyard plot's value, **6** points.
- **Drought:** every player loses half of that, **3** points. A drought never takes a score below 0: a player at 0 or less loses nothing, and one with fewer points than the loss ends at 0 (applied at final scoring, where the losses are tallied).

### Season roll

At the start of every 3rd round in Normal (rounds 3, 6, 9, ...) and every 2nd round in Flash (rounds 2, 4, 6), before the start player's turn, the holder of the season die rolls the action die for free, without spending their own turn or adding debt. Only a season face counts: a good season or a drought applies to everyone as above, and a floodgate, release or resow face does nothing. Then the round goes on as usual from its start player. The game's first start player holds the season die for the first season roll, and it passes to the left (the next seat) after each season roll, so every seat makes the same number of season rolls, within one.

### Bodega bonus

A player whose watered vineyards include 3 **different** varietals (two Malbecs count once) earns a bodega: **+6** in Normal, **+3** in Flash. A winery wants its blend.

A player earns the bonus once per bodega (**multiple bodegas**, `multiple_bodegas`, #135), and each bodega needs its own 3 watered vineyards of 3 different varietals; no vineyard counts toward two bodegas. The count is the largest number of such disjoint groups: Malbec, Malbec, Bonarda, Bonarda, Torrontés, Torrontés make 2 bodegas, but Malbec ×3, Bonarda ×2, Torrontés make only 1 (there is a single Torrontés). Dry vineyards never count. Resow can target any claimed vineyard, yours or a rival's: replanting a rival's vineyard can break one of their bodegas, and replanting your own can complete one of yours.

### Game modes

| Mode | Players | Rounds | Season roll | Board | Bodega | Target time |
| --- | --- | --- | --- | --- | --- | --- |
| **Normal** | 2 to 5 | 2p 10 · 3p 15 · 4p 12 · 5p 10 | every 3rd round | 18 hexes/player (2p 36 · 3p 54 · 4p 72 · 5p 90) | +6 | ~45–60 min (2p ~20 min) |
| **Flash** | 2 or 3 | 2p 6 · 3p 6 | every 2nd round | 14 hexes/player (2p 28 · 3p 42) | +3 | ~10–20 min |

Flash is shorter because it has fewer rounds. It is for 2 or 3 players only: with 4 or 5 its 4 rounds were biased toward the last seats and ended in too many ties, and no turn-order fix worked (#103, phases E and F of the [tuning results](roadmap.md#tuning-results)); the engine, the MCP tools, and `scripts/tune.py` reject or skip those counts with a clear error. In both modes every vineyard sits 4 hexes from the river, so it connects in 3 pieces: closer vineyards hand the first player most of the wins. Both modes start with 2 vineyards per player and 10% stone hexes. A 2-player Normal game is shorter (about 20 turns) because its board is full by then and more rounds would only add passes. Rounds were tuned in #20 and the rest in #103 ([results](roadmap.md#tuning-results)); the values live in `acequias/config.py` (see [Game config](architecture.md#game-config)).

The modes above are the Rules v2 modes, kept as `NORMAL_V2` and `FLASH_V2` (`RULES_V2`). Since #192 the shipped modes are Rules v3: `NORMAL` (`NORMAL_V3`, 2 to 5 players) and `FLASH` (`FLASH_V3`, 2 or 3), with no fixed round count: the game ends by the shared vineyard supply, a score target, or dead turns (see [Rules v3](rules-v3.md)).

### End and scoring

After the last round, each player scores:

**vineyard values + bodega bonuses − water rights paid + water rights collected − die debt + good seasons − droughts**

Only watered vineyards count toward vineyard values, the bodega bonuses, and water rights. Droughts never take a total below 0 (see [Action die](#action-die)).

The highest score wins. On a tie, the tied player with more watered vineyards wins; if that is tied too, the win is shared.

## Variants (under evaluation)

Optional rules, kept only if the simulation shows they help. The rules above are Rules v2 (#114, the shipped game from #126 until #192; `RULES_V2`); the shipped game is now [Rules v3](rules-v3.md). Flash race end and drought rounds are not implemented yet (#35, #23). The others are preset options (see [Game config](architecture.md#game-config)), off in the shipped presets.

- **Flash race end:** the first player to claim a 2nd vineyard ends the round; then score.
- **Drought rounds (_sequía_):** in some mid-game rounds part of the river runs dry. It never falls on the last round, so final scoring always uses the full river. (Not the die's Drought face.)
- **More vineyard plots:** more plots per player put more points in play and more routes to block or reopen. `vineyards_per_player` (shipped 2) is raised through `with_overrides`; at `vineyard_distance` (4, 4) each row holds one plot. #103 tried 3 plots (sweep `b4`) and kept 2.
- **Grape-cluster cap:** each player has only `grape_clusters_per_player` grape clusters (claims); see [Claims and watering](#claims-and-watering). The shipped presets have no cap (`None`); #103 tried a cap of 2 (sweep `b4`). Only the vineyards actually claimed get a roulette spin.
- **Seat bonus** (`seat_bonus`, #142): bonus points by round 1 position. #103 tried it for Flash 4-5 players and it overshot (phases E and F).
- **Rules v1** (`RULES_V1`, the presets shipped from #20 until #126): vineyards dealt on the board with fixed varietals (Malbec 3, Bonarda 2, Torrontés 1; `varietal_rules = fixed`), floodgates in the market bag (10%), and the **bribe** instead of the action die (`bribe_rules = d6`): instead of placing a piece, roll a d6, add the roll to your debt, and remove or move one floodgate. One bodega at most, +2 in Normal and +1 in Flash, for all three varietals; water rights 1 point; 15 hexes per player in Normal; Flash for 2 to 5 players (4 rounds at 4p and 5p); no season roll. The other action die options also stay: the 2/2/2 die (`ACTION_DIE_FACES`: 2 x Floodgate, 2 x Release, 2 x Resow), any `action_die_cost` (0 for testing only), explicit `season_points` and `drought_points`, and a season roll whose personal face is the holder's to use (`season_roll_personal_faces = True`).

Gains and losses show in the score as the `season` and `drought` terms (`total = vineyards + bodega - rights_paid + rights_collected - debt + season + seat_bonus - drought`), in `Player.season` and `Player.drought` during the game, and in the MCP player and score JSON. `acequias.game.next_season_roll` gives the round of the next season roll and its holder.

## Varietal roulette

The board's vineyards have no varietal. When a player claims a vineyard, they spin the roulette and that varietal is planted there for the rest of the game. The roulette has 14 equal sectors:

| Varietal | Sectors | Points |
| --- | --- | --- |
| Malbec | 2 | 6 |
| Cabernet Sauvignon | 2 | 6 |
| Cabernet Franc | 1 | 7 |
| Syrah | 2 | 6 |
| Merlot | 2 | 6 |
| Bonarda | 1 | 7 |
| Torrontés | 2 | 6 |
| Chardonnay | 2 | 6 |

The rarer Bonarda and Cabernet Franc are worth a bit more; a spin is worth 86/14, about 6.14 points, on average. The bodega bonus needs watered vineyards of 3 **different** varietals. The points are the scale-1 `ROULETTE_POINTS` (2, rare 3) at the score scale of 3 (#111), with a rare bonus of +1 instead of +3, picked in #103 (`SHIPPED_POINTS`). This table is the Rules v2 roulette (`ROULETTE_SECTORS`, also used by Rules v1 sweeps). The shipped Rules v3 roulette (`V3_ROULETTE_SECTORS`, #208) makes **Merlot** rare instead of Bonarda, since Merlot is Argentina's second-smallest varietal here (4,131 ha) and Bonarda its second red (16,360 ha): Merlot and Cabernet Franc have 1 sector and 9 points, every other varietal 2 sectors and 6 points (`V3_POINTS`); wedge colors violet 6, red 4, fluorescent green 4 ([`_docs/rules-v3.md`](rules-v3.md#varietals-and-points)).

The varietals themselves (facts, print colors, sources) are in
[`varietals.md`](varietals.md).
