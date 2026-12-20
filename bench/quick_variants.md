# JEPAfish forecast pilot

This local UCI experiment reuses the original 148,000-game weights in all modes. No training or official Arena entries were added. The two sets of games use the same 12 openings, once per color, against the original root-scoring version. The scores are from the experimental player's perspective. With only 12 opening pairs per comparison these are screening results.

| Mode | Static evaluation at the frontier | Root adjustment | 4,000 nodes W–D–L | 20 ms W–D–L | Mean ms at 4,000 nodes | Mean depth at 20 ms |
|---|---|---|---|---|---:|---:|
| foresight | Original blend | Yes | Reference | Reference | 2.46 | 6.81 |
| leaf | Blend with forecast adjustment | No | 10–4–10 | 0–0–24 | 29.55 | 3.39 |
| jepaonly | Forecast value | No | 7–5–12 | 1–0–23 | 32.70 | 3.53 |
| both | Forecast value | Yes | 5–8–11 | 0–0–24 | 33.03 | 3.46 |
| rootleaf | Blend with forecast adjustment | Yes | 6–8–10 | 0–1–23 | 29.89 | 3.55 |

Mean times use a separate, serial 40-position run with a fresh hash table for each position. Depth averages use the actual timed games. The 20 ms limit is a soft UCI budget. Six games reached the 300-ply draw cap, all in the equal-node experiment (two jepaonly and four both). The other games ended under chess rules including automatic claims at threefold repetition and 50 moves. The matches ran locally outside OpenBench. These results do not estimate Elo.

## What runs where

The original blend averages the current neural score and a deterministic material and placement score. Root and frontier adjustments use the change in neural value divided by 12, truncated toward zero and limited to ±16 centipawns. A root adjustment changes the threshold for searching each candidate and preserves immediate endings and mate scores. The horizon is selected once at the root (4, 6 or 8 plies) and held fixed throughout that move. Each forecast begins at the position being evaluated. Forecasts add no searched plies.

Frontier evaluations include stand-pat scores in quiescence and the hard ply limit. In jepaonly and both the forecast value also replaces the static score used for internal pruning tests. These two modes exclude the current-value blend and explicit material and placement score. They still depend on the original jointly trained NNUE encoder and supervised value readout. All modes retain alpha-beta search and its rules. The forecast does not directly pick moves or prune branches.

## Try the Windows build

Extract the ZIP and open a terminal in its folder. Run `./engine/jepa-variants.exe` on an AVX2/FMA machine, then enter the UCI commands below. Replace `leaf` with any mode in the table. The model and its matching predictor file must stay together.

```text
uci
setoption name Model value models/flex6.nnue
setoption name Mode value leaf
ucinewgame
position startpos
go nodes 4000
```

Wait for `bestmove` before entering `quit`. The search report lists leaf, internal and root forecast counts for the four experiments. The count excludes predictions used only for display. The UCI `eval` command returns a standalone frontier score in centipawns from the side to move.

## Reproduce from the workspace

Use the project Python environment with python-chess, requests and NumPy installed. The build script uses Zig. In the project root run

```powershell
./engine/build.ps1 -Name jepa-variants.exe
$env:JEPA_TEST_ENGINE = 'jepa-variants.exe'
./.venv/Scripts/python.exe engine/test_engine.py
./.venv/Scripts/python.exe bench/quick_variants.py --boards 40 --games 24 --nodes 4000 --jobs 6
./.venv/Scripts/python.exe bench/quick_variants.py --boards 40 --games 24 --nodes 4000 --jobs 6 --ms 20
```

The bundled games and measurements are in `runs/`. The equal-node archive records per-position telemetry and game moves. The timed archive additionally includes per-player totals for each game. Timing and timed results depend on CPU load.
