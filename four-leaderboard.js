import { engineName, ratedLabel } from "./games.js";
import { trainingGames } from "./training-games.js";

export const FLAGSHIP = "JEPAfish 384 (1M)";
export const FISH = "JEPAfish 384 (1M)";
const NNUE = "Benchmark NNUE 384 (1M)";
const blindFish = "Blind JEPAfish";
const blindNNUE = "Blind Benchmark NNUE";
const large = "JEPAfish Large";

// The two ranked Stockfish 19 entries share weights, but have separate
// records. Keep archive IDs intact when adding their strength settings.
export const STOCKFISH_2400 = "Stockfish 19 (2400)";
export const rankedStockfish = (name) =>
  name === STOCKFISH_2400 || name === "Stockfish 19" || name === "Stockfish 16";
export const arenaName = (name) => rankedStockfish(name) ? ratedLabel(name) : engineName(name);

// A model's group alone is ambiguous. Both Oracle and the external LeWM use "Policy".
export function isVariant(name) {
  return Boolean(name && name !== FLAGSHIP && /JEPAfish|JEPAminnow|JEPAguppy|Latent NNUE|Benchmark/.test(arenaName(name)));
}

const lowestFirst = new Set(["rank", "name", "ms", "acpl", "mb", "parameters"]);
const moveStats = new Set(["ms", "depth", "nodes", "acpl"]);
const records = new Set(["w", "d", "l", "scorePct", "games"]);

export function nextOrder(order, key) {
  const ascending = order?.key === key
    ? order.direction === "descending"
    : lowestFirst.has(key);
  return { key, direction: ascending ? "ascending" : "descending" };
}

function columnValue({ engine, result }, key) {
  if (key === "name") return arenaName(engine.name);
  if (key === "training") {
    const { total, label } = trainingGames(engine.name, engine.phase);
    // Two external profiles list a numeric cap or pool size instead of a total.
    return total ?? Number.parseInt(label.replaceAll(",", ""), 10);
  }
  if (records.has(key)) return result?.[key];
  // In a head-to-head row, sort by the selected player's number (left of /).
  if (moveStats.has(key)) return (result?.player ?? result)?.[key];
  return engine[key];
}

export function sortStandings(rows, { key, direction }) {
  const sign = direction === "ascending" ? 1 : -1;
  // Keep official order for ties. Never reorder the source rows or renumber ranks.
  const values = rows.map(row => ({ row, value: columnValue(row, key) }));
  values.sort(({ value: x }, { value: y }) => {
    if (key === "name") return sign * x.localeCompare(y, "en", { numeric: true });
    if (!Number.isFinite(x)) return Number.isFinite(y) ? 1 : 0;
    if (!Number.isFinite(y)) return -1;
    return sign * (x - y);
  });
  return values.map(({ row }) => row);
}

// Keep archive IDs as join keys even when the public label omits width and run.
function matchup(leg, name) {
  const dev = leg.dev === name;
  return {
    id: leg.id,
    opponent: dev ? leg.base : leg.dev,
    games: leg.games,
    w: dev ? leg.w : leg.l,
    d: leg.d,
    l: dev ? leg.l : leg.w,
    scorePct: dev ? leg.scorePct : 100 - leg.scorePct,
    player: dev ? leg.devStats : leg.baseStats,
    other: dev ? leg.baseStats : leg.devStats,
  };
}

export function standings(data, selected, showVariants = true) {
  const { rows, counts } = data;
  const complete =
    data.poolComplete === true &&
    counts.pairings === counts.expectedPairings &&
    rows.every((r) => Number.isFinite(r.rank) && Number.isFinite(r.elo));
  // Visibility affects only the list. All published ranks, games and totals stay intact.
  const visible = data.family ? [...rows,...data.variants.filter(row => !row.archivedPolicy || showVariants)] : data.variants ? (showVariants ? [...rows, ...data.variants] : rows) : rows.filter(row => showVariants || !isVariant(row.name));
  const subject = visible.find((row) => row.name === selected);
  const names = (a, b) =>
    arenaName(a.name).localeCompare(arenaName(b.name), "en");
  const byRating = (a, b) =>
    (b.elo ?? -Infinity) - (a.elo ?? -Infinity) ||
    (a.rank ?? Infinity) - (b.rank ?? Infinity) ||
    names(a, b);
  const sorted = visible.slice().sort(complete || data.provisional ? byRating : names);
  const legs = new Map();
  if (subject) {
    for (const leg of subject.supplemental ? data.variantMatches : data.matches) {
      if (leg.dev !== selected && leg.base !== selected) continue;
      const record = matchup(leg, selected);
      legs.set(record.opponent, record);
    }
  }
  return {
    complete,
    visible,
    subject,
    rows: sorted
      .filter((row) => row !== subject && (!subject || !data.variants || legs.has(row.name)))
      .map((engine) => ({
        engine,
        result: subject ? legs.get(engine.name) : engine,
      })),
  };
}

const comparisons = [
  ["superVsRegularBenchmark", "Super JEPAfish", NNUE],
  ["superVsRegularBenchmark", "Super JEPAfish", "Classic Benchmark NNUE"],
  ["regularBenchmarkVsClassical", "Classic Benchmark NNUE", "Classical Benchmark"],
  ["superVsClassical", "Super JEPAfish", "Classical Benchmark"],
  ["superBlindVsClassical", "Super Blind JEPAfish", "Classical Benchmark"],
  ["jepaVsClassical", FISH, "Classical Benchmark"],
  ["nnueVsClassical", NNUE, "Classical Benchmark"],
  ["regularBenchmarkVsTiny", "Classic Benchmark NNUE", NNUE],
  ["superBlindVsRegularBenchmark", "Super Blind JEPAfish", "Classic Benchmark NNUE"],
  ["jepaVsNnue", FISH, NNUE],
  ["blindJepaVsBlindNnue", blindFish, blindNNUE],
  ["jepaVsBlindJepa", FISH, blindFish],
  ["nnueVsBlindNnue", NNUE, blindNNUE],
  ["largeVsJepa", large, FISH],
  ["superVsJepa", "Super JEPAfish", FISH],
  ["superVsBlind", "Super JEPAfish", blindFish],
  ["superVsNnue", "Super JEPAfish", NNUE],
  ["superBlindVsBlind", "Super Blind JEPAfish", blindFish],
  ["superBlindVsSuper", "Super Blind JEPAfish", "Super JEPAfish"],
  ["superBlindVsJepa", "Super Blind JEPAfish", FISH],
  ["superBlindVsBlindNnue", "Super Blind JEPAfish", blindNNUE],
  ["superBlindVsNnue", "Super Blind JEPAfish", NNUE],
  ["jepaVsSearchless", FISH, "Searchless JEPAfish"],
  ["jepaVsOracle", FISH, "Oracle JEPAfish"],
  ["oracleVsSearchless", "Oracle JEPAfish", "Searchless JEPAfish"],
  ["superVsSearchless", "Super JEPAfish", "Searchless JEPAfish"],
  ["superVsOracle", "Super JEPAfish", "Oracle JEPAfish"],
];

export function comparisonsFor(data, complete) {
  return comparisons
    .filter(([, first,second]) => [first,second].every(name=>data.rows.some((r) => r.name === name)))
    .map(([key, first, second]) => {
      const leg = data.directMatches?.[key];
      return {
        key,
        first: arenaName(first),
        second: arenaName(second),
        result: leg ? matchup(leg, first) : null,
        gap: complete || data.provisional ? data.poolGaps?.[key] : null,
      };
    });
}
