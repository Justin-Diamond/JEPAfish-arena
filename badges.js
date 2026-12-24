import arenaNames from "./arena-names.json" with { type: "json" };

// Prefer the official artwork listed in public/logos/README.md. Never build
// a file path from an engine label supplied by a replay or imported PGN.
const marks = [
  [/^(?:NNUE Minnow Benchmark|NNUEminnow)\b/i, "benchmark-nnue.svg", "BN"],
  [/^Classical (?:Eval )?Benchmark$/i, null, "CB"],
  [
    /^(?:(?:Tiny |Latent |Blind |Classic |Searchless |Super |Oracle |Grid )*benchmark NNUE|HQ supervised|baseline|NNUE baseline)\b/i,
    "benchmark-nnue.svg",
    "BN",
  ],
  [/^(?:(?:Tiny |Latent |Classic |Searchless |Oracle |Large |48k )*NNUE Benchmark)\b/i, "benchmark-nnue.svg", "BN"],
  [/^stock[ -]?fish\b|^stockfish\d|^sf\s*\d/i, "stockfish.png", "SF"],
  [/^arasan\b/i, "arasan.gif", "AR"],
  [/^koivisto\b/i, "koivisto.png", "KO"],
  [/^reckless\b/i, "reckless.png", "RE"],
  [/^(?:lc[ -]?0|leela(?: chess)?(?: zero)?)\b/i, "lc0.svg", "LC"],
  [/^(?:antix5[ /-]+)?chess[ -]?jepa\b/i, "chessjepa.png", "CJ"],
  [/^chess[ -]?dux\b/i, "chessgpt.svg", "CD"],
  [/^lewm[ -]?chess\b/i, "lewm.svg", "LW"],
  [/^rubi[ -]?chess\b/i, "rubichess.png", "RC"],
  [/^tiny[ -]?pawn\b.*\bdavid\b/i, "tinypawn-david.svg", "TD"],
  [/^tiny[ -]?pawn\b.*\bgoliath\b/i, "tinypawn-goliath.svg", "TG"],
  [/^tiny[ -]?pawn\b/i, null, "TP"],
  [/^plenty[ -]?chess\b/i, null, "PC"],
  [/^stormphrax\b/i, null, "SP"],
  [/^small[ -]?brain\b/i, null, "SB"],
  [/^berserk\b/i, null, "BE"],
  [/^weiss\b/i, null, "WE"],
];

const own =
  /^(?:(?:Tiny |Latent |Blind |Classic |Searchless |Super |Oracle |Grid )*JEPAfish|JEPAminnow|JEPAguppy|HQ|JEPA|one ply|structural|residual|concepts only|refined|future concepts|frozen JEPA|latent only|multi[- ]horizon|multi \+ handcrafted|S73)\b/i;
const clean = (name) =>
  String(name ?? "")
    .trim()
    .replace(/\s+/g, " ");

// Archived pairings can use the original experiment name instead of its public label.
function isFish(label) {
  return own.test(label) || (Object.hasOwn(arenaNames, label) && own.test(arenaNames[label]));
}

export function logoFor(name) {
  const label = clean(name);
  const hit = marks.find(([match]) => match.test(label));
  if (hit) return hit[1] ? "./logos/" + hit[1] : null;
  return isFish(label) ? "./jepafish-320.webp" : null;
}

export function initialsFor(name) {
  const label = clean(name);
  const hit = marks.find(([match]) => match.test(label));
  if (hit) return hit[2];
  if (isFish(label)) return "JF";
  const words = label.match(/[\p{L}\p{N}]+/gu) ?? [];
  return (
    words.length > 1 ? words[0][0] + words[1][0] : words[0]?.slice(0, 2) || "?"
  ).toUpperCase();
}
