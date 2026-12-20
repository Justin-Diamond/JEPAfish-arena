# Does a variable JEPA horizon change the move? Arena vs Flex

Flex selected a different forecast horizon on **51 of 200 openings**. The recommended move changed in **3 of 400 paired comparisons** across two search modes. A changed recommendation measures influence. These searches do not establish which move is stronger.

## Fixed 4-ply forecasts versus Flex

Guided uses forecast values to order candidate moves. Foresight uses the predicted change in value to adjust the root score by at most 16 centipawns. The horizon is the distance predicted from each candidate position. Search depth counts completed iterations of the chess search.

| Mode | Flex horizon | Positions | Move changes | Score changes | Depth changes | Deeper / shallower | PV changes |
|---|---:|---:|---:|---:|---:|---:|---:|
| Guided | 2 | 13 | 0 | 0 | 0 | 0 / 0 | 0 |
| Guided | 4 | 149 | 0 | 0 | 0 | 0 / 0 | 0 |
| Guided | 8 | 38 | 1 | 3 | 2 | 2 / 0 | 3 |
| Guided | All | 200 | 1 | 3 | 2 | 2 / 0 | 3 |
| Foresight | 2 | 13 | 0 | 4 | 0 | 0 / 0 | 1 |
| Foresight | 4 | 149 | 0 | 0 | 0 | 0 / 0 | 0 |
| Foresight | 8 | 38 | 2 | 11 | 2 | 1 / 1 | 4 |
| Foresight | All | 200 | 2 | 15 | 2 | 1 / 1 | 5 |

Each row counts positions where the two runs differed. A score change can occur even when the move stays the same. PV means the principal variation, the engine’s preferred continuation. Deeper and shallower refer to Flex relative to the fixed run.

## Every changed move

Scores use the side to move’s perspective. The arrow goes from Arena to Flex.

| Opening | Mode | Flex horizon | Move | Score | Depth |
|---|---|---:|---|---|---|
| H0439 Indian Game | Guided | 8 | Nbd7 → b5 | cp 18 → cp 14 | 3 → 4 |
| H0872 Knight Opening | Foresight | 8 | Nc4 → a3 | cp -7 → cp -8 | 4 → 4 |
| H1019 Open Game | Foresight | 8 | Be6 → Bh6 | cp -24 → cp -43 | 4 → 3 |

## Selector and control checks

- The engine selects one horizon at the root and reuses it for all legal candidates. An independent python-chess calculation agreed with every reported horizon. Both models made one search forecast per legal move, 7,192 per model per mode.
- The selector chooses 2 plies when in check, when there is a legal promotion or when at least four legal captures are available (13 positions). Otherwise zero captures gives 8 plies (38 positions), and one to three captures gives 4 (149 positions).
- Separate probes in both modes confirmed 2 plies for check and for a quiet promotion, and 4 for a position whose sole capture is en passant. These six searches are excluded from the tables.
- All 298 4-ply comparisons matched exactly on the move, score, depth, node count, PV and JEPA telemetry. Static concept estimates and the evaluation blend matched at every horizon.
- The evaluator weights are byte-identical. Flex contains the 2-, 4- and 8-ply predictors in that order. Its middle block matches Arena’s predictor byte for byte.

## Reproduction

Run `.venv/Scripts/python.exe -B bench/flex_profile.py` from the repository root. The script uses the first 200 unique legal positions in [combined.txt](bench/combined.txt) in file order. Each of the 800 searches gets one thread, a fresh 16 MiB hash and an 8,000-node limit. Before every search, `ucinewgame` clears the hash, history heuristic and killer moves. The same opening move sequence restores the game history.

| Input | SHA-256 |
|---|---|
| `jepa.exe` | `48168e25538a2367d3a918f3967447da333f3d7ca43a9cff2e3f55aed2888107` |
| `combined.txt` | `fbb40dd1f193f92e1d4177c7a07f4d14cec97d8ca62447bb24dc58a151f75c45` |
| `arena.nnue` | `e2cadd1c68f03eca13a1df2bb480dbd0d1aa47618f8a2f5590ad662fc89b9db8` |
| `flex.nnue` | `e2cadd1c68f03eca13a1df2bb480dbd0d1aa47618f8a2f5590ad662fc89b9db8` |
| `arena.nnue.pred` | `1d89e78f25e0f0a61d91b75bfe2dbd4e885e4832c04c675627a3df26ea356385` |
| `flex.nnue.pred` | `df5ed5b327fdfc78498ecff7830a3880fb7a364ecc7d6f7fcc706379a1b5730a` |
