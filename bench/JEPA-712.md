# JEPAfish 712 vs classic JEPAfish

**Classic held its lead when both evaluators trained on the same 48,000 games.** The shared 712 scored 41.5% against the matched classic and 21.5% against the released million-game engine. Adding CNN forecast ordering gave 39.0% and 18.5% respectively. On a separate fixed-position test the 6.5-ply policy slightly reduced average centipawn loss, with considerable uncertainty. Named 712 came closest to classic 48k with 48.25%, a difference of −12 Elo [−55, +31]. Its separate 46.25% against the shared 712 leaves the effect of naming the neurons unresolved. These results favor keeping the released engine in the Arena.

[Replay the matches](../runs/horizon/Matches.html) · [Inspect the concepts](../runs/named/Concepts.html) · [Six-engine round robin](../runs/scale/RoundRobin.html) · [Width study](JEPA-scale.md) · [Width chart](../runs/scale/Scale.html) · [Six-ply concept forecasts](../runs/scale/Forecast.html)

## Paired OpenBench tests

Each row uses 100 openings played in both colors. Scores and Elo differences are from the first player's perspective. The time control against classic was 26 ms per move. Depth, wall time, nodes and millions of nodes per wall second list the first player followed by the second. Times include protocol overhead. Each side used one thread and 16 MiB of hash. Trials used 12 parallel pairs on a shared host. Time varied with load. Estimates are local with individual 95% intervals based on opening pairs. A clean sweep has no finite Elo estimate.

### Classic JEPAfish trained on 48,000 games

| ID | First player or comparison | W–D–L | Score | Δ Elo [95%] | Depth | ms/move | Nodes/move | MN/s |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 456 | Shared 712 | 61–44–95 | 41.50% | -59.6 [-100.9, -20.0] | 6.84 / 7.04 | 22.12 / 22.07 | 20,972 / 24,622 | 0.948 / 1.115 |
| 457 | CNN ordering | 55–46–99 | 39.00% | -77.7 [-122.4, -35.4] | 6.93 / 7.25 | 21.01 / 20.96 | 19,864 / 25,245 | 0.945 / 1.204 |
| 458 | Grid CNN | 0–0–200 | 0.00% | Unbounded | 2.02 / 5.95 | 24.53 / 21.32 | 581 / 21,117 | 0.024 / 0.991 |
| 459 | Named 712 | 70–53–77 | 48.25% | -12.2 [-55.5, +30.8] | 7.01 / 7.21 | 20.94 / 20.76 | 22,030 / 25,679 | 1.052 / 1.237 |

### Published classic trained on one million games

| ID | First player or comparison | W–D–L | Score | Δ Elo [95%] | Depth | ms/move | Nodes/move | MN/s |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 452 | Shared 712 | 28–30–142 | 21.50% | -225.0 [-281.2, -177.6] | 6.60 / 6.86 | 23.66 / 23.56 | 19,753 / 22,478 | 0.835 / 0.954 |
| 451 | CNN ordering | 19–36–145 | 18.50% | -257.6 [-325.4, -203.3] | 6.33 / 6.66 | 26.91 / 26.73 | 15,444 / 19,110 | 0.574 / 0.715 |
| 453 | Grid CNN | 0–0–200 | 0.00% | Unbounded | 2.01 / 5.97 | 24.60 / 21.49 | 567 / 20,048 | 0.023 / 0.933 |
| 454 | Named 712 | 22–39–139 | 20.75% | -232.8 [-284.8, -188.6] | 7.09 / 7.30 | 20.98 / 20.77 | 21,983 / 25,195 | 1.048 / 1.213 |

### Direct controls

| ID | First player or comparison | W–D–L | Score | Δ Elo [95%] | Depth | ms/move | Nodes/move | MN/s |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 448 | Named vs shared | 70–45–85 | 46.25% | -26.1 [-69.3, +16.3] | 6.19 / 6.17 | 20.29 / 20.36 | 12,307 / 12,299 | 0.607 / 0.604 |
| 449 | 6.5 vs off | 66–53–81 | 46.25% | -26.1 [-68.7, +15.7] | 6.63 / 6.78 | 25.41 / 25.79 | 15,958 / 17,752 | 0.628 / 0.688 |
| 450 | 6.5 vs 6 | 61–59–80 | 45.25% | -33.1 [-72.0, +5.0] | 6.88 / 6.89 | 22.14 / 22.20 | 18,479 / 18,824 | 0.835 / 0.848 |
| 455 | Exact vs named | 86–36–78 | 52.00% | +13.9 [-33.6, +62.0] | 5.46 / 5.46 | 14.48 / 12.16 | 7,768 / 7,762 | 0.536 / 0.638 |

The controls used 20 ms for named versus shared, 26 ms for the policy comparisons, and 8,000 nodes for exact versus named. Scores count half a point per draw. The formula comparison holds search work approximately fixed. Computing exact features at every evaluation costs time, so its score does not establish a timed advantage.

## What the models do

| Player | Stored weight floats | Weight MB | How it plays |
|---|---:|---:|---|
| Classic, either dataset | 399,817 | 1.599 | 512-activation JEPA-trained NNUE plus three live predictors |
| Shared 712 | 280,181 | 1.121 | 356 units per side, shared concept readouts |
| Named 712 | 280,181 | 1.121 | Four explicit neurons per side, 274,477 trainable evaluator parameters |
| CNN ordering | 661,966 | 2.648 | Shared 712 static evaluator plus separate CNN and two folded policies |
| Grid CNN | 273,881 | 1.096 | 712-output CNN evaluates every scored board |

Sizes use decimal MB, excluding the executable, training-only weights and hash table. The forecast orderer stores the CNN's nine output rows for inspection even though ordering only reads the encoder. The CNN and original 712 use different encoders. Both learned four-ply representation prediction alongside current value and concept targets. Their regular search combines neural value and piece-square rules with equal weight. Alpha-beta chooses moves.

**Matched classic.** We used the identical v1 binary in foresight mode and the same 512 evaluator that played the width round robin. The latter had live forecasts off in that event. Its encoder trained on the same 2,583,267 positions, seven epochs, seed 42 and batches of 4,096 as the 712 evaluator. We froze it and fitted three fresh heads on 2,391,267 matched starts using classic's forecast code. Classic forecasts from each legal root child. Its four-, six- or eight-ply head changes each root candidate’s score by up to 16 cp. Foresight mode has no direct move-ordering bonus. The changed scores can affect the search indirectly. No million-game weights entered the 48k model. The published model used ten epochs and batches of 8,192, so the released-to-matched gap also reflects training schedule changes. The comparison controls the data and the evaluator schedule across the new models. Different live search features remain part of the comparison.

**What the additional 200 activations learn.** The 512 and 712 both use a four-ply representation loss. During training we randomly hide about 12% of today's encoded board. A predictor estimates the vector a slowly updated copy of the encoder gives to the actual board four half-moves later. Squared error trains the predictor and the current encoder. A variance penalty discourages constant outputs. Targets are recorded continuations, so this teaches patterns across ordinary games without identifying a best move.

The difference is where the gradients go. The first 256 units per perspective learn from that prediction, the current score and concept targets. The last 100 per perspective learn only from predictive training and its variance penalty. The score and concept readouts still learn weights on all 712 activations. The named experiment puts its four supervised units inside the original 256 in each view. Their targets are the formulas below. The extra 200 remain unlabeled.

The 712 has 39.1% more evaluator parameters than the 512. We only have a 48k training point for the 712 variants. A 712 facing a more heavily trained opponent does not measure the 712's own improvement from additional data. Measuring a difference in learning rates would require both widths at a second common dataset size and matched objectives and search. The additional capacity and the change in supervision are separate factors.

**CNN ordering.** The policy sees a board and predicts the change in its frozen CNN representation at six and seven plies. For an odd horizon we rotate future inputs back to the original player's perspective. Each predictor is frozen before its linear move decoder learns source and destination squares. Folding consecutive linear maps preserves the dependence on the forecast. The two score vectors receive equal weight for an effective horizon of 6.5 plies. This is a mixture of integer horizons. It runs at the root and selected wide-window nodes with at least four plies remaining, outside check and quiescence. It reorders quiet moves without a direct score correction. It uses the same 48k games for both stages. Calling the CNN at every static evaluation instead incurred a large speed penalty.

## Move quality on fixed boards

Average centipawn loss (ACPL) is lower for better moves. We selected 500 distinct source games, one board each, excluding the earlier study's sources. Each engine started fresh. Stockfish 19 at 60,000 nodes supplied a reference and separate forced-move searches. Matching its first choice scores zero loss. We clipped scores to ±1,000 cp and losses to 0–1,000 cp. Timings here come from separate sessions. These measurements are independent of the match records and use different budgets.

### All 500 boards

| Engine | Nodes | ACPL [95%] | Stockfish move agreement | Depth | Wall ms/move |
|---|---:|---:|---:|---:|---:|
| Classic 48k | 45,000 | 29.59 [23.5, 36.1] | 58.0% | 6.54 | 40.96 |
| Classic 1M | 45,000 | 28.60 [22.1, 35.9] | 59.2% | 6.73 | 46.49 |
| Shared 712 | 45,000 | 32.40 [26.1, 39.2] | 54.6% | 6.58 | 57.15 |
| Named 712 | 45,000 | 33.47 [26.9, 41.1] | 54.2% | 6.53 | 53.17 |
| CNN ordering 6 | 45,000 | 32.55 [26.3, 39.5] | 54.4% | 6.61 | 58.94 |
| CNN ordering 6.5 | 45,000 | 31.45 [25.3, 38.1] | 54.2% | 6.60 | 59.55 |
| Classic 48k | 60,000 | 27.66 [22.2, 33.5] | 57.8% | 6.94 | 53.61 |
| Classic 1M | 60,000 | 26.09 [20.7, 31.8] | 59.2% | 7.13 | 58.02 |
| Shared 712 | 60,000 | 30.26 [24.4, 36.6] | 54.8% | 6.97 | 70.95 |
| Named 712 | 60,000 | 29.31 [23.7, 35.4] | 56.0% | 6.92 | 65.36 |
| CNN ordering 6.5 | 60,000 | 29.19 [23.4, 35.5] | 55.4% | 6.99 | 73.08 |

### First 64 boards, including the full CNN

| Engine | Nodes | ACPL [95%] | Stockfish move agreement | Depth | Wall ms/move |
|---|---:|---:|---:|---:|---:|
| Classic 48k | 45,000 | 22.19 [8.1, 42.4] | 67.2% | 6.47 | 40.25 |
| Classic 1M | 45,000 | 27.44 [11.3, 48.7] | 62.5% | 6.72 | 48.97 |
| Shared 712 | 45,000 | 29.78 [13.9, 50.2] | 60.9% | 6.55 | 37.00 |
| Named 712 | 45,000 | 14.02 [6.2, 23.6] | 64.1% | 6.39 | 54.89 |
| CNN ordering 6 | 45,000 | 28.28 [13.1, 48.7] | 59.4% | 6.56 | 40.65 |
| CNN ordering 6.5 | 45,000 | 28.05 [12.9, 48.4] | 59.4% | 6.58 | 39.00 |
| Grid CNN | 45,000 | 27.50 [12.6, 47.7] | 62.5% | 6.34 | 1617.43 |
| Classic 48k | 60,000 | 24.45 [9.3, 45.4] | 65.6% | 6.92 | 51.88 |
| Classic 1M | 60,000 | 21.00 [7.5, 40.6] | 64.1% | 7.02 | 62.06 |
| Shared 712 | 60,000 | 29.78 [13.9, 50.2] | 60.9% | 6.91 | 50.72 |
| Named 712 | 60,000 | 11.77 [5.3, 19.7] | 65.6% | 6.84 | 67.55 |
| CNN ordering 6.5 | 60,000 | 28.05 [12.9, 48.4] | 59.4% | 6.97 | 53.18 |
| Grid CNN | 60,000 | 30.91 [15.3, 50.9] | 56.2% | 6.80 | 2144.25 |

At 45,000 nodes, the blend saved 0.95 cp [−3.29, +5.27] against ordering off. At 60,000 nodes it saved 1.07 cp [−1.68, +4.37]. Increasing the blend's budget reduced its average loss by 2.26 cp [−0.63, +5.87] and raised mean depth from 6.60 to 6.99. These paired 95% intervals resample the same source games 5,000 times. Each includes zero. The same caution applies to classic 48k's 1.86 cp and 1.53 cp advantages over the blend. Full CNN estimates are limited to the 64-board subset because of its cost.

## Four explicit neurons versus deterministic formulas

Each view exposes indices 252–255 directly. The final 100 of 356 per side still receive only self-supervised gradients in the encoder. Value can use all channels. Shared and named model errors below are mean absolute deviations per side across 106,199 positions in 2,000 validation games. The formulas are the training targets and have zero error against themselves by definition.

| Concept | Deterministic definition per side | Shared error | Named error |
|---|---|---:|---:|
| Material | Count pawns, knights, bishops, rooks, queens at 1, 3, 3, 5, 9 | 0.240 pawns | 0.067 pawns |
| Space | Distinct attacked squares in the opposing half × 100/32 | 3.24 | 4.22 |
| Activity | Sum attacked destinations excluding friendly occupation for pieces other than pawns and kings, cap at 48 and scale to 100 | 4.15 | 6.39 |
| King safety | 65 + 11 per adjacent friendly pawn − 16 per attacked square on or adjacent to the king, clipped to 0–100 | 6.01 | 9.89 |

A named unit's activation multiplied by its score weight gives its direct neural contribution. Other units can also encode the same pattern. These numbers cannot explain all consequences of moving a piece. Replacing only the eight outputs at their input to the value row with exact labels shifted the neural score by 4.37 cp on average in absolute terms. Neural value error rose from 146.70 to 146.77 cp. Shared 712 achieved 143.10 cp. Those are static score errors against training annotations, distinct from loss after playing a move. The original rules blend uses material and piece placement separately. Standard play does not add all four concept outputs to the score again.

## Files and reproducibility

The ZIP contains offline HTML viewers, Windows x64 binaries, weights, source, match manifests, PGNs, audit confirmations and JSON. For matched classic run models/classic48/JEPAfish-v1.exe with its adjacent weights. The million-game release is in release/JEPAfish-v1. For CNN ordering run engine/jepa-horizon.exe with Model set to models/horizon/cnn712.nnue and Mode policy. Mode six uses one forecast and tuned disables ordering. The deeper test used the UCI command `go nodes 60000`. For the named model run engine/jepa-named.exe with models/named/named712.nnue and Mode tuned or exact.

The 2,400 follow-up games are in runs/horizon/games.pgn. The full search statistics are in results.csv alongside matched-quality.json with individual boards and paired uncertainty. runs/named/compare.json contains the label substitutions. The original 4,900-game width and policy study is separate. These investigations leave the published weights and Arena standings unchanged. Re-running training requires the original dataset shards. Local OpenBench, Stockfish 19 and per-position replay files are external dependencies for regenerating matches, judge scores and viewers.
