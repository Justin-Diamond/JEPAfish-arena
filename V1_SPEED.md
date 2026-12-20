# JEPAfish v1 search speed and move quality

At 650 ms the release completed a deeper search on **48 of 48 positions** than at 20 ms. Mean depth rose from 6.77 to 12.15 plies. The chosen move changed on 18 boards.

| Budget (ms) | Depth | Selective depth | Nodes | Search (ms) | Wall (ms) | Search nodes/s | Best move | ACPL | ≥100 cp |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 20 | 6.77 | 15.19 | 32,355 | 13.27 | 17.42 | 2,438,060 | 21/48 (43.8%) | 22.50 | 2 |
| 50 | 8.17 | 17.27 | 80,621 | 34.73 | 38.84 | 2,321,418 | 23/48 (47.9%) | 26.23 | 5 |
| 200 | 10.29 | 20.19 | 350,304 | 148.77 | 153.07 | 2,354,656 | 24/48 (50.0%) | 21.54 | 4 |
| 650 | 12.15 | 23.23 | 1,151,716 | 490.56 | 494.98 | 2,347,746 | 25/48 (52.1%) | 17.73 | 3 |

Depth, selective depth, nodes and times are means per move. Depth counts completed iterations in plies. Selective depth measures the deepest line explored. Search nodes/s divides total nodes by total engine-reported search time. Wall time includes the UCI exchange and the fresh-game reset. The engine can stop early when its preferred move stays stable or time is too short for another iteration.

Best move counts exact matches with the judge. ACPL is average centipawn loss. Lower is better. The last column counts losses of at least 100 centipawns.

## How much did the extra search help?

At 650 ms the judge assigned a smaller loss on 10 boards, a larger loss on 7 and the same loss on 31. The mean change from 20 to 650 ms was **-4.77 cp**. A 95% paired bootstrap interval runs from -18.77 to +8.31 cp. It includes zero, so the sample leaves the size and direction of the quality change uncertain. The interval resamples 48 boards with replacement 10,000 times using seed 701 and takes the 2.5th and 97.5th percentiles. It does not capture timing variation or judge error.

## Protocol and limitations

The released JEPAfish v1 executable ran in its default foresight mode with one search thread and 16 MiB of hash. After one 1,000-node warm-up, it searched one board and budget at a time. Each search started a fresh UCI game. Budget order rotated across the 48 boards so each budget went first 12 times. The same 12 early, 24 middlegame and 12 endgame positions were used at all four budgets, with equal numbers of White and Black turns per phase.

The shared-position benchmark supplied Stockfish 19 scores at 60,000 nodes per search. Each board has an unrestricted reference search and a separate search forcing each chosen move. The script reuses matching cached scores and runs any missing forced searches with the same judge binary, one thread, a fresh game and 16 MiB of hash. It caps mover scores at ±1,000 cp, including mates. Exact agreement costs zero. Other losses equal the unrestricted score minus the forced score, clipped to 0–1,000 cp. A forced search can score higher because it concentrates the budget on one move.

This is a separate timing run. Its 20 ms result can differ from the championship workbook. The sample has one search per board and budget. Timing, system load and a few costly moves can affect the means. These results cannot establish a change in Elo.

## Reproduce

The [raw results](bench/v1_scaling.json) include the FENs, moves, times, node counts, judge scores and binary checksums. The [script](bench/v1_scaling.py) uses python-chess. From the project root, run `python bench/v1_scaling.py --report-only` to regenerate this report without searching. To make a fresh measurement, use `python bench/v1_scaling.py --exe PATH_TO_JEPAFISH --stockfish PATH_TO_STOCKFISH_19 --source bench/v1_scaling.json` with the bundled model and predictor beside the release executable. A fresh run replaces both result files.
