# OpenBench results

For the optimized engine, see the [performance and depth study](OPTIMIZATION.md), [external matches and local calibration](STRENGTH.md) and [forecast horizon tests](HORIZONS.md). The count here covers only the 8,000-node and 18 ms experiments.

6,352 completed games. The fixed-node cap is 8,000 per move except for the separately listed timed tests. One-ply configurations stop after evaluating the legal children. The two engines trade colors for each opening. Excluded incomplete or failed runs include match-4, match-34.

## Confirmation

| OpenBench | Challenger | Opponent | Games | W / D / L | Score | Δ Elo | 95% interval |
|---|---|---|---:|---:|---:|---:|---:|
| [10](http://127.0.0.1:8007/test/10/), [18](http://127.0.0.1:8007/test/18/) | JEPA NNUE | Baseline NNUE | 200 | 95 / 32 / 73 | 55.5% | +38 | -12.3 to +90.8 |
| [15](http://127.0.0.1:8007/test/15/) | JEPA ordering | JEPA NNUE | 80 | 32 / 12 / 36 | 47.5% | -17 | -89.3 to +53.1 |
| [16](http://127.0.0.1:8007/test/16/), [20](http://127.0.0.1:8007/test/20/) | JEPA + rule-based | Baseline + rule-based | 200 | 102 / 30 / 68 | 58.5% | +60 | +17.7 to +103.4 |
| [17](http://127.0.0.1:8007/test/17/) | Refined ordering | JEPA NNUE | 80 | 27 / 16 / 37 | 43.8% | -44 | -117.7 to +26.6 |
| [19](http://127.0.0.1:8007/test/19/), [22](http://127.0.0.1:8007/test/22/) | JEPA multi-horizon | JEPA NNUE | 200 | 84 / 29 / 87 | 49.2% | -5 | -50.9 to +40.3 |
| [21](http://127.0.0.1:8007/test/21/) | JEPA + rule-based | JEPA NNUE | 80 | 47 / 12 / 21 | 66.2% | +117 | +41.2 to +206.1 |
| [23](http://127.0.0.1:8007/test/23/) | JEPA multi-horizon | Baseline NNUE | 120 | 50 / 23 / 47 | 51.2% | +9 | -49.8 to +67.7 |
| [24](http://127.0.0.1:8007/test/24/) | Multi + rule-based | JEPA + rule-based | 120 | 50 / 22 / 48 | 50.8% | +6 | -51.3 to +63.2 |
| [25](http://127.0.0.1:8007/test/25/) | S73 JEPA + rule-based | S73 baseline + rule-based | 120 | 57 / 14 / 49 | 53.3% | +23 | -35.7 to +83.5 |
| [28](http://127.0.0.1:8007/test/28/) | Residual JEPA | JEPA + rule-based | 200 | 38 / 36 / 126 | 28.0% | -164 | -215.7 to -118.5 |
| [29](http://127.0.0.1:8007/test/29/) | Residual JEPA | Concepts only | 80 | 60 / 9 / 11 | 80.6% | +248 | +172.2 to +351.3 |
| [31](http://127.0.0.1:8007/test/31/), [32](http://127.0.0.1:8007/test/32/) | Residual + rule-based | JEPA + rule-based | 600 | 227 / 128 / 245 | 48.5% | -10 | -35.8 to +14.8 |
| [33](http://127.0.0.1:8007/test/33/) | Structural only | Concepts only | 600 | 235 / 146 / 219 | 51.3% | +9 | -14.7 to +33.3 |
| [35](http://127.0.0.1:8007/test/35/) | Structural + rule-based | JEPA + rule-based | 600 | 232 / 127 / 241 | 49.2% | -5 | -30.4 to +19.9 |
| [36](http://127.0.0.1:8007/test/36/) | Structural JEPA | Residual JEPA | 600 | 230 / 135 / 235 | 49.6% | -3 | -27.9 to +22.1 |
| [37](http://127.0.0.1:8007/test/37/) | HQ Heuristic JEPA | JEPA + rule-based | 400 | 196 / 93 / 111 | 60.6% | +75 | +44.5 to +106.7 |
| [38](http://127.0.0.1:8007/test/38/) | HQ tuned | HQ Heuristic JEPA | 400 | 172 / 114 / 114 | 57.2% | +51 | +23.4 to +78.7 |
| [59](http://127.0.0.1:8007/test/59/) | HQ guided | HQ tuned | 400 | 145 / 126 / 129 | 52.0% | +14 | -13.1 to +41.1 |
| [60](http://127.0.0.1:8007/test/60/) | HQ tuned | HQ supervised | 400 | 137 / 124 / 139 | 49.8% | -2 | -29.2 to +25.7 |
| [61](http://127.0.0.1:8007/test/61/) | HQ foresight | HQ tuned | 400 | 146 / 112 / 142 | 50.5% | +3 | -23.4 to +30.4 |

## Timed, 18 ms per move

| OpenBench | Challenger | Opponent | Games | W / D / L | Score | Δ Elo | 95% interval |
|---|---|---|---:|---:|---:|---:|---:|
| [26](http://127.0.0.1:8007/test/26/) | JEPA + rule-based | Baseline + rule-based | 80 | 35 / 10 / 35 | 50.0% | +0 | -75.7 to +75.7 |
| [30](http://127.0.0.1:8007/test/30/) | Residual JEPA | JEPA + rule-based | 80 | 25 / 14 / 41 | 40.0% | -70 | -145.2 to -1.7 |

## Screen

| OpenBench | Challenger | Opponent | Games | W / D / L | Score | Δ Elo | 95% interval |
|---|---|---|---:|---:|---:|---:|---:|
| [1](http://127.0.0.1:8007/test/1/) | JEPA NNUE | Baseline NNUE | 48 | 25 / 5 / 18 | 57.3% | +51 | -43.0 to +153.4 |
| [2](http://127.0.0.1:8007/test/2/) | JEPA + rule-based | JEPA NNUE | 24 | 10 / 5 / 9 | 52.1% | +14 | -102.9 to +135.5 |
| [3](http://127.0.0.1:8007/test/3/) | JEPA adaptive | JEPA NNUE | 24 | 10 / 4 / 10 | 50.0% | +0 | -92.2 to +92.2 |
| [5](http://127.0.0.1:8007/test/5/) | JEPA ordering | JEPA NNUE | 24 | 14 / 4 / 6 | 66.7% | +120 | -36.0 to +354.5 |
| [6](http://127.0.0.1:8007/test/6/) | JEPA surprise | JEPA NNUE | 24 | 8 / 5 / 11 | 43.8% | -44 | -208.8 to +102.9 |
| [7](http://127.0.0.1:8007/test/7/) | JEPA full | JEPA NNUE | 24 | 8 / 6 / 10 | 45.8% | -29 | -156.5 to +90.9 |
| [8](http://127.0.0.1:8007/test/8/) | Frozen JEPA + readouts | JEPA NNUE | 24 | 1 / 0 / 23 | 4.2% | -545 | -1199.8 to -331.0 |
| [9](http://127.0.0.1:8007/test/9/) | JEPA latent only | JEPA one ply | 24 | 0 / 0 / 24 | 0.0% | — | — |
| [11](http://127.0.0.1:8007/test/11/) | JEPA future concepts | JEPA NNUE | 24 | 12 / 1 / 11 | 52.1% | +14 | -138.1 to +173.3 |
| [12](http://127.0.0.1:8007/test/12/) | JEPA one ply | Baseline one ply | 24 | 12 / 2 / 10 | 54.2% | +29 | -139.5 to +213.8 |
| [13](http://127.0.0.1:8007/test/13/) | Baseline + rule-based | Baseline NNUE | 24 | 21 / 2 / 1 | 91.7% | +417 | +260.6 to +1199.8 |
| [14](http://127.0.0.1:8007/test/14/) | JEPA + rule-based | Baseline + rule-based | 24 | 9 / 5 / 10 | 47.9% | -14 | -124.9 to +93.0 |

## Findings

### Optimized Heuristic JEPA

The expanded training run improved the standard hybrid at the same node cap (test 37). The tuned search also improved the new model under this cap (test 38). Test 44 compares the combined changes under a clock. See the performance study for timing, depth and interpretation.

### Replacing space with pawn structure

The new Activity target averages space and piece mobility on a common scale. Structural measures pawn soundness with penalties for doubled, isolated and backward pawns. Material and king safety use the same targets as before. The dashboard identifies mixed concept sets so their activity scores can be distinguished.

| Static evaluator | Original MAE in pawns | Structural MAE in pawns |
|---|---:|---:|
| Four weighted concepts | 1.998 | 1.991 |
| Four plus learned residual | 1.437 | 1.434 |
| End-to-end neural value before rule-based blending | 1.425 | 1.418 |

All rows use the same 106,199 validation positions. Tests 33 and 36 keep the encoder fixed and compare the four terms without and with a separately fitted residual. Test 34 failed during submission and contributes no games. Test 36 reruns its complete schedule. Test 35 changes the training targets from the first epoch with the same seed, data, seven epochs and 50% rule-based blend as the reference. Each completed matchup uses the same 300 opening pairs. The estimates should be interpreted separately.

Training the encoder with the new targets reduced Structural error from 6.04 to 2.85 on a 100-point scale. The new end-to-end model also reduced average normalized four-ply concept error from 0.06905 for copying the current values to 0.06675 for its refined forecast. That average spans a different set of concepts than the original model.

### Learned residual

JEPA + rule-based was the original reference engine. The five-term evaluator on its own scored 28% at 8,000 nodes per move (test 28) and 40% at 18 ms per move (test 30) against that reference. These comparisons change both the neural evaluator and the use of rule-based chess rules.

With the same 50% rule-based blend on both sides, Residual + rule-based scored 47% on the first 100 opening pairs (test 31) and 49.25% on 200 additional pairs (test 32). Across 600 games the 48.5% score leaves a small gain or loss plausible. The extra sample was chosen after seeing the first result. Treat the pooled interval as exploratory.

The residual itself helped. Against the same four weighted concept outputs with the residual set to zero, it scored 80.6% (test 29). Mean absolute error on 106,199 validation positions fell from 2.00 to 1.44 pawns. The correction can include bias and errors in concept estimates. These tests cannot identify a specific missing concept.

### Earlier experiments

The strongest evidence for JEPA was with a shared 50% rule-based evaluation blend. That advantage was smaller under a second training seed, and the short timed test tied. Treat it as a candidate for larger trials. The plain evaluator was competitive, while root guidance and multiple training horizons did not show a repeatable gain.

On 106,199 validation positions, four-ply JEPA reduced latent MSE from 0.01327 for an unchanged embedding to 0.01264. Its decoded future concepts had worse mean absolute error than simply keeping the current estimates (0.08209 vs 0.07852). Refining just the predictor reduced this to 0.07502, a 4.5% reduction against the unchanged estimates. Errors average eight values normalized by 40 for material and 100 for other concepts. This is a forecast improvement, not evidence of stronger move selection.

## Interpretation

Confirmations use balanced opening books drawn from validation games. The first 40 starts and remaining 60 form disjoint sets. Test 32 adds 200 starts disjoint by source game, eighth-ply position and final opening position. There is no score-based adjudication and the draw cap is 300 plies. Some tests reuse the same openings across experiments.

Screens use a 240-ply draw cap and stop after eight consecutive reported advantages of at least nine pawns for the same side. A missing value disables score adjudication for that window.

Elo is relative to the listed opponent at this budget. OpenBench estimates nominal intervals from five-bin opening-pair outcomes. No estimate is shown for samples with zero observed variation. Intervals do not adjust for multiple comparisons, training variance or the choice of openings. The S73 tests repeat training with a different random seed using the same data. Fixed node limits do not equalize CPU time.
