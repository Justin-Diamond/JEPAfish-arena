# JEPAfish experiments

**The four concepts can drive the whole evaluation, but that cost a lot of playing strength.** JEPA-first won one game in 40 against the hybrid trained on the same 48,000 games. JEPA Boosted kept the benchmark evaluator and used a six-ply forecast to adjust it. It scored 53% against its unadjusted control at equal nodes, with an interval that includes no effect. At equal time its score fell to 11.5%. Neither experiment establishes a playing-strength gain from forecasting.

## Open the experiments

Extract the whole ZIP. Open [JEPA-first.html](JEPA-first.html) or [JEPA-Boosted.html](JEPA-Boosted.html) directly in a browser. Both work offline. Paste a FEN or move pieces to compare estimates from White’s perspective. The pages compute network outputs locally. They do not run alpha-beta search.

* **JEPA-first** learns the representation through prediction, then fits concept readouts. The weighted differences in predicted material, space, activity and king safety account for its entire static score. At the root, a forecast from each candidate’s **resulting board** can adjust the score by up to 16 cp. Auto uses 4, 6 or 8 plies. The collapsible v1 comparison includes its own embedded reference weights. See [how the engines choose moves](bench/JEPA-first.md).
* **JEPA Boosted** freezes the Benchmark NNUE. It measures the four concepts directly on the current board and predicts them six plies ahead. A learned correction to the neural value uses the differences, capped at ±100 cp. The engine averages the corrected value with fixed piece-square rules and truncates toward zero. This computation runs throughout search. The page shows each concept’s contribution before clipping and averaging.

## Local OpenBench games

The two research pilots played **640 audited games** in separate matches. Another **400 audited games** tested the published million-game engine. Each opening was played with colors reversed. W/D/L and score refer to the engine named in the first column. Times are mean wall milliseconds per move, candidate / opponent, including communication overhead. Depth is the mean reported search depth in plies. A 20 ms setting is a requested move budget. The 8,000-node matches constrain work instead of time. These runs do not establish an absolute rating.

| Candidate | Opponent | Limit | W/D/L | Score | Wall ms | Depth | Test |
|---|---|---|---:|---:|---:|---:|---:|
| JEPA-first | Same model, forecast off | 8k nodes | 34/32/34 | 50% | 7.98 / 7.68 | 5.34 / 5.39 | 375 |
| JEPA-first | Same model, forecast off | 20 ms | 9/12/19 | 37.5% | 16.09 / 16.09 | 6.89 / 6.86 | 378 |
| JEPA-first | JEPAfish 48k hybrid | 20 ms | 1/0/39 | 2.5% | 15.09 / 14.63 | 5.31 / 5.90 | 377 |
| JEPA-first | Convolutional JEPA, four concepts | 20 ms | 26/8/6 | 75% | 15.65 / 16.43 | 6.76 / 4.50 | 376 |
| JEPA-first | Stockfish 19, setting 1320 | 20 ms | 36/1/3 | 91.25% | 15.91 / 23.41 | 5.33 / 16.73 | 374 |
| JEPA-first | Stockfish 19, setting 1600 | 20 ms | 14/1/25 | 36.25% | 18.69 / 23.82 | 5.09 / 14.30 | 372 |
| JEPA-first | Stockfish 19, setting 1900 | 20 ms | 6/3/31 | 18.75% | 15.88 / 22.82 | 5.91 / 13.29 | 373 |
| JEPA Boosted | Benchmark NNUE 48k | 8k nodes | 43/20/37 | 53% | 21.23 / 8.80 | 5.43 / 5.43 | 380 |
| JEPA Boosted | Present-only correction | 8k nodes | 40/28/32 | 54% | 19.96 / 20.15 | 5.59 / 5.57 | 381 |
| JEPA Boosted | Benchmark NNUE 48k | 20 ms | 6/11/83 | 11.5% | 16.21 / 15.84 | 5.17 / 6.75 | 382 |
| JEPAfish v1 | Same 1M model, forecast off | 20 ms | 130/135/135 | 49.375% | 17.38 / 17.46 | 6.97 / 7.03 | 379 |

**How much did the forecast matter?** In [300 paired position tests](runs/first/moves.json), toggling the forecast changed 21 JEPA-first moves and 25 v1 moves. Those changes establish influence. The equal-node JEPA-first match estimated 0 Elo with a paired 95% interval of −44 to +44. The timed v1 match estimated −4 Elo (−32 to +23). Neither resolves a strength advantage.

**What did the extra computation buy?** At 8,000 nodes, Boosted took 2.4 times as long as the benchmark and scored an estimated +21 Elo (−35 to +78). Against the similarly expensive present-only correction, it scored +28 Elo (−34 to +92). At 20 ms it averaged 6,252 nodes per move against 21,132 for the benchmark, with an estimated −355 Elo (−479 to −275). On that match’s displayed boards, the correction changed the blended static evaluation 82.5% of the time, by 2.12 cp on average in absolute terms.

## Inspect the evidence

* JEPA-first has [games](runs/first/games.pgn), [audit](runs/first/audit.txt), [results](runs/first/results.json), [CSV](runs/first/results.csv) and [frozen-encoder probes](runs/first/probe.json). The separate four-ply probe uses 2,000 games held out of probe fitting, previously used for model evaluation.
* Boosted has [games](runs/boosted/games.pgn), [audit](runs/boosted/audit.txt), [results](runs/boosted/results.json) and [CSV](runs/boosted/results.csv). The included [model metadata](models/JEPA-Boosted.json) identifies the clean skip connection and exact file hashes.
* Published v1 has [timed games](runs/boosted/v1-timed.pgn), [audit](runs/boosted/v1-audit.txt) and [results](runs/boosted/v1-results.json). That JSON also lists earlier equal-node test 268 for context. Its games are outside the 1,040 games in this package.

## Run the engines

Use a Windows x64 machine with AVX2 and FMA. In a UCI-compatible chess application, select either executable in `engine/`. Keep the `models/` directory next to `engine/`. Each executable automatically locates its own network and companion file. JEPA-first uses 1,599,268 bytes of weights and a 740,352-byte executable. Boosted uses 906,604 bytes of weights and a 744,448-byte executable. Runtime memory, including the hash table, is additional.

From PowerShell, run `.\engine\JEPA-first.exe` or `.\engine\JEPA-Boosted.exe`. Enter these commands one at a time. Wait for `bestmove` before entering `quit`.

```text
uci
isready
position startpos
go nodes 8000
quit
```

Use `setoption name Mode value tuned` before searching to disable the correction. JEPA-first defaults to `foresight`. Boosted defaults to `boosted` and also accepts `present` for the present-only control.

## Source and checks

`SHA256SUMS.txt` covers every other archive entry. To check the extracted files with Python 3.12, run `python bench/package_pilots.py --verify`. The source scripts and technical notes accompany the measurements. Full training and tournament reproduction requires the original datasets, OpenBench installation and opponents. The package omits those assets. Rebuilding the first explorer requires the two original v1 weights, which are embedded only in its HTML here.

For the pilot tests, install NumPy and python-chess. In a scratch copy of the extracted directory, run the commands below. The test expects a second filename for the frozen Benchmark weights. Tests requiring a separate research build or unfolded training checkpoints will skip when those files are absent.

```powershell
Copy-Item models/JEPA-Boosted.nnue models/baseline.nnue
python engine/test_first.py
python engine/test_boosted.py
```

Rebuild from the root with `.\engine\build.ps1 -First` or `.\engine\build.ps1 -Boosted`. The Windows build script uses the Python 3.12 launcher to install Zig locally if needed. See the [project license](LICENSE) and [chess-library license](engine/vendor/LICENSE). The HTML pages contain their third-party notices.
