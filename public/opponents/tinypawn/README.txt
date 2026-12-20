TinyPawn v1 in JEPAfish Arena

TinyPawn by Xavier Tardy. The model architecture and training code derive
from PAWN by Deven Joshi. The upstream project is MIT licensed. Its copyright
and permission notices are in LICENSE.txt. This is an independent browser port.

Project    https://github.com/Xtardy/tinypawn
Weights    https://github.com/Xtardy/tinypawn/releases/tag/v1
C sources  https://github.com/Xtardy/tinypawn/tree/9e4adb8c1ec881101ca4e9db0854bb20cc7a9324/engine

David and Goliath use the original v1 int8 files david.bin and goliath.bin.
Only the selected model and its own WebAssembly module load. The browser
checks the published weight digest when Web Crypto is available.

Each ordinary decision uses one neural policy pass. The upstream UCI front
end chooses the highest rated legal move, avoiding repetitions when it
estimates a win probability above 60% and can choose another move. The score
comes from the value head, converted to centipawns on TinyPawn's logistic
scale from the perspective of the player to move. The depth and node count
of one are TinyPawn's UCI convention. Time settings do not change its work.
A forced move bypasses inference, so there is no new score to show.

Watch can supply a positive 31-bit openingSeed for the first six plies.
The browser UCI adapter then samples up to four legal moves from that
model's policy, preserving TinyPawn's repetition handling. Each retained
move has at least 10% of the leading move's softmax weight. The sampled
move is the PV, and the value head still scores the current position.
The worker marks these policy passes with info.openingVariation. No book
or extra network is used. Challenge and unseeded calls use the usual
highest-rated move, as do all calls after the first six plies.

The Arena standings use the native PC binaries. Floating-point differences
across builds can change a score or move. Browser games are unranked.

Rebuilding

The src folder contains the upstream C engine, a browser host (browser.c)
and an integer SIMD implementation of the two-by-two dot product in
pawn_int8.c. The engine needs WebAssembly SIMD and runs in one worker.
Use Zig 0.14.1 with the build script in the JEPAfish repository.

    python engine/build_tinypawn_web.py --zig /path/to/zig

To run the worker directly, use worker.js?model=david or
worker.js?model=goliath. Wait for ready and send a go request with id,
the full list of UCI moves and the matching FEN. The reply is bestmove
with the original id, move and info. All play is local to the browser.
