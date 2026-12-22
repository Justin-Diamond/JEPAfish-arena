"""Offline OpenBench progress, standings and paired comparison with the 20 ms field.

Run with .venv/Scripts/python.exe -B bench/ltc_standings.py, or call refresh()
after submitting opening pairs. Read only the small match manifests, never PGNs.
"""
from base64 import b64encode
from collections import Counter
import csv
from datetime import datetime
from functools import lru_cache
from html import escape
import io
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
import time

import arena_ltc_worker as worker
import numpy as np
from rr_ratings import centered


ROOT = Path(__file__).resolve().parents[1]
FISH, CONTROL = worker.FISH, worker.CONTROL
OLD_NAMES = {"Super JEPAfish": FISH, "Classic Benchmark NNUE": CONTROL}
if worker.FULL:
    OLD_NAMES.update(readable for readable in json.loads((ROOT / "arena-names.json").read_bytes()).items()
                     if readable[1] in worker.NAMES)
LABELS = {"Stockfish 19": "Stockfish 19 (uncapped)",
          "Stockfish 19 (2400)": "Stockfish 19 (2,400 setting)",
          "Lc0 0.32.1": "Leela Chess Zero 0.32.1"}
REPS, SEED = 5000, 701


def read(path):
    # Windows can briefly lock a file during an atomic replacement.
    for attempt in range(5):
        try:
            return json.loads(path.read_bytes())
        except (FileNotFoundError, PermissionError):
            if attempt == 4:
                raise
            time.sleep(.1)


def write(path, content):
    with NamedTemporaryFile(dir=path.parent, delete=False) as file:
        file.write(content.encode("utf-8"))
    tmp = Path(file.name)
    try:
        for attempt in range(5):
            try:
                tmp.replace(path)
                return
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(.1)
    finally:
        tmp.unlink(missing_ok=True)


def record(w, d, l):
    games = w + d + l
    return dict(games=games, wins=w, draws=d, losses=l,
                score_pct=round(100 * (w + d / 2) / games, 2) if games else None)


def oriented(match, name):
    w, d, l = (match[k] for k in ("wins", "draws", "losses"))
    return record(w, d, l) if name == match["dev"] else record(l, d, w)


@lru_cache(maxsize=1)
def baseline(names):
    """Keep the same 20 ms match sample under both player names and both clocks."""
    # Freeze the original baseline. The public Speed Chess ratings now have
    # a different offset, computed in publish_clocks.py after this local fit.
    field = read(ROOT / "public/arena384/original-field.json")
    old = {OLD_NAMES.get(r["name"], r["name"]): r["elo"] for r in field["rows"]}
    offset = float(np.mean([old[n] for n in names]))
    matches = {}
    for m in field["matches"]:
        a, b = [OLD_NAMES.get(m[k], m[k]) for k in ("dev", "base")]
        key = frozenset((a, b))
        if not key.issubset(names):
            continue
        if key in matches or m["games"] != 100 or not m["verified"]:
            raise ValueError(f"Unexpected baseline match #{m['id']}")
        matches[key] = dict(id=m["id"], dev=a, base=b, **record(m["w"], m["d"], m["l"]))
    if len(matches) != len(names)*(len(names)-1)//2:
        raise ValueError("Incomplete 20 ms comparison field")
    return offset, matches


def pair_scores(manifest, openings):
    pairs = manifest["pairs"]
    if (sorted(manifest["openings"]) != openings or
            [p["opening"] for p in pairs] != manifest["openings"][:len(pairs)]):
        raise ValueError("Unmatched opening schedule")
    scores = {p["opening"]: p["dev_points"] for p in pairs}
    if any(len(pair) != 2 or set(pair) - {0, .5, 1} for pair in scores.values()):
        raise ValueError("Need both colors for every submitted opening")
    return scores


def matches_in_progress(out, schedule, tc, openings):
    matches = {}
    for path in sorted(out.glob("match-*.json")):
        test = int(path.stem[6:])
        trial = read(path)
        cfg, result = trial["config"], trial.get("results")
        a, b = cfg["dev_label"], cfg["base_label"]
        key = frozenset((a, b))
        if (not result or result.get("error") or result["games"] < 100
                or not (out / "verified" / f"{test}.txt").is_file()):
            continue  # count only complete, independently replayed matches
        if (key not in schedule or key in matches or cfg["tc"] != tc or cfg.get("base_tc", tc) != tc
                or cfg.get("time_margin_ns") != 250_000_000
                or cfg.get("initial_ns") != 60_000_000_000 or cfg.get("inc_ns") != 600_000_000
                or cfg["games"] != 100 or cfg["book"] != "final50.txt" or cfg["seed"] != SEED):
            raise ValueError(f"Unexpected match #{test}: {a} vs {b}")
        scores = pair_scores(trial, openings)
        counts = Counter(v for pair in scores.values() for v in pair)
        match = dict(id=test, dev=a, base=b, done=bool(result),
                     **record(counts[1], counts[.5], counts[0]))
        if result and (any(result[k] != match[k] for k in match if k != "done" and k != "score_pct")
                       or match["games"] != 100):
            raise ValueError(f"OpenBench results disagree with submitted pairs in #{test}")
        for side in ("dev", "base"):
            match[side + "_stats"] = {
                k: sum(p[side + "_" + k] for p in trial["pairs"])
                for k in ("moves", "wall_ns", "nodes", "depth_sum", "depth_count", "flags")
                if all(side + "_" + k in p for p in trial["pairs"])
            }
            if any(p.get(side + "_missing_nodes") for p in trial["pairs"]):
                match[side + "_stats"].pop("nodes", None)
        match["scores"] = scores
        matches[key] = match
    return matches


def ratings(names, matches, offset, openings, weights=None):
    """An incomplete schedule has no Elo until one network connects the field."""
    size = len(names)
    games = np.zeros((size, size))
    points = np.zeros((1 if weights is None else 50, size))
    for m in matches.values():
        a, b = names.index(m["dev"]), names.index(m["base"])
        games[a, b] = games[b, a] = m["games"]
        if weights is None:
            x = m["wins"] + m["draws"] / 2
            points[0, a] += x
            points[0, b] += m["games"] - x
        else:
            if "scores" in m:
                pairs = m["scores"]
            else:
                trial = read(ROOT / "runs" / f"match-{m['id']}.json")
                pairs = pair_scores(trial, openings)
            x = np.array([sum(pairs[k]) for k in openings])
            if x.sum() != m["wins"] + m["draws"] / 2:
                raise ValueError(f"Opening points disagree with #{m['id']}")
            points[:, a] += x
            points[:, b] += 2 - x
    if np.all(games.sum(axis=0) == 100 * (size-1)):
        observed = points if weights is None else weights @ points
        return offset + np.concatenate([centered(observed[i:i+200], 100)
                                        for i in range(0, len(observed), 200)])
    if np.linalg.matrix_rank(np.diag(games.sum(axis=0)) - games) < size - 1:
        return None
    from four_ratings import centered_partial
    return offset + centered_partial(points, games)


def interval(series):
    if series is None or len(series) == 1:
        return None, None
    return tuple(round(float(x), 2) for x in np.quantile(series[1:], [.025, .975], method="inverted_cdf"))


def estimate(series):
    return round(float(series[0]), 2) if series is not None else None


def stability(scores, names):
    """Summarize the paired refits. Equal scores share the higher place."""
    eps = 1e-7
    i, j = names.index(FISH), names.index(CONTROL)
    places = 1 + np.sum(scores > scores[:, i:i+1] + eps, axis=1)
    counts = Counter(map(int, places[1:]))
    gap = scores[1:, i] - scores[1:, j]
    def pct(n):
        return round(float(n) * 100 / len(gap), 2)
    return dict(rank=int(places[0]), rank_ci95=list(map(int, interval(places))),
                rank_counts=dict(sorted(counts.items())), same_rank_pct=pct(counts[places[0]]),
                ahead_pct=pct(np.sum(gap > eps)), tied_pct=pct(np.sum(np.abs(gap) <= eps)),
                behind_pct=pct(np.sum(gap < -eps)))


def calculate(names, schedule, tc, out):
    openings = sorted(line.split("|")[0].strip() for line in worker.BOOK.read_text(encoding="utf8").splitlines()
                      if line.strip() and not line.startswith("#"))
    offset, old = baseline(names)
    if len(set(openings)) != 50 or len(openings) != 50 or set(old) != set(schedule):
        raise ValueError("Inconsistent opening book or schedule")
    now = matches_in_progress(out, schedule, tc, openings)
    complete = sum(m["done"] for m in now.values())
    final = complete == len(schedule)
    # One resample of the 50 starting positions covers both colors, every
    # matchup and both clocks. Individual match intervals can be shown earlier.
    from four_ratings import active_draws, REPS as draws_n, SEED as draws_seed
    if (draws_n, draws_seed) != (REPS, SEED):
        raise ValueError("Inconsistent bootstrap configuration")
    draws = active_draws()
    weights = draws if final else None
    current = ratings(names, now, offset, openings, weights)
    prior = ratings(names, old, offset, openings, weights)
    rows, opponents = [], []
    for index, name in enumerate(names):
        played = [m for key, m in now.items() if name in key and m["games"]]
        records = [oriented(m, name) for m in played]
        stats = [m["dev_stats" if name == m["dev"] else "base_stats"] for m in played]
        def total(k):
            return sum(s[k] for s in stats) if stats and all(k in s for s in stats) else None
        def average(k, count, scale=1):
            value = total(k)
            return round(value * scale / count, 2) if count and value is not None else None
        moves = total("moves")
        elo = current[:, index] if current is not None else None
        previous = prior[:, index]
        delta = elo - previous if final else None
        low, high = interval(elo)
        dlo, dhi = interval(delta)
        rows.append(dict(engine=name, rank=None, elo=estimate(elo), elo_lo95=low, elo_hi95=high,
                         elo_20ms=estimate(previous), change=estimate(delta), change_lo95=dlo, change_hi95=dhi,
                         **record(*(sum(r[k] for r in records) for k in ("wins", "draws", "losses"))),
                         moves=moves, ms_per_move=average("wall_ns", moves, 1e-6),
                         depth=average("depth_sum", total("depth_count")),
                         nodes_per_move=average("nodes", moves), flags=total("flags")))
        if name == FISH:
            continue
        key = frozenset((name, FISH))
        m = now.get(key)
        before = oriented(old[key], FISH)
        score = oriented(m, FISH) if m else record(0, 0, 0)
        score_lo = score_hi = change_lo = change_hi = None
        if m:
            # In each 100-game match, one point equals one percentage point.
            original = read(ROOT / "runs" / f"match-{old[key]['id']}.json")
            earlier = pair_scores(original, openings)
            def by_opening(match, pairs):
                values = np.array([sum(pairs[k]) for k in openings])
                return values if match["dev"] == FISH else 2 - values
            now_pts = by_opening(m, m["scores"])
            prev_pts = by_opening(old[key], earlier)
            if now_pts.sum() != score["score_pct"] or prev_pts.sum() != before["score_pct"]:
                raise ValueError(f"Opening scores disagree against {name}")
            score_lo, score_hi = interval(draws @ now_pts)
            change_lo, change_hi = interval(draws @ (now_pts - prev_pts))
        opponents.append(dict(opponent=name, match_id=m["id"] if m else None,
                              done=bool(m and m["done"]), **score,
                              score_lo95=score_lo, score_hi95=score_hi,
                              change_lo95_pp=change_lo, change_hi95_pp=change_hi,
                              score_20ms_pct=before["score_pct"],
                              change_pp=round(score["score_pct"] - before["score_pct"], 2)
                              if m and m["done"] else None))
    if current is not None:
        rows.sort(key=lambda r: -r["elo"])
        for row in rows:
            row["rank"] = 1 + sum(other["elo"] > row["elo"] for other in rows)
    def gap(scores):
        return scores[:, names.index(FISH)] - scores[:, names.index(CONTROL)] if scores is not None else None
    difference = gap(current) - gap(prior) if final else None
    for m in now.values():
        del m["scores"]
    return dict(updated=datetime.now().astimezone().isoformat(timespec="seconds"), tc=tc,
                games=sum(m["games"] for m in now.values()), expected_games=len(schedule)*100,
                complete=complete, pairings=len(schedule), final=final, players=len(names),
                scale_mean=offset, resamples=REPS if final else 0, seed=SEED,
                match_resamples=REPS, flag_tolerance_ms=250, audited_only=True,
                stability=stability(current, names) if final else None,
                gap=dict(elo=estimate(gap(current)), ci95=interval(gap(current)),
                         elo_20ms=estimate(gap(prior)), change=estimate(difference), change_ci95=interval(difference)),
                rows=rows, opponents=opponents, matches=list(now.values()))


def csv_text(records):
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=list(records[0]))
    writer.writeheader()
    writer.writerows(records)
    return output.getvalue()


STYLE = """
*{box-sizing:border-box}
body{margin:0;color:#2a231c;background:#f8f5ef;font:15px/1.5 'Segoe UI',sans-serif;font-variant-numeric:tabular-nums}
main{max-width:1180px;padding:26px 16px 52px;margin:auto}
header{background:#251f18;color:white;padding:24px;border-radius:18px}
.identity,.line,.cards,nav{display:flex;align-items:center;gap:16px;flex-wrap:wrap}
.line{justify-content:space-between;font-size:14px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(185px,1fr));margin-top:15px;gap:12px}
.cards div,section{background:white;border:1px solid #dfd9cf;border-radius:14px;overflow:hidden}
.cards div{padding:14px 18px;color:#71675c;font-size:13px}
strong{display:block;color:#221d18;font-size:24px;line-height:1.35}
img{width:74px;padding:3px;background:#fff7e5;border-radius:50%}
h1,h2,p{margin:0}h1{font-size:clamp(23px,4vw,36px);line-height:1.2;letter-spacing:-.03em}
h2{font-size:20px;letter-spacing:-.02em}
header p{margin-top:14px;color:#e0d5c7}i,header b{color:#ffc252}
small{font-size:12px;letter-spacing:.1em;text-transform:uppercase}
.track,.bar{display:flex;height:8px;border-radius:9px;overflow:hidden;background:#5c5145;margin:14px 0}
.track span{background:#ffb82d}
section{margin-top:24px}.intro{padding:15px 18px}.scroll{overflow:auto}
table{width:100%;border-spacing:0;text-align:right;white-space:nowrap;font-size:14px}
td,th{padding:9px 12px;border-top:1px solid #efeae1}
th{background:#f7f4ef;color:#655c53;font-size:12px;font-weight:600}
tr{background:white}tr.fish{background:#ffedbf;font-weight:600}tr:hover{background:#fff5df}
tr>:first-child{text-align:left;position:sticky;left:0;padding-left:18px}td:first-child{background:inherit}
tr>:last-child{padding-right:18px}td b{display:inline-block;min-width:25px;color:#8a6632}
.bar{margin:0;height:9px;width:100%;min-width:75px;background:#ebe7de}.bar span{background:#238166}
.bar span+span{background:#d8cbb7}.bar span+span+span{background:#ca624e}
section p,footer{font-size:14px;color:#685d52}footer{padding:20px 4px}nav{margin-top:14px}
a{color:#80520d;text-underline-offset:3px}
@media(max-width:600px){main{padding:10px}header{padding:16px}img{width:48px}
.cards{grid-template-columns:1fr 1fr;gap:8px}.cards div{padding:10px}strong{font-size:19px}
.line{gap:3px}td:first-child,th:first-child{white-space:normal;min-width:126px}td b{min-width:18px}}
"""


def number(x, spec=",.0f", unit=""):
    return format(x, spec) + unit if x is not None else "—"


def html_report(data):
    rows, opponents, final = data["rows"], data["opponents"], data["final"]
    fish = next(row for row in rows if row["engine"] == FISH)
    control = next(row for row in opponents if row["opponent"] == CONTROL)
    gap = data["gap"]
    icon = b64encode((ROOT / "public/jepafish-icon.png").read_bytes()).decode("ascii")
    refresh_tag = '' if final else '<meta http-equiv="refresh" content="30">'
    base, increment = data["tc"].split("+")
    progress = data["games"] * 100 / data["expected_games"]
    status = "Final" if final else "Provisional" if fish["elo"] is not None else "Collecting results"
    hint = ("95% intervals reflect uncertainty across the 50 openings." if final
            else "Each verified match counts. Elo can swing sharply while schedules are uneven."
            if fish["elo"] is not None else "Elo appears when completed pairs connect all engines in one field.")
    precision = ""
    if final:
        s = data["stability"]
        lo, hi = s["rank_ci95"]
        low, high = gap["ci95"]
        rank_range = f'{lo}–{hi}' if lo != hi else str(lo)
        comment = ("The interval includes zero, so the games leave the stronger engine unresolved."
                   if low <= 0 <= high else "The interval excludes zero in this field.")
        precision = f"""<section class="intro"><h2>How certain is the result?</h2>
<p>JEPAfish scored <b>{fish['elo']:,.1f} local Elo</b> (−{fish['elo']-fish['elo_lo95']:.1f} / +{fish['elo_hi95']-fish['elo']:.1f}).
The 95% interval runs from {fish['elo_lo95']:,.1f} to {fish['elo_hi95']:,.1f}.
It held rank {s['rank']} in {s['same_rank_pct']:g}% of resamples. The central 95% of ranks covered {rank_range}.
Tied engines share a rank.</p>
<p>Across the full field, JEPAfish finished ahead of NNUE Benchmark in {s['ahead_pct']:g}% of resamples,
tied in {s['tied_pct']:g}% and behind in {s['behind_pct']:g}%.
The estimated gap was <b>{gap['elo']:+.1f} Elo</b> (95% interval {low:+.1f} to {high:+.1f}). {comment}</p>
<p>Each of 5,000 refits sampled 50 openings with replacement and kept both colors and every matchup together.
These percentages measure sensitivity to the opening mix. They exclude uncertainty in the rating scale and changes of hardware or time control.</p></section>"""
    def wdl(row):
        return " · ".join(str(row[k]) for k in ("wins", "draws", "losses")) if row["games"] else "—"
    def tr(highlight, *cells):
        return '<tr class="fish">' + lines(cells) if highlight else '<tr>' + lines(cells)
    def lines(cells, tag="td"):
        return "".join(f"<{tag}>{cell}</{tag}>" for cell in cells) + "</tr>"
    def table(title, note, headers, body):
        return (f'<section><div class="intro"><h2>{title}</h2><p>{note}</p></div>'
                f'<div class="scroll"><table><thead><tr>{lines(headers,"th")}</thead>'
                f'<tbody>{"".join(body)}</tbody></table></div></section>')
    headers = ["Engine", "Local Elo", *(["95% interval", "Δ Elo"] if final else []),
               "20 ms Elo", "Games", "W · D · L", "Score", "ms / move", "Depth", "Flags"]
    body = []
    for row in rows:
        name = row["engine"]
        extra = [f'{row["elo_lo95"]:,.0f} – {row["elo_hi95"]:,.0f}', number(row["change"], "+.1f")] if final else []
        rank = f'<b>{row["rank"]}</b>' if row["rank"] else ""
        body.append(tr(name == FISH, rank + escape(LABELS.get(name, name)),
                       number(row["elo"]), *extra, number(row["elo_20ms"]),
                       number(row["games"]), wdl(row), number(row["score_pct"], ".1f", "%"),
                       number(row["ms_per_move"], ",.1f"), number(row["depth"], ".1f"), number(row["flags"])))
    standings = table("Standings", hint, headers, body)
    body = []
    for row in opponents:
        name = row["opponent"]
        bars = "".join(f'<span style="width:{row[key]}%"></span>' for key in ("wins", "draws", "losses"))
        label = escape(LABELS.get(name, name))
        if row["match_id"]:
            label = f'<a href="http://127.0.0.1:8007/test/{row["match_id"]}/">{label}</a>'
        bounds = f'{row["score_lo95"]:g}–{row["score_hi95"]:g}%' if row["done"] else "—"
        body.append(tr(name == CONTROL, label, f'{row["games"]} / 100',
                       wdl(row), f'<div class="bar">{bars}</div>', number(row["score_pct"], ".1f", "%"),
                       bounds, number(row["score_20ms_pct"], ".1f", "%"), number(row["change_pp"], "+.1f", " pp")))
    field = table("JEPAfish vs the field",
                  "Names link to local OpenBench. Green shows wins, tan draws and red losses. A draw scores half a point.",
                  ["Opponent", "Games", "W · D · L", "", "Score", "95% interval", "20 ms score", "Change"], body)
    detail = (f'95% interval {gap["ci95"][0]:+.1f} to {gap["ci95"][1]:+.1f}' if final
              else f'20 ms gap {gap["elo_20ms"]:+.1f}')
    update = datetime.fromisoformat(data["updated"]).strftime("%b %d, %Y  %H:%M:%S %z")
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">{refresh_tag}
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>JEPAfish · {data['tc']} OpenBench standings</title><style>{STYLE}</style></head>
<body><main><header><div class="identity"><img src="data:image/png;base64,{icon}" alt="">
<div><small>OpenBench · {status}</small><h1>JEPA<i>fish</i> · {data['tc']}</h1>
<small>60 s per side + 600 ms per move · 250 ms flag tolerance · CPU only</small></div></div>
<p>{data['players']} engines · {base} seconds per side plus {increment} seconds after every move · 50 openings with colors reversed</p>
<div class="track"><span style="width:{progress:.3f}%"></span></div>
<div class="line"><b>{data['games']:,} / {data['expected_games']:,} games · {progress:.2f}%</b>
<span>{data['complete']} / {data['pairings']} matches complete</span></div></header>
<div class="cards"><div>JEPAfish · local Elo<strong>{number(fish['elo'])}</strong>20 ms refit {number(fish['elo_20ms'])}</div>
<div>JEPAfish · W · D · L<strong>{wdl(fish)}</strong>{number(fish['score_pct'],'.1f','%')} score</div>
<div>vs NNUE Benchmark<strong>{wdl(control)}</strong>{control['games']} of 100 games</div>
<div>Field Elo gap vs NNUE<strong>{number(gap['elo'],'+.1f')}</strong>{detail}</div></div>
{precision}{standings}{field}<footer>
<p>Both clocks use the same {data['players']} engines and openings. A separate Bradley–Terry fit for each clock holds the field mean
at {data['scale_mean']:,.1f}, the published average for these engines. Local Elo measures relative strength within this field.
The 20 ms target was flexible. Hardware, concurrency and time management changed between runs. Intervals use 5,000 resamples of the same 50 openings with both colors. A perfect score gives a zero-width interval because resampling those openings cannot introduce a loss.</p>
<p>Both players pay the full elapsed time. Flags count clock expirations at 250 ms or more past zero. A flag loses the game unless the opponent lacks mating material. Engines report depth differently.</p>
<p>All {data['pairings']} pairings run on ten shared AMD hosts, five openings per host per pairing with colors reversed. Each engine uses one thread where supported. Leela uses a CPU backend. Only completed matches enter the standings.</p>
<nav><a href="standings.csv" download>Standings CSV</a><a href="jepafish-vs-field.csv" download>Head-to-head CSV</a>
<a href="standings.json" download>Full results JSON</a></nav>
<p>Updated {update}{'' if final else ' · Reloads every 30 seconds'}</p></footer></main></body></html>"""


def refresh():
    out = worker.OUT
    out.mkdir(parents=True, exist_ok=True)
    data = calculate(tuple(worker.NAMES), {frozenset(pair) for pair in worker.PAIRS}, worker.TC, out)
    page = html_report(data)
    write(out / "standings.json", json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False))
    write(out / "standings.html", page)
    for filename, group in [("standings.csv", "rows"), ("jepafish-vs-field.csv", "opponents")]:
        try:
            write(out / filename, csv_text(data[group]))
        except PermissionError:
            print(f"Close {filename} to update this CSV")
    return data


if __name__ == "__main__":
    snapshot = refresh()
    print(f"{snapshot['games']:,} games · {worker.OUT / 'standings.html'}")
