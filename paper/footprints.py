"""Draw the compact-engine comparison from a championship snapshot."""
import argparse
from html import escape
import json
from pathlib import Path

from figures import (AXIS, BOLD, MUTED, NORMAL, OCHRE, RULE, TEAL, TEXT, WHITE,
                     WIDTH, Figure, pdfmetrics, register_fonts)


HEIGHT = 160
TITLE = "Parameter counts and packaged disk sizes for six chess engines"
NAMES = ("Benchmark NNUE", "Smallbrain 7", "JEPAfish", "ChessDux",
         "TinyPawn David", "TinyPawn Goliath")


class Pair(Figure):
    """Use one layout for the paper PDF and its accessible SVG companion."""

    def __init__(self, out):
        self.svg_path = out / "footprints.svg"
        self.svg = [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" '
            f'width="{WIDTH}pt" height="{HEIGHT}pt" role="img" aria-labelledby="title desc">',
            f'<title id="title">{TITLE}</title>',
            '<desc id="desc">Linear bars start at zero. The inset expands parameter counts '
            'below one million. The disk column uses decimal megabytes.</desc>',
            '<style>text{font-family:"Bitstream Vera Sans","DejaVu Sans",Arial,sans-serif}</style>',
        ]
        super().__init__(out / "footprints.pdf", HEIGHT, TITLE)

    def rect(self, x, y, w, h, fill, border=None):
        super().rect(x, y, w, h, fill, border)
        stroke = f' stroke="{border}" stroke-width=".6"' if border else ""
        self.svg.append(f'<rect x="{x}" y="{y}" width="{w:.4f}" height="{h}" fill="{fill}"{stroke}/>')

    def line(self, x1, y1, x2, y2, color=AXIS, width=0.65):
        super().line(x1, y1, x2, y2, color, width)
        self.svg.append(f'<path d="M{x1:.4f},{y1} L{x2:.4f},{y2}" stroke="{color}" stroke-width="{width}"/>')

    def text(self, x, y, s, size=8, color=TEXT, *, bold=False, anchor="left", limit=WIDTH):
        w = super().text(x, y, s, size, color, bold=bold, anchor=anchor, limit=limit)
        origin = {"left": "start", "middle": "middle", "right": "end"}[anchor]
        self.svg.append(f'<text x="{x:.4f}" y="{y}" fill="{color}" font-size="{size}" font-family="Helvetica" '
                        f'font-weight="{700 if bold else 400}" text-anchor="{origin}" '
                        f'textLength="{w:.4f}" lengthAdjust="spacingAndGlyphs">{escape(s)}</text>')
        return w

    def save(self):
        super().save()
        self.svg_path.write_text("\n".join([*self.svg, "</svg>", ""]), encoding="utf8")


def plot(snapshot, out):
    rows = [r for r in snapshot["rows"] if r["name"] in NAMES]
    if len(rows) != len(NAMES) or {r["name"] for r in rows} != set(NAMES):
        raise ValueError("Expected exactly one row per compact engine")
    rows.sort(key=lambda row: row["parameters"])
    if not (rows[-2]["parameters"] < 1_000_000 <= rows[-1]["parameters"] <= 6_500_000
            and rows[0]["parameters"] > 0 and all(0 < r["mb"] <= 7 for r in rows)):
        raise ValueError("Update the chart scales or inset for the new snapshot")

    register_fonts()
    out.mkdir(parents=True, exist_ok=True)
    fig = Pair(out)
    fig.text(1, 10, "Engine", 8.7, bold=True)
    fig.text(96, 10, "(a) Parameters", 8.7, bold=True)
    fig.text(319, 10, "(b) Packaged size on disk (MB)", 8.7, bold=True)
    fig.line(1, 16, 503, 16, RULE)
    fig.line(309, 1, 309, 157, RULE)

    def axes(x, step, ticks, suffix):
        for tick in ticks:
            pos = x + tick * step
            fig.line(pos, 21, pos, 143, RULE if tick else AXIS, 0.55)
            fig.text(pos, 155, f"{tick}{suffix if tick else ''}", 7.5, MUTED, anchor="middle")
        fig.line(x, 143, pos, 143, AXIS, 0.55)

    # The inset occupies space above the only bar longer than one million.
    axes(96, 25, range(8), "M")
    axes(319, 21, range(8), "")
    fig.rect(177, 20, 122, 101, "#F4F7F7", RULE)
    fig.text(238, 29, "Detail below 1M", 7.5, MUTED, bold=True, anchor="middle")
    for x, label in [(186, "0"), (238, "500k"), (290, "1M")]:
        fig.line(x, 35, x, 108, RULE if x != 186 else AXIS, 0.55)
        fig.text(x, 117.5, label, 6.8, MUTED, anchor="middle")

    def bar(left, width, label, right, y, color, bold):
        # Leave clear space between grid lines and every directly labelled value.
        fig.rect(left, y - 4.5, width, 9, color)
        x = left + width + 4
        size = pdfmetrics.stringWidth(label, BOLD if bold else NORMAL, 8.1)
        fig.rect(x - 1.5, y - 4.5, size + 3, 9, WHITE)
        fig.text(x, y + 2.8, label, 8.1, color if bold else TEXT, bold=bold, limit=right-x)

    for i, row in enumerate(rows):
        name, n, mb = row["name"], row["parameters"], row["mb"]
        y = 36 + 17 * i if i < 5 else 133
        color = {"JEPAfish": OCHRE, "Benchmark NNUE": TEAL}.get(name, AXIS)
        local = color != AXIS
        text = color if local else TEXT
        fig.text(1, y + 2.8, name, 8.1, text, bold=local, limit=90)
        bar(96, n / 1_000_000 * 25, f"{n:,}", 176 if i < 5 else 307, y, color, local)
        if i < 5:
            fig.rect(186, y - 3, n / 1_000_000 * 104, 6, color)
        bar(319, mb * 21, f"{mb:.3f}", 502, y, color, local)
    fig.save()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    plot(json.loads(args.snapshot.read_bytes()), args.out_dir)
