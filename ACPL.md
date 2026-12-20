# Estimating move quality from OpenBench replays

[bench/acpl.py](bench/acpl.py) reports **sampled average centipawn loss (ACPL)** for each engine in each completed test. Lower values mean smaller losses under the judge’s evaluation. This is a move-quality diagnostic. Opponents, positions and time controls all affect it, so compare matched tests and use game results for playing strength.

## Run or resume

From the project root, run the following command to score test 51.

```powershell
.venv/Scripts/python.exe -B -u bench/acpl.py 51 --jobs 2
```

Pass multiple test IDs or inclusive ranges separated by spaces. The tool accepts one to eight workers. It reads completed matches in `runs/match-ID.json` and game archives in `runs/replays/ID-GAME.json`. It performs analysis locally and never submits a match.

The [championship](Championship.html) uses 12,000 nodes per search and four workers with a dedicated `runs/final-judge` cache. Run `.venv/Scripts/python bench/score_championship.py` to process all completed tests on its final opening book. The [shared board study](COMMON.md) uses a separate budget of 60,000 nodes.

The default budget is 20,000 nodes per search. For a different budget, pass `--nodes` with a separate `--out` directory. Repeat the same command after interruption. The tool checkpoints every ten games, reuses completed games, and checks the match, replay, judge and configuration fingerprints before resuming. Run a single writer per output directory.

## Sampling

1. Replay the main line from the PGN and identify the actual mover at each ply. The reported ply in that player’s frame must match the board. This excludes opening-book moves and stale readings from the opponent.
2. Exclude terminal positions, the final recorded move and positions with only one legal choice. Split each engine’s eligible decisions in chronological order into two halves. The earlier half receives the extra decision when the count is odd.
3. Select one move per nonempty half. The first 64 bits of SHA-256 of `acpl-v1|opening|color|stage` give a deterministic percentile. Color is 0 for White and 1 for Black. Stage is `early` or `late`. Selection uses neither engine labels nor the judge's scores. A short game can contribute fewer than four decisions.

## Judging

The judge is the local Stockfish 19 universal executable at full strength with one thread, a 16 MiB hash and one principal variation. Each sample gets two independent searches from the **same position with the original game history**. The first is unrestricted and the second uses UCI `searchmoves` to force the recorded move. Both receive the same node budget and a new UCI game reset. Actual node counts can vary slightly around the target.

Both scores use the mover’s perspective. Clip each to ±1,000 cp, treating a forced win by mate as +1,000 and a forced loss as −1,000 regardless of distance. When the played move equals the unrestricted best move, assign zero loss. Otherwise use `min(1000, max(0, best_cp - played_cp))`. The second search can score the played move higher because its entire budget goes to one candidate.

ACPL is the arithmetic mean over sampled decisions. The cap limits how much extreme scores affect it and can hide mistakes in already decisive positions. Exact best-move agreement also depends on search depth and tied alternatives. Stockfish is a separate judging process, but using the same engine family as a contestant may favor that contestant.

## Output

- `runs/acpl/summary.json` maps test IDs such as `"51"` to completed summaries. Each summary contains `games`, `tc`, `base_tc`, the judging `method`, and the `dev` and `base` engine rows. These roles follow the players through both colors.
- `runs/acpl/51.json` contains the test's `inputs`, `complete` flag and per-game `records`, plus summary fields once complete. Every sampled decision includes its ply, FEN, player role, color, phase, both UCI recommendations and scores, match flag and loss.

| Engine field | Meaning |
|---|---|
| `label`, `side` | Engine label and OpenBench role |
| `n`, `early_n`, `late_n`, `eligible` | Sample size, split by phase, and total eligible decisions |
| `acpl`, `median_cp` | Mean and median sampled loss in centipawns |
| `ge50_pct`, `ge100_pct`, `ge200_pct` | Percent losing at least 50, 100 or 200 cp, including larger losses |
| `best_pct` | Percent matching the unrestricted top move exactly |
| `clusters`, `ci95_cp` | Number of represented openings and approximate 95% interval for ACPL |

All percentages use 0–100 units. The interval resamples opening pairs with replacement 2,000 times using seed 81, keeping both colors and all sampled decisions from each opening together. It uses the 2.5th and 97.5th percentiles of the resulting move-weighted means. It is absent with fewer than two represented openings. It describes variation across openings and does not capture systematic errors in the judge.
