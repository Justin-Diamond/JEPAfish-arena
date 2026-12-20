# Local OpenBench comparisons

Run from the JEPAfish folder in PowerShell with the trained weights, engine executable, pinned OpenBench checkout, and local OpenBench service on port 8007. The environment needs the OpenBench requirements and the Python chess package.

```powershell
.venv/Scripts/python -u bench/run.py --games 24 --nodes 8000 --seed 42
.venv/Scripts/python -u bench/run.py --dev-mode adaptive --dev-label "JEPA adaptive" --games 2 --movetime 650
.venv/Scripts/python -u bench/run.py --games 100 --nodes 8000 --no-feed --jobs 4 --no-adjudication --max-plies 300
.venv/Scripts/python bench/audit.py 1
```

The first command uses models/jepa.nnue and models/baseline.nnue in plain mode. Change --dev-model, --base-model, --dev-mode, --base-mode, --dev-label, --base-label as needed. Only one worker may own the dashboard's feed.json. Parallel matches require --no-feed and still produce replays. Each job uses two independent UCI engine processes and searches one side at a time. For wall-time comparisons, avoid competing jobs. Fixed nodes is a cap per move. The one-ply players can stop far below it.

For a two-game exhibition, start `npm run dev` and open [New match in the local Arena](http://127.0.0.1:5180/?lab=1). Choose Benchmark NNUE or any installed championship opponent. The `benchmark` and `field-*` presets require `models/JEPAfish-v1.nnue` and its `.pred` file. The control uses `models/million-baseline.nnue`. The local worker records the names `JEPAfish v1` and `Benchmark NNUE (lab)` to keep those games outside the official tournament. The Arena shows the familiar player names. Historical experiments retain their original files. The older supervised comparison is available as `flex6-v-baseline`.

## Other search limits and external opponents

Choose one of `--nodes 8000`, `--movetime 25` (milliseconds per move) and `--depth 4` (plies). These yield N=8000, MT=25 and D=4 respectively. A fixed depth can require very different amounts of work by position or engine. Use the actual node and wall-time totals in each pair to measure that cost.

For a depth handicap between two JEPA players add `--base-depth 5` to `--depth 4`. The base player then searches five plies in both games. The PGN uses SearchLimit for the challenger, with WhiteLimit and BlackLimit for the two color-specific budgets. Each report includes the requested limit alongside the completed depth.

For a local UCI opponent use `--base-engine` in place of `--base-model` and `--base-mode`. Pass `--base-option NAME=VALUE` once per additional UCI setting. Include any strength limit in the label to distinguish it from the full engine in results.

```powershell
.venv/Scripts/python bench/run.py --dev-mode heuristic --dev-model models/refined.nnue --dev-label "Heuristic JEPA" --base-engine .rivals/stockfish-sf_19/stockfish-windows-x86-64-universal.exe --base-label "Stockfish 19 limit 1800" --base-option UCI_LimitStrength=true --base-option UCI_Elo=1800 --movetime 25 --games 80 --book bench/holdout.txt --seed 81 --no-adjudication --max-plies 300 --no-feed
```

The worker sets Threads to one and applies `--hash` when supported. It disables OwnBook and Position learning by default. It records the actual executable digest, UCI identity, effective options sent to the engine and hashes of discoverable EvalFile or NNUE file weights. The external engine reports only its own UCI data. Unavailable readings such as NPS or concepts stay blank. If node counts are missing, the pair's `base_missing_nodes` counts the affected moves and the total nodes reported can understate the work done.

Engine strength settings are specific to each implementation and time control. Interpret results as relative to the named configuration. A configured UCI_Elo does not establish a human rating or a rating on any public engine list.

## Local speed and parity

Run `.venv/Scripts/python bench/speed.py` with a copy of the previous executable at `engine/jepa-reference.exe` and a candidate at `engine/jepa.exe`. The default experiment uses the refined model, heuristic mode, one active search at a time and a fresh 16 MiB hash per search. Each engine searches 32 opening positions twice with reversed order and a 60,000 node limit. `--tuned` includes an additional candidate in tuned mode. It only checks search parity between the two heuristic players. A nonzero exit and a list of differences indicate any change in score, best move, PV, depth or nodes.

`runs/speed.json` contains the position-level records and process memory measurements on Windows. The timer starts at the go command and ends on bestmove. It includes UCI transfer and excludes startup, loading, position setup and hash clearing. Use an idle machine and repeat measurements before drawing conclusions from small speed differences. This benchmark neither creates OpenBench tests nor changes game results.

## Method

This project uses a custom local Python UCI worker. It launches prebuilt local binaries with model files, publishes live engine telemetry, and validates moves with python-chess. It creates a fixed-game workload, machine and result record through the local OpenBench ORM. The owner local-jepa-worker has no usable password or interactive login. The worker sends authenticated requests to OpenBench's loopback client endpoints for each completed pair. OpenBench itself records W/D/L and pentanomial statistics, computes paired relative Elo, and archives uploaded PGNs. No external service, GitHub engine build, FastChess installation or distributed scheduler is involved.

The book format is one line per opening with an opening name, a vertical bar, and space-delimited SAN moves. A seeded shuffle selects unique positions. Each opening is played twice with colors reversed. The 64 built-in starts support up to 128 games. Use --book with a larger book for larger runs. Checkmate, stalemate, insufficient material, threefold repetition, fifty moves, and automatic draw rules apply. At the ply limit including opening plies the result is a draw. By default both players must report at least nine pawns in favor of the same color for eight consecutive half-moves for score adjudication. Missing scores disable that adjudication window. For confirmation use --no-adjudication. The all-latent policy may have no numerical score.

The server receives pairs in book order. On crash or illegal move the test stops with its error flag set. Treat incomplete tests as unusable. Historical and current experiments can use overlapping openings, so combining results naively overstates the evidence. Fixed-game pass/fail is a score comparison. Use paired confidence intervals and new held-out openings to judge evidence. A degenerate sample with no variation in pair outcomes has no useful empirical uncertainty estimate.

## Outputs and checks

- runs/match-ID.json records file digests, settings, openings and final results. New runs include per-pair Dev points in White/Black order and timing. The player-to-move score in PGN is converted to White's perspective in telemetry. Each entry's ply is the position actually searched.
- runs/replays/ID-ROUND.json stores each full PGN and frames for replay. The server bundles compressed PGNs every 15 seconds or so. If audit reports a pending archive after a match, wait for the next bundle. The audit checks legal moves, result counts, paired starts, score histograms, concept coverage and agreement between database, served archive and dashboard files.
- .venv/Scripts/python bench/smoke.py --jobs 2 --no-feed runs short integration games in a disposable database on a random loopback port. It leaves the real tests and dashboard feed untouched.
- .venv/Scripts/python bench/guard_nps.py applies one guard to the pinned OpenBench workload summary view. Run before starting the local server. It treats aggregate zero-millisecond timings as unavailable and displays zero NPS. Without the guard the upstream view divides by zero for very short searches. It changes no results, ratings, records or engine code. Existing servers using --noreload pick up the guard on restart.
- Early tests used the engine's truncated UCI milliseconds, occasionally all zeros. New manifests include dev_wall_ns and base_wall_ns. For these, OpenBench throughput uses the elapsed UCI request-and-response time including transport and player setup, aggregated before rounding. Raw engine timings remain in telemetry and in each pair's dev_uci_ms and base_uci_ms. Do not compare NPS across those two timing definitions.

## JEPAfish championship

The public round robin pairs 18 players across 153 matches. Each plays 1,700 games, including 100 against every other player. JEPAfish and Benchmark NNUE play their direct match on 50 starts from `retest100.txt` with seed 903. All other matches and the 800 calibration games use 50 starts from `final50.txt` with seed 701. Each opening is played in both colors. The worker requests 20 ms per move with one thread and a 16 MiB hash where supported. There are no time forfeits. Draws include games reaching 300 plies. Clock measurements include UCI overhead. Conditions vary on a shared host.

We fit one rating per player from the full round robin, using a Bradley–Terry model with a half point for draws. One additional draw per player spread across the field keeps the fit finite even for a sweep. This adjustment only applies to the rating estimate. The average of the two local ratings is set to their average separate calibration against Stockfish 19 at four UCI settings. The 95% intervals resample 50 complete opening pairs 5,000 times across matches and calibrations. The direct match uses an independent resample. See [rating estimator](rr_ratings.py) and [assembly and verification](round_robin.py). A two-engine match score can disagree with a full-field ranking.

The runnable weights are included. To train them again, start from the repository root with the development dependencies in the [main guide](../README.md). The first 600 shards reside under `data/`. You may point both `--cache` arguments at a separate data drive for the remaining 1,404. The fast encoder is optional. The one-million-game run held out 2,000 games, used 54,759,348 eligible training positions and fit each frozen-encoder predictor on 50,759,348 starts. The full run used a CUDA GPU, 20 in-memory training blocks and ten evaluator epochs.

```powershell
.venv/Scripts/python training/download.py
.venv/Scripts/python training/prepare.py
.venv/Scripts/python training/expand.py
.venv/Scripts/python training/expand.py --extra
.venv/Scripts/python training/million_data.py --cache . --fast
.venv/Scripts/python training/million.py --cache .
```

### Preserve the featured game

The public [Stockfish 19 win](https://justin-diamond.github.io/JEPAfish/?test=82&game=81&ply=62&view=projection) has a permanent address at test 82, game 81. It belongs to the earlier tournament. Keep `official/historic.bin` and `official/examples.bin` from the published archive. They contain the original game and forecasts, so a clean checkout can export new games without the earlier lab’s files.

OpenBench assigns its own IDs. The exporter rejects a new tournament pairing with ID 82 to protect that link. If your local database has already passed 82, no setup is necessary. For a **new, empty** SQLite lab that will publish a tournament, you can start IDs at 83. Run this once from the repository root after migrations, before starting OpenBench. It stops if the test table or its sequence has been used.

```powershell
@'
import sqlite3
from contextlib import closing
with closing(sqlite3.connect("file:.openbench/db.sqlite3?mode=rw", uri=True)) as db, db:
    db.execute("BEGIN IMMEDIATE")
    if db.execute("SELECT 1 FROM OpenBench_test LIMIT 1").fetchone() or db.execute(
        "SELECT 1 FROM sqlite_sequence WHERE name = 'OpenBench_test'"
    ).fetchone():
        raise SystemExit("Existing lab. No changes made.")
    db.execute("INSERT INTO sqlite_sequence(name, seq) VALUES ('OpenBench_test', 82)")
'@ | .venv/Scripts/python -
```

If a completed pairing already uses 82, keep a backup of the run. Move its `runs/match-82.json` manifest out of the active `runs/` directory before repeating the corresponding stage. The launcher can then assign the pairing a new ID. Repeat judging and final assembly so the manifest, audit, PGNs and replay URLs all refer to the same test.

### Run the tournament

Run the local OpenBench service before starting the comparisons. Build the native and browser packages using the [engine instructions](../engine/README.md). Install the external opponents listed in [field.json](field.json) separately. [ChessDux](chessgpt/README.md) requires the supplied adapter and original weights. [ChessJEPA Difference](../JEPA_RIVALS.md) uses a separate Python and CUDA environment. The shared-board diagnostic supplies move history to every player. The game judge draws up to four decisions per game and uses a separate 12,000-node search per proposed move and best continuation. The 48 shared boards use a 60,000-node judge.

```powershell
$env:JEPAFISH_STUDY = 'million'
$env:PYTHONUTF8 = '1'
.venv/Scripts/python bench/million_controls.py --jobs 7
.venv/Scripts/python bench/components.py training
.venv/Scripts/python bench/components.py forecast
.venv/Scripts/python bench/components.py full --jobs 5
.venv/Scripts/python bench/forecast_cost.py --size 298k
.venv/Scripts/python bench/forecast_cost.py --size 1m
.venv/Scripts/python bench/v1_control.py
.venv/Scripts/python bench/expanded.py rivals --jobs 12
.venv/Scripts/python bench/expanded.py rivals-gpu --jobs 1
.venv/Scripts/python bench/expanded.py rival-judge --jobs 3
.venv/Scripts/python bench/expanded.py field --jobs 12
.venv/Scripts/python bench/expanded.py gpu --jobs 1
.venv/Scripts/python bench/expanded.py judge --jobs 3
.venv/Scripts/python bench/common.py --expanded
.venv/Scripts/python bench/memory.py --expanded
.venv/Scripts/python bench/round_robin.py --final --out-dir .
```

The game launcher skips completed matches. The judge can run alongside its corresponding workers with `--watch`. For a preview omit both `--final` and `--out-dir .`. The final build requires every pairing, calibration, audit and measurement. It verifies game identities, result totals, published PGN labels, replay hashes, player files and judge samples. Keep results from different builds separate.

### Export the replay archive

To rebuild the site from the published archive, run `npm run build:official` after installing JavaScript dependencies. The static build reads the checked-in files. Only a new replay export needs the local worker files and Vite.

For a new tournament, keep `npm run dev` running in another terminal at `http://127.0.0.1:5180`. Vite serves `/api/projection` using the research executable `engine/jepa.exe` and the model files under `models/`. The exporter requests illustrations for the first game against Benchmark NNUE and verifies the forecast for the chosen move at ply 24 before writing the replay batches. If that request returns no result, check that Vite is serving this checkout, the research engine supports `project`, and the evaluator and predictor digests match the direct test’s manifest.

```powershell
.venv/Scripts/python bench/export_replays.py
npm run build:official
```

To rebuild the report directly from the published snapshot and the saved measurements, run `.venv/Scripts/python bench/standings.py`. Reproduce the scaling comparison with `.venv/Scripts/python bench/training_returns.py`. The [paired controls](training_pairs.json) include two 400-game matches for each expansion. The change in playing strength uses fixed node budgets without live forecast scoring. These matches and the three [component tests](components.py) do not contribute to the round robin.

### Stockfish rating calibration

The [100-game calibration match](https://justin-diamond.github.io/JEPAfish/?games=274) uses Stockfish 19 with `UCI_LimitStrength=true` and `UCI_Elo=2800`. It helps anchor the ratings and is excluded from the round-robin records. The [featured win](https://justin-diamond.github.io/JEPAfish/?test=274&game=22&ply=53&overview=1) opens before Black’s move 27. The search line finds mate. The optional JEPA projections show legal continuations matching the forecast, which can differ from the search line.

To regenerate `calibration/` from verified local files, keep Vite running and call `.venv/Scripts/python bench/export_calibration.py 274 22 53`. The arguments are the OpenBench test, game and ply. The exporter verifies the limited-strength configuration, identity of the release weights and both projection views at the featured ply.

### Supplemental LeWM-Chess games

The [LeWM-Chess archive](https://justin-diamond.github.io/JEPAfish/?games=lewm) has its own 200 games and filters. These games do not enter the round-robin standings or ratings. The [study script](lewm/study.py) audits both matches and writes their PGNs and `bench/lewm/result.json`. Run `.venv/Scripts/python bench/export_supplement.py` after the audit to rebuild `supplement/` from the local replays. The static build checks the separate match IDs, scores and original PGN digests.

### Isolating prediction from search

[Component games](components.py) compare the supervised evaluator, the predictively trained evaluator with forecast scoring disabled, and the full engine. [Move quality](move_quality.py) gives all three the same 2,839 positions. Only differing moves need a fresh Stockfish judgment. Run `.venv/Scripts/python bench/move_quality.py --jobs 3` with the local validation shards and judge installed. The [published board records](move_quality.json) include the identical moves as well. For the [timing study](efficiency.py), suspend tournament play, then run `.venv/Scripts/python bench/efficiency.py`. This last test verifies the exact depth-six and depth-eight node counts against [the earlier paired searches](forecast_cost_1m.json). Timings will vary by machine.

The [score blend test](blend.py) compares the final configuration against an otherwise identical version using only its neural value for static scoring. Run `.venv/Scripts/python bench/blend.py --jobs 2` with the research binary and its Zig compiler present. It creates an experiment-only binary under `runs/ablate-blend/` and verifies full-arm parity on 300 openings before playing 400 paired games. The control uses the identical network and predictor hashes. The test checks each side’s static score after the standard OpenBench audit. Neither this test nor the other component matches change the rated schedule. [Full scores and parity searches](isolate_blend.json)

The [LeWM supplement](lewm/) contains two independent 100-game comparisons. The games use the same openings and are accessible through [the Arena](https://justin-diamond.github.io/JEPAfish/?games=lewm). They do not change the round-robin ratings. The [survey](../JEPA_RIVALS.md) distinguishes how each engine uses its predictor.

### Rebuild the paper

Use the audited championship snapshot, the published measurement JSON files and the LeWM results. The figure generator requires Python with ReportLab and NumPy. The paper builder uses Tectonic. The paired gap script reads the published PGN archive, verifies all 18 ratings and intervals against the snapshot inside it, and computes the JEPAfish minus Benchmark NNUE difference within each of 5,000 joint resamples. To typeset from the self-contained [source archive](../JEPAfish-source.zip), extract it in a fresh directory and run `tectonic main.tex`.

```powershell
python bench/paired_gap.py
python paper/figures.py --out-dir runs/paper-qa/figures
python paper/footprints.py --snapshot championship.json --out-dir runs/paper-qa/figures
Copy-Item -LiteralPath runs/paper-qa/figures/footprints.svg -Destination paper/footprints.svg
python bench/paper.py
python bench/standings.py
```

## Earlier 148,000-game study

**JEPAfish v1** uses the adaptive forecast for root scoring. The first screening book used 300 openings. The subsequent 50-opening pilot selected the entry. The championship uses a separate 50-opening book with no repeated source game, eighth-ply board or final starting board across the three books. See [selection and training](../ADAPTIVE.md).

The reference, field and local tests use 20 ms per move, seed 701, one engine thread, a 16 MiB table where available, and a 300-ply limit. The local server receives complete game pairs. The configured external binaries, dependencies and options are in [field.json](field.json). The dashboard's exhibition games use the current release, a separate opening book and longer move budgets. Archive verification and ACPL sampling read the original replays.

Run these commands from the project directory with the local OpenBench server running and the opponent builds present. The launcher reuses successful match logs. Keep results from different builds and time controls in separate workspaces. The ChessJEPA adapter requires its own CUDA environment. Its tests run sequentially, while the CPU tournaments use up to ten pairs in parallel.

~~~powershell
.venv/Scripts/python bench/championship.py all
.venv/Scripts/python bench/score_championship.py --jobs 4
.venv/Scripts/python bench/common.py
.venv/Scripts/python bench/memory.py
.venv/Scripts/python bench/compile_championship.py --final
.venv/Scripts/python bench/publish_championship.py
~~~

The earlier Benchmark NNUE match used a separate book and seed. The following command reproduces the settings of test 133. OpenBench will assign a new test ID. Wall-clock results can vary.

~~~powershell
.venv/Scripts/python -u bench/run.py --dev-label JEPAfish --dev-model models/flex6.nnue --dev-mode foresight --base-label "Benchmark NNUE" --base-model models/hq-baseline.nnue --base-mode tuned --book bench/retest100.txt --games 100 --seed 903 --jobs 10 --max-plies 300 --no-feed --no-adjudication --movetime 20
~~~

To inspect a partial tournament use the compile command without `--final`, then run `.venv/Scripts/python bench/standings.py`. The complete build checks the expected roster, engine and model hashes, sample counts, position reports, game scores and verified OpenBench archives. The offline HTML and downloadable PGN archive read the same local JSON. The separate spreadsheet is a snapshot.

The Stockfish calibration fits a single rating against the four UCI levels by equating total expected points under the standard 400-point logistic scale to observed points. A rival's rating is the fitted candidate rating plus its direct Elo difference. This star-shaped schedule provides no direct games between external rivals. It is especially uncertain when an opponent wins nearly every game. Raw settings and fitted ratings are local, with no conversion to public engine or human ratings.

The 95% rating intervals resample complete opening pairs across all legs using the same opening weights in a draw. Short tests use the common subset. A perfect sweep leaves the estimated gap unbounded. For n independent pair sweeps, the 95% one-sided lower bound on sweep probability is 0.05 raised to 1/n. This also conservatively bounds the expected score fraction below. The resulting relative bound is displayed in the row notes. OpenBench's nominal match intervals are separate. The table shows an open end for its probability clamp at 0.001 or 0.999.

All clocked games are susceptible to concurrent CPU load and Windows timer granularity. Depth and node counting differ across engines. NPS divides total reported nodes by wall time for that side, including UCI transport. The one-pass policies run to completion. Lc0 uses CPU DNNL and its included network. The external ChessJEPA demonstration uses an RTX 5060, the original graph weights and an independently checked adapter. Inputs, caps, opponent effects and judging limits are described in [ACPL](../ACPL.md), [common positions](../COMMON.md) and [JEPA rivals](../JEPA_RIVALS.md).

