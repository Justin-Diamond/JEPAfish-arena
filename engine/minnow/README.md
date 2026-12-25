# JEPAminnow and NNUE Minnow Benchmark

JEPAfish by Justin Diamond. See the repository LICENSE and engine/vendor/LICENSE.

JEPAminnow is the original GJF9.3 latent 20K evaluator, seed 42. NNUEminnow is the score-only control. Both use the same fixed Guppy search, a shared 768 × 12 piece-square table, 12 biases and a 24-to-1 linear readout with bias. No heuristic labels, forecast head or classical blend are used during play. Both trained on position scores. JEPAminnow also learned to predict the embedding four plies ahead during training. The 9,253 parameters describe the evaluator, excluding search and training-only components. Each checkpoint contains 37,012 bytes of float32 parameters and 800 bytes of unused padding.

## Play

On Linux x86-64 with AVX2, BMI2 and FMA, unzip public/minnow/Minnow-Linux.zip and add either executable to a UCI GUI. The single-engine download is JEPAminnow-Linux.zip. Each released executable is 179,000 bytes uncompressed with search and weights embedded. It uses standard system libraries including libstdc++. No separate network is required. To rebuild from source run `python3 engine/minnow/build.py` from the checkout with g++ installed. The build checks both weights against their original SHA-256 digests. The resulting binaries are runs/minnow/JEPAminnow and runs/minnow/NNUEminnow. Run `python3 engine/minnow/package.py` to strip symbols and package both downloads. Sizes vary with the toolchain. The raw files require the width-12 loader.

## Supplemental event

List the 35 pairings with `python bench/minnow.py`. Running a pairing with `--match INDEX` requires the corresponding local UCI engines and assets in .rivals, using bench/field.json and bench/ltc_rivals_extra.py. Supply platform-compatible UCI wrappers when needed. The event used Linux x86-64, native Minnow binaries, the official native Stockfish 19 build for both settings, Wine for the other Windows engines, native TinyPawn and ChessDux builds, and CPU policy adapters. The re-exported LeWM-Chess ONNX file differed in hash from the original export and passed the 103-position parity check. Hardware and time management can affect results.

Only the two Minnows receive new ratings. Each plays the other and the same 17 external entries from public/arena384/rated-field.json. The seed-701 final50 book is color reversed, 60 s + 0.6 s per move, one thread, 16 MiB hash where supported, 250 ms clock tolerance, no score adjudication, 300-ply limit. PGN event numbers are local identifiers. No records are uploaded to OpenBench.

To audit, use Python 3.12 with python-chess and NumPy 2. From the root run `python bench/minnow_results.py --archive` to verify the released PGNs and reproduce the JSON without needing opponents. Omit --archive when publishing a newly completed run from runs/minnow/event/games. Run `python -m unittest discover -s bench -p test_minnow.py`. The isolated variant fit reuses all 136 external pairings in public/study-data/clock-pairs.json alongside the 35 new matches. It uses the same centered Bradley–Terry solver, one virtual draw per player, and the same five CCI E1 LTC references as bench/publish_clocks.py. Each of 5,000 joint opening resamples refits all 19 players and recomputes the CCI offset. The fixed field values in results.json are for leaderboard display and compatibility checks only. Intervals omit CCI and hardware uncertainty. The publication script only writes public/minnow.

## Browser play

Use `?play=1&opponent=minnow` or select JEPAminnow in Play or Watch. The browser loads the same 37,812-byte all-latent checkpoint and a separate WebAssembly build of the Guppy search. Position scores and JEPA prediction were used in training, without heuristic supervision. The CCI-aligned rating was measured on native CPUs. Browser speed varies by device.

With Zig 0.14.1 on PATH, run `python engine/minnow/build_web.py` to rebuild the WASM module. Set ZIG to an absolute compiler path if needed.

## JEPAguppy

JEPAguppy is the labeled 10,000-game member of the same 9,253-parameter family. All 12 units per perspective receive concept targets on both sides of the comparison. Only JEPAguppy uses a predictive loss and a feature variance penalty in training. The two controls and their JEPA counterparts all run the same search. The embedded weights distinguish the engines.

Run `python engine/minnow/build_guppy.py` for the native pair. Replay both sides with `?watch=1&white=guppy&opponent=nnue-guppy`. Verify all 3,500 PGNs and the CCI-aligned fit with `python bench/minnow_results.py --guppy --archive`. The archived event IDs start at 96000. The Minnow and Guppy matches are separate. Each pair shares 13,600 external games with the flagship analysis.

## Arena replay analysis

The original 60+0.6 PGNs preserve the played moves, scores, depth, selective depth and node counts. They omit the principal variations. The extra files in this release hold separate analysis and leave the games and ratings unchanged.

For the original searches, start a fresh native JEPAminnow or JEPAguppy process per game, set the hash to 16 MiB and issue `ucinewgame`. Replay the moves from the standard start. On each of the engine’s turns with a search report, pass the history up to that position and issue `go nodes N` with that report’s node count. Keep the engine alive between turns to preserve its transposition table and search history. Book moves enter the history without a search. The engine receives no future moves. The actual move is used to verify the resulting line.

* **Reconstructed** means the search agreed on the first move, score, depth, selective depth and node count. Each continuation is checked for legal moves. Later moves in the original search line were never logged and cannot be verified independently.
* **Recomputed** identifies separate analysis of positions without a matched report. This includes book positions. The offline fallback uses up to six plies or 12,000 nodes and revisits short lines in a separate pass with up to 60,000 nodes. If the preceding variation starts with the played move, Arena can show its remaining moves. Otherwise the browser can analyze the current position with the same WebAssembly engine as Play.

Each gzip JSON file `public/{minnow,guppy}/search-{0,1,2}.bin` holds six matches keyed by event and game number. For side 0 (White) or 1 (Black), entry i starts at ply 2i + side. Each line contains completed depth, node count and UCI moves. The corresponding character of `matched` is 1 for a reconstructed search and 0 for separate analysis.

### Reproduction

On Linux with GCC, AVX2 and Python 3.12 with python-chess, run these commands at the repository root. The full searches take many CPU hours. The final command caches one JSON file per game in the directory supplied. Omit `--calculate` to verify and pack an existing complete set of logs.

```sh
python engine/minnow/build.py
python engine/minnow/build_guppy.py
python engine/minnow/replay.py
python engine/minnow/reconstruct.py runs/reconstructed --calculate --jobs 4
```
