"""Generate vector figures at their intended two-column width (PDF points).

Run from the repository root with Python, NumPy and ReportLab installed:
    python paper/figures.py --out-dir runs/paper-qa/figures

All plotted values come from the same checked records as the research report.
Bitstream Vera and its bold companion ship with ReportLab. The license is
in reportlab/fonts/bitstream-vera-license.txt. No system fonts are required.
"""
import argparse
import json
import math
from pathlib import Path
import sys

import reportlab
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bench"))
from training_returns import GAMES, summarize
from curve import cubic_segments


WIDTH = 504
TEXT, MUTED = "#182329", "#425157"
OCHRE, TEAL = "#8C5108", "#005F62"
RULE, AXIS, WHITE = "#CFD6D6", "#6B777B", "#FFFFFF"
NORMAL, BOLD = "Vera", "VeraBold"


def register_fonts():
    directory = Path(reportlab.__file__).parent / "fonts"
    for name, filename in [(NORMAL, "Vera.ttf"), (BOLD, "VeraBd.ttf")]:
        pdfmetrics.registerFont(TTFont(name, str(directory / filename)))


class Figure:
    """All coordinates use a top-left origin. Text y positions are baselines."""

    def __init__(self, path, height, title):
        self.height = height
        self.c = Canvas(str(path), pagesize=(WIDTH, height), pageCompression=1,
                        invariant=1, initialFontName=NORMAL, initialFontSize=8)
        self.c.setTitle(title)
        self.c.setAuthor("JEPAfish")
        self.c.setLineJoin(1)
        self.rect(0, 0, WIDTH, height, WHITE)

    def rect(self, x, y, w, h, fill, border=None):
        self.c.setFillColor(HexColor(fill))
        if border:
            self.c.setStrokeColor(HexColor(border))
            self.c.setLineWidth(0.6)
        self.c.rect(x, self.height - y - h, w, h, fill=1, stroke=int(bool(border)))

    def text(self, x, y, s, size=8, color=TEXT, *, bold=False, anchor="left", limit=WIDTH):
        font = BOLD if bold else NORMAL
        w = pdfmetrics.stringWidth(s, font, size)
        x -= w * {"left": 0, "middle": 0.5, "right": 1}[anchor]
        if w > limit or x < 0 or x + w > WIDTH or y < size * 0.75 or y + size * 0.21 > self.height:
            raise ValueError(f"Label exceeds bounds ({w:.1f} pt): {s}")
        self.c.setFont(font, size)
        self.c.setFillColor(HexColor(color))
        self.c.drawString(x, self.height - y, s)
        return w

    def path(self, points, color=AXIS, width=0.65, dash=(), *, fill=False):
        self.c.setStrokeColor(HexColor(color))
        self.c.setFillColor(HexColor(color))
        self.c.setLineWidth(width)
        self.c.setDash(dash)
        p = self.c.beginPath()
        for i, (x, y) in enumerate(points):
            (p.moveTo if not i else p.lineTo)(x, self.height - y)
        if fill:
            p.close()
        self.c.drawPath(p, stroke=int(not fill), fill=int(fill))
        self.c.setDash()

    def line(self, x1, y1, x2, y2, color=AXIS, width=0.65):
        self.path([(x1, y1), (x2, y2)], color, width)

    def circle(self, x, y, r, color):
        self.c.setFillColor(HexColor(color))
        self.c.circle(x, self.height - y, r, fill=1, stroke=0)

    def arrow(self, x1, y1, x2, y2):
        # All arrows end horizontally, so the split and join stay legible in print.
        mid = (x1 + x2) / 2
        self.path([(x1, y1), (mid, y1), (mid, y2), (x2 - 4, y2)], MUTED, 0.85)
        self.path([(x2, y2), (x2 - 5, y2 - 2.2), (x2 - 5, y2 + 2.2)], MUTED, fill=True)

    def save(self):
        self.c.showPage()
        self.c.save()


def architecture(path, meta):
    fig = Figure(path, 184, "JEPAfish training and move selection")
    horizons = sorted(map(int, meta["horizons"]))
    if horizons != [4, 6, 8] or not meta["frozen_encoder_and_readouts"] or not meta["fresh_predictor"]:
        raise ValueError("The trained forecast architecture has changed")

    def section(y, label):
        width = fig.text(1, y, label, 8.6, bold=True)
        fig.line(9 + width, y - 3, 503, y - 3, RULE, 0.75)

    def block(left, top, right, bottom, title, lines, predictive=False):
        color = OCHRE if predictive else TEXT
        fill = "#FBF6EC" if predictive else "#F7F9F9"
        border = "#C9A975" if predictive else "#B5C1C3"
        fig.rect(left, top, right - left, bottom - top, fill, border)
        center = (left + right) / 2
        limit = right - left - 9
        y = (top + bottom) / 2 - 5.15 * len(lines) + 2
        fig.text(center, y, title, 8.8, color, anchor="middle", bold=True, limit=limit)
        for i, line in enumerate(lines):
            fig.text(center, y + 12 + i * 10.3, line, 7.95, anchor="middle", limit=limit)

    section(9, "(a) Learning from games")
    block(1, 16, 115, 69, "Annotated games", [
        "Piece placements,",
        "position values and four",
        "concept labels per side",
    ])
    block(137, 16, 312, 69, "Supervision + JEPA", [
        "Fit value and concept readouts.",
        "From a masked embedding, predict",
        "the EMA encoder's four-ply target.",
    ], predictive=True)
    block(334, 16, 503, 69, "JEPA + future labels", [
        "Freeze the NNUE. Fit each head",
        "to future embeddings, values and",
        "concepts at 4, 6 or 8 plies.",
    ], predictive=True)
    fig.arrow(115, 42.5, 136, 42.5)
    fig.arrow(312, 42.5, 333, 42.5)

    section(83, "(b) Selecting a move")
    block(1, 104.5, 115, 168.5, "Engine rules", [
        "Select a 4-, 6- or 8-ply",
        "forecast at the root.",
        "Apply each legal move",
        "to get a child position.",
    ])
    block(137, 90, 312, 133, "JEPA at the root", [
        "Predict from each child position.",
        "Cap (future - current) / 12 at ±16 cp.",
    ], predictive=True)
    block(137, 140, 312, 183, "Alpha-beta search", [
        "Test replies. For static scores, average",
        "JEPA-trained NNUE and rule scores.",
    ])
    block(334, 104.5, 503, 168.5, "Search + JEPA adjustment", [
        "Shift the window by the bonus.",
        "Choose the top move from the last",
        "completed iteration. Protect",
        "mate scores and immediate draws.",
    ], predictive=True)
    for y in (111.5, 161.5):
        fig.arrow(115, 136.5, 136, y)
        fig.arrow(312, y, 333, 136.5)
    for x in (125.5, 322.5):
        fig.circle(x, 136.5, 1.45, MUTED)
    fig.save()


def games_label(n):
    return "1M" if n == 1_000_000 else f"{n // 1000}k"


def scaling(path, stats, gains):
    fig = Figure(path, 161, "Evaluation error and paired Elo gains by training scale")
    if len(stats) != len(GAMES) or len(gains) != len(GAMES) - 1:
        raise ValueError("Missing a training scale")

    def marker(x, y, key):
        if key == "jepa":
            fig.circle(x, y, 2.65, WHITE)
            fig.circle(x, y, 2.05, OCHRE)
        else:
            # Hollow diamonds keep both markers visible on nearly coincident curves.
            for r, color in ((4.1, TEAL), (2.8, WHITE)):
                fig.path([(x, y-r), (x+r, y), (x, y+r), (x-r, y)], color, fill=True)

    def legend(x, label, key):
        fig.path([(x, 7), (x+22, 7)], TEAL if key == "baseline" else OCHRE,
                 1.25, (3.5, 2.3) if key == "baseline" else ())
        marker(x+11, 7, key)
        return fig.text(x+28, 9.7, label, 8.2, bold=True) + 28

    fig.line(1, 7, 125, 7, RULE)
    x = 135 + legend(135, "JEPA-trained NNUE", "jepa") + 18
    end = x + legend(x, "Benchmark NNUE", "baseline")
    fig.line(end+10, 7, 503, 7, RULE)
    fig.line(251, 20, 251, 157, RULE)
    fig.text(1, 26, "(a) Validation MAE (pawns)", 8.7, bold=True)
    fig.text(262, 26, "(b) Elo gain with paired 95% intervals", 8.7, bold=True)
    top, bottom = 36, 130

    # Left panel. A linear game axis preserves the relative size of each expansion.
    left, right = 30, 207
    xs = [left + (right-left) * (n-GAMES[0]) / (GAMES[-1]-GAMES[0]) for n in GAMES]

    def y_mae(v):
        if not 1.15 <= v <= 1.45:
            raise ValueError("Expand the MAE axis")
        return bottom - (bottom-top) * (v-1.15) / 0.30

    for tick in range(115, 146, 5):
        y = y_mae(tick / 100)
        fig.line(left-4, y, right+4, y, RULE if tick > 115 else AXIS, 0.55)
        fig.text(left-8, y+2.5, f"{tick/100:.2f}", 7.3, MUTED, anchor="right")
    for n, x in zip(GAMES, xs):
        fig.line(x, bottom, x, bottom+3)
        fig.text(x - (2.5 if n == GAMES[0] else 0), 141.5, games_label(n), 7, MUTED, anchor="middle")
    fig.text((left+right)/2, 157, "Training games (linear scale)", 8, anchor="middle")
    for key, color, dash in [("jepa", OCHRE, ()), ("baseline", TEAL, (3.6, 2.5))]:
        ys = [fig.height - y_mae(item[key]["mae_pawns"]) for item in stats]
        p = fig.c.beginPath()
        p.moveTo(xs[0], ys[0])
        for ctrl in cubic_segments(xs, ys):
            p.curveTo(*ctrl)
        fig.c.setDash(dash)
        fig.c.setLineWidth(1.3)
        fig.c.setStrokeColor(HexColor(color))
        fig.c.drawPath(p, fill=0, stroke=1)
        fig.c.setDash()
    for x, item in zip(xs, stats):
        for key in ("baseline", "jepa"):
            marker(x, y_mae(item[key]["mae_pawns"]), key)
    # Separate the two endpoint labels without moving their actual data points.
    for key, color, offset in [("jepa", OCHRE, -3.1), ("baseline", TEAL, 2.8)]:
        value = stats[-1][key]["mae_pawns"]
        y = y_mae(value)
        fig.line(right+5, y, right+9, y+offset, color)
        fig.text(right+11, y+offset+2.5, f"{value:.3f}", 7.4, color, bold=True, limit=29)

    # Right panel. Each interval belongs to a single matched, color-reversed
    # 400-game test. The pairs' bootstrap for the difference is a separate result.
    left, right = 322, 477

    def x_elo(value):
        if not 0 <= value <= 125:
            raise ValueError("Expand the Elo axis")
        return left + (right-left) * value/125

    for tick in range(0, 126, 25):
        x = x_elo(tick)
        fig.line(x, top, x, bottom, RULE if tick else MUTED, 0.55 if tick else 0.95)
        fig.text(x, 141.5, str(tick), 7.3, MUTED, anchor="middle")
    fig.line(left, bottom, right, bottom)
    fig.text((left+right)/2, 157, "Elo vs. the preceding evaluator", 8, anchor="middle")
    for i, (jepa, baseline, _) in enumerate(gains):
        y = top + (i + 0.5) * (bottom-top) / len(gains)
        label = f"{games_label(GAMES[i])} to {games_label(GAMES[i+1])}"
        fig.text(left-7, y+2.5, label, 7.4, MUTED, anchor="right", limit=54)
        for key, result, color, h in [("jepa", jepa, OCHRE, y-5.1),
                                       ("baseline", baseline, TEAL, y+5.1)]:
            lo, mid, hi = result["openbench_elo_lower_point_upper"]
            if result["games"] != 400 or not lo <= mid <= hi:
                raise ValueError("Invalid paired Elo estimates")
            fig.line(x_elo(lo), h, x_elo(hi), h, color, 1.1)
            for value in (lo, hi):
                fig.line(x_elo(value), h-2.4, x_elo(value), h+2.4, color, 0.9)
            marker(x_elo(mid), h, key)
            fig.text(502, h+2.7, f"{mid:+.0f}", 7.5, color, bold=True, anchor="right")
    fig.save()


def chess_piece(c, code, x, y, scale):
    """Small, original silhouettes in local coordinates, vertical axis up."""
    c.saveState()
    c.translate(x, y)
    c.scale(scale/20, scale/20)
    ink, paper = HexColor("#151C23"), HexColor(WHITE)
    c.setFillColor(paper if code.isupper() else ink)
    c.setStrokeColor(ink)
    c.setLineWidth(1.05)

    def path(points, closed=True):
        path = c.beginPath()
        for index, p in enumerate(points):
            if len(p) == 6:
                path.curveTo(*p)
            else:
                (path.moveTo if index == 0 else path.lineTo)(*p)
        if closed:
            path.close()
        c.drawPath(path, stroke=1, fill=int(closed))

    p = code.lower()
    if p == "p":
        path([(5,4), (6,7,9,8,8,11), (6,12,6,16,10,16),
              (14,16,14,12,12,11), (11,8,14,7,15,4)])
    elif p == "n":
        path([(4,4), (7,8,11,8,10,12), (6,9), (3,10), (4,12), (7,16), (7,18),
              (10,16), (16,16,16,8,16,4)])
        c.setFillColor(ink if code.isupper() else paper)
        c.circle(7.4, 13.1, .7, stroke=0, fill=1)
    elif p == "b":
        path([(4,4), (8,6,8,8,7,9), (4,12,8,15,10,17), (13,15,16,12,13,9),
              (12,8,12,6,16,4)])
        c.circle(10,17.5,1,fill=1,stroke=1)
        c.setStrokeColor(ink if code.isupper() else paper)
        path([(8,14.7),(10.6,11.3)],False)
    elif p == "r":
        path([(4,4),(6,6),(6,12),(4,13),(4,17),(6.6,17),(6.6,15),(8.7,15),(8.7,17),
              (11.3,17),(11.3,15),(13.4,15),(13.4,17),(16,17),(16,13),(14,12),(14,6),(16,4)])
        c.setStrokeColor(ink if code.isupper() else paper)
        path([(5.5,12.8),(14.5,12.8)],False)
    elif p == "q":
        path([(5,4),(2,14),(6,10),(6,16),(10,11),(10,17),(14,11),(14,16),(14,10),(18,14),(15,4)])
        for xx, yy in [(2,14),(6,16),(10,17),(14,16),(18,14)]:
            c.circle(xx, yy, .95, stroke=1, fill=1)
    elif p == "k":
        c.setLineWidth(1.6)
        path([(10,12),(10,18)],False)
        path([(7.8,16),(12.2,16)],False)
        c.setLineWidth(1.05)
        path([(5,4),(6,7),(0,11,4,16,10,12),(16,16,20,11,14,7),(15,4)])
        c.setStrokeColor(ink if code.isupper() else paper)
        path([(10,12),(10,7)],False)
        path([(6,7),(14,7)],False)
    else:
        raise ValueError(code)
    c.setFillColor(paper if code.isupper() else ink)
    c.setStrokeColor(ink)
    path([(4,4),(16,4),(17,2),(3,2)])
    c.restoreState()


def positions(path):
    boards = json.loads((ROOT/"bench/move_quality.json").read_bytes())["boards"]
    fig = Figure(path, 106, "Root forecast interventions on two validation positions")
    for x, key, ply, title, san in [
        (0,"H1800",15,"Black to move",("8...Ne7","8...f6")),
        (262,"H1184",28,"White to move",("15.Bxd6","15.Bg5")),
    ]:
        sample, = [b for b in boards if b["source"] == key and b["ply"] == ply]
        moves = sample["moves"][1:]
        if moves != (["g8e7","f7f6"] if ply == 15 else ["f4d6","f4g5"]):
            raise ValueError("Selected moves changed")
        size = 11.8
        for rank, s in enumerate(sample["fen"].split()[0].split("/")):
            y = 1+rank*size
            fig.text(x+3.1, y+8, str(8-rank),6.5,MUTED,anchor="middle")
            pieces = "".join(int(ch)*"." if ch.isdigit() else ch for ch in s)
            assert len(pieces) == 8
            for f, piece in enumerate(pieces):
                file = "abcdefgh"[f]
                square = file+str(8-rank)
                xx = x+8+f*size
                fill = "#EDEFEF" if (rank+f)%2 == 0 else "#ACB9BE"
                if square == moves[0][2:]:
                    fill = "#6ACBC7"
                if square == moves[1][2:]:
                    fill = "#F2B548"
                fig.rect(xx, y, size, size, fill)
                if piece != ".":
                    chess_piece(fig.c, piece, xx, fig.height-y-size, size)
                if rank == 7:
                    fig.text(xx+size/2,104,file,6.6,MUTED,anchor="middle")
        left = x+113
        fig.text(left,13,key+"   "+title,8.2,bold=True)
        fig.text(left,30,"Forecast",7.5,MUTED)
        fig.text(left+52,30,"Move",7.5,MUTED)
        fig.text(x+240,30,"Judge",7.5,MUTED,anchor="right")
        for i in (0,1):
            y = 46+15*i
            fig.rect(left,y-6,6,6,("#6ACBC7","#F2B548")[i])
            fig.text(left+10,y,("Off","On")[i],8)
            fig.text(left+52,y,san[i],8,bold=True)
            cp = sample["deep"][moves[i]]["cp"]
            fig.text(x+240,y,f"{cp:+} cp",8,anchor="right")
        fig.line(left,70,x+240,70,RULE)
        delta = sample["deep"][moves[1]]["cp"]-sample["deep"][moves[0]]["cp"]
        fig.text(left,84,"Change for mover",7.8)
        fig.text(x+240,84,f"{delta:+} cp",8.5,bold=True,anchor="right")
    fig.save()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, required=True, help="Destination for the vector figures")
    args = parser.parse_args()
    stats, gains = summarize()
    meta = json.loads((ROOT / "models/million-horizons.json").read_bytes())
    register_fonts()
    args.out_dir.mkdir(exist_ok=True, parents=True)
    architecture(args.out_dir / "architecture.pdf", meta)
    scaling(args.out_dir / "scaling.pdf", stats, gains)
    positions(args.out_dir / "positions.pdf")


if __name__ == "__main__":
    main()
