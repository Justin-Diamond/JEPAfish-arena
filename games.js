import { familySource } from "./family-archive.js";
import arenaNames from "./arena-names.json" with { type: "json" };
import arena from "./family-summary.json" with { type: "json" };
import { Chess } from "chess.js";

// Keep PGNs, match presets and OpenBench labels unchanged for historical lookups.
const displayNames = new Map([
  ...Object.entries(arenaNames),
  ["HQ flex6 foresight", "JEPAfish"],
  ["JEPAfish v1", "JEPAfish"],
  ["JEPAfish (supplement)", "JEPAfish"],
  ["HQ guided", "JEPA move ordering (4 plies)"],
  ["HQ flex6 guided", "JEPA move ordering (4/6/8 plies)"],
  ["Lc0 0.32.1", "Leela Chess Zero 0.32.1"],
  ["ChessJEPA Difference", "Antix5 ChessJEPA Difference"],
]);
export const engineName = (name) => displayNames.get(name) ?? name;
// Preserve the requested UCI level separately from a fitted Arena rating.
// Raw engine IDs stay unchanged for replay lookups and score aggregation.
export function ratedLabel(name) {
  if (/^Stockfish (16|19)$/.test(name)) return name + " · No Elo cap";
  if (name === "Stockfish 19 (2400)") return "Stockfish 19 · 2,400 setting";
  const limited=/^Stockfish 19 \((\d+)\)$/.exec(name);
  return limited ? "Stockfish 19 · "+Number(limited[1]).toLocaleString("en-US")+" limit" : engineName(name);
}
// Look up the exact entrant before applying display aliases. Older checkpoints
// can share today's display name without sharing the same Arena rating.
export function arenaPlayerLabel(name, label = ratedLabel(name), event = "long") {
  const field = event === "speed" ? arena.ratedSpeed ?? arena.speed : arena.rated ?? arena;
  const elo = field.ratings[name] ?? field.variantRatings?.[name];
  return Number.isFinite(elo) ? label + " (" + elo + ")" : label;
}

// The archived 20 ms games stay available independently of their standings.
export const showSpeedLeaderboard = true;

export function arenaRoutes(summary) {
  // The first 13-player release predates the ID manifest. Subsequent events
  // list their exact verified matches so gaps never absorb unrelated trials.
  const matches = new Set(summary.matchIds ?? Array.from({length: 78}, (_, i) => 875 + i));
  const main = Object.keys({...summary.ratings,...summary.rated?.ratings});
  const speed = Object.keys(summary.speed?.ratings ?? {});
  const players = [...new Set([...main, ...speed])];
  const entrantKeys = players.map(playerKey);
  const matchEvent = id => (matches.has(+id) || familySource(id)) ? "long" : "speed";

  function entrantKey(key, profileKey = playerKey) {
    if (key === "lewm") return "lewm-chess";
    if (!key || entrantKeys.includes(key)) return key;
    // A profile link uses the public name, while archive filters use the
    // checkpoint ID. Keep the original identifiers for lookup and export.
    const player = players.find(name => profileKey(name) === key);
    return player ? playerKey(player) : key;
  }

  function arenaEvent(params, profileKey = playerKey) {
    if (!showSpeedLeaderboard && params.has("leaderboard")) return "long";
    const match = params.get("games") || params.get("test");
    if (/^[1-9]\d*$/.test(match)) return matchEvent(match);
    if (params.get("event") === "speed") return "speed";
    const key = entrantKey(params.get("profile") || match || params.get("leaderboard"), profileKey);
    const belongs = names => names.some(name => playerKey(name) === key);
    return belongs(speed) && !belongs(main) ? "speed" : "long";
  }
  return {matchEvent, arenaEvent, entrantKeys, entrantKey};
}

export const {matchEvent, arenaEvent, entrantKeys, entrantKey} = arenaRoutes(arena);

// The original 7,800-game release reported zero forfeits before the summary
// included counts. Never infer a clean clock record for a new field.
export function forfeitLabel(flags = arena.flags ?? (arena.games === 7800 ? 0 : null)) {
  if (!Number.isSafeInteger(flags) || flags < 0) return "";
  return flags.toLocaleString("en-US") + (flags === 1 ? " time forfeit" : " time forfeits");
}

export function archiveFrames({changes, flag}) {
  const reports = [{}, {}];
  const frames = changes.map(updates => {
    for (const [side, report] of updates) reports[side] = report;
    return {engines: [...reports]};
  });
  // A failed clock check ends the game without adding a move or new search.
  if (flag) frames.at(-1).flag = flag;
  return frames;
}

export function eventLink(page, value, event) {
  const params = new URLSearchParams({[page]:value});
  if (event === "speed" && (page !== "leaderboard" || showSpeedLeaderboard))
    params.set("event", "speed");
  return "?" + params;
}

export function remainingClock(ns) {
  if (!Number.isFinite(ns) || ns < 0) return null;
  const ms = Math.round(ns / 1e6);
  return Math.floor(ms / 60000) + ":" + ((ms % 60000) / 1000).toFixed(3).padStart(6, "0");
}
export function playerKey(name) {
  if (name === "JEPAfish") return "fish";
  if (name === "Benchmark NNUE") return "benchmark";
  return name
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/-+$/, "");
}

export function tournamentMatches(data) {
  return [
    ...data.matches.map((m) => ({ dev: "JEPAfish", ...m })),
    ...(data.benchmarkMatches ?? []),
    ...(data.rivalMatches ?? []),
  ];
}

// Matchup records and the first timing/depth value follow the selected engine.
// Elo, footprint and shared-board accuracy remain attached to the row name.
export function leaderboardRows(data, field = "fish") {
  const ordered = [...data.rows].sort(
    (a, b) =>
      (a.rank ?? Infinity) - (b.rank ?? Infinity) ||
      (b.elo ?? -Infinity) - (a.elo ?? -Infinity),
  );
  const rows = ordered.map((row, i) => ({
    ...row,
    rank:
      row.rank ??
      (Number.isFinite(row.elo)
        ? 1 + ordered.findIndex((r) => r.elo === row.elo)
        : null),
    key: playerKey(row.name),
    replay: playerKey(row.name),
  }));
  if (field === "all") return rows;
  const subject = rows.find((row) => row.key === field);
  if (!subject) return [];
  const games = [];
  const byOpponent = new Map();
  for (const m of tournamentMatches(data)) {
    const first = m.dev === subject.name;
    if (!first && m.name !== subject.name) continue;
    byOpponent.set(first ? m.name : m.dev, {
      w: first ? m.w : m.l,
      d: m.d,
      l: first ? m.l : m.w,
      games: m.games,
      ms: (first ? m.ms : m.oppMs) ?? null,
      oppMs: (first ? m.oppMs : m.ms) ?? null,
      depth: (first ? m.depth : m.oppDepth) ?? null,
      oppDepth: (first ? m.oppDepth : m.depth) ?? null,
      replay: m.id,
    });
  }
  for (const row of rows) {
    if (row === subject) {
      games.push({ ...row, summary: true });
      continue;
    }
    const leg = byOpponent.get(row.name);
    if (leg)
      games.push({
        ...row,
        ...leg,
        scorePct: (100 * (leg.w + leg.d / 2)) / leg.games,
      });
  }
  return games;
}

// One row per pairing or per engine, with no extra total to double-count.
export function leaderboardCsv(rows) {
  const subject = rows.find((row) => row.summary);
  const paired = Boolean(subject);
  const heading = paired
    ? "player,opponent,w,d,l,games,scorePct,msPerMove,oppMsPerMove,depthPlies,oppDepthPlies,oppRank,oppElo,oppSharedAcpl,oppMB,oppParameters,testId"
    : "player,w,d,l,games,scorePct,msPerMove,depthPlies,rank,elo,sharedAcpl,MB,parameters";
  const lines = [heading];
  for (const r of rows) {
    if (r.summary) continue;
    lines.push(
      [
        ...(paired ? [subject.name] : []),
        r.name,
        r.w,
        r.d,
        r.l,
        r.games,
        r.scorePct,
        r.ms,
        ...(paired ? [r.oppMs] : []),
        r.depth,
        ...(paired ? [r.oppDepth] : []),
        r.rank,
        r.elo,
        r.commonACPL,
        r.mb,
        r.parameters,
        ...(paired ? [r.replay] : []),
      ]
        .map((v) =>
          typeof v === "string" ? '"' + v.replaceAll('"', '""') + '"' : v,
        )
        .join(","),
    );
  }
  return lines.join("\r\n");
}

// Prefer the main engine's match ID. Tiny, Latent and Classic have separate records.
const mainEntrant = "JEPAfish 384 (1M)";
export function archivePlayers(tests) {
  const names = new Set(tests.flatMap((t) => [t.dev, t.base]));
  return new Map(
    [...names]
      .sort((a, b) => Number(b === mainEntrant) - Number(a === mainEntrant)
        || engineName(a).localeCompare(engineName(b)))
      .map((name) => [playerKey(name), name]),
  );
}

// The entrant can play either color and can be listed first or second in
// a match. Key filters cover all of its opponents, including the direct test.
export function archivePage({ tests, games }, filter, offset, outcome = "") {
  const players = archivePlayers(tests);
  const field = players.get(filter);
  const scorer = players.get(outcome.slice(0, -2));
  const rows = games.filter((g) => {
    if (filter && (field ? !g.names.includes(field) : g.testId !== +filter))
      return false;
    if (!outcome) return true;
    if (outcome === "d") return g.result === "1/2-1/2";
    if (outcome === "white") return g.result === "1-0";
    if (outcome === "black") return g.result === "0-1";
    const side = g.names.indexOf(scorer);
    if (side < 0 || g.result === "1/2-1/2") return false;
    const win = (g.result === "1-0") === (side === 0);
    return outcome.endsWith(win ? "-w" : "-l");
  });
  // Mix the three family engines on the first pages without changing the
  // original order within an engine or the numbering of any match.
  if (!filter && tests.some(t => t.scope === "family")) {
    const engines = [mainEntrant, "JEPAminnow", "JEPAguppy"];
    const groups = engines.map(() => []);
    const other = [];
    for (const row of rows) {
      const index = engines.findIndex(name => row.names.includes(name));
      (index === -1 ? other : groups[index]).push(row);
    }
    const mixed = [];
    const count = Math.max(...groups.map(g => g.length));
    for (let i=0; i<count; i++)
      for (const group of groups) if (group[i]) mixed.push(group[i]);
    return { total:rows.length, rows:mixed.concat(other).slice(offset,offset+30) };
  }
  // Keep the archive order within each group, across both colors and all pages.
  if (!filter)
    rows.sort((a,b) => Number(b.names.includes(mainEntrant)) - Number(a.names.includes(mainEntrant)));
  return { total: rows.length, rows: rows.slice(offset, offset + 30) };
}

export const adaptiveEngine = (name) =>
  name.startsWith("HQ flex") ||
  name === "JEPAfish (supplement)" ||
  name === "JEPAfish" ||
  name === "JEPAfish v1" ||
  name === "JEPA move ordering (4/6/8 plies)";

const originalConcepts = ["Material", "Space", "Activity", "King safety"];
const structuralConcepts = [
  "Material",
  "Activity*",
  "King safety",
  "Structural",
];
export function conceptNames(report) {
  if (report?.conceptSet == null) return originalConcepts;
  if (report.conceptSet === "structural") return structuralConcepts;
  throw Error("Unknown concept set");
}
// training/prepare.py and training/structure.py in dashboard display units.
export function ruleTargets(fen, conceptSet) {
  const board = new Chess(fen);
  const pieces = board.board().flat().filter(Boolean);
  const values = { p: 1, n: 3, b: 3, r: 5, q: 9, k: 0 };
  const file = (s) => s.charCodeAt(0);
  const rank = (s) => Number(s[1]);
  const clip = (v) => Math.max(0, Math.min(1, v));
  const sides = ["w", "b"].map((color) => {
    const direction = color === "w" ? 1 : -1;
    const own = pieces.filter((p) => p.color === color);
    const material = own.reduce((v, p) => v + values[p.type], 0);
    const king = own.find((p) => p.type === "k").square;
    let space = 0,
      mobility = 0,
      shield = 0,
      danger = 0;
    for (const f of "abcdefgh")
      for (const r of "12345678") {
        const sq = f + r,
          piece = board.get(sq);
        const attackers = board.attackers(sq, color);
        if (attackers.length && rank(sq) >= 5 === (color === "w")) space++;
        if (piece?.color !== color)
          for (const a of attackers)
            if (!["k", "p"].includes(board.get(a).type)) mobility++;
        if (
          Math.abs(file(sq) - file(king)) <= 1 &&
          Math.abs(rank(sq) - rank(king)) <= 1
        ) {
          if (piece?.type === "p" && piece.color === color) shield++;
          if (board.isAttacked(sq, color === "w" ? "b" : "w")) danger++;
        }
      }
    space /= 32;
    const activity = Math.min(1, mobility / 48);
    const safety = clip(0.65 + 0.11 * shield - 0.16 * danger);
    if (conceptSet !== "structural")
      return [material, 100 * space, 100 * activity, 100 * safety];
    const pawns = pieces.filter((p) => p.type === "p");
    const ours = pawns.filter((p) => p.color === color);
    const extra = ours.length - new Set(ours.map((p) => file(p.square))).size;
    let isolated = 0,
      backward = 0;
    for (const { square } of ours) {
      const adjacent = pawns.filter(
        (p) => Math.abs(file(p.square) - file(square)) === 1,
      );
      const friends = adjacent.filter((p) => p.color === color);
      const ahead = (p) => direction * (rank(p.square) - rank(square));
      if (!friends.length) isolated++;
      else if (
        friends.every((p) => ahead(p) > 0) &&
        adjacent.some((p) => p.color !== color && ahead(p) === 2)
      )
        backward++;
    }
    const soundness = clip(1 - (extra + 0.75 * isolated + 0.5 * backward) / 8);
    return [material, 50 * (space + activity), 100 * safety, 100 * soundness];
  });
  return sides[0].map((v, k) => [v, sides[1][k]]);
}
export function searchFen(game, report) {
  if (!Number.isInteger(report?.ply)) return;
  const [, turn, , , , move] = game.positions[0].split(" ");
  const start = 2 * (Number(move) - 1) + Number(turn === "b");
  return game.positions[report.ply - start];
}

export function rulesAtSearch(game, report) {
  if (report?.mode === "external" || !report?.current) return;
  const fen = searchFen(game, report);
  if (fen) return ruleTargets(fen, report.conceptSet);
}

// Agree on rows by meaning. The structural model folds space into activity.
export function conceptRows(reports, type) {
  const rows = new Map();
  reports.forEach((report, j) => {
    if (!report?.[type]) return;
    conceptNames(report).forEach((label, k) => {
      if (!rows.has(label)) rows.set(label, Array(reports.length).fill(null));
      rows.get(label)[j] = report[type][k];
    });
  });
  return [...rows];
}
export function latestSearch(f, turn) {
  const [white, black] = f.engines || [];
  // A partial UCI report may have no timestamp. In that case use the mover.
  if ([white, black].some((e) => e?.mode === "external" && e.ply == null))
    return turn ? white : black;
  const w = white?.ply ?? -1,
    b = black?.ply ?? -1;
  if (w === b) return turn ? white : black;
  return w > b ? white : black;
}
export function playerLimit(g, f, j, tc = g.limit) {
  return f.engines?.[j]?.limit || g.limits?.[j] || tc;
}
function validateConcepts(scores) {
  if (
    scores != null &&
    (!Array.isArray(scores) ||
      scores.length !== 4 ||
      scores.some(
        (pair) =>
          !Array.isArray(pair) ||
          pair.length !== 2 ||
          !pair.every(Number.isFinite),
      ))
  )
    throw Error("Expected four pairs of concept scores");
}
function validateReport(report) {
  if (report == null) return;
  if (typeof report !== "object" || Array.isArray(report))
    throw Error("Invalid engine data");
  for (const key of [
    "eval",
    "nodes",
    "depth",
    "nps",
    "tt",
    "ply",
    "horizon",
    "mate",
    "seldepth",
    "timeMs",
    "hashfull",
    "predictions",
    "tbhits",
  ]) {
    if (report[key] != null && !Number.isFinite(report[key]))
      throw Error("Invalid engine " + key);
  }
  for (const key of ["clock", "pv", "mode", "limit"]) {
    if (report[key] != null && typeof report[key] !== "string")
      throw Error("Invalid engine " + key);
  }
  if (
    report.forecastBiasCp != null &&
    (!Number.isSafeInteger(report.forecastBiasCp) ||
      Math.abs(report.forecastBiasCp) > 16)
  )
    throw Error("Invalid engine forecastBiasCp");
  if (
    report.forecastDeltaCp != null &&
    !Number.isSafeInteger(report.forecastDeltaCp)
  )
    throw Error("Invalid engine forecastDeltaCp");
  conceptNames(report);
  validateConcepts(report.current);
  validateConcepts(report.forecast);
  if (report.blendCp != null) {
    const terms = report.blendCp;
    if (
      !Array.isArray(terms) ||
      terms.length !== 3 ||
      !terms.every(Number.isSafeInteger) ||
      Math.trunc((terms[0] + terms[1]) / 2) !== terms[2]
    ) {
      throw Error("Invalid current-position blend");
    }
  }
  const { breakdown, staticCp } = report;
  if (
    (staticCp != null && !Number.isSafeInteger(staticCp)) ||
    (breakdown != null &&
      (!Array.isArray(breakdown) ||
        breakdown.length !== 5 ||
        !breakdown.every(Number.isSafeInteger) ||
        breakdown.reduce((sum, cp) => sum + cp, 0) !== staticCp))
  )
    throw Error(
      "Expected five centipawn terms adding up to the static evaluation",
    );
}
export function parse(pgn, sample = false, frames = [], allowStart = false) {
  const c = new Chess();
  c.loadPgn(pgn.trim());
  const h = c.getHeaders(),
    moves = c.history({ verbose: true });
  if (!moves.length && !h.FEN && !allowStart) throw Error("No moves");

  if (!Array.isArray(frames)) throw Error("Expected an array of frames");
  for (const f of frames) {
    if (!f) continue;
    if (
      typeof f !== "object" ||
      (f.engines != null && (!Array.isArray(f.engines) || f.engines.length > 2))
    )
      throw Error("Invalid engine data");
    f.engines?.forEach(validateReport);
    validateConcepts(f.current);
    validateConcepts(f.forecast);
  }
  if (!frames.length && !sample) {
    // OpenBench move comments use the moving side's perspective.
    frames = [{}];
    const comments = new Map(
      c.getComments().map(({ fen, comment }) => [fen, comment]),
    );
    moves.forEach((m, k) => {
      const comment = comments.get(m.after) || "";
      const match = comment.match(
        /(?:^|\s)(unknown|M?[+-]?\d+(?:\.\d+)?)\/(\?|\d+)(?=$|[\s,])/,
      );
      const engines = [...(frames[k].engines || [{}, {}])];
      const j = +(m.color === "b");
      if (match) {
        const [, score, depth] = match;
        const report = { ply: k };
        if (score !== "unknown") {
          const mate = score.startsWith("M");
          report[mate ? "mate" : "eval"] =
            Number(mate ? score.slice(1) : score) * (j ? -1 : 1);
        }
        if (depth !== "?") report.depth = Number(depth);
        const nodes = comment.match(/\bn=(\d+)/);
        const seldepth = comment.match(/\bsd=(\d+)/);
        const seconds = Number(comment.match(/(?:^|\s)(\d*\.?\d+)s\b/)?.[1]);
        if (nodes) report.nodes = Number(nodes[1]);
        if (seldepth) report.seldepth = Number(seldepth[1]);
        if (Number.isFinite(seconds))
          report.timeMs = Math.round(seconds * 1000);
        if (seconds > 0 && nodes) {
          report.nps = Math.round(report.nodes / seconds);
          report.estimatedNps = true;
        }
        engines[j] = report;
      } else if (engines.some((e) => e.ply != null)) {
        // An unannotated move must not inherit an older reading.
        engines[j] = { ply: k };
      }
      frames.push({ engines });
    });
  }
  const positions = [moves[0]?.before || c.fen(), ...moves.map((m) => m.after)];
  return {
    pgn,
    sample,
    frames,
    positions,
    moves,
    names: [h.White || "White", h.Black || "Black"],
    opening: h.Opening || h.Event || "Imported game",
    limit: h.SearchLimit,
    limits: [h.WhiteLimit, h.BlackLimit],
    termination: h.Termination,
    result: h.Result || "*",
  };
}
export function telemetry(snapshot) {
  const { pgn, frames, testId, gameNumber } = snapshot;
  const game = parse(pgn, false, frames, true);
  if(snapshot.recomputed) game.recomputed=snapshot.recomputed;
  if (Number.isSafeInteger(+testId) && +testId > 0) game.testId = +testId;
  if (Number.isSafeInteger(+gameNumber) && +gameNumber > 0)
    game.gameNumber = +gameNumber;
  return game;
}

// Mirror OpenBench's score transform on independent pairs of reversed
// openings. Plain W/D/L counts only apply when pair totals are unavailable.
export function estimate(t) {
  const total = t.wins + t.draws + t.losses;
  if (!total || total !== t.games) return null;
  const bins = [t.LL, t.LD, t.DD, t.DW, t.WW];
  const paired =
    bins.every(Number.isFinite) &&
    2 * bins.reduce((a, b) => a + b, 0) === total;
  const counts = paired ? bins : [t.losses, t.draws, t.wins];
  const n = paired ? total / 2 : total;
  const p = (t.wins + 0.5 * t.draws) / total;
  const logit = (q) =>
    q <= 0 ? -Infinity : q >= 1 ? Infinity : 400 * Math.log10(q / (1 - q));
  const delta = p > 0 && p < 1 ? logit(p) : null;
  const variance =
    counts.reduce(
      (sum, count, k) => sum + count * (k / (counts.length - 1) - p) ** 2,
      0,
    ) / n;
  const output = { delta, score: p, paired, n, interval: null };
  // A sample with no spread (including all split pairs) cannot support
  // an empirical uncertainty estimate. Never display a zero-width interval.
  if (n < 5 || variance <= 0 || delta === null) return output;
  const df = n - 1;
  // Two-tailed 95% Student critical values for df 4–20, then the
  // large-df expansion of the inverse CDF at 0.975.
  const critical =
    df <= 20
      ? [
          2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228, 2.201, 2.179, 2.16,
          2.145, 2.131, 2.12, 2.11, 2.101, 2.093, 2.086,
        ][df - 4]
      : 1.959964 + 2.37227 / df + 2.8225 / df ** 2 + 2.56 / df ** 3;
  const radius = critical * Math.sqrt(variance / n);
  output.interval = [logit(p - radius), logit(p + radius)];
  return output;
}
export const demos = [
  [
    "Sicilian Defense",
    "JEPA Adaptive",
    "NNUE Baseline",
    "1. e4 c5 2. Nf3 d6 3. d4 cxd4 4. Nxd4 Nf6 5. Nc3 a6 6. Be3 e5 7. Nb3 Be6 8. f3 Be7 9. Qd2 O-O 10. O-O-O Nbd7 11. g4 b5 12. g5 b4 13. Ne2 Ne8 14. f4 a5 15. f5 Bxb3 16. axb3 a4 17. bxa4 Rxa4 18. Kb1 Qa8 19. Nc1 Nc7 20. Bc4 Ra1#",
  ],
  [
    "Italian Game",
    "JEPA Micro",
    "JEPA Adaptive",
    "1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. c3 Nf6 5. d4 exd4 6. cxd4 Bb4+ 7. Nc3 Nxe4 8. O-O Bxc3 9. d5 Bf6 10. Re1 Ne7 11. Rxe4 d6",
  ],
  [
    "Queen’s Gambit",
    "NNUE Baseline",
    "JEPA Micro",
    "1. d4 d5 2. c4 e6 3. Nc3 Nf6 4. Bg5 Be7 5. e3 O-O 6. Nf3 h6 7. Bh4 b6 8. cxd5 Nxd5 9. Bxe7 Qxe7 10. Nxd5 exd5 11. Rc1 Be6 12. Qa4 c5",
  ],
].map(([opening, w, b, line]) =>
  parse(
    `[White "${w}"]\n[Black "${b}"]\n[Opening "${opening}"]\n[Result "${line.endsWith("#") ? "0-1" : "*"}"]\n\n${line} ${line.endsWith("#") ? "0-1" : "*"}`,
    true,
  ),
);
export function frame(g, i) {
  if (!g.sample) return g.frames[i] || {};
  const material = [0, 0];
  for (const p of g.positions[i].split(" ")[0])
    material[+(p === p.toLowerCase())] +=
      { p: 1, n: 3, b: 3, r: 5, q: 9 }[p.toLowerCase()] || 0;
  function concepts(k) {
    const x = i + k;
    return [
      k ? [material[0], Math.max(0, material[1] - 1)] : material,
      [
        60 + Math.round(12 * Math.sin(x / 4)),
        50 + Math.round(10 * Math.cos(x / 4)),
      ],
      [72 + Math.round(13 * Math.sin(x)), 57 + Math.round(12 * Math.cos(x))],
      [
        73 + Math.round(11 * Math.cos(x / 2)),
        48 + Math.round(12 * Math.sin(x / 3)),
      ],
    ];
  }
  return {
    current: concepts(0),
    forecast: concepts(8),
    engines: [0, 1].map((j) => {
      const time = 360 - 4 * i - j * 8;
      return {
        clock: Math.floor(time / 60) + ":" + String(time % 60).padStart(2, "0"),
        eval: i
          ? 0.42 * Math.sin(i / 4) -
            0.31 * Math.sin(i / 2.6) +
            0.14 * Math.sin(i * 1.8 + j) +
            0.025 * i -
            0.19 * j
          : 0,
        depth: 21 + (i % 6) + j,
        nodes: Math.round(4215132 + 1240052 * Math.sin(i + j)),
        nps: Math.round(1203000 + 500000 * j + 102923 * Math.sin(i)),
        tt: 42 + (i % 13) + 4 * j,
        pv: g.moves
          .slice(i, i + 6 - j)
          .map((m) => m.san)
          .join(" "),
      };
    }),
  };
}
