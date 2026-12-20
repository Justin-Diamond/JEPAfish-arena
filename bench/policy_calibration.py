"""Compare the two timed Stockfish ladders, resampling the same openings for both."""
import argparse
import json
import numpy as np
from conv_rating import RUNS, calibration, match, require
from openbench_local import ROOT, digest
from strength import fit, SEED, REPS


def block(ids):
    trials = [json.loads((RUNS/f"match-{i}.json").read_bytes()) for i in ids]
    return sorted(trials, key=lambda t: t["config"]["base_config"]["UCI_Elo"])


def compare(candidate, control):
    policy, benchmark = block(candidate), block(control)
    engine = policy[0]["config"]["engine"]
    require(engine in ("jepa-policy.exe", "jepa-focus.exe"), "Wrong policy engine")
    levels = np.array([2200, 2400, 2600])
    pg = []
    records = []
    for i, (a, b) in enumerate(zip(policy, benchmark, strict=True)):
        c, d = a["config"], b["config"]
        require(c["dev_mode"]=="policy" and c["engine"]==engine, "Unexpected candidate")
        require(d["dev_mode"]=="tuned" and d["engine"]=="jepa.exe", "Unexpected control")
        for key in ("tc","base_config","base_uci","hash","max_plies","no_adjudication","jobs","book","seed"):
            require(c[key]==d[key], f"Different conditions: {key}")
        require(d["tc"]=="MT=20" and d["base_config"]["UCI_LimitStrength"]
                and d["base_config"]["UCI_Elo"]==levels[i], "Wrong opponent")
        require(d["dev_model"]=="million-baseline.nnue", "Unexpected model")
        for k, path in (("dev", ROOT/"models"/d["dev_model"]), ("engine", ROOT/"engine"/d["engine"]),
                        ("book", ROOT/"bench"/d["book"])):
            require(digest(path)==b["sha256"][k], f"Changed {path.name}")
        require(a["sha256"]["base"]==b["sha256"]["base"] and a["sha256"]["book"]==b["sha256"]["book"],
                "Mismatched Stockfish binary or book")
        require(a["openings"]==b["openings"]==policy[0]["openings"], "Mismatched pair order")
        test = b["results"]["id"]
        r = match(test, b)
        r["hashes"] = b["sha256"]
        records.append(r)
        for n in range(1,r["games"]+1):
            pg.append(json.loads((RUNS/"replays"/f"{test}-{n}.json").read_bytes())["pgn"].strip())

    n = len(policy[0]["openings"])
    resamples = np.random.default_rng(SEED).multinomial(n,np.full(n,1/n),size=REPS)
    samples, ratings = [], []
    for ts in (policy, benchmark):
        points = np.array([[sum(pair["dev_points"]) for pair in t["pairs"]] for t in ts]).T
        samples.append(fit(levels, resamples @ points.sum(1), np.full((REPS,len(levels)),2*n)))
        ratings.append(calibration(ts))
    diff = samples[0]-samples[1]
    interval = np.quantile(diff, [.025,.975],method="nearest").round(2).tolist()
    gap = round(ratings[0]["elo"]-ratings[1]["elo"],1) if all(r["elo"] is not None for r in ratings) else None
    result = dict(policy=ratings[0],benchmark=ratings[1],delta=gap,paired_95=interval,
                  note="Positive differences favor the policy. Local ladder estimates are separate from the official round robin.",
                  matches=records,games=len(pg))
    out=RUNS/"control"
    out.mkdir(exist_ok=True,parents=True)
    source = "\n\n".join(pg)+"\n"
    if engine == "jepa-focus.exe":
        require((out/"games.pgn").read_text(encoding="utf8")==source, "Reference PGNs changed")
        name = "focus-comparison.json"
    else:
        (out/"games.pgn").write_text(source,encoding="utf8")
        name = "results.json"
    result["pgn_sha256"]=digest(out/"games.pgn")
    (out/name).write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf8")
    print(ratings, gap, interval)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--candidate",type=int,nargs=3,required=True)
    parser.add_argument("--control",type=int,nargs=3,required=True)
    args=parser.parse_args()
    compare(args.candidate,args.control)
