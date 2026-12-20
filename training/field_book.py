"""Select fresh starts excluding the 300 used to select the search settings."""

from holdout import ROOT, NAMES, candidates, Counter
import sys

existing = (ROOT / "bench/combined.txt").read_text().splitlines()
replicate = "--replicate" in sys.argv
confirm = "--confirm" in sys.argv or replicate
if confirm:
    existing += (ROOT / "bench/field50.txt").read_text().splitlines()
if replicate:
    existing += (ROOT / "bench/final50.txt").read_text().splitlines()
used = {(int(line[1:5]), tuple(line.split("|")[1].split())) for line in existing}
pool = list(candidates())
exclude = [c for c in pool if (c.source, c.moves) in used]
assert len(exclude) == len(used) == (400 if replicate else 350 if confirm else 300)
games, eighths, ends = (
    {c.source for c in exclude},
    {c.positions[7] for c in exclude},
    {c.positions[-1] for c in exclude},
)
freq = Counter()
starts = []
while len(starts) < (100 if replicate else 50):
    choices = [
        c
        for c in pool
        if c.source not in games and c.positions[7] not in eighths and c.positions[-1] not in ends
    ]
    if not choices and replicate:
        # The remaining source games can share opening prefixes. Require a
        # distinct source game and distinct final board throughout this book.
        choices = [c for c in pool if c.source not in games and c.positions[-1] not in ends]
    if not choices:
        raise ValueError(f"Only {len(starts)} unused starts")
    c = min(
        choices,
        key=lambda c: (
            len(c.moves) % 2 != len(starts) % 2,
            freq[c.moves[:2]] * 0.04 + abs(c.score) + abs(c.previous) + abs(c.previous - c.score),
            c.source,
        ),
    )
    starts.append(c)
    freq[c.moves[:2]] += 1
    games.add(c.source)
    eighths.add(c.positions[7])
    ends.add(c.positions[-1])
lines = []
for c in starts:
    reply = " ".join(c.moves[:2])
    name = NAMES.get(reply, NAMES.get(c.moves[0], reply))
    lines.append(f"H{c.source:04} {name} | {' '.join(c.moves)}")
path = (
    "bench/retest100.txt" if replicate else "bench/final50.txt" if confirm else "bench/field50.txt"
)
(ROOT / path).write_text("\n".join(lines) + "\n", encoding="utf8", newline="\n")
print(
    len(starts),
    "disjoint games and final boards",
    len(eighths) - len(exclude),
    "new eighth-ply boards",
)
