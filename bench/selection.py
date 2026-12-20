"""Generate or check the 48k JEPAfish selection study from the offline evidence."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "runs/single"
MODELS = ROOT / "models"
REPORT = OUT / "Selection.md"
SERIES = (
    ("Concepts, width and search", "trials", "Trials", range(471, 483)),
    ("Twelve concepts and CNNs", "dozen", "Dozen", range(483, 493)),
    ("Live prediction on the 384", "live384", "Live384", range(493, 497)),
)


def read(path):
    return json.loads(path.read_bytes())


def study(name):
    return read(OUT / (name + ".json"))


def network(name):
    grid = name.startswith("cnn")
    stem = MODELS / ("dozen-cnn" if grid else "named") / name
    model = read(stem.with_suffix(".json"))
    raw = stem.with_suffix(".jpc" if grid else ".nnue").read_bytes()
    assert sha256(raw).hexdigest() == model["sha256"]
    assert (model["training_games"], model["validation_games"]) == (48000, 2000)
    assert (model["epochs"], model["seed"], model["horizon"]) == (7, 42, 4)
    return dict(model, file_bytes=len(raw))


def records():
    rows = {}
    openings = read(ROOT / "runs/match-493.json")["openings"]
    for _, base, viewer, ids in SERIES:
        assert (OUT / (viewer + ".html")).is_file()
        games = (OUT / (base + ".pgn")).read_text(encoding="utf-8-sig")
        counts = Counter(map(int, re.findall(r'^\[Event "OpenBench (\d+)"\]$', games, re.M)))
        with (OUT / (base + ".csv")).open(encoding="utf-8-sig", newline="") as f:
            data = list(csv.DictReader(f))
        assert len(data) == len(ids) and set(ids) == set(counts) == {int(v["id"]) for v in data}
        for row in data:
            i = int(row["id"])
            match = read(ROOT / f"runs/match-{i}.json")
            cfg, r = match["config"], match["results"]
            n = counts[i]
            assert not r["error"] and r["id"] == i and i not in rows
            assert r["games"] == int(row["games"]) == n == cfg["games"] == 2*len(match["pairs"])
            assert match["openings"] == openings[:n//2]
            assert cfg["no_adjudication"] and cfg["max_plies"] == 300 and cfg["hash"] == 16
            assert cfg["jobs"] == (2 if i == 487 else 12)
            assert row["tc"] == cfg["tc"] == cfg["base_tc"] == ("N=16000" if i == 477 else "MT=26")
            for side in ("dev", "base"):
                assert row[side] == r[side]
                nodes = sum(pair[side + "_nodes"] for pair in match["pairs"])
                assert round(float(row[side + "_nodes"])*int(row[side + "_moves"])) == nodes
            assert f"#{i} verified {n} legal games" in (OUT / f"audit-{i}.txt").read_text(encoding="utf8")
            w, d, l = (int(row[k]) for k in ("wins", "draws", "losses"))
            assert [w, d, l] == [r["wins"], r["draws"], r["losses"]] and w+d+l == n
            assert abs(float(row["score_pct"])-100*(w+d/2)/n) < 1e-6
            if i == 492:
                assert w == n and not row["elo_delta"]
            else:
                assert [float(row[k]) for k in ("low95","elo_delta","high95")] == r["openbench_elo_lower_point_upper"]
            rows[i] = row
    assert len(rows) == 26 and sum(int(v["games"]) for v in rows.values()) == 5220
    return rows


def interval(bounds, scale=1):
    return "[" + ", ".join(f"{v*scale:+.2f}" for v in bounds) + "]"


def panel(name):
    data = study(name + "_quality")
    assert data["positions"] == len(data["boards"]) == len({r["source"] for r in data["boards"]}) == 500
    assert data["judge"] == "Stockfish 19" and data["judge_nodes"] == 60000
    assert data["budget"] == 16000 and data["bootstrap"]["draws"] == 5000
    return data


def build():
    rows = records()
    nets = {k:network(k) for k in ("dozen384","dozen","dozen712","cnn512","cnn712")}
    small = nets["dozen384"]
    width = panel("dozen")
    live = panel("live384")
    protect = panel("protect384")
    assert protect["off_parity"] == 500
    for other in (live, protect):
        assert [(r["source"],r["fen"]) for r in width["boards"]] == [(r["source"],r["fen"]) for r in other["boards"]]
        assert other["means"]["off"]["acpl"] == width["means"]["dozen384"]["acpl"]
    line = []
    add = line.append

    def table(head):
        add("| " + " | ".join(head) + " |")
        add("|" + "---|" * len(head))

    def row(*cells):
        add("| " + " | ".join(map(str,cells)) + " |")

    test = rows[490]
    gain = float(test["dev_nps"])/float(test["base_nps"])-1
    saving = 1-small["file_bytes"]/nets["dozen"]["file_bytes"]
    add(f"""# JEPAfish · Choosing a compact evaluator

**Use the 384-activation incremental evaluator with twelve concepts per side, tuned alpha–beta and the live predictor off.** Against the 520 it scored 51.75% over 200 games, with {gain:.1%} higher search throughput and a {saving:.1%} smaller evaluator. Its estimated advantage of +12.2 Elo has a wide 95% interval from −31.9 to +56.6. Efficiency motivates the choice. A strength advantage is unresolved.

This study covers the **48,000-game training pilot** and 5,220 local OpenBench games across 26 matches. Every live prediction variant tested against the 384 control scored below 50%. These experiments leave the benefit of JEPA training itself open. A matched training run without the prediction loss would be needed to isolate it.

## Replay the evidence
""")
    table(["Series","Tests","Games","Offline viewer","Data"])
    for title, base, viewer, ids in SERIES:
        row(title,f"{ids.start}–{ids.stop-1}",f"{sum(int(rows[i]['games']) for i in ids):,}",
            f"[Replay]({viewer}.html)",f"[Statistics]({base}.csv) · [PGN]({base}.pgn)")

    add("""
## What drives a move

1. **Board representation.** A sparse input selects a row of a 768 × 192 table for each piece by type, relative color and square. Both perspectives reuse the same weights. A move updates the affected rows in two running sums. Adding biases and clipping gives 180 general and 12 named activations per perspective.
2. **JEPA during training.** The trainer independently masks each activation with 12% probability. A residual network with a 64-unit hidden layer predicts the embedding four plies later. An exponential moving average of the encoder supplies that target. Training combines the prediction loss, a variance penalty, two value losses and supervision on the twelve formulas. All 384 activations can receive value and prediction gradients.
3. **Evaluation during play.** A learned linear value head reads all 384 activations. The tuned evaluator gives equal weight to this neural score and a deterministic material and piece-square score, with a different table below 14 pieces. The named readings share the representation. Adding them again as bonuses would count some information twice.
4. **Search.** Iterative deepening and alpha–beta examine legal continuations, apply reductions and cutoffs, and select a move. Terminal rules handle mate and draws. The selected evaluator needs no forecast network at runtime. A board reached along the principal variation is an actual searched continuation. Its concept readings describe that board.

### Size versus strength

Each evaluator used seven epochs, seed 42 and the same 2,583,267 starts. The 106,199 validation starts came from 2,000 other games. Static mean absolute error compares neural scores with annotations clipped to ±1,400 centipawns before blending or search. MB are decimal evaluator file sizes, excluding the executable, training predictor and search memory.
""")
    table(["Evaluator","Learned parameters","Stored floats","MB","Training predictor","Static MAE, cp","Sigmoid MSE"])
    for name,label in (("dozen384","**Incremental 384**"),("dozen","Incremental 520"),("dozen712","Incremental 712"),
                       ("cnn512","Grid CNN 512"),("cnn712","Grid CNN 712")):
        v = nets[name]
        row(label,f"{v['trainable_evaluator_parameters']:,}",f"{v['evaluator_parameters']:,}",f"{v['file_bytes']/1e6:.3f}",
            f"{v['training_only_predictor_parameters']:,}",f"{100*v['metrics']['mae_pawns']:.2f}",f"{v['metrics']['sigmoid_mse']:.5f}")
    add("""
The 384 has 148,033 learned evaluator parameters. Eight fixed selector rows and their offsets add 3,080 floats for the original four readings on both sides. The remaining named units are accessible by index. Sigmoid MSE measures squared error after compressing both scores with the logistic function at 200 cp per unit.

The 712 had the best sigmoid error among the incremental models. Its 44.75% timed score against the 520 and lower throughput made it less attractive here. The convolutional networks achieved lower raw static MAE. Recomputing spatial features on the CPU limited them to about two plies in the direct games against the 520. The 520 scored 119 wins, one draw and no losses in those games. The 384 had no direct CNN match. The conclusion applies to these builds and this short time budget.""")

    m = small["metrics"]
    add(f"""
**What did predictive training learn?** On validation positions the 384 training predictor reduced four-ply embedding MSE from {m['copy_latent_mse']:.5f} for copying the current embedding to {m['predicted_latent_mse']:.5f}, a {1-m['predicted_latent_mse']/m['copy_latent_mse']:.1%} reduction. The original four normalized concept readings went the other way. Their future MAE rose from {m['copy_concept_mae']:.4f} to {m['predicted_concept_mae']:.4f}. Predicting the full representation more accurately did not guarantee better forecasts of individual features.

## What the twelve readings mean

These supervised targets describe one side of the current board. Errors are for the 384, in the target’s natural units. R² compares squared error with predicting the training mean separately for the two perspectives. A high value measures fidelity to a formula, independently of the formula’s importance to play.
""")
    table(["Concept","Deterministic target per side","MAE","R²"])
    definitions = [
        ("material","Material","Pawns, knights, bishops, rooks and queens count 1, 3, 3, 5 and 9 pawns"),
        ("space","Space","Percentage of the opposing half attacked, counting each square once"),
        ("activity","Activity","Knight, bishop, rook and queen attacks outside friendly occupancy, summed and scaled to 100 at 48"),
        ("king_safety","King safety","65 plus 11 per adjacent friendly pawn minus 16 per attacked king or adjacent square, bounded to 0–100"),
        ("knight_center","Knight centrality","Sum of the shortest distances from each knight to a board edge, capped at 6"),
        ("queen_mobility","Queen mobility","Queen attacks outside friendly occupancy, summed and capped at 27"),
        ("doubled","Doubled pawns","Sum of pawns beyond the first on each file"),
        ("isolated","Isolated pawns","Pawns with no friendly pawn on either neighboring file"),
        ("passed","Passed pawns","Pawns with no enemy pawn ahead on their own or either neighboring file"),
        ("exposed","Exposed pieces","Attacked non-king pieces with no friendly defender"),
        ("bishop_pair","Bishop pair","One for at least two bishops, otherwise zero"),
        ("rook_access","Rook access","One per rook on an open file, half for enemy pawns only, capped at two"),
    ]
    terms = small["named_terms"]
    for key,label,formula in definitions:
        v = terms[key]
        row(label,formula,f"{v['mae']:.4f}",f"{v['r2']:.5f}")

    add(f"""
**Trust the rule for exact counts.** The network estimates continuous values. For doubled and exposed counts the training target starts at 0.25 and increases by 0.12 per item up to 1. This kept gradients active near zero. Rounding at 0.5 detected only {terms['doubled']['recall_at_half']:.1%} of actual doubled-pawn cases and {terms['exposed']['recall_at_half']:.1%} of exposed-piece cases.

The earlier 520 merged pawn score used 0.5 plus twice the passed count minus isolated and doubled counts, with the net change divided by 12 and the result clipped to 0–1. Knight centrality and queen mobility together scored 57.25% against that eight-concept model in test 472. Neither single addition won its comparison. Together they scored 49.75% against the original ten in 473. Separating the pawn terms again and revising the rare targets yielded 49.25% against the merged ten in 483. This supports keeping the more informative display without claiming that twelve labels improve strength.

## Did a live forecast help?

The live experiments used separately fitted predictors with frozen evaluators. One shared network encodes the distance through a fixed offset in its hidden layer. The three-head alternative uses independent weights, selecting one head per search. At width 384 these add 49,600 and 148,800 weights respectively. Horizon selection uses four plies in check, with a legal promotion or with at least four captures, eight with at most one capture, and six otherwise. Fixed six bypasses that rule. Every candidate’s horizon starts **after** its first move. It does not add searched plies.

**Ordering** raises the priority of quiet candidates with better projected values. It can change cutoffs and late-move reductions through visit order. **Score correction** instead applies one twelfth of the predicted neural change to a root candidate, truncated and capped at ±16 cp. In 494 the average absolute correction on the chosen move was {float(rows[494]['dev_mean_abs_bias_cp']):.2f} cp. The shared adaptive ordering horizon in 493 averaged {float(rows[493]['dev_horizon']):.2f} plies.

### Equal-node move quality

Each player started cold on one position from each of 500 games with a 16,000-node budget. Stockfish 19 at 60,000 nodes judged the moves. A reference match costs zero. Otherwise the judge searches the candidate as a forced move and measures the loss against its unrestricted score. Scores are capped at ±1,000 cp and losses at 0–1,000. Lower average centipawn loss, or ACPL, is better. Changes use the indicated control and paired 95% intervals from 5,000 source-game resamples.
""")
    table(["Candidate","Control","ACPL","Δ ACPL [95%]","Moves changed","Depth"])
    for d,key,label,base in [
        (width,"off","520 off","—"),(width,"dozen712","712 off","520 off"),
        (width,"dozen384","**384 off**","520 off"),(width,"ordering","520 shared order","520 off"),
        (width,"order6","520 fixed six order","520 off"),(width,"three","520 three-head order","520 off"),
        (width,"foresight","520 score correction","520 off"),
        (live,"ordering","384 shared order","384 off"),(live,"order6","384 fixed six order","384 off"),
        (live,"three","384 three-head order","384 off"),(live,"foresight","384 score correction","384 off"),
        (protect,"current","384 protect by current score","384 off"),
        (protect,"protect","384 protect by forecast","384 off")]:
        metric = d["means"][key]
        delta,changed = "—","—"
        if key != "off":
            a = next(v for v in d["summary"] if v["earlier"] == "off" and v["later"] == key)
            delta = f"{-a['acpl_saved']:+.2f} {interval(a['acpl_saved_95'][::-1],-1)}"
            changed = a["changed"]
        row(label,base,f"{metric['acpl']:.3f}",delta,changed,f"{metric['mean_depth']:.2f}")
    add("""
The 384 and 520 differed by just 0.14 cp per decision on average despite choosing different moves 153 times. The 712 had the lowest observed loss, with an interval that also allows worse results than the 520. All four live treatments raised loss against the 384 control. The 520 score adjustment was close to neutral.

The selective test restored one ply when the usual root late-move reduction applied to a single nominated quiet move. It used either the immediate neural score or the projected score. Forecast protection changed 16 decisions and increased loss by 1.16 cp versus ordinary search. It saved 0.11 cp versus the immediate-score control, with an interval from −0.71 to +0.78. The selective test used this position panel only.

[Width measurements](dozen_quality.json) · [Live forecasts](live384_quality.json) · [Selective search](protect384_quality.json)

## Do exact formulas make the evaluator better?

First we replaced both activations of each concept with its exact training target while keeping the value weights fixed. Then we separately refitted linear scores by least squares on the training annotations with the encoder frozen. Each refit keeps the general activations and adds the indicated named inputs. All values below are validation MAE in cp before blending. Each refit optimizes squared error, while the engine trained with multiple losses.
""")
    table(["Width","Original","Exact twelve, fixed head","Refit learned","Refit exact","Refit exact + learned differences"])
    for size,stem,model in ((384,"dozen384_exact","dozen384"),(520,"dozen_exact","dozen")):
        data=study(stem)
        assert data["model_sha256"]==nets[model]["sha256"] and data["validation"]["positions"]==106199
        fit=data["refits"][f"with_{size-24}_general"]
        scores=[data["original"],data["frozen"]["all_twelve"],fit["learned_only"],fit["exact"],fit["all_twelve"]]
        row(size,*(f"{v['mae_cp']:.3f}" for v in scores))
    add("""
Direct replacement increased error for both widths. The refitted heads benefited from exact labels and improved again when given the learned deviations from those labels. Those deviations retain some useful information about the board. This does not identify a particular future event or establish an Elo gain.

[384 substitutions and refits](dozen384_exact.json) · [520 substitutions and refits](dozen_exact.json)

### Does a reading of 0.06 warn of a future weakness?

**0.06 is an estimated count. It does not mean a 6% chance.** On the twelve-concept 520, we took 98,199 starts in 2,000 validation games. For a side with exactly zero instances now, we checked for a positive count at ply six and at any point in the next six plies on that same side. AUC measures ranking ability across all eligible readings, with 0.5 indicating chance. The two rates below group observations by the current reading.
""")
    risk=study("future_risk")
    assert risk["model_sha256"]==nets["dozen"]["sha256"] and risk["test_starts"]==98199
    table(["Outcome","Below 0.02","0.05 to <0.10","Adjusted gap in pp [95%]","AUC now / forecast","Brier saving"])
    for key,title in (("doubled","Doubled"),("exposed","Exposed")):
        for when,suffix in (("at_six","at six"),("within_six","within six")):
            v=risk["results"][key][when]
            adj=v["adjusted_bins"]["bin_05_10_minus_00_02"]
            rates=[f"{v['bins'][k]['rate']:.2%}" for k in ("[0,.02)","[.05,.10)")]
            row(f"{title} {suffix}",*rates,f"{100*adj['delta']:+.2f} {interval(adj['ci95'],100)}",
                f"{v['auc']['current']:.3f} / {v['auc']['forecast']:.3f}",
                f"{v['brier']['controls_minus_binned']['relative_pct']:+.3f}%")
    add("""
The adjusted gap subtracts each group’s expected event rate from a logistic model fitted on 4,000 training games. It controls for turn, pawn count, material, non-king piece count and attacks on pieces and pawns for both sides. Intervals cluster by game. Brier saving is the relative reduction in mean squared probability error after adding indicators for all five current-reading bins to those controls.

The doubled-pawn association weakened sharply after adjustment and was nonmonotonic. At readings of 0.20 or more, doubled pawns appeared within six plies 11.14% of the time, below the 12.41% in the 0.06 group. Larger exposed-piece readings helped across the full range, while the 0.06 group alone gave no clear warning. The six-ply forecast did not improve raw ranking over the current reading. Outcomes follow recorded moves and can differ under other replies. [Rates, counts and intervals](future_risk.json)

### What remains in the unnamed activations?
""")
    probe=study("board_probe")
    assert probe["sha256"]==sha256((MODELS/"named/structure-nq.nnue").read_bytes()).hexdigest()
    def recovered(name):
        return probe["results"][name]["precision_recall_pct"]
    add(f"""A separate linear decoder examined the earlier **merged ten-concept 520**. It fitted 100,000 boards and evaluated 20,000 disjoint placements. Given the actual number of pieces, it ranked 768 combinations of relative side, piece type and square. Training frequencies recovered {recovered('training_frequency'):.2f}% of pieces, the 20 named activations recovered {recovered('named20'):.2f}%, the 500 general activations recovered {recovered('general500'):.2f}% and all 520 recovered {recovered('all520'):.2f}%. The general activations reconstructed every piece on {probe['results']['general500']['full_board_pct']:.2f}% of boards. This measures recoverable information. It cannot count dedicated board neurons or set a minimum playable width. [Decoder and subset results](board_probe.json)

## Complete OpenBench records

Scores count draws as half a win. W–D–L and relative Elo are from the first player’s perspective. Each opening was played twice with colors reversed. All matches used 26 ms per move except 477, which allowed 16,000 nodes. Players had a 16 MiB hash, a 300-ply game cap and no score adjudication. Twelve games ran concurrently except in 487, which ran two. Throughput and elapsed times depend on system load.

Paired columns give first player / opponent. Depth is mean completed search depth. kN/s is thousands of nodes per second of reported search time. Wall time is measured in milliseconds per move including communication. The CSVs also contain node totals per move and engine time. A perfect sweep has no finite Elo estimate. Intervals are individual 95% estimates without adjustment for the many comparisons. Repeated openings and one training seed limit generalization.
""")
    subtitles = [
        "The original ten kept separate pawn terms. The merged version replaced three with one. Joint models let the value loss train every activation. The predictive 712 reserved 200 activations for prediction and variance gradients. Trials 479–482 use the merged ten at width 520.",
        "Trials 484–486 and 488 apply live predictors to the twelve-concept 520. Trial 487 compares the CNNs directly. Tests 489 and 490 isolate incremental width at equal time.",
        "Trials 493–496 use identical 384 evaluator weights on both sides. Each compares a live method with ordinary tuned search.",
    ]
    for (title,_,viewer,ids),subtitle in zip(SERIES,subtitles):
        add(f"### [{title}]({viewer}.html)\n\n{subtitle}\n")
        table(["Test","First player / opponent","W–D–L","Score","Δ Elo [95%]","Depth","kN/s","Wall ms"])
        for i in ids:
            r=rows[i]
            def pair(field,div=1,digits=2):
                return " / ".join(f"{float(r[side+'_'+field])/div:.{digits}f}" for side in ("dev","base"))
            elo="Sweep"
            if r["elo_delta"]:
                est=float(r["elo_delta"]) or 0.
                elo=f"{est:+.1f} [{float(r['low95']):+.1f}, {float(r['high95']):+.1f}]"
            score=f"{float(r['score_pct']):.3f}".rstrip("0").rstrip(".")
            row(i,r["dev"]+" / "+r["base"],"–".join(r[k] for k in ("wins","draws","losses")),
                score+"%",elo,pair("depth"),pair("nps",1000,0),pair("wall"))
        add("")
    add("To verify the extracted report, run `python bench/selection.py --check` from the archive root. The check uses the standard library and local study files.")
    text="\n".join(line)+"\n"
    for link in re.findall(r"\]\(([^)]+)\)",text):
        assert (OUT/link).is_file(),link
    return text


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true")
    check=parser.parse_args().check
    if not __debug__:
        raise RuntimeError("Verification requires assertions enabled.")
    result=build().encode("utf8")
    if check:
        if REPORT.read_bytes()!=result:
            raise ValueError("Selection.md differs from the offline evidence")
    else:
        REPORT.write_bytes(result)
    print("Verified 26 matches and 5,220 games in Selection.md")
