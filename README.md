<a href="https://jepafish.com/"><img src="public/logos/jepafish-share.png" alt="Play JEPAfish, the gold leopardfish holding a black pawn. Estimated 2,687 Arena Elo with 148,033 parameters." width="800"></a>

# JEPAfish Arena

This repository hosts [jepafish.com](https://jepafish.com), the research archive and the scripts used to reproduce the experiments. The [standalone JEPAfish repository](https://github.com/Justin-Diamond/JEPAfish) holds the released engine, training code and model weights.

**[Download the Arena website template (ZIP)](https://github.com/Justin-Diamond/JEPAfish-arena/archive/refs/heads/template.zip)** to customize the site. The [template branch](https://github.com/Justin-Diamond/JEPAfish-arena/tree/template) includes the editable frontend, browser engines and replay data. It leaves out site administration, traffic tracking, the live signup service and custom domain.

To refresh the template from this checkout, run `python bench/arena_template.py` after updating the study. The script stages the standalone project in `tmp/arena-template/`. Publish only the contents of that folder to the separate `template` branch. The download is about 480 MB including all recorded games.

[Play JEPAfish](https://jepafish.com/?play=1) · [Challenge JEPAfish on Lichess](https://lichess.org/?user=JEPAfish&variant=standard&minutesPerSide=3&increment=2&gameMode=casual#friend) · [Watch](https://jepafish.com/?watch=1) · [OpenBench matches](https://jepafish.com/?openbench=1) · [Research paper](https://jepafish.com/JEPAfish-Study.pdf) · [Engine guide](engine/README.md)

[JEPAminnow · 179 kB Linux executable including weights](public/minnow/JEPAminnow-Linux.zip) · [Linux UCI pair](public/minnow/Minnow-Linux.zip) · [Reproduction](engine/minnow/README.md)

## The JEPAfish family

The [Main Arena](https://jepafish.com/?leaderboard=1) tests three pairs at 60 seconds plus 600 ms per move. Each engine played 1,800 games against 17 external engines and its matched opponent. For each pair we fit a separate round robin with the same external games, aligned to five [CCI](https://computer-chess-index.github.io/cci/CCIRatings2.html) reference engines. The small models leave the primary field unchanged. These are Arena estimates.

| Engine | Parameters | Training games | Labels per side | Arena Elo | Matched NNUE | Direct W–D–L |
|---|---:|---:|---:|---:|---:|---:|
| JEPAfish | 148,033 | 1,000,000 | 12 | 2,687 | 2,709 | 22–50–28 |
| JEPAminnow | 9,253 | 20,000 | 0 | 2,403 | 2,383 | 28–42–30 |
| JEPAguppy | 9,253 | 10,000 | 12 | 1,987 | 2,007 | 36–24–40 |

Only the JEPA side learns to predict features four plies ahead. It also uses a feature variance penalty. Within each pair, both engines share the deployed architecture, training games, score and concept targets, and search. All three paired 95% intervals for long-clock Elo differences include zero. The predictor never runs during play.

**Where does predictive training help?** Compared with their respective controls, JEPAminnow and JEPAguppy reduced mean absolute error by 3.33 and 3.54 centipawns across ten training seeds. The 95% intervals were 1.24 to 5.42 and 2.55 to 4.53 cp. At one million games JEPAfish averaged 120.51 cp against 120.23 cp for its control, an inconclusive difference. The [paper](https://jepafish.com/JEPAfish-Study.pdf) separates pre-search accuracy, direct match scores and field estimates.

JEPAfish is the strongest release in this family. JEPAminnow is the most parameter-efficient. Its interpretable cousin JEPAguppy assigns chess concepts to all 12 units per side and trains on half as many games. At the same size and 10,000 games, the latent model still had lower absolute error than the labeled model.

## Downloads and verification

[JEPAfish for Windows x64](https://jepafish.com/JEPAfish-Windows-x64.zip) · [SHA-256](https://jepafish.com/JEPAfish-Windows-x64.sha256) · [Matched NNUE](https://jepafish.com/NNUE-Benchmark-Windows-x64.zip) · [Engine source](https://jepafish.com/JEPAfish-Engine-Source.zip)

Extract the ZIP and select JEPAfish.exe in a UCI chess GUI. The 1,262,080-byte executable requires AVX2, BMI2 and FMA. The original Tiny JEPAfish and Tiny NNUE names remain in the historical records. Match 1135 is the current direct comparison. Both engines use full search bounds. The previous live-window experiment is separate.

Run these commands from the repository root with the research dependencies installed.

```sh
python bench/minnow_results.py --archive
python bench/minnow_results.py --guppy --archive
python bench/family_field.py
python bench/family_games.py
python bench/family_audit.py
python bench/family_highlights.py
python bench/family_paper.py
```

Each archive check verifies 3,500 legal games, both colors per opening, results, and the paired estimates. The full-size pair uses the original recorded game scores and the same 5,000 paired opening resamples. [Training](training/dozen_million.py) · [Loss](training/train.py) · [Windows packaging](engine/package_family.py) · [Small engines](engine/minnow/README.md)

<details>
<summary>Historical experiments and the original 18-engine tournament</summary>

## Classic JEPAfish archive

The historical results below refer to the 399,817-parameter Classic JEPAfish and NNUE Benchmark. They describe an earlier 18-player field and its original checkpoint. The archived games retain their original identifiers.

[Classic paper](JEPAfish.pdf) · [Classic Windows UCI download](release/JEPAfish-v1.zip)

### What did prediction buy in Classic JEPAfish?

The forecasts changed 175 of 2,839 moves. They reduced future concept error by 9–16% compared with carrying the current estimates forward. We found **no clear improvement in playing strength or search efficiency**. In separate 400-game matches, adding predictive training scored 49.625% against the supervised evaluator. Turning on forecast scoring then earned 53.5% against the same predictive evaluator with scoring off. Both 95% intervals include a tie. At 8,000 nodes per move the full engine measured −10 Elo [−40, +19] against NNUE Benchmark. In a separate 400-game test, combining the current neural score with material and placement rules gained +70 Elo [+41, +99] over using the neural score alone. Both players in that test used JEPA. [See the decision diagram](https://jepafish.com/Championship.html#decision). Forecasts added 8.5% to the time for 8,000 nodes and 1.8% at 60,000 nodes.

[**See a better decision**](https://jepafish.com/?study=H1800&explain=1#explain) · [See a worse decision](https://jepafish.com/?study=H1184&explain=1#explain) · [Inspect the position-level test](bench/move_quality.json) · [See the training curves](https://jepafish.com/Championship.html#training-data)

## The 18-engine tournament

OpenBench recorded 15,300 games across 153 pairings. Every entrant played 50 starts in both colors against every opponent. We retained each unchanged pairing once. The two million-game entrants played 3,300 new games between them. Elo is a joint estimate anchored by 800 separate calibration games against four Stockfish 19 UCI settings. It describes this tournament at a requested 20 ms per move. Hardware, parallel load, adapters and clock handling affect the results.

| Player | Rank | Estimated Elo [95%] | W–D–L | Game ACPL | 48-board ACPL | ms/move | Depth | Parameters | Package MB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **JEPAfish** | 15 | 2322 [2284–2360] | 462–165–1073 | 25.22 | 15.35 | 22.11 | 6.08 | 399,817 | 2.34 |
| **Benchmark NNUE** | 14 | 2341 [2304–2378] | 477–183–1040 | 23.57 | 24.75 | 22.50 | 6.23 | 201,481 | 1.83 |

The joint Elo difference was −18.61 [−46.45, +8.50] for JEPAfish, based on 5,000 paired opening resamples. JEPAfish scored 44.5% against NNUE Benchmark, 72.5% against TinyPawn David, 50.5% against TinyPawn Goliath and 6% against Smallbrain 7. Against their 16 common opponents, JEPAfish scored 31.25% and NNUE Benchmark 32.06%. The paired difference was −0.81 percentage points with a 95% interval of −2.84 to +1.12. The benchmark uses half as many parameters. A lower average centipawn loss (ACPL) is better. The game samples and common boards measure different sets of decisions.

[**All opponents against JEPAfish**](https://jepafish.com/?leaderboard=1) · [Interactive report](https://jepafish.com/Championship.html) · [Spreadsheet](Championship.xlsx) · [PGNs and judge logs](Championship-Games.zip) · [LaTeX source](JEPAfish-source.zip) · [Machine-readable snapshot](championship.json)

### Other JEPA players

Both local engines won all 100 games against ChessJEPA Difference, which compares child positions using a learned mate-distance estimate. Both also won 100 games each against LeWM-Chess, whose public player maps an image of the board to legal move probabilities. The [200 LeWM replays](https://jepafish.com/?games=lewm) form a separate study outside the round robin. These comparisons cannot isolate the benefit of JEPA or establish a global ranking. See [how the architectures differ](JEPA_RIVALS.md).

### Explore a game

[![JEPAfish and NNUE Benchmark on the same board, with a six-ply projection and evaluation history](paper/arena.png)](https://jepafish.com/?test=264&game=1&ply=24&view=projection&overview=1)

Use **Games** to filter the archive, then select a move. The concept panels show material, space, activity and king safety estimated from the current board and from a forecast four, six or eight plies away. The forecast used for scoring begins after each candidate, one ply later. The search uses the predicted change in neural value, capped after scaling at 16 centipawns per move. The legal projection illustrates a prediction. The principal variation is the line the search actually chose. **Explain this position** lets you toggle the scoring intervention and inspect the effect of individual pieces.

[**Mate in three against strength-limited Stockfish 19 (2800)**](https://jepafish.com/?test=274&game=22&ply=53&overview=1) starts after 27.Rfc1. JEPAfish found 27...Qxf2+! 28.Kh1 Rxh3+! 29.Bxh3 Qh2#. This was the fastest of 14 wins in 100 calibration games. Alpha-beta found the mate and the forecast adjustment was zero.

[**Earlier win against unrestricted Stockfish 19**](https://jepafish.com/?test=82&game=81&ply=62&view=projection) follows the b-pawn to promotion and 40.Qg5#. That win came from earlier weights trained on 148,000 games. It is preserved separately. The million-game JEPAfish drew once and lost 99 games against unrestricted Stockfish 19.

[Engine and build guide](engine/README.md) · [Match and training protocol](bench/README.md#jepafish-championship) · [Opponent architectures](RIVAL_ARCHITECTURES.md) · [Earlier selection trials](ADAPTIVE.md) · [Earlier model experiments](RESULTS.md)

## Run the public site locally

With Node 24 or newer, run `npm ci`, `npm test` and `npm run build:official`. Serve the resulting `dist/` folder with a static HTTP server, for example `python -m http.server 5196 --bind 127.0.0.1 --directory dist`. The build verifies all 153 matches and 15,300 game IDs against the standings. It also validates the separate 200 LeWM games. A modern browser with WebAssembly SIMD and DecompressionStream support is required.

The browser engine uses the same learned weights as the Windows release. The static archive stores the original position reports compressed in batches of ten games. To regenerate it from the full local lab, run `python bench/export_replays.py` with the dashboard running, then rebuild the site. The archival export maps experiment identifiers to release names. Historical binary and replay hashes refer to the original files. See [the engine build instructions](engine/README.md).

## Run the local research lab

Run `./start.ps1` in PowerShell from this directory. The local Windows setup needs Python 3.12 via py, Node 24 or newer, Git and an x64 CPU with AVX2 and FMA. This starts the local development server and the match worker. The public site runs from a separate static build. Initial setup downloads the pinned OpenBench source, dependencies and a local Zig compiler if absent. The OpenBench summary guard handles zero-millisecond measurements without changing any results. No GPU is needed to play with exported weights.

1. Open the [local lab](http://127.0.0.1:5180/?lab=1) and choose **New match**. Set a time budget and select **Watch match** for two color-reversed games against NNUE Benchmark.
2. **Positional Concepts** runs both networks on the exact position on screen. **Recorded search** shows the last search for each player, which may refer to neighboring plies.
3. **Games** loads recorded matches, including moves, principal variations, clocks or budgets, concepts and evaluations. Select a move or click the graph to inspect a position. Importing a plain PGN cannot recover unrecorded concepts. Browser imports use local storage.
4. **Leaderboard** shows the tournament, direct match records and joint Elo estimates. Use the named opponent and the same time or node limit for comparisons. Failed runs are excluded. The three demonstration games use synthetic values and never contribute to results.

**Lookahead** opens the engine's latest preferred line. Click any move to inspect its board, flip the main board to flip both views, or choose an engine to follow. **JEPA projection** reconstructs one legal sequence that approximates the predicted embedding. This visualization samples moves independently of the game continuation. Many boards can have similar embeddings, including boards with unchanged piece placement. An intermediate step just shows how to reach the endpoint.

**From board** projects the reported position. **After chosen move** shows the prediction used for root scoring. A six-ply forecast after one candidate reaches seven plies from the root. In both cases the move sequence is an illustration. Only **Search line** comes from alpha-beta. The dashboard checks the recorded network hashes before reconstructing forecasts. [Example against Stockfish](http://127.0.0.1:5180/?test=82&game=81&ply=62&view=projection)

In the earlier matched hybrid experiment, the dashboard uses **refined.nnue** with **heuristic** mode against the supervised model with the same chess rules. This is the same evaluator as jepa.nnue, with an improved forecast module. That module does not affect moves in heuristic or plain mode. The plain JEPA NNUE preset isolates training without the rule-based score.

## Classic training and earlier experiments

The shared evaluator has 201,481 FP32 parameters, 805,924 bytes. The models encode a position twice, from each side's perspective, with shared sparse piece-square weights. A 512-dimensional representation feeds one value output and eight concept estimates. The targets below come from deterministic rules. The dashboard shows learned estimates. Baseline learns them with supervision, while the JEPA models also learn to predict future representations.

| Output | Target per side |
|---|---|
| Material | Pawn-equivalent material with weights 1, 3, 3, 5 and 9 |
| Space | Fraction of squares attacked in the opponent's half |
| Activity | Non-pawn, non-king pseudo-mobility, excluding friendly destinations and capped at 48 |
| King safety | Clipped proxy from adjacent friendly pawns and enemy attacks on the king and its surrounding squares |

The dashboard uses pawn units for material and 0–100 indices for the other three. These labels approximate human concepts. They can be wrong, especially in tactics. The displayed score includes search, and the heuristic configuration averages static NNUE with a rule-based score before search.

### Earlier experiments with a learned residual

The historical **Residual JEPA** experiment is retained for reproducibility. It is excluded from the public leaderboard. **Static Evaluation** shows the weighted White-minus-Black contribution for each concept and the learned residual. All five signed values sum to the static score before search. Positive values favor White. The unrounded neural estimates feed the evaluator, so multiplying the rounded Position Concepts bars may give a slightly different result. In test 28, game 1, at ply 14, the terms in pawns were +0.13 material, +0.06 space, +0.07 activity, −0.14 king safety and +0.15 residual. That gives +0.27 static. The depth-four search returned +0.23.

The residual uses the frozen refined JEPA representation. The trainer fits the four concept weights to annotated positions, removes the linear projection on these concept differences from the latent coordinates, then fits a correction to the remaining error. This reduces linear overlap on the training set. The correction includes a bias and can capture errors in the concepts as well as other positional information. It has no unique chess interpretation. The projection is folded into the existing value row. The four weights take 16 extra bytes, bringing the evaluator to 201,485 parameters. The original blend with the rule-based score uses separate rules for material, centralization, pawn advancement, king placement and rooks.

### Earlier experiment with pawn structure

The alternative set keeps **Material** and **King safety**. **Activity** averages space and mobility after scaling both to 0–100. The dashboard marks this blended Activity with an asterisk and separates it from the older mobility reading in mixed games.

**Structural** measures pawn soundness, so higher is better. Start at 100 per side and deduct 12.5 points per extra pawn on a file, 9.375 per isolated pawn and 6.25 per backward pawn. The score bottoms out at zero. An isolated pawn has no friendly pawns on either adjacent file. The backward-pawn proxy requires adjacent friendly pawns, all further advanced, and an enemy pawn attacking the next push square. It ignores temporary blockers. A doubled pawn can also be isolated. The weights are experimental. This version leaves weak squares, pins and passed pawns outside the rule.

The two additive variants share the original encoder, material and king safety readouts, and forecast. They average the two original readouts for Activity and fit a linear Structural readout to the pawn rules. Their signed contributions and residual follow the same fit as the earlier models. The third variant learns all four concepts alongside value and JEPA prediction from the first epoch. In the comparison with chess rules each engine averages its own value head with the same deterministic chess evaluator. The four terms serve as training targets there and only the additive models expose a static breakdown.

The original four-ply JEPA objective uses an exponential moving average target encoder, partial masking of the current representation, a variance floor and a 66,112-parameter residual predictor. It learns from **played continuations** in human games. The JEPAfish heads were trained separately with that encoder frozen. The engine evaluates every legal first move and forecasts from each resulting position. Forecast assistance is restricted to the root.

| Model file stem | Training and intended use |
|---|---|
| baseline | Supervised evaluation plus concept readouts |
| hq-jepa | Original concept set trained on 7,983,808 positions with the four-ply JEPA objective |
| arena | Same value and concept readouts as hq-jepa, with the separately fitted four-ply predictor. Tuned search uses the blend with the rule-based score |
| flex6 | Same evaluator with independent 4-, 6- and 8-ply predictors. Foresight adjusts root scores using one selected predictor |
| fixed6 | Same evaluator with the six-ply predictor alone |
| flex | Pilot version switching among 2-, 4- and 8-ply predictors |
| jepa | Same plus latent prediction. Plain is the evaluation-only experiment |
| joint | Adds an explicit loss on decoded future concepts |
| multi | Alternates 2, 4, 8 and 16 ply targets. Only the 4-ply predictor ships |
| unsup | Label-free temporal training, followed by supervised probes on a frozen encoder. Latent mode ignores all supervised outputs for move selection. Plain uses the value probe |
| refined | Frozen jepa evaluator with the predictor separately fitted to future embeddings, concepts and value |
| residual | Frozen refined embedding and forecast with four weighted concept differences and a learned residual. Plain mode shows all five terms |
| concepts | Identical four weights and readouts with the correction set to zero for the control experiment |
| structural | Alternative four concepts with a learned residual on the frozen encoder |
| structural-only | Same four contributions as structural, with the residual set to zero |
| structural-jepa | JEPA trained end to end with the new labels and a standard neural value head |
| s73-baseline and s73-jepa | Second matched training run with seed 73 |

Use [the engine guide](engine/README.md) for available UCI modes. The original NNUE plus predictor uses 267,593 parameters. Search in plain mode needs only the evaluator, including its required `.add` file for residual and concepts. The `.pred` file supplies the Arena's forecast. The hash table defaults to 16 MiB per engine.

## Reproduction

For the released million-game training and OpenBench schedule, follow the [championship instructions](bench/README.md#jepafish-championship). The model stems in the table above refer to earlier experiments. The current release uses `JEPAfish-v1.nnue`, `JEPAfish-v1.nnue.pred` and `million-baseline.nnue`. The following commands reproduce the original development experiments.

### Initial training split

Data comes from the [CC0 Lichess database](https://database.lichess.org/), April 2016. The downloader streams the archive and retains 50,000 games with at least 22 evaluation annotations, storing only move text. Training starts after the first six plies. The first 2,000 games are reserved for validation. The remaining games provided 2,583,267 eligible positions. There are 106,199 validation positions. Repeated board states can occur across games. Targets use annotated evaluations clipped to ±14 pawns. The dataset reflects annotated human games and is not a benchmark of absolute playing strength.

After setup, these commands reproduce training in a separate output namespace for new experiments. The initial generation used the same commands without the rerun prefix. The torch command is for the tested CUDA 12.8 build. Training falls back to CPU with a CPU PyTorch installation.

```powershell
.venv/Scripts/python -m pip install torch==2.11.0 --index-url https://download.pytorch.org/whl/cu128
.venv/Scripts/python training/download.py
.venv/Scripts/python training/prepare.py
.venv/Scripts/python training/train.py baseline jepa unsup joint multi --prefix rerun-
.venv/Scripts/python training/verify.py rerun-baseline rerun-jepa rerun-unsup rerun-joint rerun-multi
.venv/Scripts/python training/holdout.py
.venv/Scripts/python engine/test_engine.py
npm test
npm run build
```

Each model starts from the same seed and uses seven epochs with batches of 4,096. Masking consumes randomness, so later shuffle orders can differ. The unsupervised experiment adds seven epochs to fit post-hoc probes. To reproduce the original refinement, `training/refine.py` reads jepa.nnue and rewrites the refined files. Existing data shards are reused. Keep the same data source when reusing them. Avoid overwriting model files during matches.

To repeat the five-epoch residual fit from the supplied refined files and rebuild both additive models, run the following commands. The extra opening book excludes the original sources, eighth-ply positions and final starts.

```powershell
.venv/Scripts/python training/residual.py
.venv/Scripts/python training/verify.py residual concepts refined
.venv/Scripts/python training/holdout.py --extra
```

To reproduce the structural experiments, start with the same refined files. The structural forecast refinement updates the predictor in place. The combined book joins all 300 paired starts.

```powershell
.venv/Scripts/python training/test_structure.py
.venv/Scripts/python training/residual.py --structural
.venv/Scripts/python training/train.py structural-jepa
.venv/Scripts/python training/refine.py --structural
.venv/Scripts/python training/verify.py structural structural-only structural-jepa
Get-Content bench/holdout.txt,bench/holdout-extra.txt | Set-Content -Encoding ascii bench/combined.txt
```

## Running experiments

To reproduce HQ tuned after preparing the original 100 data shards, run the following from the project root. The expansion streams 50,000 additional annotated games per month in May and June 2016. The deployment step pairs the selected value network with the separately trained four-ply head. Stop any matches using these weights before regenerating them.

```powershell
.venv/Scripts/python training/expand.py
.venv/Scripts/python training/train.py jepa --shards 300 --batch 8192 --epochs 10 --prefix hq- --best
.venv/Scripts/python training/train.py baseline --shards 300 --batch 8192 --epochs 10 --prefix hq- --best --match-jepa-rng
.venv/Scripts/python training/horizons.py
.venv/Scripts/python training/deploy.py
.venv/Scripts/python training/verify.py hq-jepa arena
.venv/Scripts/python bench/influence.py --engine engine/jepa.exe
./engine/package.ps1
.venv/Scripts/python bench/test_release.py
```

The commands below run new OpenBench tests. The field and ladder commands require the local binaries listed in [.rivals/README.md](.rivals/README.md). Replaying the same paired starts with the same settings does not generate independent evidence. Keep the timing benchmark separate from other CPU-heavy jobs. The last 50-position book used in the longer clock check takes positions 201–250 from combined.txt after a Python seed-81 shuffle.

```powershell
.venv/Scripts/python bench/depth.py --model models/arena.nnue --mode tuned
.venv/Scripts/python bench/gauntlet.py depth --games 100 --jobs 10 --mode tuned
.venv/Scripts/python bench/gauntlet.py confirm ladder field --games 100 --jobs 10 --mode tuned --movetime 20
.venv/Scripts/python bench/run.py --no-feed --no-adjudication --max-plies 300 --book bench/confirmation50.txt --seed 47 --dev-model models/arena.nnue --dev-mode tuned --dev-label "HQ tuned" --base-engine .rivals/stockfish-sf_19/stockfish-windows-x86-64-universal.exe --base-label "Stockfish 19 (2300)" --base-option UCI_LimitStrength=true --base-option UCI_Elo=2300 --games 100 --jobs 10 --movetime 50
.venv/Scripts/python bench/strength.py
```

Earlier controls can be run separately.

```powershell
.venv/Scripts/python bench/run.py --games 48 --nodes 8000 --seed 42
.venv/Scripts/python bench/matrix.py --games 24
.venv/Scripts/python bench/run.py --no-feed --jobs 6 --games 200 --book bench/holdout.txt --seed 81 --no-adjudication --max-plies 300 --nodes 8000 --dev-model models/residual.nnue --dev-label "Residual JEPA" --base-model models/refined.nnue --base-mode heuristic --base-label "JEPA + rule-based"
.venv/Scripts/python bench/run.py --no-feed --jobs 4 --games 200 --book bench/holdout.txt --seed 81 --no-adjudication --max-plies 300 --nodes 8000 --dev-mode heuristic --base-mode heuristic --dev-label "JEPA + rule-based" --base-label "Baseline + rule-based"
```

The matrix covers controls and exploratory variants. The 100 confirmation openings are split across the first 40 shuffled starts (seed 81) and the remaining 60 in extension.txt. Never pool repeated runs of the same deterministic opening with the same settings as independent evidence. Use `bench/audit.py` with test IDs after PGN upload to verify completed tests. Use `bench/report.py` to rebuild the fixed-node report from local manifests. New timed tests are shown separately in the dashboard.

New local matches stay in runs, feed.json and the OpenBench database. The public export separates 153 tournament matches, two LeWM supplements and the historical Stockfish game. To preserve replays, back up runs and .openbench/Media with the SQLite database while the services are stopped. The experiment report and model weights are included separately from these ignored working directories.

</details>

## License and credits

**JEPAfish by Justin Diamond.** The source is available for personal use and research. [Request a commercial license](mailto:justindiamondhq@gmail.com?subject=JEPAfish%20commercial%20license).

- **JEPAfish software and weights.** The [JEPAfish Personal and Research License](LICENSE) permits free personal play, research, study, modification and noncommercial sharing. Retain the license and copyright notice. Credit “JEPAfish by Justin Diamond” in the documentation, interface or credits of copies and adaptations you share or host.
- **Commercial use.** Obtain a separate written license from Justin Diamond before selling, licensing for a fee, or integrating JEPAfish into a commercial product or service. This includes offering it as a free bot, opponent or analysis tool on a commercial chess site. Contact [justindiamondhq@gmail.com](mailto:justindiamondhq@gmail.com?subject=JEPAfish%20commercial%20license).
- **Whitepaper, original figures and analysis.** These are available under [Creative Commons Attribution 4.0](https://creativecommons.org/licenses/by/4.0/). When sharing, credit Justin Diamond, link to [the original study](https://jepafish.com/JEPAfish-Study.html) and the license, and indicate changes. This covers Justin Diamond’s original work, leaving individual moves, results and third-party material outside the grant.
- **JEPAfish artwork.** The original project artwork follows the [project license](LICENSE). See [artwork credits](public/logos/README.md) for third-party assets.

The current terms preserve permissions already granted for earlier releases, including the [previous ISC license](https://github.com/Justin-Diamond/JEPAfish-arena/blob/18704b63f00f0747c56c786e0e1a56d0c110b6b7/LICENSE).

The bundled chess library has its own [MIT license](engine/vendor/LICENSE). Training games came from the [Lichess open database](https://database.lichess.org/). Third-party engine names and artwork belong to their respective owners.

The separate, on-demand [Stockfish 19 Lite](public/opponents/stockfish/index.html) and [Smallbrain 7](public/opponents/smallbrain/index.html) browser ports include their source and GPL licenses. [TinyPawn v1](public/opponents/tinypawn/README.txt) uses the [MIT license](public/opponents/tinypawn/LICENSE.txt). David and Goliath choose moves in a single policy pass. Their browser builds can produce different scores or moves from the native Arena builds. The standalone JEPAfish download excludes all of these opponents.
