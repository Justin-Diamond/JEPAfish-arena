"""Publish replayable pilot records and progress to the Arena.

Run with --watch to poll for new exports or --check for a read-only audit.
Only matches with a completed audit, replay catalogue entry and game files
are exposed. The tournament standings are stored separately.
"""
import argparse
import json
import sys
import time

from pilot_replays import ROOT, SUPER, GRID, OUT, INDEX, catalogue, read
from four_replays import write

TARGET = OUT / "profiles.json"
MODELS = ROOT / "models"


def states():
    """The scheduled grid training exports named first, then blind."""
    progress = {}
    for name, folder, net, sidecar in (
        ("Oracle JEPAfish", "oracle384", "live.nnue", True),
        ("Oracle Benchmark NNUE", "oracle-benchmark384", "live.nnue", True),
        ("Benchmark NNUE Large", "benchmark-large384-million", "large.nnue", False),
        ("Grid CNN 384 named (48k)", "grid384", "named.jpc", False),
        ("Grid CNN 384 blind (48k)", "grid384", "blind.jpc", False),
    ):
        directory = MODELS / folder
        weights = directory / net
        manifest = weights.with_suffix(".json")
        started = directory.is_dir()
        if net == "blind.jpc":
            started = (directory / "named.json").is_file() or weights.is_file()
        ready = manifest.is_file() and weights.is_file()
        if sidecar:
            ready = ready and (directory / "live.nnue.pred").is_file()
        if ready:
            expected = 48000 if folder == "grid384" else 1000000
            ready = read(manifest)["training_games"] == expected
        progress[name] = "Trained" if ready else "Training" if started else "Queued"
    return progress


def audited():
    for stamp in SUPER.glob("*.verified"):
        summary = stamp.with_suffix(".json")
        if not summary.is_file():
            continue
        row = read(summary)
        if row.get("error") is not False:
            continue
        if stamp.read_text(encoding="utf-8-sig").startswith(
                f"#{row['id']} verified {row['games']} legal games"):
            yield row

    reports = GRID / "results.json"
    if not reports.is_file():
        return
    for row in read(reports)["matches"]:
        stamp = GRID / f"{row['id']}.verified"
        if not stamp.is_file() or row.get("verified") is not True:
            continue
        proof = read(stamp)
        if proof["sha256"] == row["sha256"] and proof["message"].startswith(
                f"#{row['id']} verified {row['games']} legal games"):
            yield row


def build():
    available = {}
    for item in catalogue(INDEX):
        test = item["test"]
        number, n = test["id"], test["games"]
        if test["scope"] != "pilot" or not test["finished"] or len(item["games"]) != n:
            continue
        if all((OUT / f"{number}-{g}.bin").is_file() for g in range((n + 9)//10)):
            available[number] = test

    matches = {}
    for row in audited():
        number = row["id"]
        if number not in available:
            continue
        test = available[number]
        assert number not in matches
        assert all(test[k] == row[k] for k in ("dev", "base", "games", "tc")), number
        w, d, l = [row.get(long, row.get(short)) for long, short in
                   (("wins","w"), ("draws","d"), ("losses","l"))]
        assert (w, d, l) == (test["wins"], test["draws"], test["losses"])
        assert w + d + l == row["games"]
        assert abs(row["scorePct"] - 100 * (w + .5*d) / row["games"]) < .005
        # The OpenBench array order is lower, estimate, upper. Grid reports
        # already supply these as named fields, including any null endpoints.
        interval = row.get("openbench_elo_lower_point_upper")
        lo, delta, hi = interval or [row.get(k) for k in ("lo", "delta", "hi")]
        matches[number] = dict(id=number, dev=row["dev"], base=row["base"],
            games=row["games"], w=w, d=d, l=l, scorePct=row["scorePct"], tc=row["tc"],
            devStats=row["devStats"], baseStats=row["baseStats"], lo=lo, hi=hi, delta=delta)
    return dict(matches=[matches[k] for k in sorted(matches, reverse=True)], states=states())


def update(check=False):
    payload = build()
    raw = (json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n").encode()
    old = TARGET.read_bytes() if TARGET.is_file() else None
    if check:
        if raw != old:
            raise ValueError("profiles.json differs from the published pilots or current training status")
    elif old != raw:
        TARGET.parent.mkdir(exist_ok=True, parents=True)
        write(TARGET, raw)
    else:
        return
    print(time.ctime(), "Verified" if check else "Published", len(payload["matches"]),
          "matches", payload["states"], flush=True)


def main():
    if not __debug__:
        raise RuntimeError("Validation requires Python assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--watch", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if not args.watch:
        update(args.check)
        return
    sys.stderr = sys.stdout
    print(time.ctime(), "Watching pilot replays and model exports", flush=True)
    last_error = None
    while True:
        try:
            update()
            last_error = None
        except (PermissionError, FileNotFoundError, json.JSONDecodeError) as exc:
            if str(exc) != last_error:
                print(time.ctime(), "Retrying after a concurrent write", exc, flush=True)
            last_error = str(exc)
        time.sleep(10)


if __name__ == "__main__":
    main()
