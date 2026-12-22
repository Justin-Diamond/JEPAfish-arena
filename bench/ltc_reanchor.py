"""Generate separate, offline scale comparisons from the audited 60+0.6 games.

Run with .venv/Scripts/python.exe -B bench/ltc_reanchor.py.
The reference snapshot contains only published single-CPU release matches.
No changes to the original standings or to the live website.
"""
from html import escape
import json
from pathlib import Path

import ltc_standings as lt
import numpy as np
from four_ratings import active_draws

OUT = lt.worker.OUT
REFS = Path(__file__).with_name("ltc_references.json")
SF_LIMIT = lt.worker.CAPPED


def samples():
    official = lt.read(OUT / "standings.json")
    if not (official["final"] and official["games"] == 7800 and
            official["tc"] == "60+0.6" and official["audited_only"]):
        raise ValueError("Requires the complete 13-player long-clock tournament")
    names = tuple(entry["engine"] for entry in official["rows"])
    starts = sorted(line.split("|")[0].strip()
                    for line in lt.worker.BOOK.read_text(encoding="utf8").splitlines()
                    if line.strip() and not line.startswith("#"))
    schedule = {frozenset(p) for p in lt.worker.PAIRS}
    matches = lt.matches_in_progress(OUT, schedule, official["tc"], starts)
    if set(matches) != schedule or len(set(starts)) != 50:
        raise ValueError("Missing match or inconsistent openings")
    draws = active_draws()
    values = lt.ratings(names, matches, official["scale_mean"], starts, draws)
    assert values.shape == (5001, 13)
    for col, row in zip(values.T, official["rows"]):
        assert lt.estimate(col) == row["elo"]
        assert lt.interval(col) == (row["elo_lo95"], row["elo_hi95"])
    return official, names, values


def translate(ref, names, values):
    indices = [names.index(n) for n in ref["engines"]]
    assert len(indices) >= 2 and set(ref["engines"]).isdisjoint({lt.FISH, lt.CONTROL, SF_LIMIT})
    external = np.array([item["rating"] for item in ref["engines"].values()])
    corrections = external - values[:, indices]
    shifts = corrections.mean(axis=1)
    shifted = values + shifts[:, None]
    # One common translation keeps every pairwise difference unchanged in every draw.
    np.testing.assert_allclose(shifted - shifted[:, :1], values - values[:, :1], atol=1e-8)
    np.testing.assert_allclose(shifted[:, indices].mean(axis=1), external.mean(), atol=1e-8)
    fish = values[0, names.index(lt.FISH)]
    leave_one_out = fish + (corrections[0].sum() - corrections[0]) / (len(indices)-1)
    for i, entry in enumerate(ref["engines"].values()):
        entry["offset"] = round(float(corrections[0, i]), 2)
        entry["jepafish_if_only_reference"] = round(float(fish + corrections[0, i]), 2)
        entry["jepafish_if_omitted"] = round(float(leave_one_out[i]), 2)
    return dict(**ref, mean_offset=lt.estimate(shifts),
                per_engine={name: dict(estimate=lt.estimate(col), ci95=lt.interval(col))
                            for name, col in zip(names, shifted.T)})


def report():
    official, names, values = samples()
    refs = {code: translate(ref, names, values) for code, ref in lt.read(REFS).items()}
    rows = []
    for row in official["rows"]:
        name = row["engine"]
        record = {k: row[k] for k in ("rank", "engine", "games", "wins", "draws", "losses", "score_pct")}
        record["local_elo"] = row["elo"]
        for code, ref in refs.items():
            est = ref["per_engine"][name]
            anchor = ref["engines"].get(name, {})
            record.update({code+"_aligned": est["estimate"], code+"_lo95_openings": est["ci95"][0],
                           code+"_hi95_openings": est["ci95"][1], code+"_published": anchor.get("rating"),
                           code+"_listed_games": anchor.get("games"), code+"_anchor_offset": anchor.get("offset")})
        rows.append(record)
    return dict(tc=official["tc"], games=official["games"], resamples=official["resamples"],
                seed=official["seed"], sources=refs, gap=official["gap"]["elo"],
                gap_ci95=official["gap"]["ci95"],
                method="Equal-weight mean of published minus Arena ratings for the matched releases on each list. "
                       "For each of 5,000 opening resamples, refit the Arena and recompute the offset. "
                       "Intervals hold the published references fixed and omit cross-pool uncertainty.",
                rows=rows)


def display(data):
    refs = data["sources"]
    cci, ccrl = refs["cci"], refs["ccrl"]
    fish = lt.FISH
    badge = lt.b64encode((lt.ROOT/"public/jepafish-icon.png").read_bytes()).decode("ascii")
    def cell(ref, name):
        e = ref["per_engine"][name]
        a, b = e["ci95"]
        v = ref["engines"].get(name)
        raw = f'{v["rating"]:,}' if v else "—"
        return (f'<td><b>{e["estimate"]:,.0f}</b> <span>{a:,.0f}–{b:,.0f}</span></td>'
                f'<td class="pub">{raw}</td>')
    def card(ref, caption):
        e = ref["per_engine"][fish]
        a, b = e["ci95"]
        return (f'<article><h2>{ref["label"]} estimate</h2><strong>{e["estimate"]:,.0f}</strong>'
                f'<p>95% opening interval {a:,.0f}–{b:,.0f}</p><p>{caption} · {ref["mean_offset"]:+.1f} Elo</p></article>')
    def table_row(row):
        n = row["engine"]
        cls = ' class="fish"' if n == fish else ''
        label = lt.LABELS.get(n,n)
        return (f'<tr{cls}><th scope="row"><span>{row["rank"]}</span>{escape(label)}</th>'
                f'<td>{row["local_elo"]:,.0f}</td>{cell(cci,n)}{cell(ccrl,n)}</tr>')
    def ref_summary(ref):
        vals = [v["offset"] for v in ref["engines"].values()]
        drop = [v["jepafish_if_omitted"] for v in ref["engines"].values()]
        return (f'<p><a href="{ref["url"]}">{ref["label"]}</a> · {ref["published"]} · {ref["protocol"]}. '
                f'The individual offsets range from {min(vals):+.0f} to {max(vals):+.0f}. '
                f'Leaving out one reference at a time puts JEPAfish between {min(drop):,.0f} and {max(drop):,.0f}.</p>')
    html = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>JEPAfish · Rating comparisons</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#f8f5ef;color:#241e17;font:16px/1.46 'Segoe UI',sans-serif;font-variant-numeric:tabular-nums}}
main{{max-width:1080px;padding:24px 16px 42px;margin:auto}}header,section,article{{padding:20px;border-radius:16px}}
header{{background:#231f1b;color:white;display:flex;align-items:center;gap:20px}}img{{border-radius:50%;background:#fff5df;padding:4px;width:86px}}
h1,h2,p{{margin:0}}h1{{font-size:clamp(23px,4vw,35px);letter-spacing:-.04em;line-height:1.18}}i,header small{{color:#ffbd48}}
small{{text-transform:uppercase;letter-spacing:.1em;font-size:12px}}header p{{color:#e5d8c2;font-size:14px}}
.cards{{display:grid;gap:14px;grid-template-columns:1fr 1fr;margin:16px 0}}
article,section{{border:1px solid #e7dfd2;background:#fff}}article:first-child{{background:#ffefc6;border-color:#efd59c}}
h2{{font-size:19px}}strong{{display:block;font-size:36px;line-height:1.24;letter-spacing:-.035em}}
p{{font-size:14px;color:#594d41;margin-top:5px}}section{{margin-top:15px}}.scroll{{overflow:auto;margin:14px -20px 0}}
table{{width:100%;border-spacing:0;font-size:14px;text-align:right;white-space:nowrap}}
th,td{{padding:9px 12px;border-top:1px solid #f0eae0;background:inherit}}
thead{{background:#f7f4ee;font-size:13px}}tr{{background:#fff}}thead tr{{background:#f7f4ee}}
th:first-child{{text-align:left;position:sticky;left:0;padding-left:20px}}.fish{{background:#ffedbc}}tr:hover{{background:#fff6e0}}
th span{{display:inline-block;width:26px;font-size:13px;color:#886128}}td span{{font-size:12px;color:#605b55;margin-left:5px}}.pub{{color:#685845;padding-right:20px}}
a{{color:#794800;text-underline-offset:3px}}.notes p{{margin-top:10px}}.fine{{font-size:13px}}
@media(max-width:680px){{.cards{{gap:8px}}article,section,header{{padding:12px}}.scroll{{margin:12px -12px 0}}
h2{{font-size:16px}}img{{width:58px}}header{{gap:10px}}article p{{font-size:12px}}strong{{font-size:28px}}
th:first-child{{padding-left:10px;max-width:152px;min-width:134px;white-space:normal}}td span{{display:block}}th,td{{padding:7px}}}}
@media print{{body{{background:#fff}}main{{padding:0}}th,td{{padding:4px}}table{{font-size:11px}}section,article,header{{padding:10px}}.scroll{{margin:8px 0;overflow:visible}}.notes{{break-inside:avoid}}}}
</style></head><body><main><header><img alt="" src="data:image/png;base64,{badge}">
<div><small>13 engines · 7,800 verified games</small><h1>JEPA<i>fish</i> on two rating scales</h1>
<p>60 seconds + 0.6 seconds per move · 100 games per pairing · 50 openings with colors reversed</p></div></header>
<div class="cards">{card(cci, "Same clock · 5 releases")}{card(ccrl, "Broader coverage · 7 releases")}</div>
<section><h2>Same games, two reference lists</h2>
<p>JEPAfish placed eighth. It led NNUE Benchmark by {data["gap"]:.1f} Elo on both scales
(95% interval {data["gap_ci95"][0]:+.1f} to {data["gap_ci95"][1]:+.1f}). The games leave the stronger engine unresolved.</p>
<p>The bold numbers estimate Arena performance on each scale. The list columns give the published ratings used for calibration. A dash means the engine did not serve as an anchor.</p>
<div class="scroll"><table><thead><tr><th scope="col">Engine</th><th>Local</th><th>CCI estimate · 95%</th>
<th>CCI list</th><th>CCRL estimate · 95%</th><th>CCRL list</th></tr></thead><tbody>
{''.join(table_row(row) for row in data["rows"])}
</tbody></table></div>
<p class="fine">The intervals measure variation across openings only. All reference engines finished ahead of JEPAfish.
Neither organization issued these JEPAfish ratings. The original 2,400 setting is a requested handicap.</p></section>
<section class="notes"><h2>What changes the estimate?</h2>
<p>Each list supplies a separate reference point. For every matched release, subtract the local rating from the published rating.
Add the average difference to all 13 Arena ratings. This preserves every Elo gap and every rank. The two lists have different opponents, clocks and rating procedures.</p>
{ref_summary(cci)}{ref_summary(ccrl)}
<p>CCI uses the same time control and one thread, with different hardware and openings.
CCRL adds Smallbrain and Weiss at a longer time control. The larger shifts those two need show why one offset cannot reproduce every published rating.</p>
<p>The 2,400 Stockfish setting lacks an independent rating in these lists. CCI does not identify the Leela network.
Neither list includes TinyPawn David or Goliath. The field still includes their games.</p>
<p>Each of 5,000 resamples draws 50 openings with replacement, retains both colors across all opponents, refits all 13 engines and recalculates both offsets.
The 95% intervals keep published ratings fixed. They exclude the uncertainty from changing opponents, hardware, clock or rating method.</p>
<p><a href="https://github.com/computer-chess-index/cci/blob/main/METHODOLOGY.md">CCI methodology</a> ·
<a href="https://computerchess.org.uk/404/about.html">CCRL testing conditions</a> ·
<a href="https://github.com/computer-chess-index/cci/blob/main/engines/Lc0.json">CCI Leela entry</a></p></section>
</main></body></html>"""
    return html


if __name__ == "__main__":
    results = report()
    lt.write(OUT/"reanchored.json", json.dumps(results, indent=2, ensure_ascii=False, allow_nan=False))
    lt.write(OUT/"reanchored.csv", lt.csv_text(results["rows"]))
    lt.write(OUT/"reanchored.html", display(results))
    for source in results["sources"].values():
        print(source["label"], source["mean_offset"], source["per_engine"][lt.FISH],
              source["per_engine"][SF_LIMIT])
