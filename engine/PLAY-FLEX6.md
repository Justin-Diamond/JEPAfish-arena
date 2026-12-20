# HQ-JEPA Flex6

This is an experimental UCI chess engine for Windows x64 CPUs with AVX2 and FMA. Its playing strength is still being tested.

## Play

1. Extract the ZIP into its own folder. Keep `flex6.nnue` and `flex6.nnue.pred` beside `HQ-JEPA-Flex6.exe`. Both files are required.
2. Add the executable as a UCI engine in your chess GUI. The engine loads the included weights automatically. It runs locally on one CPU thread and defaults to a 16 MiB hash table.
3. Leave **Mode** set to **foresight** for the tournament configuration. It uses the predicted change in value to adjust move scores. Select **guided** to use the forecast for move ordering.

## What the forecast does

JEPA predicts a future representation of the position. Before searching, the engine selects a forecast distance from the current board and uses it for every candidate move. One ply is one move by one player.

| Current position, first matching rule wins | Forecast |
| --- | --- |
| In check, any legal promotion, or at least four legal captures | 4 plies |
| No legal captures | 8 plies |
| All other positions | 6 plies |

For each candidate the forecast starts **after** that move. A six-ply forecast therefore reaches seven plies from the original board. Alpha-beta search uses its own depth and time limits.

**Guided** uses the predicted neural value to decide which moves to search first. **Foresight** adjusts the root score by one twelfth of the predicted change in neural value, capped at 16 centipawns in either direction. Both search modes average a neural value with rule-based evaluation at ordinary leaf positions.

## Reading the UCI log

The `info string jepa` line reports the selected `horizon` and a separate forecast from the current board. The `current` and `forecast` arrays contain White and Black pairs in material, space, activity and king safety order. These are neural estimates. Material uses pawn units and the other concepts use a 0 to 100 scale. The four estimates help explain the position and do not add up to the score.

In foresight mode, `forecastDeltaCp` reports the predicted change after the chosen candidate, and `forecastBiasCp` reports the score adjustment. Both use a White perspective.

Board representation and move generation use Disservin's chess-library. Its MIT license is included in `chess-library-LICENSE.txt`.
