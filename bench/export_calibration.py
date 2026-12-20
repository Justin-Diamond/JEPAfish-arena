"""Export one separately audited Stockfish rating-calibration pairing for Arena."""

import argparse
import hashlib
import json

from export_replays import ROOT, RUNS, examples_for, pack_match, read, store, validate_ids


def export(test, number, ply):
    manifest = read(RUNS / f"match-{test}.json")
    cfg, result = manifest["config"], manifest["results"]
    label = "Stockfish 19 (2800)"
    audit = (RUNS / f"million-judge/{test}.verified").read_text(encoding="utf8")
    judge = read(RUNS / f"million-judge/{test}.json")
    validate_ids([result])
    main = read(ROOT / "championship.json")
    other = main["matches"] + main.get("benchmarkMatches", []) + main.get("rivalMatches", [])
    if (ROOT / "supplement/index.json").is_file():
        other += read(ROOT / "supplement/index.json")["tests"]
    if any(m["id"] == test for m in other):
        raise ValueError("Calibration test ID collides with another collection")
    if not (
        result["id"] == test and not result["error"] and result["games"] == 100
        and result["dev"] == cfg["dev_label"] == "JEPAfish"
        and result["base"] == cfg["base_label"] == label
        and cfg["base_config"]["UCI_LimitStrength"] is True
        and cfg["base_config"]["UCI_Elo"] == 2800
        and cfg["dev_model"] == "JEPAfish-v1.nnue" and cfg["dev_mode"] == "foresight"
        and judge["test_id"] == test and judge["complete"] and len(judge["records"]) == 100
        and audit.startswith(f"#{test} verified 100 legal games, 50 paired starts,")
    ):
        raise ValueError("Expected a verified JEPAfish vs Stockfish 19 (2800) calibration")
    for key, suffix in (("dev", ""), ("dev_pred", ".pred")):
        model = ROOT / "public" / "engine" / (cfg["dev_model"] + suffix)
        if hashlib.sha256(model.read_bytes()).hexdigest() != manifest["sha256"][key]:
            raise ValueError(f"Changed model {model.name}")
    if not 1 <= number <= result["games"]:
        raise ValueError("Featured game is outside this match")
    illustrations = examples_for(test, number, focus=ply)
    plies = sorted(int(k) for k in illustrations if k.isdigit() and k + "/chosen" in illustrations)
    output = ROOT / "calibration"
    output.mkdir(exist_ok=True)
    games = pack_match(output, test, result["dev"], result["base"], result["games"])
    expected = "1-0" if number % 2 else "0-1"
    if games[number - 1]["result"] != expected:
        raise ValueError("The featured calibration game must be a JEPAfish win")
    store(output, "games", games)
    store(output, "forecast", illustrations)
    match = {k: result[k] for k in ("id", "dev", "base", "games", "tc", "wins", "draws", "losses")}
    match.update(gameNumber=number, ply=ply, plies=plies)
    (output / "index.json").write_text(
        json.dumps(match, indent=2) + "\n", encoding="utf8", newline="\n"
    )
    print(f"Packed {len(games)} calibration games, featured #{test}/{number} at ply {ply}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("test", type=int)
    parser.add_argument("game", type=int)
    parser.add_argument("ply", type=int)
    args = parser.parse_args()
    export(args.test, args.game, args.ply)
