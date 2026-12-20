"""Pack only the separately audited LeWM-Chess comparison for Arena."""

from hashlib import sha256
import json
import re

from export_replays import ROOT, pack_match, published, read, store, validate_ids


def export():
    study = ROOT / "bench" / "lewm"
    output = ROOT / "supplement"
    data = read(study / "result.json")
    main = read(ROOT / "championship.json")
    matches = data["matches"]
    expected = {
        "JEPAfish (supplement)": "JEPAfish-vs-LeWM.pgn",
        "Benchmark NNUE (supplement)": "Benchmark-NNUE-vs-LeWM.pgn",
    }
    if len(matches) != 2 or {m["dev"] for m in matches} != set(expected):
        raise ValueError("Expected both LeWM-Chess comparison matches")
    validate_ids(matches)
    official = main["matches"] + main.get("benchmarkMatches", []) + main.get("rivalMatches", [])
    if {m["id"] for m in matches} & {m["id"] for m in official}:
        raise ValueError("Supplemental test IDs must be distinct from the championship")
    output.mkdir(exist_ok=True)
    games, tests = [], []
    for match in matches:
        test, dev, base = match["id"], match["dev"], match["base"]
        if (base != "LeWM-Chess" or match["error"] or match["games"] != 100
                or not match["audit"].startswith(f"#{test} verified 100 legal games, 50 paired starts,")):
            raise ValueError(f"Expected a complete audit for #{test}")
        pgn = (study / expected[dev]).read_bytes()
        if sha256(pgn).hexdigest() != match["pgnSha256"]:
            raise ValueError(f"Changed PGN for #{test}")
        entries = re.split(r"\n\n(?=\[Event )", published(pgn.decode("utf8")).strip())
        if len(entries) != match["games"]:
            raise ValueError(f"Wrong PGN game count for #{test}")
        games.extend(pack_match(output, test, dev, base, match["games"], entries))
        tests.append({k: match[k] for k in (
            "id", "dev", "base", "games", "tc", "wins", "draws", "losses"
        )})
        print("Packed supplemental test", test, dev, "vs", base)
    store(output, "games", games)
    (output / "index.json").write_text(
        json.dumps({"tests": tests}, indent=2) + "\n", encoding="utf8", newline="\n"
    )


if __name__ == "__main__":
    export()
