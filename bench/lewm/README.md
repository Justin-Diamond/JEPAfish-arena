# Additional OpenBench games against LeWM-Chess

These two matches sit outside the championship standings. Each local engine faces the same pretrained opponent on the same 50 starting positions, once with White and once with Black. The two local players use their championship weights. The extra label in OpenBench keeps these tests separate from the round robin.

| Test | Player | Wins | Draws | Losses | PGN |
|---|---|---:|---:|---:|---|
| 307 | JEPAfish | 100 | 0 | 0 | [Download all games](JEPAfish-vs-LeWM.pgn) |
| 308 | Benchmark NNUE | 100 | 0 | 0 | [Download all games](Benchmark-NNUE-vs-LeWM.pgn) |

All 200 games ended in checkmate. Both local engines scored the maximum, so these games cannot distinguish their strength. They establish a result against this specific LeWM-Chess policy. There is no common rating scale here for other JEPA engines.

[Raw results, audit messages, telemetry and checksums](result.json) · [Opening book](../final50.txt)

## Which LeWM-Chess?

The opponent is fanXvirat’s [LeWM-Chess v2 Space](https://huggingface.co/spaces/fanXvirat/LeWM-chess/tree/9c73b242795650ba2e90ea97228abcd340657362). The author also published a separate project with a CEM planner. This test follows the [Space’s play endpoint](https://huggingface.co/spaces/fanXvirat/LeWM-chess/blob/9c73b242795650ba2e90ea97228abcd340657362/app.py), which chooses the highest-scoring legal move from a policy network.

The [model and training code](https://huggingface.co/spaces/fanXvirat/LeWM-chess/blob/9c73b242795650ba2e90ea97228abcd340657362/train.py) draw a 128 × 128 RGB board. Colored circles encode the pieces. A small vision transformer and projection layers produce a 256-dimensional position vector. The image shows piece placement. The rules engine supplies the legal moves, including special moves such as castling and en passant.

The epoch-10 checkpoint specifies a 10,000-game training cap, 12 context frames and four future steps. The predictor learns the next position vector given actions. During training, a mixture of observed and predicted frames provides context for further predictions. Other objectives encourage varied representations, constrain how errors propagate, distinguish correct from shuffled actions, imitate moves and predict game outcomes. The [author’s report](https://github.com/fanXvirat/lewm-chess) describes the original training and Stockfish agreement probes.

The published playing policy makes **one forward pass on the current board**. It uses the trained encoder, projection layers and move head. The action encoder, latent predictor and value head stay idle. JEPAfish uses a sparse chess representation, evaluates nodes during alpha-beta search and incorporates the learned forecast in root move selection. The supplemental games compare those complete systems. Their scores cannot identify the effect of JEPA training alone.

| Component | Parameters | Used by the published move policy |
|---|---:|---|
| Vision transformer | 5,499,072 | Yes |
| Projection | 923,904 | Yes |
| Policy | 21,255,680 | Yes |
| Action encoder | 3,082,240 | No |
| Predictor | 20,034,304 | No |
| Value | 66,561 | No |
| **Total** | **50,861,761** | **27,678,656 active** |

The [original checkpoint](https://huggingface.co/spaces/fanXvirat/LeWM-chess/resolve/9c73b242795650ba2e90ea97228abcd340657362/lewm_chess_latest.pt) is 203,583,107 bytes. That includes all six components and excludes Python and its libraries. The adapter loads the full checkpoint on CPU and checks the SHA-256 digest before loading tensors with `weights_only=True` and strict state matching. The published move function and local UCI wrapper agreed on all 59 verification boards, including the 50 opening positions, both sides to move, positions with promotions available, checkmate and stalemate.

## Reading the results

OpenBench requested 20 ms per move. Each player used one CPU thread. The search engines manage their time. The policy always completes a single pass and cannot trade more time for deeper search. No player forfeits for exceeding the request. The game controller applies normal draw rules, including repetition, and draws at the 300-ply limit. Score-based adjudication is disabled. A 100% score gives no finite maximum-likelihood Elo difference.

The timing data cover post-book moves. `meanWallMs` includes the full UCI round trip, including sending and reconstructing the position. `meanUciMs`, `medianUciMs` and `p95UciMs` use the engines’ integer-millisecond reports. `over20UciMs` counts moves reporting more than 20 ms. LeWM-Chess reports one policy call per decision and no search depth or centipawn evaluation. Its calls do not measure the same work as search nodes. Timings come from concurrent games on a shared machine.

| Test | Player | Moves | Mean round trip | Median reported | 95th percentile reported | Reported over 20 ms |
|---|---|---:|---:|---:|---:|---:|
| 307 | JEPAfish | 1,698 | 16.62 ms | 12 ms | 18 ms | 1 |
| 307 | LeWM-Chess | 1,648 | 98.87 ms | 95 ms | 137 ms | 1,648 |
| 308 | Benchmark NNUE | 1,749 | 16.93 ms | 13 ms | 18 ms | 2 |
| 308 | LeWM-Chess | 1,699 | 98.04 ms | 95 ms | 135 ms | 1,699 |

JEPAfish searched to an average depth of 5.17 plies. It used a four-ply forecast 448 times, six plies 1,131 times and eight plies 119 times. Forecast horizon and completed search depth measure different things. Benchmark NNUE averaged 5.24 plies of search.

## Reproduction

Use the project’s Windows environment with Python 3.12, PyTorch 2.11.0, NumPy 2.5.5, chess 2.0.0, the two local models and a configured local OpenBench instance. Start in the repository root. The original model and upstream source are downloaded separately. The upstream [Space metadata](https://huggingface.co/spaces/fanXvirat/LeWM-chess/blob/9c73b242795650ba2e90ea97228abcd340657362/README.md) lists Apache 2.0.

```powershell
$target = '.rivals/lewm-chess'
New-Item -ItemType Directory -Path $target -Force | Out-Null
$revision = '9c73b242795650ba2e90ea97228abcd340657362'
$source = "https://huggingface.co/spaces/fanXvirat/LeWM-chess/resolve/$revision"
foreach ($file in @('train.py', 'app.py', 'lewm_chess_latest.pt')) {
    curl.exe -fLSs --output (Join-Path $target $file) "$source/$file"
    if ($LASTEXITCODE) { throw "Download failed for $file" }
}
foreach ($file in @('adapter.py', 'check.py', 'launcher.c')) {
    Copy-Item -LiteralPath (Join-Path 'bench/lewm' $file) -Destination (Join-Path $target $file)
}
$python = '.venv/Scripts/python.exe'
& $python -m pip install --no-deps --target "$target/runtime" --only-binary=:all: torchvision==0.26.0 timm==1.0.26 einops==0.8.2 pillow==12.2.0 tqdm==4.67.3 safetensors==0.7.0 huggingface-hub==0.36.2 pyyaml==6.0.3 packaging==26.0
& engine/.compiler/ziglang/zig.exe cc -O2 "$target/launcher.c" -o "$target/lewm.exe"
& $python -I -B "$target/check.py" bench/final50.txt
& $python bench/lewm/study.py --play 'JEPAfish'
& $python bench/lewm/study.py --play 'Benchmark NNUE'
```

To audit a new run against the OpenBench database and its PGN archive, run `python bench/lewm/study.py --export JEPAFISH_ID BENCHMARK_ID` with the two numeric test IDs. Export replaces the PGNs and result file in this directory. Timed search may yield different games on repeated runs.
