# How small is Heuristic JEPA?

**Heuristic JEPA needs 805,924 bytes of model weights to play and 1,070,372 bytes with its live forecast.** The evaluator and predictor together have about one third as many parameters as TinyPawn David and take 12% more space on disk because our weights are 32-bit floats. Stockfish 19's serialized network is about 92 times the size of those two weight files.

## Portable Windows engine

The [research build script](engine/package.ps1) produced a 1.346 MiB archive. Extracting all five files takes 1.974 MiB of file content. The package runs in a UCI chess GUI without Python or the research dashboard.

| Contents | Bytes | MiB |
|---|---:|---:|
| Evaluator weights alone, `arena.nnue` | 805,924 | 0.769 |
| Evaluator plus predictor weights | 1,070,372 | 1.021 |
| Windows executable alone, `HQ-JEPA.exe` | 996,352 | 0.950 |
| Executable plus evaluator for tuned play | 1,802,276 | 1.719 |
| Executable plus both weight files | 2,066,724 | 1.971 |
| Complete uncompressed folder, including README and license | 2,070,102 | 1.974 |
| Compressed ZIP | 1,411,227 | 1.346 |

These rows overlap. The 264,448-byte predictor supplies tuned mode's live forecast and is required for guided and foresight move selection. The [depth 2–12 study](DEEP.md) measured a 22.66 MiB peak working set for the running engine, including a 16 MiB transposition table.

## Model files

These figures count deployed weights and biases, including any stored zeros. They exclude the engine executable, opening books, search tables, training states and the dashboard. MiB means 1,048,576 bytes. The rows with and without a forecast describe alternative deployments of the same evaluator.

| Model | Architecture | Parameters | File bytes | MiB |
|---|---|---:|---:|---:|
| Baseline NNUE or Heuristic JEPA evaluator only | Shared 768 → 256, two views → 9 outputs, FP32 | 201,481 | 805,924 | 0.769 |
| Heuristic JEPA with forecast | Evaluator plus 512 → 64 → 512 predictor, FP32 | 267,593 | 1,070,372 | 1.021 |
| Structural JEPA trained end to end, with forecast | Same shapes, new concept targets | 267,593 | 1,070,372 | 1.021 |
| Original or structural additive evaluator only | Four additional FP32 coefficients | 201,485 | 805,940 | 0.769 |
| Either additive evaluator with forecast | Includes the coefficients and predictor | 267,597 | 1,070,388 | 1.021 |
| [RukChess NNUE2](https://github.com/Ilya-Ruk/RukChess#architecture-of-efficiently-updatable-neural-network-nnue) | Shared 768 → 512, two views → 1 output | 394,753 | 1,579,024 | 1.506 |
| [TinyPawn David v1](https://github.com/Xtardy/tinypawn/releases/tag/v1) | 8 transformer blocks, width 96, 4 heads, int8 deployment | 880,538 | 955,504 | 0.911 |
| [TinyPawn Goliath v1](https://github.com/Xtardy/tinypawn/releases/tag/v1) | 16 transformer blocks, width 192, 6 heads, int8 deployment | 6,172,410 | 6,389,488 | 6.093 |
| [Arasan 26.1](https://github.com/jdart1/arasan-chess/releases/tag/v26.1) | 9 king buckets, width 1,792, 8 output stacks, mixed integers | 12,622,216 | 25,024,576 | 23.865 |
| [Stockfish 19](https://github.com/official-stockfish/Stockfish/releases/tag/sf_19) | 86,896 sparse features, width 1,024, 8 output stacks, mixed integers | 89,957,768 | 98,511,183 | 93.948 |

## What one move costs

In the [HQ tuned benchmark](OPTIMIZATION.md), the optimized heuristic evaluator searched 2.23 million nodes per second against 1.51 million before the implementation changes, with matching results on the fixed-node parity suite. Tuned search reached 2.14 million nodes per second with the same reference weights. The deployed engine peaked at 22.63 MiB in the [depth study](DEPTH.md). The optimized engine keeps two extra phase scores per accumulator and a 6 KiB piece-square table, all outside the learned weights.

**Heuristic JEPA** uses the same learned evaluator for standard alpha-beta search and for the dashboard. The shared encoder has 768 × 256 + 256 = 196,864 parameters. One scalar evaluation and eight concept readouts add 9 × 513 = 4,617. The optional forecast adds 512 × 64 + 64 + 64 × 512 + 512 = 66,112. The hand-written chess evaluation adds no neural parameters. The original, refined, joint, multi-horizon, unsupervised-probe and end-to-end structural models all use these deployment shapes. The four-concept controls retain a zeroed residual row, so their files occupy the same space as the learned-residual variants. [Network code](engine/nnue.hpp) · [Training code](training/train.py) · [Residual fit](training/residual.py)

| Operation | Approximate scalar arithmetic in the FP32 engine |
|---|---|
| Incremental update after a quiet move | 1,024 additions or subtractions across both perspectives |
| Ordinary capture | 1,536 additions or subtractions |
| One neural static value | Clip 512 values and perform one 512-element dot product plus bias |
| Heuristic blend | Add the deterministic chess evaluation and average the two scores |
| Live concept readouts | 8 × 512 multiply-accumulates per current or forecast board |
| Four-ply latent forecast | 65,536 multiply-accumulates, plus biases, activations and the residual connection |

In heuristic mode, the predictor runs for the live report at the end of a search. The move-ordering and adaptive modes can also forecast once per legal root move. An additive model folds the four weighted differences into the value row at load time, keeping one dot product for a neural static score. An 8,000-node budget does not imply 8,000 evaluations. Repetitions, table hits, cutoffs and other search decisions change that count. These operation counts omit move generation, memory traffic, branch costs and search bookkeeping. [Search implementation](engine/search.hpp)

**TinyPawn** computes move scores directly in one transformer pass over 64 squares. The author estimates roughly 55 million multiply-adds per move for David and 404 million for Goliath. Its reported workspace is 36.6 KB and 72.7 KB respectively, with weights stored separately. A complete alpha-beta move may evaluate thousands of positions, so parameter ratios alone cannot establish speed, energy usage or strength. [TinyPawn measurements](https://github.com/Xtardy/tinypawn#numbers)

**Memory during play** includes a configurable 16 MiB transposition table per engine by default. The original FP32 implementation also reserves 93 two-sided accumulators, 186 KiB total. Just the default table, accumulators and full Heuristic JEPA weights add up to about 17.20 MiB before other search arrays, code and runtime overhead. Two opponents each have their own search table. The UCI Hash option permits a smaller table, which can affect search performance. [UCI settings](engine/main.cpp) · [Search data](engine/search.hpp)

## How the external counts were checked

- **TinyPawn.** The two float archives in the [v1 release](https://github.com/Xtardy/tinypawn/releases/tag/v1) contain a `manifest.json` each. The sums of tensor element counts match their `total_floats` fields. The [asset metadata](https://api.github.com/repos/Xtardy/tinypawn/releases/tags/v1) supplies the sizes of `david.bin` and `goliath.bin`. The [exporter](https://github.com/Xtardy/tinypawn/blob/main/tools/tinypawn_blob.py) includes scales, vectors and a header in addition to the quantized matrices.
- **RukChess.** The [published file format](https://github.com/Ilya-Ruk/RukChess#architecture-of-efficiently-updatable-neural-network-nnue) holds 768 × 512 + 512 + 1,024 + 1 floats and a 12-byte header. The [loader](https://github.com/Ilya-Ruk/RukChess/blob/master/NNUE2.cpp) converts the weights to integers for inference.
- **Arasan.** The [dimensions](https://github.com/jdart1/arasan-chess/blob/v26.1/src/nnue/nnparams.h) and [layer definitions](https://github.com/jdart1/arasan-chess/blob/v26.1/src/nnue/network.h) give (768 × 9 + 1) × 1,792 + 8 × (1,793 × 16 + 17 × 32 + 33) parameter slots. File size is from `arasanv8-20261005.nnue` in the [26.1 Windows distribution](https://github.com/jdart1/arasan-chess/releases/tag/v26.1).
- **Stockfish 19.** The [tagged default network](https://github.com/official-stockfish/Stockfish/blob/sf_19/src/evaluate.h) is [nn-1a298aa575a0.nnue](https://github.com/official-stockfish/networks/blob/master/nn-1a298aa575a0.nnue). The exact serialized size comes from the [network file metadata](https://api.github.com/repos/official-stockfish/networks/contents/nn-1a298aa575a0.nnue). The input dimensions sum to 86,896 from [22,528 king-relative piece features](https://github.com/official-stockfish/Stockfish/blob/sf_19/src/nnue/features/half_ka_v2_hm.h), [59,808 threat features](https://github.com/official-stockfish/Stockfish/blob/sf_19/src/nnue/features/full_threats.h) and [4,560 pawn pairs](https://github.com/official-stockfish/Stockfish/blob/sf_19/src/nnue/features/pp_3wide.h).

Stockfish's [feature transformer](https://github.com/official-stockfish/Stockfish/blob/sf_19/src/nnue/nnue_feature_transformer.h) stores 86,896 × (1,024 + 8) + 1,024 scalar parameters. Each of the eight [output stacks](https://github.com/official-stockfish/Stockfish/blob/sf_19/src/nnue/nnue_architecture.h) adds 1,025 × 32 + 65 × 32 + 129 = 35,009. [One stack is selected by piece count](https://github.com/official-stockfish/Stockfish/blob/sf_19/src/nnue/network.cpp). Its three affine layers have at most 34,944 weight products before sparsity savings. The decoded scalar payload is approximately 109.78 MiB using the [integer types](https://github.com/official-stockfish/Stockfish/blob/sf_19/src/nnue/nnue_common.h) and [affine layer layout](https://github.com/official-stockfish/Stockfish/blob/sf_19/src/nnue/layers/affine_transform.h). This excludes alignment, engine state and search memory. Some tensors are encoded with variable-length integers on disk.

For playing strength, use the time controls and opponents in the [external match report](STRENGTH.md). A fitted rating against limited-strength Stockfish depends on the chosen levels, hardware and clock. TinyPawn's author illustrates how selecting a different subset of levels changes the fitted rating on the same games. [TinyPawn match protocol](https://github.com/Xtardy/tinypawn#against-stockfish)
