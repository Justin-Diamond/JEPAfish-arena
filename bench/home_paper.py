"""Render the Arena homepage example in the print and editable study."""
import json
import math
from html import escape
from pathlib import Path

import chess
import chess.svg

ROOT = Path(__file__).resolve().parents[1]
COPY = json.loads((ROOT / "home-copy.json").read_bytes())
GAME = json.loads((ROOT / "home-example.json").read_bytes())


def cp(n):
    return f"{n/100:+.2f}".replace("-", "−")


def abstract(fish, count, games):
    c = COPY
    rank = c["rank"].format(rank=fish["rank"], players=count)
    return f"""<section class="abstract"><h2>Abstract</h2>
<p><b>{c["tagline"]}</b> {c["intro"]} {c["jepa"]} {c["purpose"]} I trained a <b>single-horizon, action-free temporal JEPA</b> to predict a board representation four plies ahead. The JEPA-trained NNUE learns from this self-supervised task, supervised position scores and 12 chess heuristics per side.</p>
<p>Trained on one million games, the 1.57 MB engine reached {fish["elo"]:,} local Elo in {games:,} OpenBench games. The Arena used 20 ms per move as a flexible target. Engines could finish earlier or run over.</p>
<p>{rank} {c["record"]}</p>
<p>{c["hypothesis"]}<b>{c["finding"]}</b>{c["limits"]}</p></section>"""


def board(position):
    return chess.svg.board(chess.Board(position["fen"]), size=270,
                           colors={"square light":"#f3e1c0","square dark":"#b48860"})


def replay(position):
    return f'./?test={position["match"] if "match" in position else position["test"]}&amp;game={position["game"]}&amp;ply={position["ply"]}'


def feature_maps():
    # Mirror the 24-by-16 layout, palette and transfer functions of FeatureMap.
    now, future = GAME["current"], GAME["predicted"]
    assert len(now) == len(future) == 384
    change = [b - a for a, b in zip(now, future)]
    parts = ['<figure class="network"><svg viewBox="0 0 940 266" font-family="Arial, sans-serif" role="img" '
             'aria-label="384 features before 13.dxc5, the four-ply forecast and the change. The white outline marks White’s king safety.">']
    for col, (title, values) in enumerate((("Current", now), ("Forecast +4 plies", future), ("Change", change))):
        parts.append(f'<g transform="translate({col*316},0)"><rect width="308" height="266" rx="7" fill="#201d19"/>'
                     f'<text x="11" y="23" fill="#fff7eb" font-weight="700" font-size="18">{title}</text>')
        for i, value in enumerate(values):
            x, y = 11 + i%24*12, 35 + i//24*12 + 5*(i//192)
            color = "#a992ff" if value < 0 else "#f6c174"
            opacity = .06 + .94 * min(1, math.sqrt(abs(value)*(5 if col==2 else 1)))
            border = ' stroke="#efdAB0" stroke-width="1"' if i%192 >= 180 else ""
            parts.append(f'<rect x="{x}" y="{y}" width="9.3" height="9.3" rx="1.5" fill="{color}" fill-opacity="{opacity:.3f}"{border}/>')
            if i == 191:
                parts.append(f'<rect x="{x-1.3}" y="{y-1.3}" width="12" height="12" rx="2" stroke="white" stroke-width="2.3" fill="none"/>')
        value = (f'{values[191]:+.3f}' if col == 2 else f'{values[191]:.3f}').replace("-", "−")
        parts.append('<g font-size="16" font-weight="600" fill="#f6c174"><text x="11" y="253">White · King safety</text>'
                     f'<text x="297" y="253" text-anchor="end">{value}</text></g></g>')
    parts.append(f'''</svg><figcaption><b>Figure 4b. The 384 features in the same position.</b> White occupies the top eight rows and Black the bottom eight. <b>Current and forecast.</b> {COPY["map"]} {COPY["brightness"]} <b>Change.</b> {COPY["color"]} I computed changes before rounding and magnified them fivefold for display.</figcaption></figure>''')
    return "".join(parts)


def walkthrough():
    c, g = COPY, GAME
    forecast = c["forecast"].format(current=f'{g["current"][191]:.3f}', predicted=f'{g["predicted"][191]:.3f}')
    evaluation = c["evaluation"].format(neural=cp(g["neuralCp"]), classical=cp(g["ruleCp"]))
    predictor = c["predict"].format(projected=cp(g["projectedNeuralCp"]), drift=f'{g["driftMse"]:.6f}')
    return f"""<section class="full architecture" id="features"><h2>{c["help"]}</h2>
<figure class="boards tactic">{board(g)}<div>
<h3>After 12…Bxd7</h3><p class="byline">JEPAfish vs NNUE Benchmark · Game 1</p>
<p>{forecast}</p><p>{c["encoder"]}</p>
<a href="{replay(g)}">Replay this position</a> · <a href="./#ed-title">Inspect individual features</a></div></figure>
{feature_maps()}
<div class="methods">
<div><h3>Evaluate the board · {cp(g["blendCp"])}</h3><p>{evaluation}</p>
<h3>Guide the search · ±{g["windowCp"]/100:.2f}</h3><p>{c["search"]}</p>
<h3>Play {escape(g["move"])} · {cp(g["searchCp"])}</h3><p>{c["play"].format(depth=g["depth"])}</p></div>
<div><h3>{c["task"]}</h3><p>{c["train"]}</p><p>{predictor}</p></div></div>
<p class="caption">The game record contains the search score and the selected window. I reconstructed the maps from the published weights and the board before White moved. The middle panel shows a forecast made without seeing the continuation.</p></section>"""


def install():
    puzzle = json.loads((ROOT / "home-puzzle.json").read_bytes())
    return f"""<figure class="boards tactic install">{board(puzzle)}<div>
<h3>{COPY["run"]}</h3><p>{COPY["install"]}</p><p>{COPY["hardware"]}</p>
<p class="byline">JEPAfish vs TinyPawn Goliath · {COPY["puzzle"]}</p>
<a href="{replay(puzzle)}">Replay the solution</a> · <a href="./JEPAfish-Windows-x64.zip">Windows x64 · 1.02 MB ZIP</a> · <a href="./JEPAfish-Engine-Source.zip">Engine source and weights</a></div></figure>"""
