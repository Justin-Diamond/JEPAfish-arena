"""Append missing matchups to the completed 13-player, 250 ms tolerance event.

Run this module locally to check the original players, copy verified results
without changing their OpenBench IDs, and write the ten disjoint work queues.
Set JEPA_LTC_FULL=1 for packing, playback, import and local standings.
"""
from collections import Counter
from itertools import combinations, product
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from openbench_local import ROOT, digest


ORIGINAL = ROOT / "runs/arena-ltc-250"
OUT = ROOT / "runs/arena-ltc-full"
OLD_LEGS = 78
SLOTS = 10
# Every player has a completed 20 ms match against Stockfish 19. This lets
# us verify the actual binary and all the weights independently of the label.
# (speed match, executable, model, mode, read native position telemetry)
INTERNAL = {
    "Tiny JEPAfish": (529, "jepa-384.exe", "dozen-million/dozen.nnue", "tuned", True),
    "Tiny NNUE Benchmark": (547, "jepa-384.exe", "benchmark384-million/benchmark.nnue", "tuned", True),
    "Tiny Latent JEPAfish": (579, "jepa-384.exe", "blind-jepa384-million/blind-jepa.nnue", "tuned", False),
    "Tiny Latent NNUE Benchmark": (601, "jepa-384.exe", "blind-benchmark384-million/blind-benchmark.nnue", "tuned", False),
    "Latent JEPAfish": (696, "super384.exe", "super-blind384/live.nnue", "super", True),
    "Tiny Searchless JEPAfish": (719, "searchless384.exe", "dozen-million/dozen.nnue", "greedy", True),
    "Oracle JEPAfish": (720, "oracle384.exe", "oracle384/live.nnue", "multioracle", True),
    "Classical Eval Benchmark": (792, "classical384.exe", None, None, False),
}
RIVALS = ("Arasan 26.1", "RubiChess 20240817", "Stormphrax 8", "ChessDux",
          "LeWM-Chess", "ChessJEPA Difference")
NEW = (*INTERNAL, *RIVALS)


def schedule(original):
    # Preserve every existing leg number, including the workers' temporary IDs.
    old = list(combinations(original, 2))
    names = original + NEW
    pairs = old + list(product(original, NEW)) + list(combinations(NEW, 2))
    if (len(old) != OLD_LEGS or len(set(names)) != len(names) or len(names) != 27
            or len(pairs) != 351 or len(set(map(frozenset, pairs))) != 351):
        raise ValueError("Wrong field or duplicate matchups")
    return names, pairs


def player_flags(pair, arena):
    """Use both native binaries when the two players have different evaluators."""
    flags = []
    binaries = {}
    for name, side in zip(pair, ("dev", "base")):
        if name == arena.FISH:
            binary, network, mode = arena.ENGINE, arena.MODEL, "super"
        elif name == arena.CONTROL:
            binary, network, mode = arena.BASE, ROOT / arena.NET, "tuned"
        elif name in INTERNAL:
            _, exe, model, mode, native = INTERNAL[name]
            binary = ROOT / "engine" / exe
            network = ROOT / "models" / model if model else None
            if not native:
                # The two latent full-window players have no named readings.
                # Classical telemetry has its own external reader in run.py.
                flags += [f"--{side}-engine", str(binary)]
                if network:
                    flags += [f"--{side}-option", "Model=../models/" + model,
                              f"--{side}-option", "Mode=" + mode]
                continue
        else:
            flags += arena.external(name, side)
            continue
        binaries[side] = binary
        flags += [f"--{side}-model", str(network), f"--{side}-mode", mode]
    if binaries:
        default = binaries["base"] if "base" in binaries else binaries["dev"]
        flags += ["--engine", str(default)]
        if "dev" in binaries and binaries["dev"] != default:
            flags += ["--dev-native", str(binaries["dev"])]
    return flags


def internal_hashes():
    """Extract only the expected input hashes, omitting old results from the bundle."""
    hashes = {}
    for name, (mid, exe, model, mode, native) in INTERNAL.items():
        speed = json.loads((ROOT / f"runs/match-{mid}.json").read_bytes())
        cfg, sha = speed["config"], speed["sha256"]
        expected = {"engine/" + exe: sha["engine" if native else "dev"]}
        if model:
            key = "dev" if native else "dev_Model"
            expected["models/" + model] = sha[key]
            if mode in ("super", "multioracle"):
                expected["models/" + model + ".pred"] = sha[key + "_pred"]
        if native:
            valid = (cfg["engine"] == exe and cfg["dev_mode"] == mode
                     and cfg["dev_model"] == Path(model).name)
        else:
            options = ["Model=../models/" + model, "Mode=" + mode] if model else []
            valid = cfg["dev_engine"] == exe and cfg["dev_option"] == options
        if not valid or cfg["base_label"] != "Stockfish 19" or speed["results"]["games"] != 100:
            raise ValueError(f"Wrong 20 ms reference for {name}")
        for rel, value in expected.items():
            if hashes.setdefault(rel, value) != value or digest(ROOT / rel) != value:
                raise ValueError(f"Changed input for {name}: {rel}")
    return hashes


def queues(pairs):
    # Give each VM five color pairs per matchup. Rotate the VM responsible
    # for each opening to distribute slow positions and opponents evenly.
    indices = range(OLD_LEGS, len(pairs))
    work = [[[leg, 10*k + (slot + leg) % SLOTS] for leg in indices for k in range(5)]
            for slot in range(SLOTS)]
    seen = Counter(tuple(item) for jobs in work for item in jobs)
    if seen != Counter(product(indices, range(50))):
        raise ValueError("Queue omission, duplicate, or previously completed matchup")
    return work


def preserve(dest, data):
    """Restartable, byte-for-byte archival copy. Never overwrite other results."""
    if dest.exists():
        if dest.read_bytes() != data:
            raise ValueError(f"Refusing to change {dest}")
        return
    with NamedTemporaryFile(dir=dest.parent, delete=False) as tmp:
        tmp.write(data)
    Path(tmp.name).rename(dest)


def stage():
    import arena_ltc_worker as arena
    import ltc_standings as standings
    if arena.OUT != OUT or len(arena.PAIRS) != 351:
        raise RuntimeError("Use JEPA_LTC_FULL=1")
    arena.verify_core()
    hashes = internal_hashes()
    openings = [title for title, _ in arena.run.schedule(arena.options(0, 1))]
    # Confirm the entire 20 ms roster agrees by names AND opponent combinations.
    _, speed = standings.baseline(arena.NAMES)
    if set(speed) != set(map(frozenset, arena.PAIRS)):
        raise ValueError("Roster differs from the original 27-player field")
    prior = standings.matches_in_progress(
        ORIGINAL, set(map(frozenset, arena.PAIRS[:OLD_LEGS])), arena.TC, sorted(openings))
    if len(prior) != OLD_LEGS or {m["id"] for m in prior.values()} != set(range(875, 953)):
        raise ValueError("Missing audited original matches")
    for group in ("replays", "verified", "cloud", "incoming"):
        (OUT / group).mkdir(parents=True, exist_ok=True)
    plan = []
    for leg, pair in enumerate(arena.PAIRS):
        row = dict(leg=leg, dev=pair[0], base=pair[1], games=100)
        plan.append(row)
        if leg >= OLD_LEGS:
            continue
        mid = row["reused_id"] = prior[frozenset(pair)]["id"]
        path = ORIGINAL / f"match-{mid}.json"
        manifest = json.loads(path.read_bytes())
        cfg = manifest["config"]
        receipt = ORIGINAL / "verified" / f"{mid}.txt"
        if (manifest["cloud"]["leg"] != leg or manifest["openings"] != openings
                or (cfg["dev_label"], cfg["base_label"]) != pair or cfg["hash"] != 16
                or not cfg["no_adjudication"] or cfg["max_plies"] != 300
                or manifest["sha256"]["book"] != digest(arena.BOOK)
                or not receipt.read_bytes().startswith(f"#{mid} verified 100 legal games, 50 paired starts,".encode())):
            raise ValueError(f"Unmatched protocol for match {mid}")
        for number in range(1, 101):
            game = f"replays/{mid}-{number}.json"
            preserve(OUT / game, (ORIGINAL / game).read_bytes())
        preserve(OUT / path.name, path.read_bytes())
        preserve(OUT / "verified" / receipt.name, receipt.read_bytes())
    def save(name, data):
        preserve(OUT / name, json.dumps(data, indent=2).encode())
    save("plan.json", dict(players=arena.NAMES, tc=arena.TC, time_margin_ns=250_000_000,
                           openings=openings, book_hash=digest(arena.BOOK), internal=hashes, matches=plan))
    for slot, work in enumerate(queues(arena.PAIRS)):
        save(f"cloud/queue-{slot}.json", work)
    print("Verified 7,800 carried games, queued 27,300 new games on ten hosts")
    standings.refresh()


if __name__ == "__main__":
    os.environ["JEPA_LTC_FULL"] = "1"
    stage()
