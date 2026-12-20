# Does JEPA change which move gets played?

Each row compares two searches of the same 300 openings. Every search starts a new game with an empty 16 MiB hash, one thread, and an 8,000-node cap. Positions follow the file order in bench/combined.txt and include move history. Changes measure influence on this sample. They do not establish which move is better.

| Comparison | From | To | Move changes | Rate | Score changes | Depth changes | PV changes |
|---|---|---|---:|---:|---:|---:|---:|
| Training | baseline | tuned | 119 | 39.7% | 283 | 78 | 280 |
| Use forecast for ordering | tuned | guided | 26 | 8.7% | 47 | 31 | 58 |
| Use forecast for scoring | tuned | foresight | 17 | 5.7% | 134 | 10 | 28 |
| Learned ordering vs identity | guided_identity | guided | 8 | 2.7% | 9 | 5 | 14 |
| Learned scoring vs identity | foresight_identity | foresight | 17 | 5.7% | 134 | 10 | 28 |
| Ordering vs scoring | guided | foresight | 33 | 11.0% | 154 | 33 | 68 |
| Ordering using child value only | tuned | guided_identity | 28 | 9.3% | 48 | 32 | 60 |
| Tuned predictor control | tuned_identity | tuned | 0 | 0.0% | 0 | 0 | 0 |
| Zero correction control | tuned | foresight_identity | 0 | 0.0% | 0 | 0 | 0 |

## Reading the comparisons

Baseline uses hq-baseline.nnue in tuned search. All other variants use the same arena.nnue evaluator. Both training runs used the same data, seed and matched masking random draws. Their differences reflect the training intervention on this run, with no predictor calls used in tuned move selection.

Guided orders root moves by predicted future value. Foresight instead applies a bounded correction to the root score from the change between the child value and its four-ply forecast. The correction divides this change by 12, truncates toward zero and caps the result at ±16 centipawns. The scoring and ordering arms each forecast once per legal root move.

The identity controls replace the predictor with 66,112 zero weights in a temporary copy. The residual predictor then copies its input. This leaves the ordinary child value available for ordering and gives exactly zero score correction. We checked the copied concept readings, zero correction, and equality of move, PV, score, depth and node count between tuned searches and the identity scoring control on all 300 positions.

## First changed moves in book order

The first three differing boards per comparison appear below. The last column shows the learned foresight correction on its chosen move in White-perspective centipawns. Changes to the scores of other candidates can affect the choice even when this number is zero.

### Training

| Opening | FEN | baseline | tuned | Foresight correction |
|---|---|---|---|---:|
| H1267 e4 g6 | `r1bq1rk1/pp2ppbp/3p1np1/2n5/4P3/2N1BN1P/PPPQ1PP1/R3KB1R w KQ - 0 9` | e5 | Bd3 | — |
| H0009 Sicilian | `r2qkbnr/pp2pppp/2n5/3pPb2/3P4/8/PP3PPP/RNBQKBNR w KQkq - 1 6` | Nc3 | Nf3 | — |
| H1288 Open Game | `r1bqk2r/ppp1bppp/2np1n2/4p3/2B1PP2/2NP1N2/PPP3PP/R1BQK2R b KQkq - 1 6` | exf4 | O-O | — |

### Use forecast for ordering

| Opening | FEN | tuned | guided | Foresight correction |
|---|---|---|---|---:|
| H0009 Sicilian | `r2qkbnr/pp2pppp/2n5/3pPb2/3P4/8/PP3PPP/RNBQKBNR w KQkq - 1 6` | Nf3 | Nc3 | — |
| H0952 Open Game | `r1bq1rk1/ppp1bppp/2p2n2/8/4P3/3B4/PPP2PPP/RNBQ1RK1 b - - 3 8` | a5 | Bd6 | — |
| H0508 Sicilian | `r1bqkb1r/1p3ppp/p1nppn2/8/2B1P3/2N1QN2/PPP2PPP/R1B1K2R w KQkq - 0 8` | a3 | Be2 | — |

### Use forecast for scoring

| Opening | FEN | tuned | foresight | Foresight correction |
|---|---|---|---|---:|
| H0009 Sicilian | `r2qkbnr/pp2pppp/2n5/3pPb2/3P4/8/PP3PPP/RNBQKBNR w KQkq - 1 6` | Nf3 | Nc3 | -1 |
| H0952 Open Game | `r1bq1rk1/ppp1bppp/2p2n2/8/4P3/3B4/PPP2PPP/RNBQ1RK1 b - - 3 8` | a5 | Bd6 | +0 |
| H0474 e4 Nc6 | `r3kbnr/p1p2ppp/2pp1q2/8/3QP3/5P2/PPP2P1P/RNB2RK1 w kq - 0 9` | Qc3 | Qxf6 | +2 |

### Learned ordering vs identity

| Opening | FEN | guided_identity | guided | Foresight correction |
|---|---|---|---|---:|
| H0952 Open Game | `r1bq1rk1/ppp1bppp/2p2n2/8/4P3/3B4/PPP2PPP/RNBQ1RK1 b - - 3 8` | Bg4 | Bd6 | — |
| H0581 French | `r1bqkb1r/pp3ppp/2nppn2/2p5/4P3/3P1NP1/PPPN1PBP/R1BQK2R b KQkq - 2 6` | h6 | Be7 | — |
| H0627 Alekhine | `rnb1k2r/ppp1ppbp/8/8/8/8/PPPB1PPP/2KR1BNR b kq - 1 8` | Nc6 | Be6 | — |

### Learned scoring vs identity

| Opening | FEN | foresight_identity | foresight | Foresight correction |
|---|---|---|---|---:|
| H0009 Sicilian | `r2qkbnr/pp2pppp/2n5/3pPb2/3P4/8/PP3PPP/RNBQKBNR w KQkq - 1 6` | Nf3 | Nc3 | -1 |
| H0952 Open Game | `r1bq1rk1/ppp1bppp/2p2n2/8/4P3/3B4/PPP2PPP/RNBQ1RK1 b - - 3 8` | a5 | Bd6 | +0 |
| H0474 e4 Nc6 | `r3kbnr/p1p2ppp/2pp1q2/8/3QP3/5P2/PPP2P1P/RNB2RK1 w kq - 0 9` | Qc3 | Qxf6 | +2 |

### Ordering vs scoring

| Opening | FEN | guided | foresight | Foresight correction |
|---|---|---|---|---:|
| H0508 Sicilian | `r1bqkb1r/1p3ppp/p1nppn2/8/2B1P3/2N1QN2/PPP2PPP/R1B1K2R w KQkq - 0 8` | Be2 | a3 | -1 |
| H0474 e4 Nc6 | `r3kbnr/p1p2ppp/2pp1q2/8/3QP3/5P2/PPP2P1P/RNB2RK1 w kq - 0 9` | Qc3 | Qxf6 | +2 |
| H0956 Open Game | `r1bq1rk1/pppp1ppp/2n2n2/2b1p3/4P3/2NP1N2/PPP1BPPP/R1BQ1RK1 b - - 8 6` | d6 | a5 | +0 |

### Ordering using child value only

| Opening | FEN | tuned | guided_identity | Foresight correction |
|---|---|---|---|---:|
| H0009 Sicilian | `r2qkbnr/pp2pppp/2n5/3pPb2/3P4/8/PP3PPP/RNBQKBNR w KQkq - 1 6` | Nf3 | Nc3 | — |
| H0952 Open Game | `r1bq1rk1/ppp1bppp/2p2n2/8/4P3/3B4/PPP2PPP/RNBQ1RK1 b - - 3 8` | a5 | Bg4 | — |
| H0508 Sicilian | `r1bqkb1r/1p3ppp/p1nppn2/8/2B1P3/2N1QN2/PPP2PPP/R1B1K2R w KQkq - 0 8` | a3 | Be2 | — |

All 300 boards, recommendations, search scores in side-to-move units, principal variations, and engine and model hashes are in runs/influence.json.
