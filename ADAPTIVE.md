# Why JEPAfish v1 entered the tournament

The requirement was a JEPA engine with a forecast centred on six plies and a separate, adaptive alpha-beta search. **JEPAfish v1** met that requirement and won the timed comparison against the alternative that used predictions for move ordering. The estimate is specific to short games on this machine. The evidence for changing horizons alone was inconclusive.

## How each move is scored

1. The shared neural network evaluates the current position. Search averages this with a rule-based material and piece-placement score. The dashboard displays both in pawn units from White’s perspective. The four supervised concept readouts describe material, space, activity and king safety. They are separate from the scalar value.
2. At the root, the engine counts available legal captures. In check, with any promotion available or at least four captures, it shortens its horizon to four plies. With no captures and no higher-priority trigger it uses eight. Otherwise it uses six. This is a deterministic rule. All candidates use the same predictor for a given root.
3. For each legal first move, JEPA predicts a future embedding from the position after that move. The value readout estimates the difference between that embedding and the position directly after the move. A typical six-ply forecast therefore reaches seven plies from the starting board.
4. Foresight divides the predicted change by 12, truncates toward zero and caps the adjustment at ±16 centipawns at the root. A positive change for the moving player improves its candidate score. Search handles terminal results and protects mate scores. Guided uses the predicted value for ordering instead.
5. Alpha-beta uses iterative deepening, quiescence, reductions and pruning. Its completed depth can exceed or fall short of the JEPA horizon. Longer time controls allow another iteration later in the budget when the best move changes or the score swings. [Depth, time and search rules](OPTIMIZATION.md)

## Paired selection tests

Each fixed-node row contains 600 games on 300 shared starts at 8,000 nodes per move. The timed pilots contain 100 games on another 50 openings at 20 ms per move. Each pair swaps colors. Scores are the challenger’s wins plus half the draws divided by games. Intervals use OpenBench’s paired estimates. No score-based adjudication was used. These tests reuse positions across rows, so their intervals do not account for selecting among several experiments.

| Test | Challenger | Opponent | W / D / L | Score | Δ Elo with 95% interval |
|---|---|---|---:|---:|---:|
| [63](http://127.0.0.1:8007/test/63/) | Guided 2/4/8 | Guided 4 | 210 / 186 / 204 | 50.5% | +3 [−14, +21] |
| [64](http://127.0.0.1:8007/test/64/) | Foresight 2/4/8 | Foresight 4 | 210 / 180 / 210 | 50.0% | 0 [−20, +20] |
| [65](http://127.0.0.1:8007/test/65/) | Guided 4/6/8 | Guided 6 | 195 / 205 / 200 | 49.6% | −3 [−19, +13] |
| [66](http://127.0.0.1:8007/test/66/) | Foresight 4/6/8 | Foresight 6 | 206 / 164 / 230 | 48.0% | −14 [−34, +6] |
| [68](http://127.0.0.1:8007/test/68/) | Guided 4/6/8 | Guided 4 | 204 / 185 / 211 | 49.4% | −4 [−22, +14] |
| [69](http://127.0.0.1:8007/test/69/) | Foresight 4/6/8 | Foresight 4 | 227 / 170 / 203 | 52.0% | +14 [−8, +36] |
| [70](http://127.0.0.1:8007/test/70/) | Guided 4/6/8 timed | Tuned | 25 / 40 / 35 | 45.0% | −35 [−86, +15] |
| [71](http://127.0.0.1:8007/test/71/) | Guided 4/6/8 timed | Guided 4 | 33 / 35 / 32 | 50.5% | +3 [−54, +61] |
| [72](http://127.0.0.1:8007/test/72/) | Foresight 4/6/8 timed | Guided 4/6/8 | 42 / 33 / 25 | 58.5% | +60 [+7, +115] |

Row 72 reverses the published sides to show the selected engine’s perspective. Guided pilot calibrations 73–76 and the spectator match 67 are excluded from the championship. The entry was locked before the first championship game. The final 50 starts have different source games, eighth-ply positions and starting boards from the 350 used during selection. Some common opening fragments can recur. [Timed championship results](Championship.html)

## Follow-up games

At 20 ms per move, JEPAfish scored 42% on the 100-game field book and 51.5% on the 200-game retest against fixed four-ply root scoring (tests 99 and 104). Together that is 105 wins, 80 draws and 115 losses, or 48.3% of the points. Against adaptive forecast ordering, it scored 55% and 50% (tests 103 and 114). Together that is 110 wins, 90 draws and 100 losses, or 51.7%. These follow-ups leave the benefit of changing horizons and the choice between ordering and scoring uncertain. The separate [Benchmark NNUE match](https://justin-diamond.github.io/JEPAfish/?games=133) compares the complete engines.

## What adaptation costs

The estimator stores 201,481 parameters. Each forecast head stores 66,112. JEPAfish therefore stores 399,817 FP32 parameters across the estimator and all three heads. Only one head is evaluated per candidate. A fixed-horizon build stores 267,593 parameters. The extra two predictors add 528,896 bytes. The portable executable and all required weights total 2,338,596 bytes. The separate 16 MiB search table and process memory are outside that disk footprint.

On 200 openings, the selector used 4/6/8 on 13/149/38 roots. Enabling adaptation changed 1 guided choice and 3 foresight choices versus fixed six. All six-ply selections matched the corresponding control on moves, PV, score, nodes and depth. The number of decisions changed by adaptation alone should be distinguished from the effects of JEPA training and switching the entire predictor on or off. [Move checks](FLEX6_PROFILE.md) · [Earlier predictor intervention](INFLUENCE.md) · [Forecast errors](HORIZONS.md)

## Reproduction

Use the project Python environment. Train the standard HQ encoder and horizon heads as described in the [README](README.md), then run the following from the project root when no matches are using the files.

~~~powershell
.venv/Scripts/python training/horizons.py --six
.venv/Scripts/python training/flex.py --six
.venv/Scripts/python training/field_book.py
.venv/Scripts/python training/field_book.py --confirm
./engine/build.ps1
./engine/package-jepafish.ps1
~~~

The local OpenBench tests use the same executable and search mode on both sides of each matched horizon comparison. Read the individual run manifests under runs/match-ID.json for engine and network hashes, opening order, pair scores, elapsed time, node counts and options.

