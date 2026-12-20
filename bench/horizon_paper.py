"""Compile the matched 712 comparison in Markdown from audited results."""
from horizon_results import OUT, ROOT, verify
import json

NAMES={448:"Named vs shared",449:"6.5 vs off",450:"6.5 vs 6",451:"CNN ordering",452:"Shared 712",453:"Grid CNN",
       454:"Named 712",455:"Exact vs named",456:"Shared 712",457:"CNN ordering",458:"Grid CNN",459:"Named 712"}


def render():
    verify(ROOT)
    rows={r["id"]:r for r in json.loads((OUT/"results.json").read_bytes())["matches"]}
    studies=json.loads((OUT/"matched-quality.json").read_bytes())
    out=[]
    add=out.append
    add("""# JEPAfish 712 vs classic JEPAfish

**Classic held its lead when both evaluators trained on the same 48,000 games.** The shared 712 scored 41.5% against the matched classic and 21.5% against the released million-game engine. Adding CNN forecast ordering gave 39.0% and 18.5% respectively. On a separate fixed-position test the 6.5-ply policy slightly reduced average centipawn loss, with considerable uncertainty. Named 712 came closest to classic 48k with 48.25%, a difference of −12 Elo [−55, +31]. Its separate 46.25% against the shared 712 leaves the effect of naming the neurons unresolved. These results favor keeping the released engine in the Arena.

[Replay the matches](../runs/horizon/Matches.html) · [Inspect the concepts](../runs/named/Concepts.html) · [Six-engine round robin](../runs/scale/RoundRobin.html) · [Width study](JEPA-scale.md) · [Width chart](../runs/scale/Scale.html) · [Six-ply concept forecasts](../runs/scale/Forecast.html)

## Paired OpenBench tests

Each row uses 100 openings played in both colors. Scores and Elo differences are from the first player's perspective. The time control against classic was 26 ms per move. Depth, wall time, nodes and millions of nodes per wall second list the first player followed by the second. Times include protocol overhead. Each side used one thread and 16 MiB of hash. Trials used 12 parallel pairs on a shared host. Time varied with load. Estimates are local with individual 95% intervals based on opening pairs. A clean sweep has no finite Elo estimate.
""")
    groups=[("Classic JEPAfish trained on 48,000 games",[456,457,458,459]),
            ("Published classic trained on one million games",[452,451,453,454]),
            ("Direct controls",[448,449,450,455])]
    for label,ids in groups:
        add(f"### {label}\n")
        add("| ID | First player or comparison | W–D–L | Score | Δ Elo [95%] | Depth | ms/move | Nodes/move | MN/s |")
        add("|---:|---|---:|---:|---:|---:|---:|---:|---:|")
        for k in ids:
            r=rows[k]
            def pair(field,spec=".2f",unit=1):
                return " / ".join(format(r[side+"_"+field]/unit,spec) for side in ("dev","base"))
            elo="Unbounded" if r["elo"] is None else f'{r["elo"]:+.1f} [{r["lo"]:+.1f}, {r["hi"]:+.1f}]'
            add(f'| {k} | {NAMES[k]} | {r["wins"]}–{r["draws"]}–{r["losses"]} | {r["score_pct"]:.2f}% | {elo} | {pair("depth")} | {pair("wall_ms")} | {pair("nodes",",.0f")} | {pair("wall_nps",".3f",1e6)} |')
        add("")
    add("""The controls used 20 ms for named versus shared, 26 ms for the policy comparisons, and 8,000 nodes for exact versus named. Scores count half a point per draw. The formula comparison holds search work approximately fixed. Computing exact features at every evaluation costs time, so its score does not establish a timed advantage.

## What the models do

| Player | Stored weight floats | Weight MB | How it plays |
|---|---:|---:|---|
| Classic, either dataset | 399,817 | 1.599 | 512-activation JEPA-trained NNUE plus three live predictors |
| Shared 712 | 280,181 | 1.121 | 356 units per side, shared concept readouts |
| Named 712 | 280,181 | 1.121 | Four explicit neurons per side, 274,477 trainable evaluator parameters |
| CNN ordering | 661,966 | 2.648 | Shared 712 static evaluator plus separate CNN and two folded policies |
| Grid CNN | 273,881 | 1.096 | 712-output CNN evaluates every scored board |

Sizes use decimal MB, excluding the executable, training-only weights and hash table. The forecast orderer stores the CNN's nine output rows for inspection even though ordering only reads the encoder. The CNN and original 712 use different encoders. Both learned four-ply representation prediction alongside current value and concept targets. Their regular search combines neural value and piece-square rules with equal weight. Alpha-beta chooses moves.

**Matched classic.** We used the identical v1 binary in foresight mode and the same 512 evaluator that played the width round robin. The latter had live forecasts off in that event. Its encoder trained on the same 2,583,267 positions, seven epochs, seed 42 and batches of 4,096 as the 712 evaluator. We froze it and fitted three fresh heads on 2,391,267 matched starts using classic's forecast code. Classic forecasts from each legal root child. Its four-, six- or eight-ply head changes each root candidate’s score by up to 16 cp. Foresight mode has no direct move-ordering bonus. The changed scores can affect the search indirectly. No million-game weights entered the 48k model. The published model used ten epochs and batches of 8,192, so the released-to-matched gap also reflects training schedule changes. The comparison controls the data and the evaluator schedule across the new models. Different live search features remain part of the comparison.

**What the additional 200 activations learn.** The 512 and 712 both use a four-ply representation loss. During training we randomly hide about 12% of today's encoded board. A predictor estimates the vector a slowly updated copy of the encoder gives to the actual board four half-moves later. Squared error trains the predictor and the current encoder. A variance penalty discourages constant outputs. Targets are recorded continuations, so this teaches patterns across ordinary games without identifying a best move.

The difference is where the gradients go. The first 256 units per perspective learn from that prediction, the current score and concept targets. The last 100 per perspective learn only from predictive training and its variance penalty. The score and concept readouts still learn weights on all 712 activations. The named experiment puts its four supervised units inside the original 256 in each view. Their targets are the formulas below. The extra 200 remain unlabeled.

The 712 has 39.1% more evaluator parameters than the 512. We only have a 48k training point for the 712 variants. A 712 facing a more heavily trained opponent does not measure the 712's own improvement from additional data. Measuring a difference in learning rates would require both widths at a second common dataset size and matched objectives and search. The additional capacity and the change in supervision are separate factors.

**CNN ordering.** The policy sees a board and predicts the change in its frozen CNN representation at six and seven plies. For an odd horizon we rotate future inputs back to the original player's perspective. Each predictor is frozen before its linear move decoder learns source and destination squares. Folding consecutive linear maps preserves the dependence on the forecast. The two score vectors receive equal weight for an effective horizon of 6.5 plies. This is a mixture of integer horizons. It runs at the root and selected wide-window nodes with at least four plies remaining, outside check and quiescence. It reorders quiet moves without a direct score correction. It uses the same 48k games for both stages. Calling the CNN at every static evaluation instead incurred a large speed penalty.

## Move quality on fixed boards

Average centipawn loss (ACPL) is lower for better moves. We selected 500 distinct source games, one board each, excluding the earlier study's sources. Each engine started fresh. Stockfish 19 at 60,000 nodes supplied a reference and separate forced-move searches. Matching its first choice scores zero loss. We clipped scores to ±1,000 cp and losses to 0–1,000 cp. Timings here come from separate sessions. These measurements are independent of the match records and use different budgets.
""")
    labels={"classic48":"Classic 48k","classic":"Classic 1M","tuned":"Shared 712","named":"Named 712","six":"CNN ordering 6","policy":"CNN ordering 6.5","grid":"Grid CNN"}
    for section,title in (("full","All 500 boards"),("grid_subset","First 64 boards, including the full CNN")):
        add(f"### {title}\n")
        add("| Engine | Nodes | ACPL [95%] | Stockfish move agreement | Depth | Wall ms/move |")
        add("|---|---:|---:|---:|---:|---:|")
        means=studies[section]["means"]
        for tail in ("","_deep"):
            for k,label in labels.items():
                if k+tail not in means: continue
                v=means[k+tail]
                lo,hi=v["acpl_95"]
                add(f'| {label} | {v["budget"]:,} | {v["acpl"]:.2f} [{lo:.1f}, {hi:.1f}] | {v["match_pct"]:.1f}% | {v["mean_depth"]:.2f} | {v["mean_wall_ms"]:.2f} |')
        add("")
    add("""At 45,000 nodes, the blend saved 0.95 cp [−3.29, +5.27] against ordering off. At 60,000 nodes it saved 1.07 cp [−1.68, +4.37]. Increasing the blend's budget reduced its average loss by 2.26 cp [−0.63, +5.87] and raised mean depth from 6.60 to 6.99. These paired 95% intervals resample the same source games 5,000 times. Each includes zero. The same caution applies to classic 48k's 1.86 cp and 1.53 cp advantages over the blend. Full CNN estimates are limited to the 64-board subset because of its cost.

## Four explicit neurons versus deterministic formulas

Each view exposes indices 252–255 directly. The final 100 of 356 per side still receive only self-supervised gradients in the encoder. Value can use all channels. Shared and named model errors below are mean absolute deviations per side across 106,199 positions in 2,000 validation games. The formulas are the training targets and have zero error against themselves by definition.

| Concept | Deterministic definition per side | Shared error | Named error |
|---|---|---:|---:|
| Material | Count pawns, knights, bishops, rooks, queens at 1, 3, 3, 5, 9 | 0.240 pawns | 0.067 pawns |
| Space | Distinct attacked squares in the opposing half × 100/32 | 3.24 | 4.22 |
| Activity | Sum attacked destinations excluding friendly occupation for pieces other than pawns and kings, cap at 48 and scale to 100 | 4.15 | 6.39 |
| King safety | 65 + 11 per adjacent friendly pawn − 16 per attacked square on or adjacent to the king, clipped to 0–100 | 6.01 | 9.89 |

A named unit's activation multiplied by its score weight gives its direct neural contribution. Other units can also encode the same pattern. These numbers cannot explain all consequences of moving a piece. Replacing only the eight outputs at their input to the value row with exact labels shifted the neural score by 4.37 cp on average in absolute terms. Neural value error rose from 146.70 to 146.77 cp. Shared 712 achieved 143.10 cp. Those are static score errors against training annotations, distinct from loss after playing a move. The original rules blend uses material and piece placement separately. Standard play does not add all four concept outputs to the score again.

## Files and reproducibility

The ZIP contains offline HTML viewers, Windows x64 binaries, weights, source, match manifests, PGNs, audit confirmations and JSON. For matched classic run models/classic48/JEPAfish-v1.exe with its adjacent weights. The million-game release is in release/JEPAfish-v1. For CNN ordering run engine/jepa-horizon.exe with Model set to models/horizon/cnn712.nnue and Mode policy. Mode six uses one forecast and tuned disables ordering. The deeper test used the UCI command `go nodes 60000`. For the named model run engine/jepa-named.exe with models/named/named712.nnue and Mode tuned or exact.

The 2,400 follow-up games are in runs/horizon/games.pgn. The full search statistics are in results.csv alongside matched-quality.json with individual boards and paired uncertainty. runs/named/compare.json contains the label substitutions. The original 4,900-game width and policy study is separate. These investigations leave the published weights and Arena standings unchanged. Re-running training requires the original dataset shards. Local OpenBench, Stockfish 19 and per-position replay files are external dependencies for regenerating matches, judge scores and viewers.""")
    (ROOT/"bench/JEPA-712.md").write_text("\n".join(out)+"\n",encoding="utf8")


if __name__=="__main__":
    render()
