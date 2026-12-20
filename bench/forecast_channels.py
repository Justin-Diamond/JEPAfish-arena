"""Check how the named coordinates enter the actual four-ply window choice.

Run after super384_quality.py. --check also works from the portable data and
published weights alone. No moves are searched and no thresholds are tuned.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from test_engine import chess, embed, forecast, np, unpack

PANEL = ROOT / "runs/super384/quality.json"
OUT = ROOT / "public/study-data/forecast-channels.json"


def window(drift):
    return 20 if drift <= .0008 else 60 if drift >= .0028 else 40


def build():
    if PANEL.exists():
        panel = json.loads(PANEL.read_bytes())
        hashes = [panel["hashes"]["models/super384/live.nnue" + suffix] for suffix in ("", ".pred")]
        boards = [dict(source=b["source"], fen=b["fen"], drift=b["players"]["super"]["driftMse"],
                       window=b["players"]["super"]["windowCp"]) for b in panel["boards"]]
    else:
        published = json.loads(OUT.read_bytes())
        boards, hashes = published["boards"], published["sha256"]
    assert len(boards) == len({r["source"] for r in boards}) == 500
    files = [ROOT / "public/engine" / s for s in ["JEPAfish-384.nnue", "JEPAfish-live.pred"]]
    assert hashes == [hashlib.sha256(p.read_bytes()).hexdigest() for p in files]
    net = unpack(files[0], [(768,192),(192,),(9,384),(9,)])
    head = unpack(files[1], [(64,384),(64,),(384,64),(384,)])
    named = np.arange(384) % 192 >= 180
    terms = []
    for r in boards:
        b = chess.Board(r["fen"])
        x = embed(b, net, b.turn)
        sq = (forecast(x, head) - x) ** 2
        assert abs(sq.mean() - r["drift"]) < 1e-7
        assert window(sq.mean()) == r["window"]
        terms.append(sq)
        r["withoutNamedWindow"] = window(sq[~named].mean())
        r["namedOnlyWindow"] = window(sq[named].mean())
    all_sq = np.array(terms)
    counts = {k: sum(r[k] != r["window"] for r in boards)
              for k in ("withoutNamedWindow", "namedOnlyWindow")}
    return dict(
        method="Recompute all 384 squared forecast changes. Change only which terms enter the mean, "
               "retaining the original thresholds and the complete encoder and predictor inputs. "
               "No retraining, new searches or game results.",
        sha256=hashes, namedCoordinates=24, positions=len(boards),
        namedSharePct=round(100 * all_sq[:,named].sum() / all_sq.sum(), 3),
        changed=counts, boards=boards)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    opts = cli.parse_args()
    result = build()
    if opts.check:
        assert json.loads(OUT.read_bytes()) == result
    else:
        OUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print({k:v for k,v in result.items() if k not in ("boards", "sha256")})
