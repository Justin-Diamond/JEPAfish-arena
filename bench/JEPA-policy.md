# JEPAfish policy lab

**Predicting a change in the board representation affected move selection. These tests found no clear playing-strength gain from adding that prediction task.** The strongest evidence comes from comparing policies with the same encoder, architecture and search. Across 200 games per comparison, the JEPA policy scored 48.5% with broad activation and 51.5% with focused activation against the policy trained only on the next move. Both paired 95% intervals include zero Elo.

The clearest efficiency result came from **where the engine ran the policy**. In two 400-game matches against the same benchmark with the same openings, focused search averaged 45 policy calls per turn, down from 319. Both still used the policy in over 99% of searches. The focused engine reached slightly greater depth within a similar time budget. This comparison changes the search rules and leaves the weights fixed.

**We kept the focused two-ply policy for further research** because it influences move ordering while requiring fewer policy calls than broad activation. Published JEPAfish v1 remains the public engine. Across two additional 400-game matches, the focused policy scored 47.0% against v1 and 47.125% against the same research engine with its policy disabled. Both estimates favor the opponent. The intervals still allow a small benefit or a meaningful loss.

## Explore a position

Extract the archive and open [JEPA-policy.html](JEPA-policy.html) in a browser. The viewer includes the board, legal move generator and both trained policies. It runs offline.

1. Load a sample position or paste a FEN and select **Load position**.
2. Hover over a move or focus it with the keyboard. Compare its starting-square and destination scores, combined ordering bonus and rank. The arrows show rank changes relative to the direct policy.
3. Click a ranked move or use the board to play any legal move. **Undo** and **Flip board** help compare alternatives.

The viewer ranks eligible quiet moves at a fresh search root. A higher bonus makes the engine try a move earlier. It has no centipawn or probability interpretation. The viewer performs no alpha-beta search, so its first choice can differ from the engine's final move. A side in check must respond to the threat and skips the policy.

## What the experiment changes

**Representation and evaluation.** Both policies read the same frozen 512-number NNUE representation from the million-game JEPAfish evaluator. Its original training combined supervised targets with predictive representation learning. Static evaluation still averages the neural score and deterministic positional rules. Alpha-beta search handles legal continuations, cutoffs and the final move. The two policies share this evaluator even when their own training objectives differ.

**Two-ply training.** The policy study used 2,506,378 moves from 48,000 games and validated on 103,040 moves from 2,000 separate games. Both policies learned the next move's source and destination squares using cross-entropy. Castling examples were excluded because two friendly pieces move. The JEPA policy also predicted the change from the current embedding to the embedding two plies later, after one move by each side. That target came from the recorded game. It represents one observed continuation, which may differ from best play.

Both training runs used seed 2400 and eight epochs. The JEPA loss added 150 times the mean squared error of the predicted future embedding. A linear decoder converted the predicted change into 64 source and 64 destination scores. The direct control used the same layers without the future-embedding loss. It still used the JEPAfish encoder. This comparison isolates the policy's extra objective within these runs, while leaving the encoder's own JEPA training in place.

On validation, the JEPA prediction reduced mean squared embedding error from 0.008067 for copying the current embedding to 0.007962. The two individually highest-scoring squares matched the recorded move in 8.82% of examples for JEPA and 9.08% for direct training. These raw square predictions precede legal move filtering and search.

**During play.** Combining the final two linear layers at export gives a 512 → 32 → 128 policy. This lets the engine use the learned mapping without constructing a future board or computing a separate 512-number forecast during play. For each eligible quiet move, it sums the two square scores, multiplies by 400, adds 3,000 and clips to 0–9,500 before truncation. Existing move history also contributes to the ordering. Captures, promotions, the transposition-table move and killer moves have separate handling. Move order can affect which branches get reduced or cut off, and which move a limited search eventually chooses.

The NNUE file contains 201,481 floats. Each exported policy adds 20,640 floats. The sidecar stores both alternatives for comparison, so the files together occupy 971,044 bytes. One policy uses 222,121 stored coefficients including the evaluator. This count excludes training-only layers, engine code and the hash table.

## How often the policy ran

Both builds cache the root prediction across iterative deepening. They skip positions in check and quiescence search. Below the root, the broad build runs the policy with at least three plies remaining. The focused build also requires a search window wider than one centipawn, or at least four plies remaining with six or more legal moves and no transposition-table move.

The following averages come from tests 386 and 393 against the million-game Benchmark NNUE using the same selective search as the candidate and no policy. Each test played 400 games. A search is one engine turn after the opening book.

| Metric | Broad | Focused |
|---|---:|---:|
| Searches with at least one policy call | 99.65% | 99.72% |
| Searches with a root policy call | 89.43% | 88.65% |
| Policy calls per search | 319.40 | 45.15 |
| Quiet moves scored per search, including repeats | 5,341 | 966 |
| Completed depth in plies | 7.23 | 7.45 |
| Nodes per search | 12,949 | 14,375 |
| Engine-reported search time | 12.94 ms | 12.88 ms |
| Wall time including UCI overhead | 16.74 ms | 16.34 ms |
| Opponent depth in plies | 7.41 | 7.51 |
| Opponent wall time | 16.65 ms | 16.32 ms |

Focused activation used 85.9% fewer policy calls. The reduction applies to policy inferences only. Total elapsed time remained similar, and the builds did not play a direct match against each other.

## Head-to-head results

Each record is from the policy's perspective. Draws count half a point. The ranges are paired OpenBench 95% intervals for the Elo difference against that opponent.

| Test | Policy | Opponent | W–D–L | Score | Elo difference [95% interval] |
|---:|---|---|---:|---:|---:|
| 386 | Broad | Benchmark NNUE, matched search | 129–126–145 | 48.0% | −13.9 [−42.2, +14.2] |
| 387 | Broad | Direct policy | 64–66–70 | 48.5% | −10.4 [−46.8, +25.7] |
| 388 | Broad | Same evaluator, policy off | 63–72–65 | 49.5% | −3.5 [−44.5, +37.5] |
| 389 | Broad | Benchmark NNUE, original search | 43–78–79 | 41.0% | −63.2 [−103.1, −25.0] |
| 393 | Focused | Benchmark NNUE, matched search | 137–135–128 | 51.125% | +7.8 [−20.1, +35.8] |
| 394 | Focused | Direct policy | 62–82–56 | 51.5% | +10.4 [−28.9, +50.0] |
| 398 | Focused | Benchmark NNUE, original search | 56–69–75 | 45.25% | −33.1 [−73.3, +6.2] |
| 417 | Focused | Published JEPAfish v1 | 114–148–138 | 47.0% | −20.9 [−48.3, +6.3] |
| 418 | Focused | Same evaluator, policy off | 117–143–140 | 47.125% | −20.0 [−48.2, +8.0] |

Tests 387 and 394 compare the training objectives most directly. Tests 388 and 418 switch off the entire policy while preserving the JEPA-trained evaluator. Test 417 changes both the search and how the forecast is used. The benchmark matches change the evaluator too, and tests 389 and 398 additionally change search. The broad policy lost clearly to the original benchmark in test 389. The results provide no basis for attributing that entire gap to predictive training.

Tests 417 and 418 used fresh games on the same 200 paired starts as test 393. Their scores share opening effects. Neither match enters the separate Stockfish calibration.

In test 418 the policy ran in 27,291 of 27,376 turns (99.69%), averaging 41.91 calls per turn. The control recorded zero calls. At nearly identical wall times (16.772 and 16.765 ms), the policy searched 13,849 nodes to a mean depth of 7.38 plies, compared with 14,097 nodes and 7.42 plies for the control. Fewer nodes here came with slightly less depth and a lower score. This test shows no clear efficiency gain from enabling the policy.

An earlier experiment in tests 383–385 used the original 4/6/8-ply forecast to prioritize root moves and adjust search reductions. It scored 51% against published JEPAfish, 42% against priority based on the immediate position and 42% against the selective search without that allocation scheme. Those 300 games are separate from the two-ply policy matches.

### Did the policy change decisions?

On 500 positions from 440 games, each engine got 8,000 nodes. Unrestricted Stockfish 19 evaluated differing choices with 60,000 nodes per forced move. Identical choices contributed zero. Scores were clipped at ±1,000 centipawns. Positive means favor JEPA. The 95% intervals resample entire source games.

| Policy | Comparison | Moves changed | Mean difference across 500 positions |
|---|---|---:|---:|
| Broad | Policy off | 104 | +2.10 cp [−2.41, +6.84] |
| Broad | Direct policy | 61 | +0.04 cp [−3.01, +3.65] |
| Focused | Policy off | 83 | +2.91 cp [−1.00, +7.41] |
| Focused | Direct policy | 37 | −0.83 cp [−2.68, +0.96] |

These are paired differences between alternative moves. They show that the policy influenced decisions, with no clear improvement in average judged quality. The sample reuses validation positions, and the judge has a finite search budget.

## Local Stockfish 19 calibration

Each row used the same 50 paired openings at each of three strength-limited settings, giving 300 games per engine. The benchmark used its original search. Records show wins, draws and losses.

| Engine | 2200 | 2400 | 2600 | Local Elo [95% interval] | Gap to benchmark [95% interval] |
|---|---:|---:|---:|---:|---:|
| Broad policy | 64–13–23 | 39–28–33 | 18–24–58 | 2409.9 [2370.3, 2451.0] | −25.5 [−79.4, +28.4] |
| Focused policy | 61–16–23 | 39–22–39 | 18–27–55 | 2401.4 [2361.8, 2442.5] | −34.0 [−88.1, +19.9] |
| Benchmark NNUE | 68–18–14 | 44–18–38 | 18–29–53 | 2435.4 [2397.2, 2472.6] | Reference |

The point estimates for both policies exceed 2400. Both confidence intervals include ratings below 2400. The fit uses the standard 400-point logistic Elo scale across all three settings. The 5,000 bootstrap samples preserve both colors, all levels and the shared benchmark result for each opening. The intervals describe opening variation. They omit model selection, training seeds, machine load and uncertainty in Stockfish's strength settings.

**Official standings remain unchanged.** The separate 18-player JEPAfish Arena round robin placed published JEPAfish at 2322 and Benchmark NNUE at 2341 over 1,700 games each. That study had different opponents, calibration levels and openings. Subtracting those ratings from this table would give a misleading estimate of progress. All figures use local engine scales. They do not establish a FIDE or online rating.

## Match protocol and files

The archive covers 21 local OpenBench tests and 3,800 games. Each engine had one thread, a 16 MiB hash table and a requested 20 ms per move. Twelve opening pairs could run concurrently. Both colors were played from every opening. There were no score-based resignations or time forfeits. The runner applied draw rules and a 300-ply cap. Hardware and scheduling influence measured speed.

Tests 383–385 reused the original 50-opening book. The two policy builds used the same new March 2016 Lichess books, with 200 opening pairs available for direct tests and 50 separate pairs for calibration. The 200-game comparisons used a subset of the direct book. Reusing starts improves comparability but means the match results are correlated. The focused search was a follow-up experiment, and these tests did not replicate training across multiple seeds.

- [comparisons.csv](comparisons.csv) contains every match, score, depth, time and available policy counts.
- [Root allocation](runs/target/games.pgn), [broad policy](runs/policy/games.pgn), [focused policy](runs/focus/games.pgn) and [benchmark calibration](runs/control/games.pgn) contain the 3,800 games. Open a PGN in a chess GUI to replay it.
- Each group has a `results.json`. The [broad comparison](runs/control/results.json) and [focused comparison](runs/control/focus-comparison.json) use the same 300 benchmark games.
- [Broad move judgments](runs/policy/quality.json) and [focused move judgments](runs/focus/quality.json) include all 500 positions, choices and recorded judge scores.
- [Policy training metadata](models/JEPA-policy.json) contains the held-out metrics. [SHA256SUMS.txt](SHA256SUMS.txt) lists the archive's file digests.

## Run the Windows research engine

Use an x86-64 Windows machine with AVX2 and FMA support. From the extracted directory, launch `engine\jepa-focus.exe` for focused search or `engine\jepa-policy.exe` for broad search. In a UCI GUI, set **Model** to the absolute path of `models\JEPA-policy.nnue` and **Mode** to `policy`. Keep `JEPA-policy.nnue.policy` next to the NNUE file.

For an interactive console test, send the following lines from the extracted directory. Wait for `uciok` before setting the options and `readyok` before starting the search.

```text
uci
setoption name Model value models/JEPA-policy.nnue
setoption name Mode value policy
setoption name Hash value 16
isready
position startpos
go nodes 8000
```

After `bestmove`, send `quit` to exit. Use `go movetime 20` for the tournament budget. Set **Mode** to `directpolicy` for the move-only training control or `tuned` to disable the policy. The final `info string jepa` reports `policyCalls` and `policyMoves`. When the root network ran, `policyFrom` and `policyTo` show the selected move's raw square scores. These counters are separate from the original JEPAfish forecast mechanism.

The archive includes the research source and tested binaries. The offline viewer and UCI engines need no Python environment. Reproducing training and the full tournament requires the training data, dependencies, local OpenBench installation, position replay logs and separate Stockfish binary. The included [project license](LICENSE), [chess library license](engine/vendor/LICENSE) and viewer notices describe the corresponding software licenses.
