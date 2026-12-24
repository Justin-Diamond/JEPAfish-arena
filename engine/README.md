# JEPAfish

## Current Arena

JEPAfish and NNUE Benchmark share iterative deepening, alpha-beta, tactical extensions, a transposition table and the same 50/50 blend of neural and classical evaluation. Both trained on one million games.

| Player | Parameters | Activations | Concepts per side | Search window |
|---|---:|---:|---:|---|
| JEPAfish | 197,633 | 384 | 12 | ±20, ±40 or ±60 cp from depth four |
| NNUE Benchmark | 148,033 | 384 | 12 | ±40 cp from depth four |
| Tiny JEPAfish | 148,033 | 384 | 12 | Full |
| Tiny NNUE Benchmark | 148,033 | 384 | 12 | Full |
| Large NNUE Benchmark | 400,921 | 1,040 | 12 | Full |

JEPAfish’s 49,600-parameter predictor estimates four-ply change once per turn. Its search starts near the previous score and retries with full bounds on failure. Both Tiny players use the same full-window search, so their comparison isolates predictive training. The primary NNUE matches the evaluator width, score targets, training data and concept labels. The primary games measure predictive training together with live window selection. Miniature boards show searched continuations.

Run `node engine/headless.mjs --model jepafish --nodes 8000 e2e4 e7e5` or select `--model benchmark` for the matched control. The Watch workers are `engine/worker.js?model=jepafish` and `engine/worker.js?model=benchmark`. The Tiny models use `--model 384` and `--model benchmark384`. For the original four-label comparison use `--model archived201`.

Latent players omit the named concept labels. Super JEPAfish uses only the neural value at every static evaluation, retaining the live predictor. Classical Eval Benchmark uses only material and placement with a fixed ±40 cp window. Tiny Searchless JEPAfish and Oracle JEPAfish rank legal successors without searching replies. See the [Arena study](../public/JEPAfish-Study.html) for comparisons.

Public names in [arena-names.json](../arena-names.json) resolve the original OpenBench identifiers, which remain unchanged for replay and audit integrity.

## Classic JEPAfish v1

## Portable release and browser build

The [Windows release](../release/JEPAfish-v1.zip) and archived browser worker use the same evaluator, three forecast heads, foresight search and 16 MiB transposition table. The installation guide is in [PLAY-JEPAFISH.md](PLAY-JEPAFISH.md).

For an offline command-line search from the repository root, run `node engine/headless.mjs --nodes 8000 e2e4 e7e5`. The [headless setup guide](PLAY-JEPAFISH.md#run-without-a-gui) covers using WebAssembly on small devices.

Both release evaluators trained on the same one million games. [The training script](../training/million.py) exports the evaluator as `models/JEPAfish-v1.nnue` and concatenates its separately fitted 4-, 6- and 8-ply heads into `models/JEPAfish-v1.nnue.pred`. The control is `models/million-baseline.nnue`.

Run these commands from the project root after the models are available. The two packaging commands leave the research executable alone. The parity checks require an existing research build.

```powershell
.\engine\package-jepafish.ps1
.venv\Scripts\python.exe -B engine/test_jepafish_release.py
.\engine\build-web.ps1
.venv\Scripts\python.exe -B engine/test_web.py
.venv\Scripts\python.exe -B engine/test_explain.py
```

The release test compares the evaluator and the ordered heads with their training exports. It checks the ZIP contents and compares UCI search against the research engine at 8,000 nodes on 50 positions in each of two modes. The browser test needs Node.js 24 or newer, NumPy, python-chess, the portable executable and the research executable. It runs both workers with a local file adapter, checks static evaluations against independent NumPy calculations, and compares search with native UCI. The explanation test checks individual feature masks and runs both searches with forecast scoring enabled and disabled. WASM uses four-lane SIMD and separate multiply and add operations, while the Windows binary uses AVX2 and FMA. Floating point rounding and different time budgets may produce different results.

The web build uses Zig 0.14.1 targeting `wasm32-wasi` in reactor mode. It writes the module, two unchanged weight files and the chess-library license alongside [worker.js](../public/engine/worker.js). The browser and Windows release use the same JEPAfish filenames. For browser compatibility, `models/million-baseline.nnue` ships as `public/opponents/hq-baseline.nnue`. Serve both folders over HTTP or HTTPS. The workers run locally and require WebAssembly SIMD.

The Classic benchmark worker is available at `opponents/worker.js?engine=baseline`. The two Classic workers share the WASM implementation and each uses a separate 16 MiB transposition table allocated on its first search. NNUE Benchmark uses the supervised network and tuned search. It shares Classic JEPAfish’s 50/50 blend of neural and rule-based static scores. Only Classic JEPAfish loads the three prediction heads and applies the forecast adjustment to root moves.

Create a classic Worker for `engine/worker.js`. It posts `{type: "ready"}` after initialization. A request includes `type: "go"`, an `id`, a standard `fen`, think time `ms` and optionally an array of UCI `moves` from the starting board. Send the complete move history for repetition checks. The worker validates moves against the legal list, checks that the resulting position matches the FEN and limits elapsed-time requests to 20–10,000 ms. For repeatable tests, a positive integer `nodes` limit of at most one million overrides the time limit.

The reply contains `type: "bestmove"`, the request ID, a UCI `move` and `info`. The info object includes `depth`, `seldepth`, `nodes`, `nps`, `timeMs`, `pv`, `score` in centipawns or `mate` in moves and the engine’s JEPA telemetry. Score and mate favor the side to move when positive. Errors return `type: "error"`, a message and the request ID when available. To cancel an in-progress search immediately, terminate the worker.

For static analysis send `{type: "evaluate", id, fen, moves}` to either worker. The optional move history enables threefold repetition detection. The reply `{type: "evaluation", id, info}` includes `terminal`, `mode`, `current` and `blendCp`. The four current concept pairs list White and Black values for material, space, activity and king safety. The three blend values are neural, rule-based and combined scores, all in White-perspective centipawns. On nonterminal boards JEPAfish also returns `horizon`, `forecast` and `forecastValueCp`. This last value comes directly from the predicted embedding in White-perspective centipawns before blending. The forecast starts at the displayed board. The move selection adjustment uses a separate prediction after each candidate move.

## Research engine

The native engine is single-threaded for search, with a separate UCI input thread. Its input loop accepts standard chess positions. Use trusted model files and legal positions.

## Build and verify

Run from the repository root on Windows x64 with AVX2 and FMA, Python 3.12 and PowerShell.

```powershell
.\engine\build.ps1
.venv\Scripts\python.exe engine/test_engine.py
.\engine\jepa.exe
```

The build script installs a local Zig 0.14.1 C++17 toolchain in the ignored engine/.compiler folder on first use. For another platform with AVX2, try a C++17 compiler with -O3 -DNDEBUG -mavx2 -mfma -pthread. The test suite requires numpy and chess. It exercises legal move generation, mates, all modes, legal principal variations, incremental child scores, label-free move choice, forecasts and independently computed current concepts. The tests also pick up any exported models/*.nnue.

Run these UCI commands interactively after training, waiting for bestmove before quitting.

```text
uci
setoption name Model value models/jepa.nnue
setoption name Mode value plain
setoption name Hash value 16
ucinewgame
isready
position startpos moves e2e4 c7c5 g1f3 d7d6
go nodes 8000
```

A Model path is mandatory. Its predictor is loaded from the same path with .pred appended. The baseline and JEPA plain variants use the exact same search code and value readout shape. The named horizon models below require a predictor. For models with an optional predictor, copy the .nnue and any companion .add into a separate folder with no predictor to disable forecast telemetry. Preserve both filenames.

## Search and modes

Plain search uses iterative deepening, principal variation search, a direct-mapped transposition table, capture/promotion ordering, history and killer moves, late move reductions with verification and quiescence including check evasions. Depth and nodes count the tree search, including quiescence. Candidate embedding prediction is outside the node count. Compare equal-time games separately to measure its cost.

| Mode | Decision rule |
| --- | --- |
| plain | Search with the exported value head only. Use the baseline model as control and JEPA as the evaluation-only treatment. |
| heuristic | Average NNUE and a rule-based score with material, centralization, pawn advancement, king placement and rook bonuses. |
| tuned | Same 50% blend, with reverse futility pruning at depths 1–3 and reduced null-move searches from depth 3. The extra cutoffs are limited to narrow windows outside check and the principal variation, with material, draw and mate safeguards. |
| guided | Tuned search with each candidate's forecast neural value added to its root ordering priority. |
| foresight | Tuned search with a root score correction of one twelfth of the forecast change from each child, capped at ±16 cp. Search windows are translated to the child's scale. Immediate terminal moves and mate scores bypass the correction. |
| searchless | Score each legal child once with NNUE. Handle mate and draw outcomes directly. No quiescence or deeper search. |
| ordering | Add a bounded predicted value bonus to root move priorities. |
| adaptive | Adjust the usual reduction by one ply for late quiet root candidates at depth three or greater when predicted value changes by over 15 centipawns. Verify any promising reduced search. |
| surprise | Compare the prior iteration's candidate search score with predicted value. Promote candidates with larger discrepancies and cancel root late reductions for discrepancies over 35 centipawns. A fail-low yields only a lower bound on possible error. |
| full | Combine ordering, adaptive and surprise hooks. |
| latent | Pick the legal child closest by cosine similarity to the predicted root future, encoding the child from the root player's perspective. A proven mate takes priority. No learned score or concept influences selection. For an unsupervised policy, use an unsupervised encoder. Without a predictor, this mode warns and uses the current embedding as the target. |

The six forecast-assisted alpha-beta modes need a predictor file. Foresight reports the selected move's forecastDeltaCp and forecastBiasCp in White-perspective centipawns. The separate dashboard forecast starts at the current root. Search discrepancies compare different horizons and can reflect bounds or tactical changes.

## Forecast horizon

Use `setoption name Model value models/JEPAfish-v1.nnue` with `guided` or `foresight` to start from six plies and adjust by two. The selector looks at legal moves on the root board once per search. A ply is one move by one side. The rule is deterministic and changes how far the predictor looks ahead. Alpha-beta depth still follows the usual search limits.

| Root position, first matching row wins | `JEPAfish-v1.nnue` | `fixed6.nnue` | `flex.nnue` | `arena.nnue` |
| --- | --- | --- | --- | --- |
| In check, any legal promotion, or at least four legal captures | 4 | 6 | 2 | 4 |
| No legal captures | 8 | 6 | 8 | 4 |
| One to three legal captures | 6 | 6 | 4 | 4 |

The `horizon` field is the length of the forecast from its input position. The same predictor is used for the dashboard root forecast and for every candidate. A six-ply forecast after a candidate therefore ends seven plies from the root. The selector is independent of the UCI search mode named `adaptive`, which controls late move reductions.

The required `.pred` file for each flexible model contains three consecutive predictor tensors in ascending horizon order, with no header. For `JEPAfish-v1.nnue`, `large-fish.nnue` and `flex6.nnue` the file contains 4, 6 and 8 plies. For `flex.nnue` it contains 2, 4 and 8. The size is exactly 793,344 bytes. The fixed six-ply control requires one 264,448-byte predictor. The engine rejects missing or incorrectly sized files for these model names. Other filenames retain the original single four-ply predictor format.

## Weights and telemetry

All tensors are raw little-endian float32 in row-major order. The 201,481 deployed NNUE parameters comprise feature weights [768,256], bias [256], readout [9,512] and bias [9]. Friendly piece types occupy rows 0 through 383 in PNBRQK order, opponents the second half. Index a1 is 0, with ranks mirrored for the black perspective. The first-layer sums for both perspectives are updated incrementally, clipped to [0,1] and concatenated side-to-move first. The optional 66,112-parameter predictor contains [64,512], [64], [512,64] and [512] tensors. A ReLU hidden layer predicts a residual added to the input and clipped again.

Each turn ends with an info string jepa JSON payload before bestmove. Each pair in `current` and the optional `forecast` is ordered White then Black. Material is in pawn units and the other concepts are scaled to 0-100. These are neural estimates in display units. TT hits are percentages of probed main-search nodes. Predictions counts policy calls and excludes the dashboard readout. UCI scores are from the side-to-move perspective. Latent play omits centipawn scores.

The model filename determines the concept order. This order applies to both sets of pairs, the four additive weights and the first four entries in `breakdown`.

| Model basename | JSON field in all modes | Concept order |
| --- | --- | --- |
| `structural.nnue`, `structural-only.nnue`, `structural-jepa.nnue` | `"conceptSet":"structural"` | Material, Activity, King safety, Structural |
| All other models | Field omitted | Material, Space, Activity, King safety |

A higher Structural estimate indicates sounder pawn structure for that side. The end-to-end `structural-jepa.nnue` uses its ordinary value head and ignores any stray `.add` file. It reports concept estimates without an additive breakdown.

In the research build, `tuned`, `guided` and `foresight` report `blendCp` as three White-perspective integer centipawn scores for the current board. The order is NNUE, rule-based, then their average truncated toward zero. The average equals the root static evaluation. Search and any candidate-specific forecast bias are separate. The standalone build omits this field.

## Forecast board projection

The research executable accepts `project` after a model and position are set. The standalone arena build excludes this extension.

```text
setoption name Model value models/arena.nnue
position startpos moves e2e4
project
```

The command prints one line beginning with `projection ` followed by JSON. It returns `projection null` without a predictor, at game over or when no continuation reaches the selected horizon. Otherwise `moves` contains exactly `horizon` legal UCI moves from the source board. The `forecast` and `horizon` match the ordinary root forecast. The projection is a visualization of the embedding and can differ from the principal variation. It uses only the source position, its history and the loaded weights. It leaves the position and normal search state unchanged.

To inspect the forecast used by `guided` or `foresight` for a particular root move, pass one legal UCI move, for example `project c7c5` after the position above. The engine selects the horizon on the original board before the candidate. First play the returned `candidate` on the root board, then apply the entries in `moves`. This gives `horizon + 1` plies in all. Illegal and immediately terminal candidates return `projection null`.

The candidate forecast uses the same incremental accumulator as search. Its source is the board after the candidate, encoded for the player about to reply. The `forecast` pairs remain ordered White then Black. Two extra integer centipawn fields use the **candidate mover's** perspective. The field `expectedCp` is the neural value of the forecast embedding. The field `deltaCp` is the change from the neural value immediately after the candidate. For the chosen move in `foresight`, multiply `deltaCp` by +1 for a White move or −1 for a Black move to recover the White-perspective `forecastDeltaCp` in the search report.

The decoder keeps up to 32 candidate lines after each intermediate ply. It ranks legal continuations by mean squared distance to the same prediction, encoding every position from the perspective of the side to move at the forecast source. The reported `mse` compares the selected final board to the target over 512 embedding components. The `copyMse` baseline compares the unchanged source to that target. A reversible sequence can return to the original piece placement and tie the baseline. A higher error is also possible because the beam explores a limited set of legal lines. The `candidates` count includes every scored extension across all plies, including transpositions.

## Additive static evaluation

Use `Model models/residual.nnue` with `Mode plain` to report the five contributions. The companion `models/residual.nnue.add` contains four little-endian float32 weights in pawn units per normalized concept unit. The engine requires an appended `.add` file for `residual.nnue`, `concepts.nnue`, `structural.nnue` and `structural-only.nnue`. The two ablations `concepts.nnue` and `structural-only.nnue` export a zero residual head. Except for `structural-jepa.nnue`, other filenames opt into additive evaluation when the corresponding `.add` exists. An absent required file or a malformed loaded sidecar clears the model and produces a UCI error.

For these models, output zero in the weight file is the learned residual. The static value in pawns is

```text
residual + sum(weight[k] * (own[k] - opponent[k]))
```

The differences use raw linear outputs before display rounding or clipping. At load time the engine folds the weighted differences into the value head, so search still evaluates a single dot product at each leaf. At the root it retains and evaluates the original residual for reporting.

In plain mode the telemetry field `breakdown` lists signed White-perspective centipawns for the four concepts in the order above followed by the residual. Their sum equals `staticCp` exactly. Rounding differences go to terms with the largest fractional errors. If a pathological evaluation hits the ±200-pawn search cap, the residual absorbs any excess. The separate UCI search score includes tactical calculation and can differ from this static total. The residual measures the learned correction and carries no guaranteed semantic interpretation.

## Dependencies

Move generation, board state and UCI move notation use [Disservin/chess-library](https://github.com/Disservin/chess-library/tree/e6ef6b7a54a38534864f4cdafe8354162cd3e23e), pinned at e6ef6b7a54a38534864f4cdafe8354162cd3e23e. The unchanged header and MIT license are in vendor/.
