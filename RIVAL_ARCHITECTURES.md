# Neural models and deployment sizes of the Windows opponents

The smallest neural opponent here is **TinyPawn David** at 1,187,952 bytes for its executable and weights together. **Smallbrain 7** has fewer parameters but a larger executable. Its 789,508-byte network is already inside the executable. **Stockfish 19** ships a single embedded network in this release.

[Machine-readable inventory](bench/rival_architectures.json) includes each executable path, the exact files included in the deployment total, their SHA-256 digests, parameter arithmetic and upstream references. The inventory covers native Windows UCI opponents. [ChessJEPA Difference](JEPA_RIVALS.md) uses a separate GPU adapter for the published demo. The [LeWM-Chess supplement](bench/lewm/) documents the additional vision policy separately from the 18-player ladder.

## Installed file sizes

Every size below is in bytes. Deployed size counts the selected executable once, plus external model files and any engine-specific DLL required by this build. Shared operating-system and Microsoft runtime components, archives, optional books, tablebases, documentation, training files and RAM are excluded. Embedded weight bytes are already included in the executable column.

| Opponent and upstream release | Neural parameters | Weight bytes | EXE bytes | Deployed bytes | Model storage |
| --- | ---: | ---: | ---: | ---: | --- |
| [Weiss 2](https://github.com/TerjeKir/weiss/releases/tag/v2.0) | 0 | 0 | 450,783 | 450,783 | None |
| [TinyPawn David](https://github.com/Xtardy/tinypawn/releases/tag/v1) | 880,538 | 955,504 | 232,448 | 1,187,952 | david.bin |
| [Smallbrain 7](https://github.com/Disservin/Smallbrain/releases/tag/7.0.0) | 394,753 | 789,508 | 6,302,063 | 6,302,063 | nn-dfb6dafd17fab88-380.nnue (embedded) |
| [TinyPawn Goliath](https://github.com/Xtardy/tinypawn/releases/tag/v1) | 6,172,410 | 6,389,488 | 222,208 | 6,611,696 | goliath.bin |
| [Koivisto 9](https://github.com/Luecx/Koivisto/releases/tag/v9.0) | 6,292,993 | 12,585,988 | 15,685,147 | 15,685,147 | networks/default.net (embedded) |
| [RubiChess 20240817](https://github.com/Matthies/RubiChess/releases/tag/20240817) | 23,389,320 | 21,233,797 | 993,792 | 22,227,589 | nn-bc638d5ec9-20240730.nnue |
| [Arasan 26.1](https://github.com/jdart1/arasan-chess/releases/tag/v26.1) | 12,622,216 | 25,024,576 | 1,228,288 | 26,252,864 | arasanv8-20261005.nnue |
| [Berserk 14](https://github.com/jhonnold/berserk/releases/tag/14) | 12,617,297 | 25,201,924 | 26,567,470 | 26,567,470 | berserk-9b84c340af7e.nn (embedded) |
| [Lc0 0.32.1](https://github.com/LeelaChessZero/lc0/releases/tag/v0.32.1) | 10,889,588 | 18,648,209 | 2,196,992 | 40,446,481 | 791556.pb.gz |
| [Stockfish 16](https://github.com/official-stockfish/Stockfish/releases/tag/sf_16) | 34,989,704 | 40,119,326 | 41,409,024 | 41,409,024 | nn-5af11540bbfe.nnue (embedded) |
| [PlentyChess 8](https://github.com/Yoshie2000/PlentyChess/releases/tag/b-v8.0.0) | 47,185,416 | 53,111,616 | 53,943,296 | 53,943,296 | 0178r.bin → processed.bin (embedded) |
| [Stormphrax 8](https://github.com/Ciekce/Stormphrax/releases/tag/v8.0.0) | 48,603,016 | 55,914,848 | 56,961,536 | 56,961,536 | undertown.nnue (embedded) |
| [Reckless 0.9.0](https://github.com/codedeliveryservice/Reckless/releases/tag/v0.9.0) | 57,353,608 | 63,266,880 | 64,664,576 | 64,664,576 | v54-5478683c.nnue (embedded) |
| [Stockfish 19](https://github.com/official-stockfish/Stockfish/releases/tag/sf_19) | 89,957,768 | 98,511,183 | 103,046,300 | 103,046,300 | nn-1a298aa575a0.nnue (embedded) |

For **Lc0**, deployment includes 19,601,280 bytes for `dnnl.dll`. Including both optional mimalloc DLLs from its release would add 176,128 bytes. The dependency check used the import tables of the local executable and its DNNL library. For **Arasan**, **RubiChess** and both **TinyPawn** builds, the deployment is the executable plus one external model. Other rows use just their executable.

## How the parameters were counted

The counts include the learned scalar slots in the deployed architecture, including biases, auxiliary heads, all output stacks and any stored zeros. Shared layers count once even when evaluated for both sides. Extra alignment slots, compression metadata, fixed chess constants and running normalization statistics are excluded. The model-byte column uses the actual serialized representation, which can include headers, scales and alignment. None of these quantities measures playing strength or computational cost per move.

In the NNUE formulas, a term such as `(768 + 1) × 512` includes a bias per output. The eight additional values per input feature in Stockfish and RubiChess are the piece-square table outputs. The weights for all eight material-dependent stacks count toward deployment even when search evaluates only one stack for a given position.

### Weiss 2

Classical tapered evaluation. The evaluator combines rule-based terms with game-phase interpolation. Its tuned chess constants are excluded from neural counts. [Evaluation](https://github.com/TerjeKir/weiss/blob/v2.0/src/evaluate.c) · [Evaluation terms](https://github.com/TerjeKir/weiss/blob/v2.0/src/evaluate.h)

0 neural parameters.

### TinyPawn David

Policy transformer, eight blocks, width 96, four heads. Locally built Windows UCI adapter with the upstream v1 int8 blob beside it. The manifest counts the underlying model. Export scales and the blob header contribute bytes. [PC source](https://github.com/Xtardy/tinypawn/tree/9e4adb8c1ec881101ca4e9db0854bb20cc7a9324) · [Blob exporter](https://github.com/Xtardy/tinypawn/blob/9e4adb8c1ec881101ca4e9db0854bb20cc7a9324/tools/tinypawn_blob.py)

Sum of v1 David tensor shape products = 880,538.

### Smallbrain 7

NNUE, 768 → 512 shared, 1,024 → 1. The tagged default network occurs byte for byte in the executable. Its weights and hidden biases use 16 bits and the output bias uses 32 bits. [Dimensions](https://github.com/Disservin/Smallbrain/blob/7.0.0/src/nnue.h) · [Weight loader](https://github.com/Disservin/Smallbrain/blob/7.0.0/src/nnue.cpp) · [Tagged network](https://github.com/Disservin/Smallbrain/blob/7.0.0/src/nn-dfb6dafd17fab88-380.nnue)

769 × 512 + 1,025 = **394,753**.

#### Why a small network can play strong chess

Smallbrain 7 spends its network budget on current evaluation. The two views of the board share a 768-by-512 input matrix. When a piece moves, the engine subtracts the old square's row and adds the new one. Most weights use two bytes. A linear output combines the two 512-unit views after rectification. The evaluation adjusts the result for the halfmove clock and clips scores near mate. [Accumulator and output](https://github.com/Disservin/Smallbrain/blob/7.0.0/src/nnue.cpp) · [Evaluation](https://github.com/Disservin/Smallbrain/blob/7.0.0/src/evaluation.cpp)

The author reports over a billion generated training positions, including positions from depth-7 and depth-9 searches and 150 million Double Fischer Random positions. JEPAfish's initial million-game run supplied 54,759,348 eligible training positions. These counts describe different data-generation and selection procedures. [Smallbrain 7 training notes](https://github.com/Disservin/Smallbrain/blob/7.0.0/README.md) · [JEPAfish run](models/million-jepa.json)

In the [100 official games](https://justin-diamond.github.io/JEPAfish/?games=285), Smallbrain won 91, drew six and lost three. Each engine received a requested 20 ms per move. Per-turn means below exclude opening-book moves.

| Engine | Reported depth | Nodes | Engine time | Wall time | Sampled game ACPL |
|---|---:|---:|---:|---:|---:|
| Smallbrain 7 | 13.36 | 16,000 | 12.95 ms | 24.19 ms | 18.63 |
| JEPAfish | 6.78 | 21,529 | 12.98 ms | 15.95 ms | 23.22 |

Smallbrain uses history-based ordering, static exchange tests, late-move reductions, singular extensions and aspiration windows. It reached greater reported depth on fewer nodes. Different engines count depth and nodes differently, and wall time includes communication. The results are consistent with effective selective search. They cannot isolate how much strength came from search, training data or the wider evaluator. [Smallbrain search](https://github.com/Disservin/Smallbrain/blob/7.0.0/src/search.cpp) · [Tournament snapshot](championship.json)

The JEPAfish evaluator and Benchmark NNUE each use 256 units per perspective and 201,481 evaluation parameters. Both train on four two-sided concept targets. For ordinary static evaluation both average their learned scalar with a fixed score for material and piece placement. These concept outputs have no separate additive weights in that formula. JEPAfish also stores three 66,112-parameter predictors and applies a bounded forecast adjustment to legal root moves. The benchmark has no predictor. [Scoring and search](engine/search.hpp) · [Piece-square rules](engine/nnue.hpp)

### TinyPawn Goliath

Policy transformer, 16 blocks, width 192, six heads. Locally built Windows UCI adapter with the upstream v1 int8 blob beside it. Parameter count checked against every tensor in the float export manifest. [PC source](https://github.com/Xtardy/tinypawn/tree/9e4adb8c1ec881101ca4e9db0854bb20cc7a9324) · [Blob exporter](https://github.com/Xtardy/tinypawn/blob/9e4adb8c1ec881101ca4e9db0854bb20cc7a9324/tools/tinypawn_blob.py)

Sum of v1 Goliath tensor shape products = 6,172,410.

### Koivisto 9

NNUE, 16 king buckets, width 512, 1,024 → 1. The exact default.net from the tagged network submodule occurs byte for byte in the Windows executable. [Dimensions](https://github.com/Luecx/Koivisto/blob/v9.0/src_files/eval.h) · [Weight loader](https://github.com/Luecx/Koivisto/blob/v9.0/src_files/eval.cpp) · [Model choice](https://github.com/Luecx/Koivisto/blob/v9.0/src_files/makefile) · [Pinned network](https://github.com/Luecx/KoivistoNetworks/blob/8cae81230c6bf36733a292ee7633602dfbbe9c49/default.net)

(768 × 16 + 1) × 512 + 1,025 = **6,292,993**.

### RubiChess 20240817

HalfKAv2_hm NNUE, width 1,024, eight output stacks. NNUENetpath selects this external file. Its decompressed header identifies HalfKAv2_hm and width 1,024. The second affine layer consumes 30 logical inputs per output. [NNUE loader and layer definitions](https://github.com/Matthies/RubiChess/blob/20240817/src/nnue.cpp)

22,528 × (1,024 + 8) + 1,024 + 8 × (1,025 × 16 + 31 × 32 + 33) = **23,389,320**.

### Arasan 26.1

NNUE, nine king buckets, width 1,792, eight output stacks. The Windows distribution keeps the network in a separate file. The two perspectives share the feature transformer. [Dimensions](https://github.com/jdart1/arasan-chess/blob/v26.1/src/nnue/nnparams.h) · [Layer definitions](https://github.com/jdart1/arasan-chess/blob/v26.1/src/nnue/network.h)

(768 × 9 + 1) × 1,792 + 8 × (1,793 × 16 + 17 × 32 + 33) = **12,622,216**.

### Berserk 14

NNUE, 16 king buckets, width 1,024, 2,048 → 16 → 32 → 1. The network size follows the mixed integer file layout. The embedded payload has the SHA-256 prefix in the upstream filename. [Dimensions](https://github.com/jhonnold/berserk/blob/14/src/types.h) · [Weight loader](https://github.com/jhonnold/berserk/blob/14/src/nn/evaluate.c) · [Model choice](https://github.com/jhonnold/berserk/blob/14/src/makefile) · [Network release](https://github.com/jhonnold/berserk-networks/releases/tag/networks)

(768 × 16 + 1) × 1,024 + 2,049 × 16 + 17 × 32 + 33 = **12,617,297**.

### Lc0 0.32.1

15 residual SE blocks, width 192, attention policy, WDL and moves-left heads. Parsed the bundled LINEAR16 protobuf. The count excludes running means and variances and includes learned batch-normalization scale and offset. The CPU DNNL build imports dnnl.dll, MSVCP140.dll, VCOMP140.DLL, VCRUNTIME140.dll and VCRUNTIME140_1.dll. Shared Microsoft runtimes are excluded. The two bundled mimalloc DLLs are optional. [DNNL build](https://github.com/LeelaChessZero/lc0/blob/v0.32.1/meson.build) · [Weight loader](https://github.com/LeelaChessZero/lc0/blob/v0.32.1/src/neural/loader.cc) · [Pinned network schema](https://github.com/LeelaChessZero/lczero-common/blob/b326b154221a6eb91977bdccf11d6f89e8547875/proto/net.proto) · [Network architecture](https://lczero.org/dev/backend/nn/)

10,901,572 stored layer scalars − 11,984 batch-normalization running statistics = **10,889,588**.

### Stockfish 16

HalfKAv2_hm NNUE, width 1,536, eight output stacks. The embedded file hash matches the network filename. The 30-input second affine layer excludes two columns of alignment padding per output. [Default network](https://github.com/official-stockfish/Stockfish/blob/sf_16/src/evaluate.h) · [Layer widths](https://github.com/official-stockfish/Stockfish/blob/sf_16/src/nnue/nnue_architecture.h) · [Feature transformer](https://github.com/official-stockfish/Stockfish/blob/sf_16/src/nnue/nnue_feature_transformer.h) · [Piece features](https://github.com/official-stockfish/Stockfish/blob/sf_16/src/nnue/features/half_ka_v2_hm.h) · [Network metadata](https://api.github.com/repos/official-stockfish/networks/contents/nn-5af11540bbfe.nnue)

22,528 × (1,536 + 8) + 1,536 + 8 × (1,537 × 16 + 31 × 32 + 33) = **34,989,704**.

### PlentyChess 8

Threat and pawn-pair NNUE, 12 king buckets, width 640, eight output stacks. Upstream distributes a 47,804,242-byte compressed model. The build expands it to a 53,111,584-byte tensor payload and 32 bytes of trailing alignment before embedding. [Layer dimensions](https://github.com/Yoshie2000/PlentyChess/blob/b-v8.0.0/src/nnue.h) · [Input features](https://github.com/Yoshie2000/PlentyChess/blob/b-v8.0.0/src/threat-inputs.h) · [Network identifier](https://github.com/Yoshie2000/PlentyChess/blob/b-v8.0.0/network.txt) · [Network conversion](https://github.com/Yoshie2000/PlentyChess/blob/b-v8.0.0/tools/process_net.cpp) · [Build process](https://github.com/Yoshie2000/PlentyChess/blob/b-v8.0.0/Makefile) · [Source network](https://github.com/Yoshie2000/PlentyNetworks/releases/tag/0178r)

(64,368 + 768 × 12 + 1) × 640 + 8 × (641 × 16 + 33 × 32 + 65) = **47,185,416**.

### Stormphrax 8

Merged-king NNUE, 16 buckets, width 640, eight output stacks. The packaged CBNF header identifies stormphrax_undertown. Model bytes include its 64-byte header. Merged kings reduce the piece-square features per bucket to 704. [Architecture](https://github.com/Ciekce/Stormphrax/blob/v8.0.0/src/eval/arch.h) · [Piece features](https://github.com/Ciekce/Stormphrax/blob/v8.0.0/src/eval/nnue/features/psq.h) · [Threats](https://github.com/Ciekce/Stormphrax/blob/v8.0.0/src/eval/nnue/features/threats.h) · [Input tensors](https://github.com/Ciekce/Stormphrax/blob/v8.0.0/src/eval/nnue/input.h) · [Output layers](https://github.com/Ciekce/Stormphrax/blob/v8.0.0/src/eval/nnue/arch/multilayer.h) · [Network identifier](https://github.com/Ciekce/Stormphrax/blob/v8.0.0/network.txt) · [Model file](https://github.com/Ciekce/stormphrax-nets/releases/tag/undertown)

(64,368 + 704 × 16 + 1) × 640 + 8 × (641 × 32 + 65 × 64 + 65) = **48,603,016**.

### Reckless 0.9.0

Threat NNUE, 10 king buckets, width 768, eight output stacks. The tagged build embeds a 64-byte-aligned structure. Network bytes include alignment. The installed executable imports the shared Microsoft VCRUNTIME140.dll runtime. [Tensor declarations](https://github.com/codedeliveryservice/Reckless/blob/v0.9.0/src/nnue.rs) · [Model choice](https://github.com/codedeliveryservice/Reckless/blob/v0.9.0/build/build.rs) · [Network release](https://github.com/codedeliveryservice/RecklessNetworks/releases/tag/networks)

(66,864 + 768 × 10 + 1) × 768 + 8 × (769 × 16 + 17 × 32 + 33) = **57,353,608**.

### Stockfish 19

NNUE, 86,896 features, width 1,024, eight output stacks. This tagged release uses a single network. The installed UCI options and the embedded file hash agree with the tagged evaluator. It has 22,528 king-relative, 59,808 threat and 4,560 pawn-pair features. [Default network](https://github.com/official-stockfish/Stockfish/blob/sf_19/src/evaluate.h) · [Layer widths](https://github.com/official-stockfish/Stockfish/blob/sf_19/src/nnue/nnue_architecture.h) · [Feature transformer](https://github.com/official-stockfish/Stockfish/blob/sf_19/src/nnue/nnue_feature_transformer.h) · [Piece features](https://github.com/official-stockfish/Stockfish/blob/sf_19/src/nnue/features/half_ka_v2_hm.h) · [Threats](https://github.com/official-stockfish/Stockfish/blob/sf_19/src/nnue/features/full_threats.h) · [Pawn pairs](https://github.com/official-stockfish/Stockfish/blob/sf_19/src/nnue/features/pp_3wide.h) · [Network metadata](https://api.github.com/repos/official-stockfish/networks/contents/nn-1a298aa575a0.nnue)

86,896 × (1,024 + 8) + 1,024 + 8 × (1,025 × 32 + 65 × 32 + 129) = **89,957,768**.

## Independent checks on the packaged files

- The embedded networks in both Stockfish binaries match their published filenames when their serialized contents are hashed. The Stockfish 19 build exposes one `EvalFile`, `nn-1a298aa575a0.nnue`. Its single transformer combines three feature families. The [tagged evaluator](https://github.com/official-stockfish/Stockfish/blob/sf_19/src/evaluate.h) and [network definition](https://github.com/official-stockfish/Stockfish/blob/sf_19/src/nnue/nnue_architecture.h) specify this layout.
- The saved [TinyPawn v1 release](https://github.com/Xtardy/tinypawn/releases/tag/v1) manifests give the shape of each tensor. Summing the products of those shapes reproduces both reported float counts. The deployed models use the compact `.bin` files.
- For Lc0, the bundled gzip expands to a 21,807,357-byte protobuf. The [network schema](https://github.com/LeelaChessZero/lczero-common/blob/b326b154221a6eb91977bdccf11d6f89e8547875/proto/net.proto) identifies LINEAR16 encoding. Summing half the byte lengths of the `Layer.params` fields gives 10,901,572 stored values. The initial convolution, 30 residual convolutions, value convolution and moves-left convolution store two running statistics per channel. Removing 2 × (31 × 192 + 32 + 8) gives the count above.
- The RubiChess network expands through zlib to 25,401,525 bytes. Its header selects the 1,024-wide architecture in the [20240817 loader](https://github.com/Matthies/RubiChess/blob/20240817/src/nnue.cpp). The smaller compressed file is the one needed on disk.
