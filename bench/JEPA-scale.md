# JEPAfish research · Wider evaluation and six-ply concept forecasts

**The clearest distinction in this pilot is between prediction quality and the quality of a move.** Forecasting changes to Material, Space, Activity and King Safety reduced average normalized six-ply forecast error by 6.1% over predicting zero change. The move-ordering policy that used only those eight changes lost its 200-game timed test against policy off. A separate, wider NNUE with 200 self-supervised units per perspective scored 54.38% against its same-size supervised control. In a balanced six-engine round robin the standard JEPA 512 scored highest. The extra width cost speed and gave no clear advantage against the standard NNUE at equal time.

Open [RoundRobin.html](../runs/scale/RoundRobin.html) to replay the 1,500 games, [Scale.html](../runs/scale/Scale.html) to compare search budgets and [Forecast.html](../runs/scale/Forecast.html) to inspect 12 validation examples. The small board replays the six recorded plies. The network sees the starting board alone. Each move priority is a sorting bonus, with alpha-beta responsible for final selection.

## Three different experiments

1. **Evaluator width.** The standard NNUE has 256 units per perspective, 512 total activations and 201,481 parameters. The wider model has 456 per perspective, 912 activations and 358,881 parameters. The same weights process both views, so adding 200 shared units adds 157,400 coefficients and 629,600 bytes. All evaluator tests averaged the neural score with material and piece-placement rules, using the same tuned alpha-beta search. The wider binary and standard binary matched search traces on eight boards when the new units were zeroed by padding.
2. **Policy width.** We left the published million-game evaluator frozen and changed the move-ordering module from 32 to 200 hidden units. The module predicts how the learned position representation changes after two plies. We froze those features before teaching a decoder to rank moves. A separate control learned directly from recorded moves. This changes the policy, leaving the NNUE size constant.
3. **Concept change.** We kept the frozen evaluator and replaced the policy target with eight signed changes, one per side for each of the four concepts. A 512 → 32 → 8 network uses only the current embedding. A frozen eight-number prediction feeds an 8 → 128 linear decoder for starting and ending squares. The policy has 17,832 parameters (71,328 bytes). It ranks eligible quiet moves where focused search calls the policy. It adds no centipawns, directly prunes no branch and does not simulate an opponent. The control uses the identical binary with the policy switched off.

### What counts as JEPA here?

NNUE describes an efficiently updated encoder. The earlier 544-unit CNN uses convolutions instead. Either encoder can be trained to predict a future representation. In the evaluator study, **Joint** means the supervised value and four two-sided concept losses share the entire encoder with a four-ply JEPA loss. **Free** means the last 100 units per perspective in JEPA 712 or 200 per perspective in JEPA 912 receive only the self-supervised prediction and variance losses. A stop-gradient prevents evaluation and concept labels from updating those units. The output weights still learn how to use them. All other units receive joint training. The same-width baseline omits the prediction objective.

The JEPA predictor sees a partially masked current representation and learns the embedding of a recorded future via a moving-average target encoder. It runs in training only for this evaluator study. A precise term for this is *a JEPA-trained position evaluator*. Its training system models typical future features without conditioning on a proposed move. A chess simulator that answers what happens after a particular move has a different job. Chess rules already supply the exact transition. Our algorithm uses the learned values to evaluate the positions selected by search. For background see [I-JEPA](https://arxiv.org/abs/2301.08243) and [V-JEPA 2](https://arxiv.org/abs/2506.09985).

The six-ply concept policy uses a JEPA-trained encoder and **supervised change targets** measured by chess rules on the actual boards. Its extra prediction task is distinct from self-supervised JEPA. The observed continuation supplies a training target and may differ from best play. For example, forecasting a decline in king safety gives no specific squares to defend. A move-conditioned forecast could distinguish alternatives, at a potential cost per candidate.

## Six-engine round robin

**JEPA 512 scored highest at 57.5%.** JEPA 712 came second with 51.6%, 1.5 points out of 500 ahead of NNUE 512. These are local, short games. The baseline in this experiment trained on the same 48,000 games as its challengers. It differs from the million-game benchmark in the main Arena.

| Rank | Engine | Parameters | W–D–L | Score | Relative Elo [95% interval] | Depth | Wall ms/move | Nodes/move |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | JEPA 512 | 201,481 | 229–117–154 | 57.5% | +36.3 [+1.8, +71.3] | 6.75 | 16.63 | 19,146 |
| 2 | JEPA 712 | 280,181 | 205–106–189 | 51.6% | +1.8 [-31.7, +35.5] | 6.59 | 16.79 | 15,967 |
| 3 | NNUE 512 | 201,481 | 185–143–172 | 51.3% | 0 reference | 6.83 | 16.73 | 18,784 |
| 4 | NNUE 712 | 280,181 | 191–116–193 | 49.8% | -8.7 [-39.6, +22.7] | 6.52 | 16.75 | 15,708 |
| 5 | JEPA 912 | 358,881 | 164–124–212 | 45.2% | -35.6 [-70.2, -0.6] | 6.42 | 17.13 | 13,561 |
| 6 | NNUE 912 | 358,881 | 159–128–213 | 44.6% | -39.1 [-74.4, -4.7] | 6.35 | 17.25 | 13,666 |

We matched the first 50 openings in each of 15 engine pairs and reversed colors. Six existing matches supplied 600 games and nine new matches added 900. These 1,500 games are a subset of the 4,900 in the full study. Each engine played each rival 100 times at a requested 20 ms per move. The same opening contributed 30 games across all engines. We fit a logistic rating model with NNUE 512 fixed at zero and resampled whole openings 10,000 times for 95% intervals. This preserves correlations across opponents. A rank is descriptive. Close ranks can reverse in another sample.

JEPA 712 scored 57% against JEPA 912, 44.5% against JEPA 512 and 56.5% against NNUE 912. JEPA 912 scored 41% against JEPA 512. The head-to-head table below also includes games beyond the balanced subset in the longer tests. The PGNs preserve original trial names. Early labels 256 and 456 count one perspective, whereas the table always counts both. Joint 912 is a separate fully shared model outside the round robin.

## Width and strength

The wider Free 200 model scored **55.25%** in its exploratory 200 games against equal-width NNUE, then **53.50%** on 100 fresh openings with colors reversed. Pooling the two gives 176 wins, 83 draws and 141 losses, +30.5 Elo [0.3, 61.1]. The model was selected after the first batch. Its second interval alone includes a tie. These are exploratory estimates, unadjusted for trying multiple models.

The normal-width Joint model scored 56.25% in its first batch and 47.0% on the fresh openings against normal-width NNUE. Pooling gives 159 wins, 95 draws and 146 losses, +11.3 Elo [−18.1, 40.9]. The observed gap between these two relative scores was 2.75 percentage points [−3.25, 8.88]. That comparison changes the training rule along with width. Comparing Joint to its own equal-width control at both sizes on the initial openings gave a change of −4.0 points [−12.0, 4.25]. There is no clear evidence yet that increasing width improves JEPA's advantage.

In the full 400-game timed matches, the 712 model scored 51.75% against NNUE 712 and 50.5% against NNUE 512. At 8,000 nodes it scored 51.75% and 47.75% respectively over 200 games per opponent. The 912 model scored 46.13% against NNUE 512 at equal time and 55% at equal nodes. All six intervals include a tie. Against the much more heavily trained million-game NNUE, JEPA 912 scored just 17% at equal time.

### What does the extra capacity buy?

The 712 evaluator has 356 units per view, including 100 self-supervised per view. It has 280,181 coefficients (1,120,724 bytes). These additional features can encode patterns that are useful across many boards. They also consume time. In the timed 712 vs 512 match, JEPA 712 processed 873,228 nodes per wall second against 1,037,520. Against equal-width NNUE, it processed 948,763 versus 947,717. In 25 interleaved native timing trials on 80 boards, the median paired JEPA-to-control cost ratios were 1.006, 1.011 and 1.000 at 512, 712 and 912. These warm tests measured the value readout and rule blend on precomputed accumulators. They exclude board updates and search. We found little evidence of a speed advantage from predictive training. A trained value can affect cutoffs, changing total nodes and depth at the same evaluation cost.

Replacing the added 200 activations with their training means changed the 712 neural score by 21.12 cp on average in absolute terms. Validation value error rose from 1.431 to 1.465 pawns. That intervention measures reliance within this fitted model. It cannot establish an Elo gain over a retrained smaller network.

The existing evaluator has separate outputs for the mover and opponent for each concept. Its value row reads the same 712 activations independently. To ask how localized this information is, we fitted linear probes on 100,000 training positions and measured variance explained on 106,199 validation positions. We selected the inputs separately per output. Each column averages results across both sides by pooling squared errors relative to the training means.

| Concept | One activation | Four | Eight | All 712 | Added 200 alone |
|---|---:|---:|---:|---:|---:|
| Material | 86.9% | 96.5% | 98.4% | 99.9% | 98.4% |
| Space | 28.0% | 55.4% | 66.9% | 87.2% | 51.2% |
| Activity | 33.4% | 65.2% | 70.5% | 90.6% | 62.1% |
| King safety | 31.0% | 53.2% | 65.7% | 86.2% | 59.9% |

These probes measure what a reader can recover. The value output can use different combinations of the same features. No individual unit in the original 712 was assigned a concept target. See runs/scale/ablation.json and sparse.json for the interventions and fitting methods.

The 200-unit policy reduced two-ply embedding MSE by 13.3% relative to copying the current embedding, compared with 6.1% for the 32-unit policy. It scored 42.5% in their direct match and 56.5% against the 200-unit move-supervised policy. Neither match resolved the strength difference. Both policies compress the two final linear layers for play. They use 128,328 and 20,640 active coefficients respectively. Files also contain a second policy for controlled comparisons.

## Did forecasting save work?

| Six-ply target | No-change mean absolute error | Learned forecast error |
|---|---:|---:|
| Material, pawns | 2.220 | 1.932 |
| Space, points | 7.60 | 7.02 |
| Activity, points | 10.35 | 9.18 |
| King safety, points | 12.72 | 12.98 |

Across 102,199 validation starts, normalized mean absolute error fell from 0.09054 to 0.08501. The corresponding two-ply version increased error from 0.04950 to 0.05248 on the same starts. Each forecast has a different target horizon. The two heads forecast measured changes, independently per side. The six-ply decoder's highest-scoring source and destination matched the recorded move together on just 0.78% of the 99,059 validation move examples, before legal move filtering. No other board features reach that decoder.

| Native benchmark | Under tournament load | After the matches paused |
|---|---:|---:|
| One warm forecast and decoder call, median | 1.505 µs | 0.878 µs |
| Depth 6, policy off, mean engine time | 12.10 ms | 5.37 ms |
| Depth 6, policy on, mean engine time | 12.57 ms | 5.47 ms |
| Mean nodes off / on | 8,848 / 8,905 | 8,848 / 8,905 |

We timed 232,500 calls per condition with an existing embedding. Each complete search used one thread and cleared the hash and history. Thirty positions were searched twice each in counterbalanced order. The policy changed nine choices. It averaged 13.57 calls per search. These timings are descriptive. One forecast costs very little, but the actual engine still searches for tactics. The policy did not save nodes at depth six.

At a requested 20 ms per move the policy scored 43.25%, −47 Elo [−85, −11] against off. At 8,000 nodes it scored 45.5%, −31 Elo [−69, +6]. On a separate 500-position test at 8,000 nodes, 84 moves changed. Stockfish 19 at 60,000 nodes per forced move preferred 34 by at least 10 cp, preferred the control in 35, and rated 15 closer than 10 cp. The average change over all positions was +2.18 cp [−1.76, +6.71], resampling 440 source games. That judge test did not resolve a quality gain. A change in score on individual positions and a match result measure different things.

## All local OpenBench matches

W–D–L and score refer to the first player. Each draw earns half a point. Limits apply per move. Intervals use pairs of games from the same opening and the OpenBench pentanomial calculation. This table reports within-match differences. These runs do not assign absolute ratings.

| ID | Candidate | Opponent | Limit | W–D–L | Score | Δ Elo [95% interval] |
|---:|---|---|---|---:|---:|---:|
| 419 | Joint 912 | NNUE 912 | 20 ms | 86–37–77 | 52.25% | +15.7 [-26.7, +58.4] |
| 420 | Frozen JEPA policy 200 | Frozen JEPA policy 32 | 20 ms | 31–23–46 | 42.50% | -52.5 [-107.9, +0.4] |
| 421 | JEPA 912 | NNUE 912 | 20 ms | 88–45–67 | 55.25% | +36.6 [-4.7, +79.0] |
| 422 | Frozen JEPA policy 200 | Direct policy 200 | 20 ms | 39–35–26 | 56.50% | +45.4 [-3.0, +95.7] |
| 423 | Concept change 6 ply | Policy off | 20 ms | 55–63–82 | 43.25% | -47.2 [-84.6, -10.8] |
| 424 | JEPA 512 | NNUE 512 | 20 ms | 85–55–60 | 56.25% | +43.7 [+3.4, +85.1] |
| 425 | Concept change 6 ply | Joint JEPA policy 32 | 20 ms | 32–36–32 | 50.00% | 0.0 [-59.0, +59.0] |
| 426 | Concept change 6 ply | Concept change 2 ply | 20 ms | 27–48–25 | 51.00% | +7.0 [-45.5, +59.7] |
| 427 | NNUE 912 | NNUE 512 | 20 ms | 24–31–45 | 39.50% | -74.1 [-135.3, -17.0] |
| 428 | Joint 912 | JEPA 512 | 20 ms | 37–24–39 | 49.00% | -7.0 [-56.8, +42.6] |
| 429 | Concept change 6 ply | Policy off | 8k nodes | 56–70–74 | 45.50% | -31.4 [-69.1, +5.7] |
| 430 | JEPA 912 | NNUE 912 | 20 ms | 88–38–74 | 53.50% | +24.4 [-20.1, +69.7] |
| 431 | JEPA 512 | NNUE 512 | 20 ms | 74–40–86 | 47.00% | -20.9 [-64.1, +21.8] |
| 432 | JEPA 912 | NNUE 512 | 20 ms | 135–99–166 | 46.13% | -27.0 [-57.7, +3.3] |
| 433 | JEPA 912 | Benchmark 512 (1M) | 20 ms | 17–34–149 | 17.00% | -275.4 [-339.5, -224.0] |
| 434 | JEPA 912 | NNUE 512 | 8k nodes | 87–46–67 | 55.00% | +34.9 [-11.5, +82.5] |
| 435 | JEPA 712 | NNUE 712 | 20 ms | 165–84–151 | 51.75% | +12.2 [-18.2, +42.7] |
| 436 | JEPA 712 | NNUE 512 | 20 ms | 154–96–150 | 50.50% | +3.5 [-27.2, +34.2] |
| 437 | JEPA 712 | NNUE 712 | 8k nodes | 83–41–76 | 51.75% | +12.2 [-30.2, +54.9] |
| 438 | JEPA 712 | NNUE 512 | 8k nodes | 76–39–85 | 47.75% | -15.7 [-57.8, +26.1] |
| 439 | JEPA 712 | JEPA 912 | 20 ms | 48–18–34 | 57.00% | +49.0 [-19.1, +121.0] |
| 440 | JEPA 712 | JEPA 512 | 20 ms | 33–23–44 | 44.50% | -38.4 [-113.5, +33.3] |
| 441 | JEPA 912 | JEPA 512 | 20 ms | 30–22–48 | 41.00% | -63.2 [-132.4, +1.3] |
| 442 | NNUE 712 | NNUE 912 | 20 ms | 36–28–36 | 50.00% | 0.0 [-53.6, +53.6] |
| 443 | NNUE 712 | NNUE 512 | 20 ms | 34–24–42 | 46.00% | -27.9 [-88.4, +31.0] |
| 444 | JEPA 712 | NNUE 912 | 20 ms | 48–17–35 | 56.50% | +45.4 [-30.6, +126.2] |
| 445 | JEPA 912 | NNUE 712 | 20 ms | 28–27–45 | 41.50% | -59.6 [-119.0, -3.5] |
| 446 | NNUE 712 | JEPA 512 | 20 ms | 38–16–46 | 46.00% | -27.9 [-96.7, +38.9] |
| 447 | NNUE 912 | JEPA 512 | 20 ms | 29–24–47 | 41.00% | -63.2 [-120.0, -9.6] |

## Reproduction and limits

All new training used 48,000 annotated April 2016 Lichess games with a separate 2,000-game validation split. The evaluator runs used seven epochs, seed 42, equal initial weights within each width and the same 2,583,267 starts in the same order. The move policies use a frozen million-game evaluator, eight epochs per training stage and seed 2400. The labeled move datasets exclude castling. The concept predictors use 2,487,267 starts with at least six plies of recorded continuation. The additional NNUE features have no individual targets, though the original 256 and the prediction target share information with the rest of the encoder.

The games used one thread per player, 16 MiB of hash, up to 12 parallel pairs, both colors and a 300-ply cap. Host load varied and some training overlapped play. A 20 ms request need not yield exactly 20 ms wall time. Earlier and later trials reuse openings except the two explicit confirmation matches. The same training seed and exploratory model selection limit generalization.

- Open runs/scale/games.pgn, results.csv or results.json for the games, ratings, times, depth and policy calls. The audit files record legal replay checks. The match manifests contain opening pairs and engine digests.
- See runs/scale/summary.json for pooled results and matched-opening comparisons, quality.json for the judged moves, and cost.json and cost-quiet.json for timings.
- The Windows x64 binaries target Haswell-class instructions. For JEPA 712 run engine/jepa-712.exe with UCI Model set to models/scale/medium-free.nnue and Mode set to tuned. For the wider model run engine/jepa-large.exe with UCI Model set to models/scale/large-free.nnue and Mode set to tuned. For the concept policy use engine/jepa-delta.exe with models/scale/delta6.nnue and Mode policy. Its tuned mode is the policy-off control. Use paths relative to the working directory or absolute paths.
- The source includes training/scale.py, training/scale_policy.py, training/delta6.py and engine/build.ps1. Use the Width712, Large, Focus200 or Delta build switch. Reproduction needs the original shards, local OpenBench installation and individual replay frames for re-auditing. The Stockfish judge is external. Each bundled HTML viewer is self-contained.

The public JEPAfish model and official Arena leaderboard are unchanged.
