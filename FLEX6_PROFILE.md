# Does a variable JEPA horizon change the move? Fixed6 vs JEPAfish

JEPAfish selected a different forecast horizon on **51 of 200 openings**. The recommended move changed in **4 of 400 paired comparisons** across two search modes. A changed recommendation measures influence. These searches do not establish which move is stronger.

## Fixed 6-ply forecasts versus JEPAfish

Guided uses forecast values to order candidate moves. Foresight uses the predicted change in value to adjust the root score by at most 16 centipawns. The horizon is the distance predicted from each candidate position. Search depth counts completed iterations of the chess search.

| Mode | JEPAfish horizon | Positions | Move changes | Score changes | Depth changes | Deeper / shallower | PV changes |
|---|---:|---:|---:|---:|---:|---:|---:|
| Guided | 4 | 13 | 0 | 0 | 0 | 0 / 0 | 0 |
| Guided | 6 | 149 | 0 | 0 | 0 | 0 / 0 | 0 |
| Guided | 8 | 38 | 1 | 2 | 2 | 1 / 1 | 2 |
| Guided | All | 200 | 1 | 2 | 2 | 1 / 1 | 2 |
| Foresight | 4 | 13 | 1 | 5 | 1 | 0 / 1 | 1 |
| Foresight | 6 | 149 | 0 | 0 | 0 | 0 / 0 | 0 |
| Foresight | 8 | 38 | 2 | 7 | 1 | 0 / 1 | 4 |
| Foresight | All | 200 | 3 | 12 | 2 | 0 / 2 | 5 |

Each row counts positions where the two runs differed. A score change can occur even when the move stays the same. PV means the principal variation, the engine’s preferred continuation. Deeper and shallower refer to JEPAfish relative to the fixed run.

## Every changed move

Scores use the side to move’s perspective. The arrow goes from Fixed6 to JEPAfish.

| Opening | Mode | JEPAfish horizon | Move | Score | Depth |
|---|---|---:|---|---|---|
| H0439 Indian Game | Guided | 8 | Nbd7 → b5 | cp 18 → cp 14 | 3 → 4 |
| H1965 d4 c6 | Foresight | 8 | Nc3 → O-O | cp -4 → cp -5 | 4 → 4 |
| H0054 French | Foresight | 4 | cxd4 → Nh4 | cp -7 → cp -3 | 5 → 4 |
| H1941 Sicilian | Foresight | 8 | Nf3 → e5 | cp 12 → cp 12 | 5 → 5 |

## Selector and control checks

- The engine selects one horizon at the root and reuses it for all legal candidates. An independent python-chess calculation agreed with every reported horizon. Both models made one search forecast per legal move, 7,192 per model per mode.
- The selector chooses 4 plies when in check, when there is a legal promotion or when at least four legal captures are available (13 positions). Otherwise zero captures gives 8 plies (38 positions), and one to three captures gives 6 (149 positions).
- Separate probes in both modes confirmed 4 plies for check and for a quiet promotion, and 6 for a position whose sole capture is en passant. These six searches are excluded from the tables.
- All 298 6-ply comparisons matched exactly on the move, score, depth, node count, PV and JEPA telemetry. Static concept estimates and the evaluation blend matched at every horizon.
- The evaluator weights are byte-identical. JEPAfish contains the 4-, 6- and 8-ply predictors in that order. Its middle block matches Fixed6’s predictor byte for byte.

## Reproduction

Run `.venv/Scripts/python.exe -B bench/flex_profile.py --six` from the repository root. The script uses the first 200 unique legal positions in [combined.txt](bench/combined.txt) in file order. Each of the 800 searches gets one thread, a fresh 16 MiB hash and an 8,000-node limit. Before every search, `ucinewgame` clears the hash, history heuristic and killer moves. The same opening move sequence restores the game history.

| Input | SHA-256 |
|---|---|
| `jepa-six.exe` | `154554fe44f46fa15cddc5a4a178fded6fb629fa0cb1cc13f914eaa222920179` |
| `combined.txt` | `fbb40dd1f193f92e1d4177c7a07f4d14cec97d8ca62447bb24dc58a151f75c45` |
| `fixed6.nnue` | `e2cadd1c68f03eca13a1df2bb480dbd0d1aa47618f8a2f5590ad662fc89b9db8` |
| `flex6.nnue` | `e2cadd1c68f03eca13a1df2bb480dbd0d1aa47618f8a2f5590ad662fc89b9db8` |
| `fixed6.nnue.pred` | `35013578fd7f9c023fc17913bab17f0ece4ae6afa6c5a63b2f9bf0fc41a3eaf2` |
| `flex6.nnue.pred` | `f287288900f0c0e5e9c93a5da85e111b091b185318eea33569640c3480bcbe14` |
