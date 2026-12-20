import book from "./watch-openings.json" with { type: "json" };

const key = "jepafish.watch.openings.v1";
const openings = new Map(book.map(row => [row.id, row]));
let cycle;

function shuffle(previous) {
  const remaining = book.slice();
  const counts = new Map();
  for (const { name } of book) counts.set(name, (counts.get(name) ?? 0) + 1);
  const order = [];
  while (remaining.length) {
    // If one family holds a majority, it must go next to leave room for
    // separators. Otherwise any line outside the previous family is safe.
    const majority = remaining.find(row => counts.get(row.name) * 2 > remaining.length);
    const options = remaining.filter(row => majority ? row.name === majority.name : row.name !== previous);
    const pick = options[Math.floor(Math.random() * options.length)];
    order.push(pick.id);
    previous = pick.name;
    counts.set(pick.name, counts.get(pick.name) - 1);
    remaining.splice(remaining.indexOf(pick), 1);
  }
  return { order, index: 0 };
}

function restore() {
  try {
    const saved = JSON.parse(globalThis.sessionStorage?.getItem(key) ?? "null");
    if (!saved) return null;
    const { order, index } = saved;
    if (!Array.isArray(order) || order.length !== book.length ||
        new Set(order).size !== book.length || !Number.isInteger(index) ||
        index < 0 || index > order.length) return null;
    for (let i = 0; i < order.length; ++i) {
      const row = openings.get(order[i]);
      if (!row || row.name === openings.get(order[i - 1])?.name) return null;
    }
    return { order, index };
  } catch {
    return null;
  }
}

export function nextOpening() {
  cycle ??= restore() ?? shuffle();
  if (cycle.index === cycle.order.length) {
    cycle = shuffle(openings.get(cycle.order.at(-1)).name);
  }
  const entry = openings.get(cycle.order[cycle.index++]);
  try {
    globalThis.sessionStorage?.setItem(key, JSON.stringify(cycle));
  } catch {
    // Keep advancing the in-memory cycle if storage is blocked or full.
  }
  const line = entry.line.split(" ").map((san, i) => i % 2 ? san : (i / 2 + 1) + ". " + san).join(" ");
  return { ...entry, line, moves: [...entry.moves] };
}
