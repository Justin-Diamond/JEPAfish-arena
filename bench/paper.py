"""Prepare LaTeX inputs and build the two-column manuscript from audited data.

The --draft flag creates a layout proof under runs/ with placeholders for the
unresolved tables. A release requires both the final round robin and supplements.
"""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
FISH, BASE = "JEPAfish", "Benchmark NNUE"
ARMS = [BASE, "JEPA training only", FISH]
BUDGETS = {"N8000": "8k nodes", "N60000": "60k nodes", "D6": "6 plies", "D8": "8 plies"}


def read(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def require(value, context):
    if not value:
        raise ValueError(context)


def decimal(n, digits=2):
    return "--" if n is None else f"{n:.{digits}f}"


def params(n):
    if n is None:
        return "--"
    if not n:
        return "0"
    return f"{n / 1e6:.2f}M" if n >= 1e6 else f"{n / 1e3:.1f}k"


def pct(n, digits=1):
    return f"{n:.{digits}f}\\%"


def signed(n, digits=1):
    return "$" + f"{n:+.{digits}f}" + "$"


def interval(low, high, digits=1):
    return f"$[{low:+.{digits}f},{high:+.{digits}f}]$"


def record(row):
    return "/".join(str(row[k]) for k in "wdl")


def row(*items, highlight=None):
    items = (str(i) for i in items)
    if highlight in (FISH, BASE):
        kind = "fish" if highlight == FISH else "test"
        items = ("\\" + kind + "{" + v + "}" for v in items)
    return " & ".join(items) + r" \\" + "\n"


def comparisons(draft):
    controls = quality = concepts = ""
    for key, label in [("training", "Predictive training ($T$ vs.\\ $B$)"),
                       ("forecast", "Live forecast ($F$ vs.\\ $T$)")]:
        d = read(f"bench/isolate_{key}.json")
        s = d["results"]
        require(len(d["pairs"]) == 200 and s["games"] == 400 and not s["error"], key)
        lo, mid, hi = s["openbench_elo_lower_point_upper"]
        w, draws, l = (s[k] for k in ("wins", "draws", "losses"))
        controls += row(label, w, draws, l, pct((w + draws / 2) / 4, 3), signed(mid), interval(lo, hi))
    if draft and not (ROOT / "bench/isolate_full.json").exists():
        controls += row("Full engine vs.\\ benchmark", *(["--"]*6))
        full = "The full comparison and confidence interval will be inserted here when verified at equal search nodes."
    else:
        final = read("bench/isolate_full.json")
        trial = final["results"]
        require(len(final["pairs"]) == 200 and trial["games"] == 400 and not trial["error"]
                and trial["tc"] == "N=8000" and final["openings"] == d["openings"], "full control")
        lo, mid, hi = trial["openbench_elo_lower_point_upper"]
        w, draws, l = (trial[k] for k in ("wins", "draws", "losses"))
        controls += row("Full engine ($F$ vs.\\ $B$)", w, draws, l, pct((w + draws/2)/4, 3),
                        signed(mid), interval(lo,hi), highlight=FISH)
        full = (f"At 8,000 nodes per move, the full engine measured {signed(mid)} Elo "
                f"(95\\% interval {interval(lo,hi)}) against Benchmark NNUE in 400 games.")
    m = read("bench/move_quality.json")
    require(m["positions"] == 2839 and m["source_games"] == 1403, "Judge sample")
    labels = ["Training ($T$ vs.\\ $B$)", "Forecast ($F$ vs.\\ $T$)",
              "Full engine ($F$ vs.\\ $B$)", "Forecast, deeper check"]
    for label, item in zip(labels, m["summary"], strict=True):
        quality += row(label, item["changed"], item["better"], item["close"], item["worse"],
                       signed(item["mean_cp"], 2), interval(*item["interval_cp"], 2))
    h = read("models/million-horizons.json")
    require(h["validation_positions"] == 98199, "Forecast sample")
    for k, r in h["horizons"].items():
        cells = [f"{r[j]['persistence']:.2f} $\\to$ {r[j]['forecast']:.2f}"
                 for j in ("Material", "Space", "Activity", "King safety")]
        concepts += row(k + " plies", *cells, pct(r["normalized_concept_mae"]["gain_percent"]),
                        pct(r["latent_mse"]["gain_percent"]))
    return dict(controlRows=controls, qualityRows=quality, conceptRows=concepts, fullFinding=full)


def timing(draft):
    if draft and not (ROOT / "bench/efficiency.json").exists():
        return dict(timingRows="".join(row(k, *(["--"] * 5)) for k in BUDGETS.values()),
                    abstractSpeed="Separate timing experiment pending.",
                    speedResult="Controlled measurements will be inserted after verification.")
    d = read("bench/efficiency.json")
    require(d["arms"] == ARMS and d["threads"] == 1, "timing conditions")
    timings = ""
    for tag, name in BUDGETS.items():
        budget = d["budgets"][tag]
        require(len(budget["trials"]) == 300, tag)
        s = budget["summary"]
        cells = [decimal(s[k]["mean_ms"]) for k in ARMS]
        for change in ("forecast", "full"):
            r = s[change]
            cells.append(signed(r["ms_change_pct"]) + r"\% " + interval(*r["ci95_pct"]))
        timings += row(name, *cells)
    def delta(b, change="forecast"):
        return d["budgets"][b]["summary"][change]["ms_change_pct"]
    require(all(delta(k) > 0 for k in ("N8000", "N60000")), "Review speed conclusion")
    return dict(timingRows=timings,
                abstractSpeed=f"Forecasts cost {pct(delta('N8000'))} more time at 8,000 nodes and "
                              f"{pct(delta('N60000'))} more at 60,000, with no evidence of less search work.",
                speedResult=f"At 8,000 nodes, changing the training objective alone changed time by "
                            f"{signed(delta('N8000', 'training'))}\\% "
                            f"{interval(*d['budgets']['N8000']['summary']['training']['ci95_pct'])}. "
                            "With the predictor enabled the "
                            f"full engine needed {pct(delta('N8000', 'full'))} more time than the benchmark.")


def lewm_result():
    data = read("bench/lewm/result.json")
    a, b = data["matches"]
    for name, entry in ((FISH, a), (BASE, b)):
        require(entry["dev"] == name + " (supplement)" and entry["base"] == "LeWM-Chess"
                and entry["games"] == 100 and entry["tc"] == "MT=20" and not entry["error"]
                and "verified 100 legal games" in entry["audit"], "Unverified LeWM match")
    require([p["opening"] for p in a["openingPoints"]] == [p["opening"] for p in b["openingPoints"]]
            and len(a["openingPoints"]) == 50, "LeWM book")
    def wdl(entry):
        return "/".join(str(entry[k]) for k in ("wins", "draws", "losses"))
    time_a, time_b = (r["telemetry"]["base"]["meanWallMs"] for r in (a, b))
    return (r"In a separate \arena{?games=lewm}{200-game supplement}, JEPAfish went "
            f"{wdl(a)} against LeWM and Benchmark NNUE went {wdl(b)} on the same 50 paired starts. "
            f"LeWM took {time_a:.1f} and {time_b:.1f} ms per move respectively, including communication. "
            f"The opponents averaged {a['telemetry']['dev']['meanWallMs']:.1f} and "
            f"{b['telemetry']['dev']['meanWallMs']:.1f} ms. Both sweeps ended entirely by checkmate. "
            "The requested 20 ms was unenforced. Both local players achieved the maximum score, so this supplement cannot distinguish them. It has no weight in the joint ratings.")


def blend(draft):
    """Keep the rule term distinct from supervised concept targets."""
    if draft and not (ROOT / "bench/isolate_blend.json").exists():
        return dict(blendRow=row("Static score blend", *["--"]*6),
                    blendObservation="Layout proof. This result is pending a separate audit. " * 3,
                    publicInference="Effects of the static term are pending.")
    d = read("bench/isolate_blend.json")
    r = d["results"]
    require(not r["error"] and r["games"] == 400 and r["tc"] == "N=8000", "blend games")
    require(d["sha256"]["base"] == d["sha256"]["dev"] and
            d["sha256"]["base_pred"] == d["sha256"]["dev_pred"], "blend weights")
    require(d["referenceParity"] == len(d["trials"]) == 300 and min(d["verifiedStaticScores"]) > 0, "blend parity")
    require(d["openings"] == read("bench/isolate_forecast.json")["openings"], "mismatched openings")
    w, draws, l = [r[k] for k in ("wins", "draws", "losses")]
    lo, elo, hi = r["openbench_elo_lower_point_upper"]
    n = sum(b["withBlend"]["bestmove"] != b["withoutBlend"]["bestmove"] for b in d["trials"])
    total = sum(d["verifiedStaticScores"])
    claim = ("The score blend improved results at this budget." if lo > 0 else
             "The neural-only score was stronger at this budget." if hi < 0 else
             "This comparison did not establish a gain for either scoring rule.")
    return dict(blendRow=row("Static blend, current weights", w, draws, l, pct((w+draws/2)/4, 3),
                             signed(elo), interval(lo,hi), highlight=FISH),
                blendObservation=f"{claim} We verified {total:,} static score reports from the two players. "
                                 f"Removing the rules changed the first move on {n} of 300 opening boards. "
                                 "An effect on a specific move is distinct from a gain over a full game.",
                publicInference=f"Adding material and placement rules to the same JEPA engine gained {signed(elo,0)} Elo {interval(lo,hi,0)}.")


def calibration(data):
    results = {(r["dev"], r["name"]): r for r in data["calibrations"]}
    require(len(results) == 8, "Missing calibration")
    lines = ""
    for level in (1900, 2200, 2500, 2800):
        players = [results[name, f"Stockfish 19 ({level})"] for name in (FISH, BASE)]
        lines += r"\textbf{" + str(level) + "} " + r"\,|\, ".join(record(p) for p in players) + r"\hfill "
    return lines.rstrip().removesuffix(r"\hfill")


def standings(draft):
    data = read("runs/million-rr/championship.json" if draft else "championship.json")
    if draft:
        names = [r["name"] for r in data["rows"]]
        require(len(names) == 18, "Draft requires the 18-engine roster")
        return dict(
            calibrationRows=calibration(data),
            abstractResult="Layout proof only. Standings pending audit. This line reserves space for the main comparison.",
            fieldLead="The ratings will be inserted after the closing audit of the complete field. " * 3,
            rankingRows="".join(row(i, n, "pending", *(["--"] * 9), highlight=n) for i, n in enumerate(names, 1)),
            directLead="The direct comparison and paired field interval will appear here after verification. " * 3,
            opponentRows="".join(row(n, *(["--"] * 10)) for n in names if n != FISH),
            duxResult="Results pending.", deploymentResult=("Measured search telemetry and horizon mix pending. " * 5),
            lewmResult=lewm_result() if (ROOT / "bench/lewm/result.json").exists() else "Supplement pending.",
            conclusionResult="Final assessment pending verification.")
    rows = {r["name"]: r for r in data["rows"]}
    legs = {r["name"]: r for r in data["matches"]}
    require(data["final"] and data["trainingGames"] == 1000000 and len(rows) == 18
            and data["counts"]["games"] == 15300 and data["counts"]["pairings"] == 153
            and len(legs) == 17 and len(data["rivalMatches"]) == 120, "Unfinished round robin")
    fish, base = rows[FISH], rows[BASE]
    require(record(fish) == "462/165/1073" and record(legs[BASE]) == "28/33/39", "Review text and controls")
    ranking = ""
    for r in sorted(rows.values(), key=lambda r: r["rank"]):
        name = r["name"]
        require(r["games"] == 1700 and r["commonN"] == 48, name)
        rating = f"{r['elo']} [{r['eloLo']},{r['eloHi']}]"
        rate = "--" if r["nps"] is None else decimal(r["nps"]/1e3, 3 if r["nps"] < 1000 else 0)
        ranking += row(r["rank"], name, rating, record(r), decimal(r["scorePct"], 1),
                       decimal(r["acpl"], 1), decimal(r["commonACPL"], 1), decimal(r["ms"], 1),
                       decimal(r["depth"], 1), rate, params(r["parameters"]), decimal(r["mb"], 2), highlight=name)
    opponents = ""
    for r in sorted(legs.values(), key=lambda r: (-r["scorePct"], r["name"])):
        name = r"\arena{?games=" + str(r["id"]) + "}{" + r["name"] + "}"
        opponents += row(name, r["w"], r["d"], r["l"], pct(r["scorePct"]),
                         *(decimal(r[k], 2) for k in ("acpl", "oppAcpl", "ms", "oppMs", "depth", "oppDepth")))
    opponents += r"\midrule" + row("JEPAfish total", fish["w"], fish["d"], fish["l"], pct(fish["scorePct"], 2),
                                    decimal(fish["acpl"]), "--", decimal(fish["ms"]), "--",
                                    decimal(fish["depth"]), "--", highlight=FISH)
    paired = data["pairedField"]
    gap = read("bench/field_gap.json")
    assert abs(fish["elo"] - base["elo"] - gap["delta"]) < 1
    mix = [pct(100 * data["horizons"][k] / fish["moves"]) for k in ("4", "6", "8")]
    return dict(
        rankingRows=ranking, opponentRows=opponents, lewmResult=lewm_result(), calibrationRows=calibration(data),
        abstractResult=f"In a 15,300-game round robin, JEPAfish ranked {fish['rank']} out of 18 "
                       f"({fish['elo']:,} estimated Elo) versus {base['elo']:,} for a supervised baseline "
                       "with half as many parameters. "
                       f"The difference was {signed(gap['delta'],2)} Elo (paired 95\\% interval "
                       f"{signed(gap['lo'],2)} to {signed(gap['hi'],2)}). "
                       "We found no clear playing-strength gain from JEPA.",
        fieldLead=f"JEPAfish scored {pct(fish['scorePct'],2)} and Benchmark NNUE {pct(base['scorePct'],2)}. "
                  f"They averaged {fish['nodes']:,.0f} and {base['nodes']:,.0f} nodes per move. "
                  "The table reports jointly estimated ratings on a local, Stockfish-anchored scale.",
        directLead=f"Against the same 16 outside opponents, JEPAfish scored {pct(paired['fishScorePct'],2)} "
                   f"and Benchmark NNUE {pct(paired['benchmarkScorePct'],2)}. The paired difference was "
                   f"{signed(paired['deltaPp'],2)} percentage points, with a 95\\% interval of "
                   f"{interval(paired['loPp'],paired['hiPp'],2)}. The table also includes their direct match.",
        duxResult=f"JEPAfish scored {pct(legs['ChessDux']['scorePct'],0)} against this decoding policy.",
        deploymentResult=f"Across {fish['moves']:,} decisions, JEPAfish averaged {fish['depth']:.2f} plies "
                         f"of completed search. It selected horizons of four, six and eight plies on {mix[0]}, "
                         f"{mix[1]} and {mix[2]} of moves, respectively. It forecast {fish['forecasts']:.1f} "
                         f"children on average. The winning move received a nonzero adjustment on "
                         f"{data['biasMoves']:,} decisions.",
        conclusionResult="The strongest evidence for this design concerns strategic forecasts.")


def build(draft):
    dest = ROOT / "runs" / "paper-qa" / ("draft" if draft else "release")
    dest.mkdir(exist_ok=True, parents=True)
    fields = dict(edition="Layout proof" if draft else "Research report, December 2026",
                  **comparisons(draft), **timing(draft), **blend(draft), **standings(draft))
    (dest / "results.tex").write_text("".join("\\newcommand{\\" + k + "}{" + v + "}\n"
                                                for k, v in fields.items()), encoding="utf8")
    for filename in ("main.tex", "jepafish.png", "architecture.pdf", "scaling.pdf", "positions.pdf", "arena.png", "mate.png", "footprints.pdf"):
        folder = "paper" if filename in ("main.tex", "arena.png", "mate.png") else "public" if filename == "jepafish.png" else "runs/paper-qa/figures"
        shutil.copyfile(ROOT / folder / filename, dest / filename)
    subprocess.run(["tectonic", "--keep-logs", "main.tex"], cwd=dest, check=True)
    print(dest / "main.pdf")
    if not draft:
        with zipfile.ZipFile(ROOT / "JEPAfish-source.zip", "w", zipfile.ZIP_DEFLATED) as z:
            for filename in ("main.tex", "results.tex", "jepafish.png", "architecture.pdf", "scaling.pdf", "positions.pdf", "arena.png", "mate.png", "footprints.pdf"):
                z.write(dest / filename, filename)
        shutil.copyfile(dest / "main.pdf", ROOT / "JEPAfish.pdf")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--draft", action="store_true", help="Check layout without publishing any results")
    build(parser.parse_args().draft)
