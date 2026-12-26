# JEPAguppy

A UCI chess engine by Justin Diamond in the [JEPAfish family](https://github.com/Justin-Diamond/JEPAfish).

JEPAguppy uses 9,253 evaluator parameters trained on 10,000 games. All 12 neurons per side track named chess concepts. The Linux executable includes search and the trained evaluator. No separate network file is required.

## Install

Use Linux x86-64 with AVX2, BMI2, FMA and libstdc++. Extract the ZIP and add `JEPAguppy` as a UCI engine in your chess GUI. If your file manager dropped the executable permission, run `chmod +x JEPAguppy` in the extracted folder.

To test from a terminal, run `./JEPAguppy`. Enter `uci` and wait for `uciok`. Enter `isready` and wait for `readyok`. Then enter these commands one line at a time.

```text
ucinewgame
position startpos
go nodes 8000
```

Wait for `bestmove` before entering `quit`.

## Source and licenses

The [Arena source tree](https://github.com/Justin-Diamond/JEPAfish-arena/tree/main/engine/minnow) contains the search and build scripts. From the Arena repository root, run `python3 engine/minnow/build_guppy.py` with g++ installed, then `python3 engine/minnow/package_guppy.py`.

See LICENSE and engine/vendor/LICENSE in this package.
