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
    rank = rank.split(" Its rating")[0]
    record = c["record"].replace("NNUE Benchmark", "NNUE Benchmark (2,695)")
    return f"""<section class="abstract"><h2>Abstract</h2>
<p>{c["intro"]} {c["jepa"]} {c["purpose"]}</p>
<p>The theory is that JEPA can train an NNUE to use latent and heuristic concepts to help predict how a position will develop, to assist traditional chess search in exploiting that development.</p>
<p><b>JEPA trains the NNUE evaluator to understand both latent and heuristic concepts, and guides alpha-beta search.</b> At every depth, the evaluator uses 360 latent features overall and 12 explicit chess heuristics per side. These heuristics help players and researchers interpret the evaluation, and comparisons with unlabeled versions of JEPAfish showed no evidence that adding this layer of interpretability weakened JEPAfish’s play.</p>
<p>The Main Arena ran {games:,} games at its standard time control of 60 seconds per side plus a 600 ms increment per move. No game ended in a timeout. {rank} Using five matching releases on the Computer Chess Index (CCI) scale, the Arena estimates JEPAfish at {fish["estimate"]:,.0f} Elo (95% opening interval 2,645–2,766).</p>
<p>{record} In 1,000 separate games at the same clock, live prediction cut full-window retries by 13.3% (95% interval 12.2–14.4%) with no clear change in speed or strength. Future tests will vary the training schedule, forecast horizon, explicit heuristics and time control.</p></section>"""


def board(position):
    return chess.svg.board(chess.Board(position["fen"]), size=270,
                           colors={"square light":"#f3e1c0","square dark":"#b48860"})


def replay(position):
    return f'./?test={position["match"] if "match" in position else position["test"]}&amp;game={position["game"]}&amp;ply={position["ply"]}'


def feature_maps():
    # Match the landing page and Arena. Each 192-feature perspective has
    # nine rows of 20 latent features followed by 12 larger cells for explicit heuristics.
    now, future = GAME["current"], GAME["predicted"]
    assert (GAME["match"], GAME["game"], GAME["ply"], GAME["horizon"]) == (632, 1, 24, 4)
    assert len(now) == len(future) == 384
    change = [b - a for a, b in zip(now, future)]
    parts = ['<figure class="network"><svg viewBox="0 0 940 364" font-family="Arial, sans-serif" role="img" '
             'aria-label="After 12…Bxd7. Each map shows 180 latent features and 12 larger cells for explicit heuristics per side. The white outline marks White’s king safety.">']
    for col, (title, values) in enumerate((("Current", now), ("Forecast +4 plies", future), ("Change", change))):
        parts.append(f'<g transform="translate({col*316},0)"><rect width="308" height="364" rx="7" fill="#201d19"/>'
                     f'<text x="11" y="23" fill="#fff7eb" font-weight="700" font-size="18">{title}</text>')
        for side, label in enumerate(("WHITE","BLACK")):
            parts.append(f'<text transform="translate(19,{106+side*151}) rotate(-90)" text-anchor="middle" '
                         f'font-weight="600" font-size="12" letter-spacing="1" fill="#d1c7ba">{label}</text>')
        for i, value in enumerate(values):
            side, slot = divmod(i, 192)
            named = slot >= 180
            width = 20 if named else 11.2
            x = 34 + ((slot-180)*22 if named else slot%20*13.2)
            y = 35 + side*151 + (122 if named else slot//20*13.2)
            color = "#a992ff" if value < 0 else "#f6c174"
            opacity = .06 + .94 * min(1, math.sqrt(abs(value)*(5 if col==2 else 1)))
            border = ' stroke="#efdab0" stroke-width="1"' if named else ""
            parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{width}" height="{width}" rx="2" fill="{color}" fill-opacity="{opacity:.3f}"{border}/>')
            if i == 191:
                parts.append(f'<rect x="{x}" y="{y}" width="{width}" height="{width}" rx="2" stroke="white" stroke-width="2.6" fill="none"/>')
        value = (f'{values[191]:+.3f}' if col == 2 else f'{values[191]:.3f}').replace("-", "−")
        parts.append('<g font-size="16" font-weight="600" fill="#f6c174"><text x="11" y="352">White · King safety</text>'
                     f'<text x="297" y="352" text-anchor="end">{value}</text></g></g>')
    parts.append(f'''</svg><figcaption><b>Figure 4b. The 384 features after 12…Bxd7.</b> {COPY["map"]} The white outline marks White’s king safety. <b>Current and forecast.</b> {COPY["brightness"]} <b>Change.</b> {COPY["color"]} Changes use the values before display rounding and a fivefold color scale.</figcaption></figure>''')
    return "".join(parts)


def walkthrough():
    c, g = COPY, GAME
    forecast = c["forecast"].format(current=f'{g["current"][191]:.3f}', predicted=f'{g["predicted"][191]:.3f}')
    evaluation = c["evaluation"].format(neural=cp(g["neuralCp"]), classical=cp(g["ruleCp"]))
    predictor = c["predict"].format(projected=cp(g["projectedNeuralCp"]), drift=f'{g["driftMse"]:.6f}')
    return f"""<section class="full architecture" id="features"><h2>{c["help"]}</h2>
<figure class="boards tactic">{board(g)}<div>
<h3>After 12…Bxd7</h3><p class="byline">Speed Chess · JEPAfish (2,556*) vs archived four-label NNUE · Game 1</p>
<p>{forecast}</p><p>{c["encoder"]}</p>
<a href="{replay(g)}">Replay this position</a> · <a href="./#ed-title">Inspect individual features</a></div></figure>
{feature_maps()}
<div class="methods">
<div><h3>Evaluate the board · {cp(g["blendCp"])}</h3><p>{evaluation}</p>
<h3>Guide the search · ±{g["windowCp"]/100:.2f}</h3><p>{c["search"]}</p>
<h3>Play {escape(g["move"])} · {cp(g["searchCp"])}</h3><p>{c["play"].format(depth=g["depth"])}</p></div>
<div><h3>{c["task"]}</h3><p>{c["train"]}</p><p>{predictor}</p></div></div>
<p class="caption">The game record supplies the search score and selected window. The maps use the published weights and the board before White moved. The middle panel shows what JEPAfish predicted without seeing the continuation.</p></section>"""


def install():
    puzzle = json.loads((ROOT / "home-puzzle.json").read_bytes())
    return f"""<figure class="boards tactic install">{board(puzzle)}<div>
<h3>{COPY["run"]}</h3><p>{COPY["install"]}</p><p>{COPY["hardware"]}</p>
<p class="byline">20 ms archive · JEPAfish (2,556*) vs TinyPawn Goliath (2,524*) · {COPY["puzzle"]}</p>
<a href="{replay(puzzle)}">Replay the solution</a> · <a href="https://github.com/Justin-Diamond/JEPAfish/releases/download/v0.1.0/JEPAfish-Windows-x64.zip">Windows x64 · 1.02 MB ZIP</a> · <a href="https://github.com/Justin-Diamond/JEPAfish/releases/download/v0.1.0/JEPAfish-Engine-Source.zip">Engine source and weights</a></div></figure>"""
