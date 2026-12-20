# How the JEPA players differ

The current JEPAfish uses an incremental NNUE trained with a four-ply JEPA objective plus value and concept supervision. At play time one forecast of the root representation sets an alpha-beta search window. Tiny JEPAfish uses the same evaluator without the live predictor. Latent JEPAfish omits concept targets. These engines all average the neural value and a material and placement score. Classical Eval Benchmark uses the rule score alone.

| Tested player | Input and targets | Decision in play | Forecast used at decision time | Parameters |
|---|---|---|---|---:|
| [JEPAfish](engine/README.md) | Piece-square accumulators, future embeddings, value and 12 concepts per side | Alpha-beta with an adaptive score window | One four-ply forecast per turn | 197,633 |
| Tiny JEPAfish | Same evaluator as JEPAfish | Full-window alpha-beta | Training only | 148,033 |
| Tiny NNUE Benchmark | Value and 12 concepts per side | Full-window alpha-beta | None | 148,033 |
| Classical Eval Benchmark | Material and placement | Fixed-window alpha-beta | None | 0 |
| Classic JEPAfish | Piece-square accumulators, future embeddings, value and four concepts | Score each first move, search actual replies, compare adjusted scores | Yes, four, six or eight plies from each child | 399,817 |
| [ChessJEPA Difference](https://github.com/Antix5/ChessJEPA/blob/43c9a621def7448978e0f7bfc9c0e991ec8ffb0f/chapters/01-a-first-model.md) | Transformer board encoder, mate distance and a successor embedding objective | Compare both players’ mate estimates on each legal child | The tested policy uses the encoder and probe only | 1,357,764 in the encoder and probe |
| [LeWM-Chess](https://huggingface.co/spaces/fanXvirat/LeWM-chess/tree/9c73b242795650ba2e90ea97228abcd340657362) | Rendered board images, action-conditioned future embeddings, imitation and game outcomes | Highest-scoring legal move from the current image | The public policy uses the image encoder and policy head only | 50,861,761 stored, 27,678,656 used by that policy |
| [NNUE Benchmark](models/million-baseline.json) | Same current-board inputs, value and concept targets as Classic JEPAfish | Same static blend with no forecast | No predictive objective or forecast | 201,481 |

**Which comparison answers which question?** A win over another project measures the complete system, including its search, training set, hardware and move policy. JEPAfish won 100 games against ChessJEPA Difference and scored 99 wins and one draw against LeWM-Chess. The following tests refer to Classic JEPAfish. The [training control](bench/isolate_training.json) and [forecast control](bench/isolate_forecast.json) isolate the two JEPA interventions within our own engine. They scored 49.625% and 53.5% respectively over 400 games each. Both 95% intervals include an even score.

## LeWM-Chess

We used the public Hugging Face Space. Its [training program](https://huggingface.co/spaces/fanXvirat/LeWM-chess/blob/9c73b242795650ba2e90ea97228abcd340657362/train.py) learns to predict future latent states given actions. At inference its [public player](https://huggingface.co/spaces/fanXvirat/LeWM-chess/blob/9c73b242795650ba2e90ea97228abcd340657362/app.py) maps a 128 × 128 image to a 256-number vector and masks illegal policy outputs. The predictor is available in the checkpoint. This particular player never calls it to rank moves. The [separate planning repository](https://github.com/fanXvirat/lewm-chess-engine) explores a different procedure. These results apply only to the pinned policy.

In the archived matches, Classic JEPAfish and NNUE Benchmark each won all 100 games by checkmate. Classic JEPAfish averaged 16.62 ms per move, NNUE Benchmark 16.93 ms and LeWM 98.87 and 98.04 ms in the two matches. LeWM completed each inference even when it exceeded the requested 20 ms. We applied no time forfeits. Neither sweep has a finite direct Elo estimate.

The [200-game study](https://justin-diamond.github.io/JEPAfish/?games=lewm) uses the same 50 opening pairs against both local models. The supplement is separate from the closed 18-engine round robin. The expanded Arena includes LeWM and excludes these two archived matches from the active rating fit. See the [adapter, validation and PGNs](bench/lewm/).

## ChessJEPA Difference

The checkpoint is training update 1,750. [Author’s report](https://github.com/Antix5/ChessJEPA/blob/43c9a621def7448978e0f7bfc9c0e991ec8ffb0f/chapters/01-a-first-model.md) · [Playable demo](https://chessjepa-demo.onrender.com)

## Why this version

The author tested three rules over 64 games each, with eight openings, colors reversed, against four deliberately weakened opponents. Stockfish used a 1,320 Elo limit and 3,000 nodes per move. The test replaced 15%, 35%, 65% or 85% of its moves with random legal moves. Difference earned 19 points, ahead of successor prediction at 16 and attack at 11.5. The author's 453.1 rating for Difference is specific to that pool. It cannot anchor our OpenBench Elo scale. [Original results and calibration](https://github.com/Antix5/ChessJEPA/blob/43c9a621def7448978e0f7bfc9c0e991ec8ffb0f/chapters/01-a-first-model.md)

The public model uses a 128-dimensional board representation and a linear probe for estimated distance to mate. Six distinct transformer blocks produce twelve block applications. The middle three repeat three times. Four residual streams carry the results. Training used 20,000 Lichess games and 600 validation games. Mate supervision provided the main learning signal. A separate 128 → 256 → 128 predictor learned to match representations after Stockfish-selected moves, with gradients through both sides of a shared encoder. The author describes this as JEPA-like. **The deployed Difference rule uses the trained encoder and probe. It does not call the predictor during play.** [Architecture and training](https://github.com/Antix5/ChessJEPA/blob/43c9a621def7448978e0f7bfc9c0e991ec8ffb0f/chapters/01-a-first-model.md)

## What the match measures

The local UCI adapter evaluates every nonterminal legal child from both players' perspectives. It takes an immediate checkmate, skips draws when another choice exists, and otherwise prefers the largest opponent distance minus mover distance, with both readings floored at one. Ties go to the first UCI move in sorted order. Each decision starts from the current FEN as in the demo. The match controller handles repetition across moves. [Official move selection and embedded ONNX model](https://github.com/Antix5/ChessJEPA/blob/43c9a621def7448978e0f7bfc9c0e991ec8ffb0f/demo/index.html)

This is a fixed one-ply policy. More time or nodes cannot deepen it. UCI nodes count legal successors visited, and depth is one. The adapter reports its move and elapsed time without inventing centipawn evaluations. A timed match compares two complete engines on this machine, with this opponent using the GPU. It cannot isolate the benefit of JEPA training or demonstrate equal computational cost.

## Verification on this machine

The adapter loads the original FP32 ONNX weights, evaluates up to 40 children together on an RTX 5060 and repeats for larger move lists. It preserves all 20 row/column normalization cycles per mixing step and disables TF32 matrix multiplication. Against the original ONNX Runtime CPU graph, the largest absolute difference across 210 probe readings on 105 legal children was 0.00000108 or less. The selected moves also matched the original JavaScript policy running through ONNX Runtime Web in Node on all four positions. Floating-point rounding could change a near tie elsewhere.

| Starting line | Children | Move on all three backends | Local UCI time |
|---|---:|---|---:|
| Initial position | 20 | a2a3 | 25 ms |
| 1. e4 | 20 | a7a6 | 32 ms |
| 1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 | 32 | f3g1 | 25 ms |
| 1. d4 Nf6 2. c4 e6 3. Nc3 d5 | 33 | d1b3 | 28 ms |

These are individual smoke tests, excluding roughly 10 seconds of startup. Extra boundary tests checked the fifty-move draw threshold and mate priority at that threshold.

## Local files and sizes

Run `.rivals/chessjepa-antix5/chessjepa.exe` with no options. The official weights were decoded from the demo's `model-data` field at commit `43c9a621def7448978e0f7bfc9c0e991ec8ffb0f`. The launcher and Python implementation are local additions. The source demo and model stay outside the project's distributable package. [Pinned demo](https://github.com/Antix5/ChessJEPA/blob/43c9a621def7448978e0f7bfc9c0e991ec8ffb0f/demo/index.html) · [Machine-readable sizes](bench/chessjepa_rival.json)

| File | Bytes | SHA-256 |
|---|---:|---|
| `chessjepa.bin` | 5,844,996 | `c2ecdbf9644b1e25e473c752913d614f8edd170bd7f37166daf82bde4282baf5` |
| `chessjepa.exe` | 170,496 | `58ff3f67bee4a4ba49438f2b7bb026442d96c57c89802ccf19fbd4b016f9f38c` |
| `adapter.py` | 3,316 | `63c296d12150afb202f22d448c90ed406e1184ea0709cc2a633a0a7d3d98d8a0` |
| `gpu.py` | 3,630 | `4f64603a8a7a553f919ba5a356fb823519a9ddaf3c79baf59413aedf78eb2b42` |

The author counts **1,357,764 parameters** for the encoder and probe. The model file also contains graph instructions and constants. The four local files total **6,022,438 bytes (5.74 MiB)**. This size excludes the required Python environment, PyTorch 2.11.0+cu128, CUDA, ONNX 1.24.0, NumPy 2.5.5 and chess 2.0.0. The launcher depends on these runtimes. PyTorch reported 122 MiB peak reserved CUDA allocator memory during the probe, which excludes CUDA context overhead and CPU memory.

## Can we claim the highest-rated JEPA engine?

We did not find an independent list rating these projects on a common scale in our December 2026 survey. Public repositories, model listings, demos and papers use a mix of probe accuracy, imitation of a reference engine, single games, handicapped opponents and ratings relative to local opponents. These measure different things. The Arena anchors its own schedule to Stockfish 19 UCI settings. Our study can establish an ordering for the entrants and policies tested here. It cannot establish a world ranking.

- **Hero.** The [training plan](https://github.com/LiquidGunay/chess-dfm-jax/blob/master/docs/hero_epoch_plan.md) combines a policy, a predictive objective and discrete flow matching. Its [four-player study](https://github.com/LiquidGunay/chess-dfm-jax/blob/master/research/experiment_hero_policy_round_robin.md) reports 253 wins, three draws and zero losses for the jointly trained policy against greedy BT4. Both used only a policy. Its +660 joint relative Elo is specific to that pool. The result gives no direct comparison with a searching Lc0 or JEPAfish.
- **Chess World Model.** A [one-ply latent planner](https://github.com/Usaid-Siddiqui/Chess-World-Model/blob/main/results/phase4-play.md) lost all 200 games to its autoregressive counterpart. Despite approximately 90% per-square board recovery, the latent estimate of material correlated only 0.441 with the target. Good reconstruction can coexist with an unreliable move score. A sharper value function or a different search may behave differently.
- **Representation research.** [RePAIR](https://arxiv.org/abs/2606.11860) investigates what learned representations capture. [CCranney’s project](https://github.com/CCranney/JEPA-chess) also emphasizes representations. These goals can be achieved without producing a rated chess engine.
- **Other candidates.** We looked for public checkpoints with an identifiable JEPA objective and a policy for standard chess. We could not verify a suitable playable release for [ChessJEPA v2](https://github.com/purplegummy/chessjepav2), [CAISSA-JEPA](https://github.com/dakiemdarktharr/caissa-jepa) or [Chess-JEPA](https://github.com/andreisavu/chess-jepa). [OpenJev’s chess study](https://github.com/kw2828/OpenJev/blob/HEAD/docs/chess-candidate.md) uses known one-ply consequences. Its [JEPA reward study](https://github.com/kw2828/OpenJev/blob/HEAD/docs/jepa-rl-study.md) concerns Doom. We therefore excluded those particular chess models from this category.
