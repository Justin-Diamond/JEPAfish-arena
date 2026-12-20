# JEPAfish research · Four named concepts and a learned remainder

**The evaluator learned to display the four concepts clearly. Most of its score still came from other units.** Holding the eight named contributions at their training means changed 12 of 300 moves. Holding the 24 new unnamed contributions at their means changed 62. Naming the concepts produced no clear playing-strength gain against the same-width control. This experiment is a separate playable research build. The published JEPAfish weights and leaderboard are unchanged.

Open **Concepts.html** after extracting the ZIP. It compares 12 positions from validation games with their recorded continuations. The second board shows the actual position four plies later. The network predicts eight numbers for the future display without seeing that board. Select a position to compare measured quantities, estimates and signed contributions to the score.

## What each part learns

A position becomes 12 piece planes oriented to the side to move. Three convolutions (16 channels at 8×8, 86 at 4×4 and 22 at 4×4) feed a fully connected layer with activations clipped to [0,1]. The wider version expands 512 units to 544. All units train jointly from scratch.

| Zero-based units | Role in Named 544 |
|---|---|
| 0–511 | General representation with no individual concept targets |
| 512–535 | 24 more freely learned units |
| 536–537 | Material for the mover and opponent |
| 538–539 | Space for the mover and opponent |
| 540–541 | Activity for the mover and opponent |
| 542–543 | King safety for the mover and opponent |

The model learns the eight quantities directly. The exported concept rows simply select these units. The 536 free units can learn additional patterns or repeat information from the four concepts. The term *remainder* refers to their additive contribution to the neural value. There is no separate residual target, independence constraint or fixed bonus for matching a rule.

- **Material** sums pawns, knights, bishops, rooks and queens at 1, 3, 3, 5 and 9. The training target divides by 40. Named estimates top out at 40 pawns, which can clip unusually high totals after promotion.
- **Space** counts distinct attacked squares in the enemy half and divides by 32. Friendly-occupied squares can be defended. The rule uses geometric attacks.
- **Activity** sums the squares attacked by each knight, bishop, rook and queen after excluding friendly-occupied destinations. Divide by 48 and cap at one. Overlapping destinations count for each active piece.
- **King safety** starts at 0.65. Add 0.11 per adjacent friendly pawn and subtract 0.16 for each distinct enemy-attacked square on or adjacent to the king. Clip to [0,1]. The last three concepts display on a 0–100 scale.

These are the four used in the main Arena. The earlier pawn-structure study and the Extra 544 comparison below use different targets.

**Supervision and JEPA.** A single linear value uses all units and a bias to predict the annotated evaluation from the mover's perspective. Training also fits the two-sided concept targets. For the JEPA runs a separate predictor reconstructs the representation four plies later in the game. It receives the current encoding with 12% random masking, predicts an update through a 64-unit hidden layer and learns against a moving-average target encoder. The loss combines value, bounded value, concept, temporal prediction and variance terms. See training/train.py and training/wide.py. Each observed future is one recorded continuation. It need not be best play.

**During play** the CNN computes current value at positions selected by alpha-beta search. Blended mode averages the neural centipawn score with deterministic piece values and piece-square rules. The extra forecast network runs during training and offline inspection. These CNN builds do not use live forecasting for cutoffs, move ordering or scoring. The public JEPAfish hybrid has a separate live root forecast. Comparing the CNNs to the public build changes more than one component.

## Measurements

All five CNNs used seed 42, seven epochs and 2,583,267 eligible positions from 48,000 annotated April 2016 Lichess games. The validation set contained 106,199 eligible positions in 2,000 different games. These validation games have been used in earlier experiments. Results reflect one seed. The columns below count learned evaluator coefficients and the on-disk float32 evaluation file. They exclude engine code, the hash table and training-only modules.

| Model | Learned evaluator parameters | File bytes | Neural mean absolute error, pawns |
|---|---:|---:|---:|
| Direct 512, supervised CNN | 201,481 | 805,932 | 1.40914 |
| JEPA 512 | 201,481 | 805,932 | 1.40448 |
| Shared 544, distributed concept readout | 213,065 | 852,268 | 1.39565 |
| Extra 544, auxiliary pawn and exposure labels | 213,065 | 852,268 | 1.39682 |
| **Named 544, four concepts directly assigned** | **208,705** | **852,268** | **1.39564** |

JEPA 512 matches the 48k NNUE's 196,864 encoder parameters and 201,481 total evaluator parameters. Named 544 learns 208,160 encoder parameters and 545 value coefficients. The common file format still stores 4,360 fixed selector entries. The JEPA predictors use 66,112 or 70,240 additional training-only parameters. Shared 544 and Named 544 have equal width and different numbers of trainable outputs. The named units start with a bias of 0.5 to keep them trainable inside the clipped activation.

### Prediction and influence

| Concept | Named mean absolute error | Shared mean absolute error | Named R² | Moves changed when pair held at mean |
|---|---:|---:|---:|---:|
| Material | 0.76 pawns | 0.69 pawns | 98.9% | 7 / 300 |
| Space | 4.69 points | 4.51 points | 75.0% | 4 / 300 |
| Activity | 6.47 points | 6.19 points | 79.2% | 6 / 300 |
| King safety | 10.20 points | 9.22 points | 65.1% | 13 / 300 |

Across the four concepts, average R² was 79.56% from the eight named units and 82.06% from the shared readout. R² compares squared errors to the side-specific means of a 100,000-position training sample. Grouping by concept gives all four equal weight. All eight named units varied. A linear probe of the other 536 units still explained 77.01% on average, showing substantial overlap.

Replacing the eight direct contributions with their training means shifted the neural score by **0.85 centipawns on average** before blending. Value error barely moved (1.39564 to 1.39549 pawns). For the 300 opening positions in bench/combined.txt we repeated each 1,000-node search with the specified group's contribution held constant at every evaluation. All other weights, displayed concepts and rules were unchanged. The effect of a group can cancel or reinforce another's. Counts overlap and cannot be added. A changed move can be better or worse. For example, in H0102 English the engine chose 7...Nd4 with all channels active and 7...O-O with the eight named contributions held constant.

At four plies the named predictor reduced latent mean squared error from 0.00918 for copying the current encoding to 0.00868. Its concept error rose from 0.08587 to 0.09877 on normalized scales. The gain in latent prediction did not translate to better forecasts of these specific concepts.

The separate **Extra 544** control trained a 264-parameter linear readout on the final 32 units to estimate doubled, isolated and passed pawns and attacked, undefended non-king pieces for both sides. A matched linear probe of the last 32 improved from 11.07% to 20.41% average R² on these auxiliary labels. Neither of these auxiliary readouts runs in Named 544.

## Local OpenBench results

Each row covers 100 games, with colors reversed on 50 openings from the same shuffled book. Draws count half. Intervals are paired 95% estimates of the candidate's relative Elo within each match. A sweep has no finite empirical Elo estimate. The reused openings make comparisons across rows correlated. These pilots provide no absolute rating or proof of equivalence.

| Test | Candidate | Opponent | Limit | W–D–L | Score | Δ Elo [95% interval] |
|---:|---|---|---|---:|---:|---:|
| 414 | Named 544 | Shared 544 | 20 ms | 34–21–45 | 44.5% | -38 [-98, 19] |
| 415 | Named 544 | Shared 544 | 1k nodes | 40–15–45 | 47.5% | -17 [-86, 50] |
| 416 | Named 544 | JEPA NNUE 48k | 1k nodes | 31–17–52 | 39.5% | -74 [-142, -11] |
| 402 | JEPA 512 | JEPA NNUE 48k | 20 ms | 0–0–100 | 0.0% | Sweep |
| 403 | JEPA 512 | JEPA NNUE 48k | 1k nodes | 21–10–69 | 26.0% | -182 [-279, -105] |
| 404 | JEPA 512 | Direct 512 | 20 ms | 38–12–50 | 44.0% | -42 [-110, 24] |
| 405 | JEPA 512 | Benchmark NNUE 1M | 20 ms | 0–0–100 | 0.0% | Sweep |
| 406 | JEPA 512 | Benchmark NNUE 48k | 20 ms | 0–0–100 | 0.0% | Sweep |
| 407 | JEPA 512 | JEPAfish 1M | 20 ms | 0–0–100 | 0.0% | Sweep |
| 408 | Extra 544 | Shared 544 | 20 ms | 40–16–44 | 48.0% | -14 [-77, 48] |
| 409 | Extra 544 | JEPA 512 | 20 ms | 42–15–43 | 49.5% | -3 [-69, 62] |
| 410 | Shared 544 | JEPA 512 | 20 ms | 51–13–36 | 57.5% | 53 [-17, 127] |
| 411 | JEPA 512 | Benchmark NNUE 1M | 1k nodes | 9–12–79 | 15.0% | -301 [-392, -235] |
| 412 | JEPA 512 | JEPAfish 1M | 1k nodes | 7–8–85 | 11.0% | -363 [-489, -284] |
| 413 | Extra 544 | Shared 544 | 1k nodes | 42–16–42 | 50.0% | 0 [-57, 57] |

The time comparison matters for lightweight play. In #402 the CNN averaged 460 nodes and 1.84 completed plies per move, versus 14,888 and 5.51 for the parameter-matched JEPA NNUE. On 109 of 2,950 CNN turns the engine completed no iteration. The 20 ms setting was a requested budget. In #403 the 1,000-node limit brought depth closer (2.75 versus 2.70). The CNN still took 33.76 ms versus 5.48 ms per move including engine communication, and scored 26%. In #416 Named 544 took 29.61 ms versus 3.65 ms, reaching 2.73 versus 2.76 plies. Each player used a single thread and 16 MiB of hash. Twelve pairs ran concurrently and some trials overlapped other work. These timings describe this computer under load.

**Decision.** Keep the named model available for inspection. Its direct contribution is measurable and its strength remains uncertain relative to Shared 544. The substantial CPU cost and the loss to JEPA NNUE at equal nodes argue against replacing the public evaluator with this CNN. A stronger role for a live predictor can be tested separately in the policy and root-forecast experiments.

## Run and verify

The archive includes a Windows x64 Haswell-targeted engine, all five CNNs, the NNUE controls, source and the local OpenBench records. From the extracted root start `engine/jepa-wide.exe` and enter the following UCI commands, waiting for the best move before quitting.

```text
uci
setoption name EvalFile value models/conv-wide/named.jpc
setoption name Mode value blended
isready
position startpos
go nodes 1000
```

- Open runs/wide/results.csv for depth, wall time, engine time, node count and speed. The JSON includes hashes, options and termination reasons. runs/wide/games.pgn contains all 1,500 audited games. The audit files verify legal moves and the local OpenBench records. External NNUE model hashes are recorded at export where unavailable in the match manifest.
- Inspect runs/wide/named-probe.json, probe.json and moves.json for the underlying measurements. The standalone viewer works offline without raw training games.
- To retrain in a separate copy with Python, NumPy, PyTorch, python-chess, requests and zstandard, run training/download.py and training/prepare.py to recreate the first 100 shards, then training/extra_labels.py. Run `python training/wide.py jepa direct capacity extra named` and both `python training/wide_probe.py` and `python training/wide_probe.py --named`. Training on GPU may vary slightly by device.
- Rebuild with `./engine/build.ps1 -Wide`. Use `python engine/test_wide.py` to verify the native output. Run `python bench/wide_moves.py` to reproduce the interventions. Viewer regeneration with `python bench/wide_explorer.py` additionally needs Node and the package dependencies. Full match re-audits and exports require the local OpenBench database and individual replay frames, which are separate from this archive.
