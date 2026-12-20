# HQ tuned · Heuristic JEPA

**HQ stands for High Quality.** HQ tuned scored 71% against the previous best at 20 ms per move. It uses the original four concepts, new weights, the same 50% rule-based blend and a more selective search. It retains 201,481 neural parameters for play. An optional 66,112-parameter predictor provides a forecast after each search.

[Model sizes](COMPARISON.md) · [External results](STRENGTH.md) · [Research build script](engine/package.ps1) · [Training data comparison](https://justin-diamond.github.io/JEPAfish/Championship.html#training-data)

## Direct comparisons

Each pair swaps colors on the same opening. The intervals use OpenBench's five-bin opening-pair outcomes. All players in a match use the same engine executable, including the speed optimizations. The third row compares the combined training and search changes. These are separate estimates and should not be added.

| Test | Change | Opponent | Budget per move | W / D / L | Score | Δ Elo, 95% interval |
|---|---|---|---|---:|---:|---:|
| [37](http://127.0.0.1:8007/test/37/) | Expanded training | Previous JEPA + rule-based | 8,000 nodes | 196 / 93 / 111 | 60.6% | +75 [+44, +107] |
| [38](http://127.0.0.1:8007/test/38/) | Tuned search | Same new weights, earlier search | 8,000 nodes | 172 / 114 / 114 | 57.3% | +51 [+23, +79] |
| [44](http://127.0.0.1:8007/test/44/) | Both changes | Previous JEPA + rule-based | 20 ms | 61 / 20 / 19 | 71.0% | +156 [+96, +226] |

The alternative with pawn structure did not establish a gain, so we retained the original labels. [Three structural comparisons](RESULTS.md)

## What JEPA changes

**Tuned** uses the JEPA-trained value during search and the predictor for the final report. **Guided** also uses predicted values to order the legal root moves. **Foresight** adjusts each candidate's root score by one twelfth of its predicted four-ply value change, capped at ±16 centipawns. The latter two modes require the predictor.

On [300 identical opening positions](INFLUENCE.md), the tuned JEPA model chose a different move from the matched supervised model 119 times. To isolate the predictor, we replaced it with a temporary copy that returns the current embedding unchanged. Restoring the learned predictor changed 8 choices in guided mode and 17 in foresight. Tuned returned identical moves, principal variations, scores, depths and node counts in both runs.

| OpenBench | Challenger | Opponent | Budget per move | W / D / L | Score | Δ Elo, 95% interval |
|---|---|---|---|---:|---:|---:|
| [59](http://127.0.0.1:8007/test/59/) | HQ guided | HQ tuned | 8,000 nodes | 145 / 126 / 129 | 52.0% | +13.9 [−13.1, +41.1] |
| [60](http://127.0.0.1:8007/test/60/) | HQ tuned | HQ supervised | 8,000 nodes | 137 / 124 / 139 | 49.75% | −1.7 [−29.2, +25.7] |
| [61](http://127.0.0.1:8007/test/61/) | HQ foresight | HQ tuned | 8,000 nodes | 146 / 112 / 142 | 50.5% | +3.5 [−23.4, +30.4] |
| [62](http://127.0.0.1:8007/test/62/) | HQ guided | HQ tuned | 50 ms | 33 / 44 / 23 | 55.0% | +34.9 [−17.5, +88.9] |

Each match swapped colors and disabled score adjudication. All four intervals include zero. Guided scored above 50% against tuned at both budgets, but the data still allow a loss. The matches support keeping tuned as the default. The 71% result in test 44 covers the combined training and search upgrade. Test 60 isolates the JEPA training objective more closely, with both engines using tuned search.

## Depth and cost

A ply is one move by one side. Search depth controls how much work the engine does now. The JEPA forecast horizon controls how far into a played continuation the predictor looks. Both leave the deployed parameter count unchanged.

| Depth | Median nodes | Median ms | Time vs previous | W / D / L vs previous | Score | Δ Elo, 95% interval |
|---|---:|---:|---:|---:|---:|---:|
| 2 | 309 | 0.596 | — | — | — | — |
| [3](http://127.0.0.1:8007/test/39/) | 916 | 0.814 | 1.37× | 70 / 25 / 5 | 82.5% | +269 [+201, +361] |
| [4](http://127.0.0.1:8007/test/40/) | 2,613 | 1.644 | 2.02× | 59 / 25 / 16 | 71.5% | +160 [+103, +226] |
| [5](http://127.0.0.1:8007/test/41/) | 7,319 | 3.528 | 2.15× | 68 / 23 / 9 | 79.5% | +235 [+172, +317] |
| [6](http://127.0.0.1:8007/test/42/) | 15,075 | 6.050 | 1.71× | 51 / 37 / 12 | 69.5% | +143 [+92, +201] |
| [7](http://127.0.0.1:8007/test/43/) | 39,822 | 16.469 | 2.72× | 61 / 24 / 15 | 73.0% | +173 [+114, +243] |
| 8 | 85,196 | 34.991 | 2.12× | — | — | — |
| 9 | 134,334 | 55.087 | 1.57× | — | — | — |
| 10 | 248,662 | 116.034 | 2.11× | — | — | — |
| 11 | 566,453 | 214.986 | 1.85× | — | — | — |
| 12 | 877,824 | 333.530 | 1.55× | — | — | — |

**Watch defaults to two seconds per move.** The [UCI handler](engine/main.cpp) reserves 2 ms from a fixed move time. The [search](engine/search.hpp) checks its hard limit every 128 nodes and retains the last completed iteration. It can stop early on a forced mate. Quiescence can search tactical continuations beyond the nominal depth.

For an internal time budget of at least 500 ms, tuned, guided and foresight use the latest completed iteration to decide whether to start another. The threshold is 80% of the budget after the first iteration, a change in best move or a score swing of at least half a pawn. It drops to 65% after one or two stable iterations and 45% after three or more. Shorter timed searches use 50%. This controller leaves fixed-node and fixed-depth tests unchanged.

The [depth 2–12 timing study](DEEP.md) used 48 positions searched sequentially on a Ryzen 7 2700X. Depth 12 took about 20 times the median time and 22 times the median nodes of depth 7. At depth 12, the mean time of 645 ms was almost double the median, reflecting the cost of harder positions. The separate games through depth 7 used the same 50 paired starts per comparison with ten games in parallel. The deeper side got more compute. The timing study alone cannot establish Elo gains at depths 8–12.

## Training and implementation

We added 100,000 games from the May and June 2016 [Lichess database](https://database.lichess.org/) to the April corpus. With 2,000 April games reserved for validation, 148,000 games supplied 7,983,808 eligible training positions. We ran ten epochs in batches of 8,192 on an RTX 5060. Epoch nine had the lowest validation sigmoid MSE. Unblended neural pawn error fell from 1.425 to 1.288 and sigmoid MSE from 0.01850 to 0.01668. Checkpoint selection used this validation set. Some board positions repeat across games. The opening book is reused across comparisons, and the new training run used one seed.

The faster engine updates the rule-based piece-square totals incrementally for both game phases, fuses neural clipping with the value dot product and checks for a quiescence cutoff before generating a full move list. With the original weights, we searched 32 positions twice in alternating order at 60,000 nodes each. All 64 moves, scores, principal variations, depths and node counts matched. Single-worker wall throughput rose from 1.51 to 2.23 million nodes per second, a 47.8% gain on these positions.

Tuned mode also uses shallow reverse futility pruning and reduced null-move searches outside the principal variation with check, material, score and draw guards. These deliberately change move selection. Throughput measured 2.14 million nodes per second with the reference weights. Peak process working set was about 22.64 MiB with a 16 MiB transposition table. The deployed model recorded a 22.63 MiB peak in the separate depth run.

## Reading the four concepts

**Rules** computes these values for each color at the indicated ply. Two engines' last searches can refer to adjacent positions. [Label code](training/prepare.py)

| Concept | Deterministic target |
|---|---|
| Material | Add 1 per pawn, 3 per knight or bishop, 5 per rook and 9 per queen. Kings contribute zero. The balance is White's total minus Black's. |
| Space | Combine the squares attacked by all friendly pieces. Count distinct squares in the opponent's half and multiply by 100/32. Overlap counts once. |
| Activity | For each knight, bishop, rook or queen count attacked squares without a friendly occupant. A shared destination counts for each piece. Pinned pieces can contribute. Cap the sum at 48 and multiply by 100/48. |
| King safety | Start at 65. Add 11 per adjacent friendly pawn. Subtract 16 per distinct enemy-attacked square on or next to the king. Clamp to 0–100. |

**Current** uses eight supervised readouts on the JEPA-trained embedding. Material is normalized by 40 in training and displayed in pawn units. Other labels are normalized to 0–1 and displayed on a 100-point scale. The learned estimates can differ from the rules.

**Forecast** applies those same readouts to a predicted future embedding. In training, a partially masked representation predicts the moving-average encoder's representation of a played continuation. We then fitted three prediction heads on identical examples with the encoder frozen. Two plies gave the smallest absolute error. Eight improved most over copying the current estimates. All cost the same per inference. The default four-ply head preserves the existing dashboard horizon and reduces normalized concept error from 0.07619 to 0.07041. These forecasts reflect human continuations. [Forecast metrics](HORIZONS.md)

**Move selection** averages a separate neural value with a rule-based evaluation. The latter uses 100/320/330/500/900 centipawns for material, centralization, pawn advancement, a rook bonus and phase-dependent king placement. Search then examines tactical continuations. The dedicated additive models sum four weighted differences and a learned residual. They remain available in the dashboard.
