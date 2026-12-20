# Can JEPA play chess without NNUE?

**The four-concept evaluator reached about 1,550 local Elo with alpha-beta. The player trained only on next-board prediction made legal moves but won none of its 204 games.** Both began from random weights. Neither loads an NNUE network. These 882 OpenBench games are a separate pilot outside the published JEPAfish leaderboard.

## Strength at a requested 20 milliseconds per move

| Model | What determines the score or move | Estimated local Elo | 95% interval |
|---|---|---:|---:|
| Direct value control | Convolutional network trained on annotated evaluations plus alpha-beta | 1,751 | 1,681–1,820 |
| Future concepts | Four predicted differences four plies ahead plus alpha-beta | 1,559 | 1,491–1,626 |
| Current concepts | Four predicted differences on the board being scored plus alpha-beta | 1,534 | 1,465–1,601 |
| Pure JEPA | Closest legal successor to the predicted next embedding | Uncalibrated | Lost all 40 games at the lowest Stockfish setting |

Each calibrated player met Stockfish 19 set to 1,320, 1,600 and 1,900 in 40 games per setting. These are local performance estimates, conditional on this hardware, software and time control. Each match used 20 openings with colors reversed. We fit a fixed-slope Elo curve and resampled complete opening pairs jointly across opponents 5,000 times. The forecast’s 25-point lead over current concepts had a paired 95% interval of −51 to +105 Elo. In direct play, current concepts scored 18 wins, 9 draws and 13 losses against future concepts. Neither test settles which is stronger.

The current concept player scored 3–7–30 against the direct value control, 0–0–40 against the original 148,000-game JEPAfish and 23–1–0 against pure JEPA. These comparisons vary learning targets, search or training volume. They do not isolate the causal effect of JEPA.

## What the four concepts contribute

We used 48,000 games from the April 2016 annotated Lichess sample, with another 2,000 games held out. A spatial convolutional encoder reads 12 board planes from the mover’s perspective. The training loss combines present and future concept errors with prediction of a slowly updated target encoder’s representation four plies ahead. Training uses 2,583,267 valid starts. No engine scores, outcomes, material tables at inference or free residual value enter this player’s evaluation.

The eight readouts estimate each side’s material, space, activity and king safety. Material counts pieces at 1/3/3/5/9 pawns. Space counts distinct attacked squares in the opposing half. Activity counts non-pawn, non-king attacks excluding friendly destinations, capped at 48. King safety starts at 65, adds 11 per adjacent friendly pawn and subtracts 16 for each attacked square in the king’s ring or on its square, clipped to 0–100. Space and activity are also scaled to 0–100.

**Static score in centipawns = 100 × material difference in pawns + space difference + 2 × activity difference + king safety difference.** We chose these weights in advance. Every term is a model prediction. The model has no separate learned score. Its raw estimates can extend outside the label ranges. Search can override any static evaluation with checkmate or a draw.

The two versions share all trained weights. One reads concepts directly from the current representation, the other reads them after a learned four-ply transformation. The predictor is linear, so we can combine it, the concept readouts and the fixed scoring formula into one mathematically equivalent readout before deployment. Both versions recompute spatial features from the board at every evaluation. Each exported scorer stores 5,041 floats in a 20,172-byte file. The additional unfused heads are included for inspection.

| Concept | Current error | Forecast error at +4 | Error from carrying the current estimate forward |
|---|---:|---:|---:|
| Material, pawns | 0.23 | 1.61 | 1.58 |
| Space, points | 4.07 | 6.69 | 6.79 |
| Activity, points | 5.56 | 8.81 | 9.15 |
| King safety, points | 8.84 | 12.58 | 12.49 |

Mean absolute errors use both sides across 106,199 held-out positions. The forecast improved space and activity estimates slightly. Material and king safety got slightly worse. Future labels follow the recorded game, which may contain mistakes.

## What the pure player learned

The separate 9,184-parameter policy saw only consecutive board placements. It learned to predict the next representation from the board before a move. In play it embeds every legal successor and chooses the closest to the prediction. It makes one legal move to construct each candidate board. It has no reply search, score, outcome labels, concept supervision or mate bonus. The legal move generator and match controller still enforce the rules.

| Opponent | Wins | Draws | Losses |
|---|---:|---:|---:|
| Uniform random legal moves | 0 | 41 | 19 |
| ChessDux | 0 | 37 | 3 |
| Stockfish 19 limited to 1,320 | 0 | 0 | 40 |
| Frozen JEPA encoder with value probe and search | 0 | 2 | 38 |
| Current concepts with search | 0 | 1 | 23 |

The model reduced next-embedding MSE by 7.96% relative to copying the current embedding. It matched 46 of 1,000 held-out human choices, compared with 42 for a disabled predictor and 53 expected under uniform legal selection. It chose a mate in one on 3 of 200 positions. The alpha-beta versions found 199, benefiting from explicit terminal checks. In the example in `runs/conv-pilot/checkmate.json`, Black could play 46...Rh1# and the policy chose 46...f3. Against random play 34 of 41 draws reached the 300-ply cap. A draw against this control is weak evidence of playing skill.

The 0–41–19 record corresponds to approximately −114 Elo relative to this random control, with a paired interval of −168 to −65. No absolute estimate is justified. Prediction accuracy and choosing moves that win are different objectives. One possible failure mode is that an average predicted representation lies near a quiet successor when the right move would make a large change. We did not test that explanation directly.

## Additional controls

An encoder trained only to predict four-ply representations and then frozen scored 0–1–39 against the 1,320 setting with a linear score readout. The same encoder with a game-outcome readout scored 0–1–29. Neither result brackets a rating. The annotated-score readout lost 8–5–27 to a matched readout fitted to a randomly initialized frozen encoder. These tests give no evidence for using this frozen representation alone as a strong static evaluator.

For the released million-game engine, medians on 48 boards were 0.83 microseconds to play, score and undo a known six-ply line, 7.95 microseconds to forecast one future value, and 6.45 milliseconds to search to depth six. A prediction does not establish which tactical reply is forced. Those measurements concern the published engine, not the small convolutional players.

## Running the bundled experiment

The Windows x64 executables require AVX2 and FMA. The extracted `engine/jepa-conv.exe` defaults to current concepts and `engine/jepa-pure.exe` defaults to the transition-only policy. To switch the convolutional engine to the future scorer, set its UCI EvalFile to the absolute path of `models/conv-pilot/future.jpc`. For example, from the extracted root start `./engine/jepa-conv.exe` and enter the following commands.

```text
uci
setoption name EvalFile value models/conv-pilot/future.jpc
isready
position startpos
go movetime 20
```

Run `python bench/conv_inspect.py` with an optional quoted FEN to see both sets of concept contributions. This needs NumPy and python-chess. The game archive includes one PGN per test, per-match measurements, and a CSV of match records. The original study used one thread per engine, 10 parallel opening pairs, a 16 MiB hash where supported, book final50, seed 701, no score adjudication and a 300-ply cap. Timed scores can vary with machine load.

The source directories mirror the JEPAfish repository. Training requires PyTorch and the original prepared shards. Run `training/conv_concepts.py` and `training/conv_pure.py` from the repository root. The additional controls use `training/conv_pilot.py` followed by `training/conv_outcome.py`. Native builds use `engine/build.ps1 -Conv` and `engine/build-pure.ps1`. The archive excludes raw training games, the OpenBench installation and third-party opponent engines.
