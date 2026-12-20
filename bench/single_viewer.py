"""Export the matched JEPAfish forecast trials to offline HTML, CSV and PGN."""
import argparse
from base64 import b64encode
from collections import Counter
import csv
from html import escape
import json
from pathlib import Path
import subprocess

if __package__:
    from . import horizon_viewer as viewer
else:
    import horizon_viewer as viewer


OUT = viewer.RUNS / "single"
HORIZONS = (4, 6, 8)


def collect(event):
    row, games = viewer.load_match(event)
    counts = {k: Counter() for k in ("dev", "base")}
    pgns = []
    for game in games:
        n = game[0]
        replay = json.loads((viewer.RUNS / f"replays/{event}-{n}.json").read_bytes())
        pgns.append(replay["pgn"].strip())
        if len(replay["frames"]) != len(game[4]) + 1:
            raise ValueError(f"Frame count differs from moves in {event}/{n}")
        readings = []
        for ply, frame in enumerate(replay["frames"][:-1]):
            e = frame["engines"][ply % 2]
            if not e:
                readings.append(None)
                continue
            if e["ply"] != ply:
                raise ValueError(f"Stale frame in {event}/{n} at {ply}")
            side = "dev" if n % 2 != ply % 2 else "base"
            t = counts[side]
            t["moves"] += 1
            if e["mode"] == "external":
                readings.append(None)
                t["external"] += 1
                continue
            horizon = e.get("horizon")
            calls = e["predictions"]
            if e["mode"] == "tuned":
                if calls:
                    raise ValueError(f"Unexpected forecast in off mode at {event}/{n}/{ply}")
            elif e["mode"] in ("ordering","order6"):
                if horizon not in HORIZONS or e.get("forecastBiasCp") or calls<0:
                    raise ValueError(f"Invalid ordering telemetry in {event}/{n}/{ply}")
            elif (e["mode"] not in ("foresight", "fixedsix", "drift") or calls <= 0 or horizon not in HORIZONS
                  or (e["mode"] == "fixedsix" and horizon != 6)):
                raise ValueError(f"Inconsistent forecast at {event}/{n}/{ply}")
            ordering=e["mode"] in ("ordering","order6")
            if calls or ordering:
                t[horizon] += 1
                t["calls"] += calls
                t["bias"] += abs(e.get("forecastBiasCp",0))
                t["nonzero"] += int(e.get("forecastBiasCp",0) != 0)
            if e["mode"] == "drift":
                if e["calibrationForecasts"] != 1 or not 0 <= e["driftMse"] <= 1:
                    raise ValueError(f"Invalid calibration forecast at {event}/{n}/{ply}")
                t["calibrations"] += 1
            readings.append([horizon, calls, e.get("forecastBiasCp"), e["current"], e.get("forecast"), e.get("driftMse"),ordering])
        game.append(readings)
    for side, t in counts.items():
        stats = row["stats"][side]
        if stats["moves"] != t["moves"]:
            raise ValueError(f"Search count mismatch in {event}, {side}")
        active = sum(t[h] for h in HORIZONS)
        if active and active != t["moves"]:
            raise ValueError(f"Missing forecasts in {event}, {side}")
        stats.update(horizon=sum(h*t[h] for h in HORIZONS)/active if active else None,
                     external=bool(t["external"]), h4=t[4], h6=t[6], h8=t[8],
                     mean_calls=t["calls"]/t["moves"] if not t["external"] else None,
                     extra_calibrations=t["calibrations"],
                     mean_abs_bias_cp=t["bias"]/active if active else None,
                     nonzero_bias_pct=100*t["nonzero"]/active if active else None)
    return row, games, pgns


def summary(row):
    result = {k: row[k] for k in ("id", "dev", "base", "tc", "games", "wins", "draws", "losses")}
    result["score_pct"] = (row["wins"] + row["draws"] / 2) * 100 / row["games"]
    lo, mid, hi = row.get("openbench_elo_lower_point_upper") or (None,) * 3
    result.update(elo_delta=mid, low95=lo, high95=hi)
    for side, metrics in row["stats"].items():
        for k, v in metrics.items():
            result[f"{side}_{k}"] = round(v, 6) if isinstance(v, float) else v
    return result


NOTES = """
<p>Test 470 compares ten and four named concepts at width 520. The replay shows the four common readings. <a href="Ten.html">Inspect all ten against their formulas</a> on five example boards.</p>
<p>The Named 520 versus Named 712 comparison turns live forecasts off for both sides. Classic 48k uses its normal live forecast corrections in its match against the 520. Named 520 contains 256 general units and four
named units per view. Named 712 uses 252 general units, four named units and 100 units trained only by
the predictive objective in each view. The named units estimate material, space, activity and king safety.
An em dash marks an external player without recorded forecast telemetry.</p>
<p>The 712 evaluators share the same 280,181 stored coefficients. The single predictor uses 91,912 more
and encodes the requested horizon through fixed offsets. Three predictors store 275,736 more
and choose one specialist per search. The rule-based horizon uses four plies in check,
with a promotion or at least four captures available. Otherwise they use eight for zero or one capture
and six for two or three. The fixed control always uses six.</p>
<p>The drift setting makes one extra six-ply prediction. It measures how far the predicted representation
moves from the current one using mean squared error. Larger changes trigger shorter horizons.
The candidate count excludes that initial prediction.</p>
<p>Forecast is the mean horizon in plies, counted once per move. The predictor scores each legal candidate
from the board after that move. Its correction can add or subtract up to 16 centipawns.
Off means no forecast affects play, even when the engine reports predictions for inspection.
Search depth measures completed alpha-beta iterations and is independent of the forecast.</p>
"""


PANEL = """
<aside id="concepts" hidden>
<div class="row"><b id="origin"></b><small id="active"></small></div>
<p id="influence"></p>
<div class="scroll"><table><thead><tr><th>Concept</th><th>White now</th><th>White forecast</th>
<th>Black now</th><th>Black forecast</th></tr></thead><tbody id="scores"></tbody></table></div>
<p>The board shows the played move. The concept readings describe the position before it.
Material is in pawns. Other scores run from 0 to 100. The correction for the played move uses a separate
forecast starting after that move. Positive corrections favor White.</p></aside>
"""


SHOW = """
 const reading=entry[6][ply-1];
 $('concepts').hidden=!reading;
 if(reading){
  const [h,calls,bias,current,future,drift,ordering]=reading;
  $('origin').textContent='Before '+last.san+' · '+(ply%2?'White':'Black')+' to move';
  $('active').textContent=(calls||ordering)?h+'-ply forecast':'Forecast off';
  $('influence').textContent=ordering?calls+' quiet candidate forecasts · Ordering only · No score correction':calls?calls+' candidate forecasts · Played move correction '+(bias>0?'+':'')+bias+' cp'+
    (drift==null?'':' · Six-ply drift '+drift.toFixed(6)):
   (future?h+'-ply diagnostic only · No effect on play':'No forecast used');
  $('scores').innerHTML=['Material','Space','Activity','King safety'].map((name,i)=>
   '<tr><th>'+name+'</th>'+[0,1].map(c=>'<td>'+fmt(current[i][c],1)+'</td><td class="gold">'+
    (future?fmt(future[i][c],1):'—')+'</td>').join('')+'</tr>').join('');
 }
"""


def template():
    page = viewer.template().replace("Forecast &amp; evaluation matches", "Forecasts and evaluator width")
    page = page[:page.index("<p>JEPA 712 uses")] + NOTES + page[page.index("<p>Search statistics"):]
    page = page[:page.index("const group=id")] + page[page.index("$('matches').innerHTML"):]
    page = page[:page.index(" const title=i&&group")] + """
 const horizon=s=>s.horizon!=null?fmt(s.horizon,2):s.external?'—':'Off';
 """ + page[page.index("return title+"):]
    return (page.replace("return title+", "return ")
            .replace("+' matches · '", "+(league.matches.length===1?' match · ':' matches · ')")
            .replace("<th>Depth</th>", "<th>Forecast (ply)</th><th>Search depth</th>")
            .replace("stat('depth',2)", "stack(horizon(m.stats.dev),horizon(m.stats.base))+stat('depth',2)")
            .replace('<p class="hint">Use', PANEL + '<p class="hint">Use')
            .replace(" const info=entry", SHOW + " const info=entry")
            .replace("</style>", "#concepts{display:block;margin-top:10px}#concepts[hidden]{display:none}"
                                "#concepts th,#concepts td{padding:2px 6px}#concepts table{margin:5px 0}"
                                "#moves{height:145px}@media(max-width:700px){#moves{height:76px}}</style>"))


def build(ids, folder=OUT):
    if not ids or len(set(ids)) != len(ids):
        raise ValueError("Supply distinct match IDs")
    matches, games, pgns = [], {}, []
    for event in ids:
        match, games[event], records = collect(event)
        matches.append(match)
        pgns.extend(records)
        print(event, match["dev"], match["base"], len(records), flush=True)
    modules = viewer.ROOT / "node_modules"

    def js(v):
        return json.dumps(v, ensure_ascii=False, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")

    assets = dict(
        LOGO=b64encode((viewer.ROOT / "public/jepafish.png").read_bytes()).decode(),
        PIECES=subprocess.check_output(["node", "--input-type=module", "-e", viewer.PIECES], cwd=viewer.ROOT, text=True),
        CHESS=(modules/"chess.js/dist/cjs/chess.js").read_text(encoding="utf8").split("//# sourceMappingURL")[0],
        LICENSES=escape("\n\n".join(k+"\n"+(modules/k/"LICENSE").read_text(encoding="utf8")
                                  for k in ("chess.js", "react-chessboard"))),
        LEAGUE=js(dict(matches=matches)), GAMES=js(games))
    page = template()
    for key, value in assets.items():
        page = page.replace("@"+key+"@", value)
    folder.mkdir(exist_ok=True, parents=True)
    (folder / "Matches.html").write_text(page, encoding="utf8")
    (folder / "games.pgn").write_text("\n\n".join(pgns)+"\n", encoding="utf8")
    rows = [summary(m) for m in matches]
    with (folder / "results.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(folder, len(matches), "matches", len(pgns), "games")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--ids", nargs="+", required=True, type=int)
    cli.add_argument("--out", type=Path, default=OUT)
    args = cli.parse_args()
    build(args.ids, args.out)
