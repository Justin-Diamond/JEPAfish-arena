# JEPAfish Main Arena and Speed Chess

The [Main Arena](https://jepafish.com/?leaderboard=1) archive contains 35,100 games
at 60 seconds per side plus a 600 ms increment after each accepted move.
The [Speed Chess archive](https://jepafish.com/?openbench=1&event=speed)
retains the original 35,100 games at a flexible 20 ms target per move.

Each rated table uses 17,100 games between JEPAfish, NNUE Benchmark and 17 external entries. The other controls have separate fits against the external field, with a matched counterpart where available. The full 27-entry archive remains available for sensitivity analysis. The separate 1,000-game retry study contributes no rated games. The speed table pools match-level timing by move count and ACPL by sampled decision count. The speed reference is approximate.

## Reproducing the public ratings

From a checkout with Python 3 and NumPy 2, run `python bench/publish_clocks.py`.
It reconstructs the match scores from [color pairs](../public/study-data/clock-pairs.json),
checks the recorded results and fits each field separately. The original
[27-engine snapshot](../public/arena384/original-field.json) provides
the earlier game statistics and metadata. The reference list sets the new
scale independently of the old Elo offset. The script generates both
leaderboards and CSVs without network access or the private game database.

The [Computer Chess Index](https://computer-chess-index.github.io/cci/CCIRatings2.html)
E1 snapshot of December 21, 2026 supplies five single-thread references for the Main Arena. The 8 + 0.08 column documents the superseded full-field speed estimate.

| Release | Main Arena reference (60 + 0.60) | Speed reference (8 + 0.08) |
|---|---:|---:|
| Stockfish 19 unrestricted | 3,640 | 3,536 |
| PlentyChess 8.0.0 | 3,602 | 3,401 |
| Reckless 0.9.0 | 3,613 | 3,457 |
| Berserk 14 | 3,567 | 3,352 |
| Koivisto 9.0 | 3,406 | 3,209 |

The Main Arena fit sets the mean of the five releases to their published mean.
Every participant receives the same shift within that event. The procedure
preserves ranks and Elo gaps. The Main Arena matches CCI's long clock.
All Speed Chess ratings are provisional. The flexible 20 ms target per
move is not a standard CCI clock. Every speed fit, including the separate
variant comparisons, sets Stockfish 19 at its 2,400 setting to 2,400 Elo.
The unrestricted entry is independent. Each of 5,000 opening resamples
uses the same convention. The resulting intervals exclude anchor uncertainty.
Compare rating gaps within a pool. See the
[provisional speed results](../public/arena384/rated-speed-field.json).

CCI did not directly measure JEPAfish. All five references finished above it.
The 95% intervals cover variation across the 50 openings, with both colors
kept together and the offset recomputed on each of 5,000 resamples. They
exclude uncertainty from the published ratings, hardware and differing pools.
[CCI methodology](https://github.com/computer-chess-index/cci/blob/main/METHODOLOGY.md)
describes those testing conditions.

## Original 13-engine experiment (first 7,800 games)

The private run produced local standings in `runs/arena-ltc-250/standings.html`.
This round robin started from zero with a 250 ms flag tolerance. The earlier
strict-clock trial under `runs/arena-ltc/` contributes no games to this table.
Only complete, audited 100-game matches enter the standings. A host can
finish an opening pair well before the other hosts finish the match.

## Protocol

- The 13 entries in `arena_ltc_worker.py` play 100 games per matchup. All
  78 matchups use the same 50 positions from `final50.txt` in both colors.
  Each engine plays 1,200 games. The seed is 701.
- Both clocks start at 60 seconds after the opening. The runner charges
  wall time around the UCI play call and adds 0.6 seconds after each accepted
  move. A clock at or below −0.250 s triggers a loss on time unless the
  opponent lacks mating material. A smaller overrun still reduces the time
  available after the increment. This follows the [OpenBench worker's
  timemargin convention](https://github.com/AndyGrant/OpenBench/blob/master/Client/worker.py).
  A hung engine interrupts the batch for review. It does not earn a result.
- Engines use one thread and 16 MiB of hash where supported. Each of ten
  DigitalOcean shared AMD hosts runs up to eight games concurrently.
  Each host plays five opening pairs per match. The opening assignments
  rotate across hosts. The engines run under Wine on Linux. Leela uses a
  CPU backend. Both TinyPawn
  policies normally return their move immediately. The two Stockfish entries
  share a binary and only one enables strength limiting.
- No score adjudication. A third occurrence, the fifty-move rule or the
  300-ply cap can draw a game. Completed records include moves, remaining
  clocks, measured durations and the telemetry each player provides.
- No game ended in a time forfeit. CPU Leela went past nominal zero in
  78 games. The largest accepted overrun was 213.42 ms. The
  [clock audit](../public/study-data/clock-study.json) includes the effect
  of scoring the same moves under a hypothetical zero-tolerance rule.

## Interpretation

The 20 ms comparison reuses only games between these same 13 entrants.
Each Bradley–Terry fit holds the mean at their published mean rating.
This measures relative strength within the pool. A uniform improvement by
all engines would be invisible. The 2,400 Stockfish setting supplies no
rating anchor in the Main Arena. The comparison changes both available time and how engines
allocate it. Hardware and concurrency also changed. These CPU results
cannot estimate JEPAfish's strength on the AtomS3R.

The table withholds ratings until the field connects. Early ranks can swing
sharply because some engines initially play only JEPAfish. At completion,
5,000 resamples keep both colors of each opening together across every
matchup and both controls. The rating fit spreads one virtual draw per
engine across its opponents. The 95% intervals span the 2.5th to 97.5th
percentiles of the refits. For the JEPAfish minus NNUE Benchmark gap, each
refit pairs the ratings before computing the difference. The JSON also
records how often JEPAfish finishes ahead, tied and behind and how often
each rank occurs. Ties share the higher place. These frequencies show
sensitivity to the opening mix. They cannot establish the probability
of winning a new match or the accuracy of the absolute rating scale.

## Reading the local results

Use the prepared research checkout with its original binaries, networks,
archived 20 ms manifests, OpenBench database and virtual environment.
From the repository root, run `.venv/Scripts/python.exe -B bench/ltc_standings.py`
to rebuild the table from the audited files. The opponent links use the
local OpenBench server on 127.0.0.1 port 8007. During this run the cloud
monitor owns the queue and importer. Starting a separate local schedule
would risk playing the same match twice.

Results live under `runs/arena-ltc-250/`. The HTML, two CSV files and JSON are
separate from the published Arena. Each completed match gets an independent
PGN, clock, move and database check. Check `verified/` for audit receipts.
PGN files identify the local OpenBench instance. The host assignment and
flag tolerance are recorded separately in cloud queues and match manifests.
Keep the paired results and their transfer receipts together for auditing.
