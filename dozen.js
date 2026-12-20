import { Chess, SQUARES } from "chess.js";

const WIDTH = 192;
const BIAS = 768 * WIDTH;
const WEIGHTS = BIAS + WIDTH + 9 * (2 * WIDTH + 1);
const VALUE = { p: 1, n: 3, b: 3, r: 5, q: 9, k: 0 };
const COLORS = ["w", "b"];
const clipped = x => Math.max(0, Math.min(1, x));
const count = z => Math.max(0, (z - 0.25) / 0.12);
const points = z => 100 * z;
const concepts = [
  ["material", "Material", "pawns", 188, z => 40 * z,
    "Pawns count as 1, knights and bishops as 3, rooks as 5 and queens as 9."],
  ["space", "Space", "points", 189, points,
    "Percentage of the opponent’s half under attack. Each square counts once."],
  ["activity", "Activity", "points", 190, points,
    "Count targets of knights, bishops, rooks and queens outside friendly occupancy. Each attacker counts separately, up to 48 targets for 100 points."],
  ["safety", "King safety", "points", 191, points,
    "Start at 65, add 11 per adjacent friendly pawn and subtract 16 per attacked square on or next to the king. Limit the result to 0–100."],
  ["doubled", "Doubled pawns", "pawns", 182, count,
    "Count every friendly pawn after the first on each file."],
  ["isolated", "Isolated pawns", "pawns", 183, z => 8 * z,
    "Count pawns with no friendly pawn on either adjacent file."],
  ["passed", "Passed pawns", "pawns", 184, z => 8 * z,
    "Count pawns with no enemy pawn ahead on their own file or an adjacent file."],
  ["exposed", "Exposed pieces", "pieces", 185, count,
    "Count undefended pieces under attack, including pawns and excluding the king."],
  ["bishop_pair", "Bishop pair", "pair", 186, z => z,
    "Score 1 for two or more bishops and 0 otherwise. The model gives a continuous estimate."],
  ["rook_access", "Rook file access", "files", 187, z => 2 * z,
    "Each rook gets 1 on a pawn-free file or ½ on a file with only enemy pawns. The total is capped at 2."],
  ["knight_center", "Knight centrality", "points", 180, points,
    "Sum each knight’s distance to the nearest board edge. Six squares or more gives 100 points."],
  ["queen_mobility", "Queen mobility", "points", 181, points,
    "Count queen targets outside friendly occupancy, including attacks by pinned queens. The score reaches 100 at 27 targets."],
];

// Each perspective reserves the same final 12 slots in the labeled checkpoints.
export const featureLabels = new Map(concepts.map(([, label, unit, slot, decode]) =>
  [slot, { label, unit, decode }]));

export async function loadDozen(benchmark = false) {
  const response = await fetch((import.meta.env?.BASE_URL ?? "/") + (benchmark ? "engine/Benchmark-384.nnue" : "engine/JEPAfish-384.nnue"));
  if (!response.ok) throw new Error(`Could not load the evaluator (HTTP ${response.status}).`);
  const bytes = await response.arrayBuffer();
  if (bytes.byteLength !== WEIGHTS * 4) throw new Error("Unexpected JEPAfish evaluator size.");
  const weights = new Float32Array(bytes);
  if (!weights.every(Number.isFinite)) throw new Error("Invalid JEPAfish evaluator weights.");
  return weights;
}

const file = s => s % 8;
const rank = s => s >> 3;
const distance = (a, b) => Math.max(Math.abs(file(a)-file(b)), Math.abs(rank(a)-rank(b)));

// Each perspective uses its own pieces first, with its home rank at the bottom.
// Only the 12 named slots per 192-wide view are needed to inspect a position.
function readChannels(pieces, side, weights) {
  const rows = pieces.map(p => {
    const plane = "pnbrqk".indexOf(p.type) + (p.color === side ? 0 : 6);
    return (64 * plane + (p.s ^ (side === "w" ? 0 : 56))) * WIDTH;
  });
  return concepts.map(([, , , slot, decode]) => {
    let x = weights[BIAS + slot];
    for (const row of rows) x += weights[row + slot];
    return decode(clipped(x));
  });
}

function rules(pieces, attacks, index) {
  const side = COLORS[index];
  const ours = pieces.filter(p => p.color === side);
  const own = type => ours.filter(p => p.type === type);
  const pawns = own("p");
  const foes = pieces.filter(p => p.color !== side && p.type === "p");
  const files = new Set(pawns.map(p => file(p.s)));
  const enemyFiles = new Set(foes.map(p => file(p.s)));
  const king = own("k")[0].s;
  const { targets, activity, queens } = attacks[index];
  const enemy = attacks[1 - index].targets;
  const shield = pawns.filter(p => distance(p.s, king) === 1).length;
  const danger = [...enemy].filter(s => distance(s, king) <= 1).length;
  const center = own("n").reduce((n, {s}) =>
    n + Math.min(file(s), 7-file(s), rank(s), 7-rank(s)), 0);
  const access = own("r").reduce((n, {s}) =>
    n + (files.has(file(s)) ? 0 : enemyFiles.has(file(s)) ? 0.5 : 1), 0);
  return {
    material: ours.reduce((sum, p) => sum + VALUE[p.type], 0),
    space: points([...targets].filter(s => (s >= 32) === (side === "w")).length / 32),
    activity: points(clipped(activity / 48)),
    safety: Math.max(0, Math.min(100, 65 + 11 * shield - 16 * danger)),
    doubled: pawns.length - files.size,
    isolated: pawns.filter(({s}) => !files.has(file(s)-1) && !files.has(file(s)+1)).length,
    passed: pawns.filter(({s}) => !foes.some(({s:t}) => Math.abs(file(s)-file(t)) <= 1 &&
      (side === "w" ? rank(t) > rank(s) : rank(t) < rank(s)))).length,
    exposed: ours.filter(p => p.type !== "k" && enemy.has(p.s) && !targets.has(p.s)).length,
    bishop_pair: Number(own("b").length >= 2),
    rook_access: Math.min(2, access),
    knight_center: points(clipped(center / 6)),
    queen_mobility: points(clipped(queens / 27)),
  };
}

/** Evaluate just the supplied board. All pairs are White/Black. */
export function evaluateDozen(fen, weights) {
  if (weights?.length !== WEIGHTS) throw new Error("Missing or invalid 12-concept evaluator.");
  const game = new Chess(fen);
  const cells = game.board().flat();
  const pieces = cells.flatMap((p, i) => p ? [{...p, s: i ^ 56}] : []);
  if (pieces.length > 32) throw new Error("At most 32 pieces can be encoded.");
  // Geometric attacks include defended pieces and pinned attackers, as in the training data.
  const attacks = COLORS.map(side => {
    const targets = new Set();
    let activity = 0, queens = 0;
    SQUARES.forEach((square, i) => {
      const sources = game.attackers(square, side);
      if (sources.length) targets.add(i ^ 56);
      if (cells[i]?.color === side) return;
      for (const source of sources) {
        const { type } = game.get(source);
        if ("nbrq".includes(type)) activity++;
        if (type === "q") queens++;
      }
    });
    return { targets, activity, queens };
  });
  const exact = COLORS.map((_, i) => rules(pieces, attacks, i));
  const readings = COLORS.map(side => readChannels(pieces, side, weights));
  return concepts.map(([key, label, unit, , , description], i) => ({
    key, label, model: readings.map(row => row[i]), rule: exact.map(row => row[key]), description, unit,
  }));
}

// The Arena only compares learned channels. Exact board targets remain
// available for offline checks and never enter these readouts.
export function displayedConcepts(fen, fish, benchmark = null) {
  if (fish?.length !== WEIGHTS || (benchmark !== null && benchmark.length !== WEIGHTS)) throw new Error("Invalid weights");
  const pieces = new Chess(fen).board().flat().flatMap((p,i)=>p?[{...p,s:i^56}]:[]);
  const read = w => COLORS.map(side=>readChannels(pieces,side,w));
  return displayChannels(read(fish), benchmark && read(benchmark));
}

// An even-ply forecast retains the mover/opponent order. Map that back to
// White/Black before applying the same channel units as the current board.
export function forecastConcepts(embedding, turn) {
  const rows = COLORS.map((_, side) => {
    const offset = (turn ^ side) * WIDTH;
    return concepts.map(([, , , slot, decode]) => decode(embedding[offset + slot]));
  });
  return displayChannels(rows);
}

function displayChannels(a, b = null) {
  const scale={material:.01, doubled:7, isolated:8, passed:8, exposed:15, rook_access:2};
  return concepts.map(([key,label,unit],i)=>{
    const display = side=>side[i]/(scale[key]||1);
    const range = key==="material"?"centipawns":unit==="points"?"0–100":"0–1";
    return {key,label,range,fish:a.map(display),benchmark:b?.map(display) ?? null};
  });
}
