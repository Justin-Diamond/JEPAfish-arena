# Common-position move quality

**JEPAfish** averaged **15.35 centipawns lost** on 48 positions. It matched Stockfish 19 on 25 boards and lost at least one pawn of evaluated value on 3. Each of the 18 players chose a move from exactly the same boards.

Lower average centipawn loss (ACPL) is better. The three columns on the right show ACPL by phase. Best counts exact matches with the judge's first choice. Other moves can also have zero loss. The ≥100 column counts choices costing at least 100 centipawns.

| Player | Boards | ACPL | Best | ≥100 | Early (12) | Middle (24) | End (12) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Stockfish 19 | 48 | 2.79 | 38 (79.2%) | 0 (0.0%) | 3.00 | 3.88 | 0.42 |
| PlentyChess 8 | 48 | 7.12 | 27 (56.2%) | 0 (0.0%) | 14.33 | 7.00 | 0.17 |
| Stockfish 16 | 48 | 7.83 | 27 (56.2%) | 0 (0.0%) | 15.83 | 7.75 | 0.00 |
| Berserk 14 | 48 | 13.33 | 27 (56.2%) | 1 (2.1%) | 9.25 | 19.79 | 4.50 |
| Lc0 0.32.1 | 48 | 13.48 | 27 (56.2%) | 1 (2.1%) | 6.75 | 17.50 | 12.17 |
| Smallbrain 7 | 48 | 14.85 | 29 (60.4%) | 3 (6.2%) | 14.83 | 22.08 | 0.42 |
| **JEPAfish** | 48 | 15.35 | 25 (52.1%) | 3 (6.2%) | 8.58 | 22.67 | 7.50 |
| Arasan 26.1 | 48 | 17.58 | 22 (45.8%) | 2 (4.2%) | 21.33 | 24.08 | 0.83 |
| Reckless 0.9.0 | 48 | 17.90 | 24 (50.0%) | 2 (4.2%) | 12.42 | 29.33 | 0.50 |
| TinyPawn David | 48 | 21.48 | 23 (47.9%) | 2 (4.2%) | 6.67 | 32.75 | 13.75 |
| TinyPawn Goliath | 48 | 23.10 | 28 (58.3%) | 3 (6.2%) | 3.75 | 21.54 | 45.58 |
| Benchmark NNUE | 48 | 24.75 | 25 (52.1%) | 3 (6.2%) | 11.67 | 41.21 | 4.92 |
| Koivisto 9 | 48 | 25.71 | 23 (47.9%) | 2 (4.2%) | 15.83 | 24.25 | 38.50 |
| Stormphrax 8 | 48 | 27.19 | 25 (52.1%) | 3 (6.2%) | 15.58 | 46.29 | 0.58 |
| RubiChess 20240817 | 48 | 34.71 | 23 (47.9%) | 4 (8.3%) | 15.67 | 37.88 | 47.42 |
| Weiss 2 | 48 | 73.35 | 20 (41.7%) | 8 (16.7%) | 13.50 | 72.54 | 134.83 |
| ChessDux | 48 | 154.85 | 11 (22.9%) | 15 (31.2%) | 79.00 | 191.33 | 157.75 |
| ChessJEPA Difference | 48 | 389.06 | 5 (10.4%) | 30 (62.5%) | 550.75 | 341.00 | 323.50 |

## How the boards were selected

The sample uses one board per source game from the first 2,000 validation games in `data/lines.txt`. It excludes the source IDs and final book positions from `combined.txt`, `field50.txt` and `final50.txt`. A seeded SHA-256 ordering selects games and eligible plies before any engine searches. A repeated opening could still occur elsewhere in the training data.

Each phase is split evenly between White and Black to move. Early positions follow 10–19 plies. Middlegames follow 24–60 plies with at least 16 pieces. Endgames contain at most 12 pieces, including kings. Each position offers at least two legal moves and has an original PGN evaluation within ±1.50 pawns. This filter uses the source annotation, which can disagree with the independent search. Players receive only the FEN.

## Search and scoring

Each player received a fresh UCI game and a 20 ms move request per board, one player at a time. Settings match [the championship](bench/championship.py), including one thread and 16 MiB of hash where supported. Some policies ignore time limits. ChessJEPA Difference uses the GPU. Wall time and search depth can vary with system load during the tournament. Median reported times were 11 ms for the candidate, 21 ms for Stockfish 19, 93 ms for TinyPawn Goliath and 38 ms for ChessJEPA Difference.

Stockfish 19 used one thread and 60,000 nodes per search. The judge searched each board freely, then with each distinct submitted move forced at the root. Across 864 decisions that required 48 unrestricted and 228 forced searches. Every judge search started a fresh game to clear the transposition table. Identical choices on the same board share one forced result.

Following [the replay scoring method](bench/acpl.py), scores use the mover's point of view and are clipped to ±1,000 cp, including mates. Matching the reference move costs zero. For other moves, loss is the unrestricted score minus the forced score, clipped to 0–1,000 cp.

**Limitations.** Stockfish 19 judges its own moves and can favor engines with similar evaluation and search. A forced search can concentrate its budget and score above the unrestricted search. One decision per board leaves timing noise and a few large errors can shift the mean substantially. This diagnostic cannot determine Elo or resolve small strength differences. The OpenBench games measure the separate question of how well each engine converts decisions into results.

[Download the games and shared-board measurements](Championship-Games.zip) · [Sampling and scoring code](bench/common.py)
