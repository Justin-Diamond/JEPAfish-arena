<img src="JEPAfish-v1.png" alt="JEPAfish" width="84">

# JEPAfish v1

JEPAfish is an experimental UCI chess engine for Windows x64 CPUs with AVX2 and FMA. Its evaluator trained on one million games. It runs locally on one search thread and defaults to a 16 MiB hash table.

## Play

1. Extract the ZIP to its own folder. Keep `JEPAfish-v1.nnue` and `JEPAfish-v1.nnue.pred` beside `JEPAfish-v1.exe`. Both files are required.
2. In your chess GUI, add `JEPAfish-v1.exe` as a UCI engine. It appears as **JEPAfish v1** and loads its weights automatically.
3. Leave **Mode** on **foresight** to use the tournament configuration. Choose **guided** to try using forecasts for move ordering.

## Run without a GUI

The [Arena repository](https://github.com/Justin-Diamond/JEPAfish-arena) includes a command-line version that uses the Arena’s WebAssembly engine. It runs offline with Node.js 24 or newer and WebAssembly SIMD. No GPU, npm packages, browser or compiler are needed. From the repository root, try these commands.

```sh
node engine/headless.mjs
node engine/headless.mjs --nodes 8000 e2e4 e7e5
node engine/headless.mjs --ms 500 f2f3 e7e5 g2g4
node engine/headless.mjs --evaluate --fen "4k3/P7/8/8/8/8/8/4K3 w - - 0 1"
node engine/headless.mjs --explain e2e4 e7e5
```

Each command analyzes one position and prints JSON. The third should find checkmate with `d8h4`. Pass the full move history in UCI coordinates for repetition detection. A quoted FEN alone has no earlier history. Search returns the chosen move, principal variation, depth, nodes and score from the side to move. The default limit is 8,000 nodes. Use `--evaluate` for the static White-perspective score and concepts without running search. Terminal positions have no forecast.

Use `--explain` to run two 8,000-node searches of the same board. Both use the JEPA-trained evaluator. Only the first applies the forecast correction to candidate moves. The piece list also shows how masking each piece’s input changes the current and predicted neural values. These sensitivities can overlap and do not sum to the score.

For a small headless setup, the [Raspberry Pi Zero 2 W](https://www.raspberrypi.com/products/raspberry-pi-zero-2-w/) has a 64-bit ARM CPU and 512 MB of RAM. It is a **proposed hardware target**. We tested the wrapper on Windows x64. We have yet to measure performance on a physical Pi. Use a current 64-bit Raspberry Pi OS Lite image and the [Linux ARM64 version of Node.js](https://nodejs.org/en/download). For a minimal copy, preserve the paths `engine/headless.mjs`, `public/engine/` and `LICENSE` from the repository. The Windows ZIP contains the native Windows engine only.

## How forecasts affect play

The evaluator combines a neural position score with a rule-based evaluation in equal parts. A joint embedding predictive architecture (JEPA) predicts how a position may develop. Before searching, the engine selects a forecast distance using the current board. It applies the first matching rule to every candidate move.

| Current board | Forecast after each candidate |
| --- | --- |
| In check, any legal promotion, or at least four legal captures | 4 plies |
| No legal captures | 8 plies |
| All other positions | 6 plies |

One ply is one move by one player. A six-ply forecast after a candidate therefore reaches seven plies from the current position. Alpha-beta search uses its own depth and time limits.

**Foresight** adjusts each candidate’s root score by one twelfth of the predicted change in neural value, capped at 16 centipawns in either direction. Immediate terminal positions and mate scores bypass this adjustment. **Guided** uses predicted neural values to order the moves searched at the root.

## Read the UCI log

The `info string jepa` line reports the selected `horizon` and a separate forecast from the current board. The `current` and `forecast` arrays show White and Black pairs in material, space, activity and king safety order. These are neural estimates. Material uses pawn units and the other concepts use a 0 to 100 scale. The four estimates help explain the position and do not add up to the score.

In foresight mode, `forecastDeltaCp` reports the predicted change after the chosen move. The `forecastBiasCp` field reports the adjustment applied to its score. Positive values favor White.

Board representation and move generation use Disservin’s chess-library. See the included `chess-library-LICENSE.txt` for its MIT license.
