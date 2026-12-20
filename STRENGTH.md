# Heuristic JEPA · OpenBench gauntlet

1,500 completed games. All scores are from the arena model's perspective. Wins count one point and draws half a point. Each opening is played with colors reversed.

The last column gives average elapsed seconds per game spent waiting for HQ and the opponent, in that order, including UCI overhead. The requested move budget is a search instruction with no time forfeits. Engines may finish early or overrun it. TinyPawn makes a single policy pass regardless of the clock. Compare times within the same row because game lengths vary. [TinyPawn implementation](https://github.com/Xtardy/tinypawn)

## HQ tuned · MT=20 vs MT=20

Mode `tuned`, model `e2cadd1c68f0`, engine `1549222cf664`, book `fbb40dd1f193`. 10 parallel workers, 16 MiB hash where supported, 300-ply cap, score adjudication off.

### Previous Heuristic JEPA

| Test | Opponent | Games | W / D / L | Score | Δ Elo | Paired 95% interval | Seconds per game |
|---|---|---:|---:|---:|---:|---|---:|
| [44](http://127.0.0.1:8007/test/44/) | JEPA + rule-based | 100 | 61 / 20 / 19 | 71.00% | +156 | +95.7 to +225.7 | 0.96 / 0.99 |

### Stockfish 19 ladder

| Test | Opponent | Games | W / D / L | Score | Δ Elo | Paired 95% interval | Seconds per game |
|---|---|---:|---:|---:|---:|---|---:|
| [49](http://127.0.0.1:8007/test/49/) | Stockfish 19 (1320) | 100 | 99 / 1 / 0 | 99.50% | +920 | +727.6 to unbounded | 0.49 / 0.65 |
| [47](http://127.0.0.1:8007/test/47/) | Stockfish 19 (1600) | 100 | 90 / 5 / 5 | 92.50% | +436 | +338.5 to +634.5 | 0.63 / 0.92 |
| [45](http://127.0.0.1:8007/test/45/) | Stockfish 19 (1900) | 100 | 78 / 9 / 13 | 82.50% | +269 | +190.4 to +382.7 | 0.78 / 1.11 |
| [46](http://127.0.0.1:8007/test/46/) | Stockfish 19 (2200) | 100 | 48 / 20 / 32 | 58.00% | +56 | +0.2 to +115.0 | 1.09 / 1.45 |
| [48](http://127.0.0.1:8007/test/48/) | Stockfish 19 (2500) | 100 | 25 / 21 / 54 | 35.50% | -104 | -172.1 to -42.5 | 1.28 / 1.67 |
| [50](http://127.0.0.1:8007/test/50/) | Stockfish 19 (2800) | 100 | 5 / 18 / 77 | 14.00% | -315 | -413.5 to -245.9 | 1.18 / 1.72 |

**Stockfish 19 settings in tests 45, 46, 47, 48, 49, 50**

All levels fit **2,299 (95% opening bootstrap 2,255 to 2,347)** on this local scale across 50 distinct openings.

Using only levels 1900, 2200, 2500 gives **2,290 (95% opening bootstrap 2,245 to 2,337)**. This is a sensitivity check selected by observed score.

### Unrestricted opponents

| Test | Opponent | Games | W / D / L | Score | Δ Elo | Paired 95% interval | Seconds per game |
|---|---|---:|---:|---:|---:|---|---:|
| [51](http://127.0.0.1:8007/test/51/) | Stockfish 19 | 100 | 3 / 5 / 92 | 5.50% | -494 | -708.7 to -394.9 | 1.00 / 1.34 |
| [52](http://127.0.0.1:8007/test/52/) | Arasan 26.1 | 100 | 1 / 3 / 96 | 2.50% | -636 | unbounded to -509.3 | 0.77 / 1.33 |
| [53](http://127.0.0.1:8007/test/53/) | Berserk 14 | 100 | 0 / 0 / 100 | 0.00% | — | — | 0.75 / 1.31 |
| [54](http://127.0.0.1:8007/test/54/) | Koivisto 9 | 100 | 0 / 4 / 96 | 2.00% | -676 | unbounded to -555.4 | 0.78 / 1.15 |
| [55](http://127.0.0.1:8007/test/55/) | Smallbrain 7 | 100 | 1 / 5 / 94 | 3.50% | -576 | -872.5 to -467.6 | 1.11 / 1.77 |
| [56](http://127.0.0.1:8007/test/56/) | TinyPawn David | 100 | 71 / 20 / 9 | 81.00% | +252 | +189.7 to +332.1 | 0.85 / 0.75 |
| [57](http://127.0.0.1:8007/test/57/) | TinyPawn Goliath | 100 | 35 / 23 / 42 | 46.50% | -24 | -87.0 to +36.7 | 0.88 / 4.44 |

## HQ tuned · MT=50 vs MT=50

Mode `tuned`, model `e2cadd1c68f0`, engine `1549222cf664`, book `e45db31d874e`. 10 parallel workers, 16 MiB hash where supported, 300-ply cap, score adjudication off.

### Stockfish 19 ladder

| Test | Opponent | Games | W / D / L | Score | Δ Elo | Paired 95% interval | Seconds per game |
|---|---|---:|---:|---:|---:|---|---:|
| [58](http://127.0.0.1:8007/test/58/) | Stockfish 19 (2300) | 100 | 56 / 22 / 22 | 67.00% | +123 | +72.4 to +179.3 | 2.31 / 3.18 |

**Stockfish 19 settings in tests 58**

No ladder calibration. At least two distinct levels need variable pair scores.

## Interpreting the numbers

MT is requested milliseconds per move. N is the node cap and D is the depth limit. Each row compares only the two players at its stated limits. OpenBench uses five possible opening-pair totals to estimate relative Elo and its nominal interval. A dash means the pairs had no observed variation, including sweeps. Unbounded endpoints indicate that OpenBench clipped its probability to 0.001 or 0.999.

Stockfish deliberately introduces randomized weaker moves at limited strength. Hardware, time budget and level selection all matter. The fitted numbers apply only to this local Stockfish ladder. They establish no FIDE, online or absolute engine rating. [Stockfish's explanation](https://official-stockfish.github.io/docs/stockfish-wiki/Stockfish-FAQ.html#how-do-skill-level-and-uci-elo-work) · [TinyPawn's level sensitivity example](https://github.com/Xtardy/tinypawn#against-stockfish)

The ladder fit solves for the rating R whose total predicted points equal the observed points, using 1 / (1 + 10^((level − R) / 400)) per game. It requires two variable levels bracketing 50%. All completed levels, including sweeps, enter the main fit. The sensitivity fit uses up to three variable levels closest to 50%, leaving out at least one level.

Bootstrap intervals resample opening names 5,000 times with replacement (NumPy seed 81). Each sampled opening carries its two colors at every level together. The intervals describe opening-sample uncertainty only. They exclude systematic calibration error, training variation and the effects of changing hardware. Regenerate with `.venv/Scripts/python bench/strength.py` using local match manifests and the pinned OpenBench installation.
