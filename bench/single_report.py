"""Report the single predictor and matched 520 versus 712 controls after PGN audit."""
from pathlib import Path
from hashlib import sha256
import json
import csv

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"runs/single"
IDS=range(459,471)


def read(p):
    return json.loads(p.read_bytes())


def verify(row):
    i=int(row["id"])
    t=read(ROOT/f"runs/match-{i}.json")
    c,r=t["config"],t["results"]
    assert not r["error"] and r["id"]==i
    assert c["games"]==r["games"]==2*len(t["pairs"])==(400 if i in (460,463,467) else 200)
    assert c["no_adjudication"] and c["max_plies"]==300 and c["hash"]==16 and c["jobs"]==12
    assert c["tc"]==c["base_tc"]==r["tc"]==("N=16000" if i==464 else "MT=26")
    assert int(row["games"])==r["games"] and all(int(row[k])==r[k] for k in ("wins","draws","losses"))
    assert row["dev"]==r["dev"] and row["base"].replace(" · "," ")==r["base"]
    assert f'#{i} verified {r["games"]} legal games' in (OUT/f"audit-{i}.txt").read_text(encoding="utf8")
    hashes={"engine":ROOT/"engine"/c["engine"],"book":ROOT/"bench"/c["book"]}
    net=ROOT/"models"
    for side in ("dev","base"):
        if i in (459,467) and side=="base":
            assert c["base_config"]["Mode"]=="foresight"
            hashes.update(base=net/"classic48/JEPAfish-v1.exe",base_Model=net/"classic48/JEPAfish-v1.nnue",
                          base_Model_pred=net/"classic48/JEPAfish-v1.nnue.pred")
        elif i in (468,469) and side=="base":
            assert c["base_config"]["Mode"]=="tuned"
            hashes.update(base=net/"classic48/JEPAfish-v1.exe",
                          base_Model=net/"scale"/("small-jepa.nnue" if i==468 else "small-baseline.nnue"))
        elif c[side+"_engine"]:
            assert i in (463,464) and side=="base" and c["base_config"]["Mode"]=="tuned"
            hashes[side]=ROOT/"engine/jepa-712.exe"
            hashes["base_Model"]=net/"named/named712.nnue"
        else:
            live=c[side+"_mode"]!="tuned"
            p=net/("single" if live else "named")/c[side+"_model"]
            hashes[side]=p
            if live: hashes[side+"_pred"]=p.with_suffix(".nnue.pred")
        assert sum(k[side+"_nodes"] for k in t["pairs"])==round(float(row[side+"_nodes"])*int(row[side+"_moves"]))
    assert {k:sha256(p.read_bytes()).hexdigest() for k,p in hashes.items()}==t["sha256"]
    return t["openings"]


def main():
    with (OUT/"results.csv").open(encoding="utf-8-sig") as f:
        rows={int(v["id"]):v for v in csv.DictReader(f)}
    assert set(rows)==set(IDS)
    common=verify(rows[460])
    controls=verify(rows[459])
    for v in rows.values():
        expected=controls if int(v["id"]) in (459,468,469) else common
        assert verify(v)==expected[:int(v["games"])//2]
    assert (OUT/"games.pgn").read_text(encoding="utf8").count('[Event "OpenBench ')==3000
    quality=read(OUT/"quality.json")
    extra=read(OUT/"extended.json")
    oracle=read(OUT/"oracle.json")
    assert quality["positions"]==extra["positions"]==oracle["positions"]==500
    for name,d in extra["sha256"].items():
        assert sha256((ROOT/name).read_bytes()).hexdigest()==d
    out=[]
    def add(x=""):out.append(x)
    add("""# JEPAfish · Named 520 and flexible forecasts

**Named 520 won the timed width comparison with 54.5% over 400 games.** It uses 27% fewer stored evaluator coefficients than Named 712. At equal node budgets on 500 separate boards, neither network consistently chose better moves. The results support the smaller model for short games on this CPU. They do not establish which model will scale better with additional training.

[Replay all 3,000 games](Matches.html) · [Match statistics](results.csv) · [PGN](games.pgn)

## Head-to-head matches

All records are from the first player's perspective. Draws score half a point. Elo differences have individual 95% OpenBench intervals based on pairs of games with colors reversed. Depth, forecast horizon and wall time show first player / opponent. A dash indicates disabled or unavailable forecast telemetry. Classic 48k used its three live heads in foresight mode in tests 459 and 467. All players trained on the same 48,000 games. Width tests use the named models without live prediction. The direct forecast controls use a byte-identical named 712 evaluator.
""")
    add("| Test | Players | Limit | W–D–L | Score | Δ Elo [95%] | Forecast plies | Search depth | Wall ms/move |")
    add("|---:|---|---:|---:|---:|---:|---:|---:|---:|")
    for i in (470,459,468,469,467,463,464,460,461,462,465,466):
        v=rows[i]
        def pair(k):
            return " / ".join(f"{float(v[s+'_'+k]):.2f}" if v[s+'_'+k] else "—" for s in ("dev","base"))
        elo=[float(v[k]) for k in ("elo_delta","low95","high95")]
        add(f'| {i} | {v["dev"]} vs {v["base"]} | {"16k nodes" if i==464 else "26 ms"} | {v["wins"]}–{v["draws"]}–{v["losses"]} | {float(v["score_pct"]):.3f}% | {elo[0]:+.1f} [{elo[1]:+.1f}, {elo[2]:+.1f}] | {pair("horizon")} | {pair("depth")} | {pair("wall")} |')
    a=rows[463]
    speed=float(a["dev_nps"])/float(a["base_nps"])-1
    add(f"""
Named 712 used no live forecast in tests 459, 468 and 469. Test 459 used Classic 48k with three active forecast heads available. Test 468 used the identical 512 evaluation weights with forecasting off. Test 469 substituted supervised NNUE weights trained without the representation-prediction loss. Alpha-beta and deterministic scoring rules were active in all three tests. Scores against different opponents need not translate to a stable ranking.

In the direct Classic 48k comparison the 520 scored {float(rows[467]["score_pct"]):.3f}%. Classic ran the released executable with a 48k evaluator and freshly fitted four-, six- and eight-ply heads. This comparison includes differences in architecture and live search. It does not project a million-game result.

The 520 searched {speed:.1%} more nodes per engine second than the 712 in the timed test. We ran one thread and 16 MiB hash per player, with 12 parallel matches, a 300-ply cap and no score adjudication. Trials 459, 468 and 469 used the same 100 paired openings (seed 712). The others used seed 6512 from the same book. We reused 459 from the prior study. Timing varies under load. These exploratory intervals do not adjust for multiple comparisons.

## What changed in the encoder?

Both models trained on 48,000 games for seven epochs with seed 42. Each uses one encoder twice, once from each side's perspective. Four channels per view are explicitly supervised with material, space, activity and king safety. The remaining 256 per view in Named 520 receive joint training. Named 712 has 252 such channels plus 100 per view shielded from direct value and concept gradients. Their values can still affect the final score. This comparison changes both width and gradient routing. Both models use alpha-beta and the same 50/50 blend of neural score and piece-square rules.

| Evaluator | Stored coefficients | Trainable | FP32 MB | Value error, cp | Material, pawns | Space | Activity | Safety |
|---|---:|---:|---:|---:|---:|---:|---:|---:|""")
    for width in (520,712):
        z=read(ROOT/f"models/named/named{width}.json")
        m=z["metrics"]
        add(f'| {width} | {z["evaluator_parameters"]:,} | {z["trainable_evaluator_parameters"]:,} | {z["evaluator_parameters"]*4/1e6:.3f} | {100*m["mae_pawns"]:.2f} | {m["material_mae"]:.3f} | {m["space_mae"]:.3f} | {m["activity_mae"]:.3f} | {m["safety_mae"]:.3f} |')
    add("""
Errors are mean absolute errors on 106,199 validation boards from 2,000 games. The fixed selector rows account for the difference between stored and trainable coefficients. The last three concept targets use a 0–100 scale. Value error measures static neural scores against position annotations. Centipawn loss below measures move choice.

### Do the 200 predictive channels affect play?

The 712 uses 504 general activations, eight supervised concept activations and 200 predictive-only activations. The first two groups also receive predictive training. The last group receives only future-representation and variance gradients during encoder training. The value head reads all three groups. We replaced those 200 activations with their means from 100,000 training boards, leaving the four concept readouts intact. With live forecasts off, the mean absolute neural score shift was 24.31 cp and validation MAE rose from 146.70 to 149.88 cp. At 45,000 nodes 95 of 500 moves changed. This shows reliance on those features. It cannot establish their Elo benefit over retraining a control. [Intervention data](dependence.json)

## Are ten supervised concepts better?

Test 470 gave ten concepts 86 wins, 40 draws and 74 losses against four. The 53% score translates to +20.87 Elo with an interval from −19.75 to +62.07. The neural validation error increased from 145.07 to 146.63 cp. This is a promising match result with substantial uncertainty, and the validation metric moved in the other direction. Neither the benefit of each concept nor an optimal set follows from this one match.

In the ten-concept 520, six general channels per side became supervised, with initial biases of 0.5 and an additional squared-error objective. That leaves 250 general and ten supervised channels per view. Both versions store 204,629 coefficients and used the same base initialization, data order, clock and search settings with live forecasts disabled. The ten concept estimates describe the current position. No independent centipawn bonuses were added.

[Compare model readings, rules and individual pieces](Ten.html)

| Concept | Target for each side | Mean absolute error | R² | Model zero | Rule zero |
|---|---|---:|---:|---:|---:|""")
    ten=read(ROOT/"models/named/named10.json")
    check=read(ROOT/"runs/named/named10-check.json")
    assert check["sha256"]==ten["sha256"]==sha256((ROOT/"models/named/named10.nnue").read_bytes()).hexdigest()
    assert ten["control_sha256"]==sha256((ROOT/"models/named/named520.nnue").read_bytes()).hexdigest()
    assert ten["evaluator_parameters"]==204629 and check["positions"]==106199
    assert [int(rows[470][k]) for k in ("wins","draws","losses")]==[86,40,74]
    dep=read(OUT/"dependence.json")
    assert dep["changed"]==95 and dep["positions"]==500
    for name,h in dep["sha256"].items():
        assert sha256((ROOT/name).read_bytes()).hexdigest()==h
    formulas=[
        ("Material","Piece counts weighted 1, 3, 3, 5, 9 in pawns"),
        ("Space","Percentage of opposing half attacked"),
        ("Activity","Minor and major piece attacks outside friendly occupancy, scaled to 100 at 48"),
        ("King safety","65 + 11 per adjacent friendly pawn − 16 per attacked king or ring square, bounded to 0–100"),
        ("Doubled","Excess pawns on each file, summed"),
        ("Isolated","Pawns with no friendly pawn on neighboring files"),
        ("Passed","Pawns with no enemy pawn ahead on this or neighboring files"),
        ("Exposed","Attacked, undefended non-king pieces"),
        ("Bishop pair","At least two bishops, 0 or 1"),
        ("Rook access","1 per open file rook, ½ for enemy pawns only, capped at 2")]
    for (k,m),(label,rule) in zip(ten["named_terms"].items(),formulas,strict=True):
        c=check["concepts"][k]
        add(f'| {label} | {rule} | {m["mae"]:.3f} | {m["r2_vs_training_mean"]:.3f} | {c["predicted_zero"]:.2%} | {c["true_zero"]:.2%} |')
    add("""
R² compares squared error with predicting the training mean for each perspective. Negative values mean that even this constant prediction beat the neuron. The two nearly silent channels are unsuitable for reporting weaknesses. A perfect count of bishops is easy to obtain from the board. Fidelity alone cannot tell us whether training on it improves decisions.

### Which of the six additions mattered?

Two measurements answer different questions. First we replaced each named pair in the frozen neural evaluator with its training means. The mean absolute shift describes how much its score moved. The MAE increase measures how much less accurate it became, before the rules blend and search. The intervals use 2,000 paired resamples of whole validation games. Second, we fitted a linear score using only the four exact original formulas for both sides and an intercept, then added one exact formula at a time and refitted. The last column shows the percentage reduction in validation mean squared error against the same annotations. Both analyses use the same 48,000 training games and 2,000 validation games. Neither identifies an individual Elo effect.

| New concept | Mean absolute shift, cp | MAE increase, cp [95%] | Exact formula MSE reduction |
|---|---:|---:|---:|""")
    signal=read(OUT/"signal.json")
    reliance=read(OUT/"reliance.json")
    assert reliance["sha256"]==ten["sha256"] and signal["validation"]["positions"]==106199
    titles={k:v[0] for k,v in zip(ten["named_terms"],formulas,strict=True)}
    for key in ("bishop_pair","rook_access","isolated","passed","doubled","exposed","all_six_added"):
        r=reliance["results"][key]
        a=signal["all_vs_four"] if key=="all_six_added" else signal["add_one_to_four"][key]
        lo,hi=r["mae_increase_95_cp"]
        def val(x):
            return "≈0" if abs(x)<.0005 else f"{x:+.3f}"
        add(f'| {titles.get(key,"All six together")} | {r["mean_abs_shift_cp"]:.4f} | {val(r["mae_increase_cp"])} [{val(lo)}, {val(hi)}] | {a["pct_mse_saved"]:+.2f}% |')
    add("""
**Bishop pair had the largest direct benefit in the trained model.** Rook access and isolated pawns also helped. Passed pawns shifted the score, but the uncertainty in error included zero. Removing all six readings from this trained model hurt accuracy slightly. Training the four-channel control separately still produced lower error. Other features can learn to compensate. The measured effects are small and these intervals are exploratory.

**Exposed pieces were the biggest missed opportunity.** The exact formula added the most signal to the simple four-concept score while the corresponding learned unit was almost silent. A piece can become exposed when a blocker moves or a defender disappears. Its location alone cannot capture that relationship. Try an exact attack-and-defense input or a small shared scorer that combines each piece's situation with the board representation. Treat a higher value for attacking an undefended queen than a pawn as a hypothesis to test. Check whether the signal survives search, which already examines captures.

[Neural readout measurements](reliance.json) · [Exact formula analysis](signal.json)

### A score for each piece

The offline inspector attributes the existing ten-concept model's raw neural evaluation to individual pieces. It holds the kings, biases and turn fixed and gradually activates the remaining piece inputs together. Each piece receives its contribution through the value weights for the fraction of the path where a unit is between its clipping limits. The shares and the kings-and-bias reference sum to the neural evaluation before rounding. These numbers depend on the reference. A rook's share can exceed five pawns and should never be used as its exchange price. This is an explanation of existing weights. We did not add scores to the engine or train an independent piece evaluator.

## What does a shared predictor do?

One 91,912-parameter network serves all three horizons. A fixed alternating offset in its hidden layer encodes distance. At six plies the offset is zero. At four or eight it takes opposite signs. The same 712 → 64 → 712 residual network learned all distances on the same 2,391,267 starts. Three specialists each learned a different distance using the same starts. The loss combined latent error with concept and value targets. The one-head package stores 372,093 floats (1.488 MB), versus 555,917 floats (2.224 MB) with three heads. Each specialist is invoked only for its own horizon, so sharing mainly saves memory.

The engine applies each legal candidate once, predicts the representation another four, six or eight plies from that child and reads the neural value before and after the forecast. It divides the difference from the original player's perspective by 12, truncates toward zero and caps the correction at ±16 cp. Alpha-beta incorporates it in the root window and candidate score. There is no direct ordering or pruning bonus here. Terminal outcomes and mate scores take precedence. The separate forecast shown for the current board is diagnostic.

In game 1 of trial 460, White played 10.Qc2. The engine examined 26 legal candidates with eight-ply forecasts. The forecast after Qc2 improved White's projected value by 15 cp, so the move received +1 cp. Its completed search depth was four plies. This example illustrates the arithmetic without asserting the correction alone chose Qc2.

- **One adaptive** uses four plies in check, with a promotion available or at least four available captures. Otherwise it uses eight for zero or one capture and six for two or three.
- **One fixed 6** uses the same predictor at six in every position. **Three predictors** uses three sets of weights with the same tactical rule as One adaptive.
- **JEPA change** uses a six-ply prediction on the root to measure mean squared change across the 712 activations. It takes eight plies for the most stable 35%, four for the highest 10% and six for the rest on the 13,353-position calibration set. Those thresholds stay fixed in play, so the actual mean varies. The selector adds no neural weights and one calibration forecast per move.
- On a separate 98,199-position sample, the highest-change group had 0.01683 six-ply latent MSE against 0.01126 in the most stable group. The correlation was modest at 0.158. A signal for error need not predict which horizon produces the strongest move.

## Move quality on 500 matched boards

Stockfish 19 at 60,000 nodes judged each decision on the same positions from distinct games. A match to its selected move scores zero loss. Other moves receive a fresh forced search. Scores were clipped to ±1,000 cp and losses to 0–1,000. The intervals use 5,000 paired resamples of source games. They apply to this fixed-board test, separate from timed play.
""")
    add("| Player | 45k nodes ACPL | Depth | 60k nodes ACPL | Depth |")
    add("|---|---:|---:|---:|---:|")
    for k,label in [("named520","Named 520"),("named712","Named 712"),("fixed","One fixed 6"),("single","One adaptive"),("three","Three predictors"),("drift","JEPA change"),("classic48","Classic 48k")]:
        src=quality if k=="three" else extra
        cells=[]
        for tail in ("","_deep"):
            v=src["means"][k+tail]
            cells.extend([f'{v["acpl"]:.3f}',f'{v["mean_depth"]:.3f}'])
        add("| "+label+" | "+" | ".join(cells)+" |")
    add("""
At 45k nodes, Named 520 saved 0.86 cp [−4.35, +5.92] versus Named 712. At 60k the estimate reversed to −0.72 cp [−5.48, +3.66]. The shared predictor's 54.125% score against three specialists translated to +28.73 Elo [−0.18, +58.04]. Its score against forecasting off was 45.25%. The cheaper predictor remains worth keeping as an experiment, with no consistent evidence that live forecasting improves strength.

### Does an optimal horizon exist?

When forced to use four, six or eight plies on the same board, the shared predictor led to the same move across all three horizons on 460 of 500 boards at 45k nodes and 452 at 60k. A unique best horizon by judged loss existed on only 15 and 21 boards respectively. Choosing with perfect hindsight would cut loss from 32.73 to 30.05 cp at 45k and 28.16 to 25.10 cp at 60k versus fixed six. These are optimistic bounds for this set of choices. A learned selector would have to predict those rare differences before seeing the results. The present selector uses fixed thresholds, with no learned horizon labels.

The CSV includes timings, depth, counts per horizon and correction magnitudes. JSON files contain the full position samples and estimates. These research runs leave the public Arena standings unchanged.""")
    (OUT/"Study.md").write_text("\n".join(out)+"\n",encoding="utf8")
    print("Verified all twelve matches, 3000 games and paired panels.")


if __name__=="__main__":
    main()
