import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { Chess } from "chess.js";
import {
  comparisonLines,
  paperStudies,
  rankPieces,
  signedCp,
  squareOrder,
} from "./insight.js";
import {
  buildGame,
  legalDestinations,
  moveFromUci,
  outcome,
  whiteScore,
} from "./play-game.js";
import {
  demos,
  engineName,
  arenaPlayerLabel,
  arenaEvent,
  arenaRoutes,
  forfeitLabel,
  eventLink,
  matchEvent,
  remainingClock,
  adaptiveEngine,
  leaderboardRows,
  leaderboardCsv,
  archivePage,
  archivePlayers,
  playerKey,
  parse,
  frame,
  conceptNames,
  conceptRows,
  ruleTargets,
  rulesAtSearch,
  latestSearch,
  playerLimit,
  searchFen,
} from "./games.js";
import {
  horizonReason,
  searchLine,
  projectedLine,
  projectionNote,
} from "./preview.js";

test("The Stormphrax puzzle replays the new JEPAfish mating attack", () => {
  const games = JSON.parse(readFileSync(new URL("./best-games.json", import.meta.url)));
  const puzzle = games.find(g => g.test === 539 && g.game === 47);
  assert.equal(puzzle.ply,54);
  const board = new Chess(puzzle.fen);
  assert.equal(board.move(puzzle.move).san,"Qxf7+");
  for (const san of ["Kh7","Ng5+","Kh8","fxg7+","Nxg7","Bxg7#"])assert.equal(board.move(san).san,san);
  assert(board.isCheckmate());
});

test("Arena seats identify the entrant's Elo independently of its display name or UCI target", () => {
  const summary = JSON.parse(readFileSync(new URL("./family-summary.json", import.meta.url)));
  for (const [event, entry] of [["long",summary.rated ?? summary],["speed",summary.ratedSpeed]]) {
    for (const [raw, elo] of Object.entries(entry.ratings)) {
      assert.ok(arenaPlayerLabel(raw, undefined, event).endsWith(" (" + elo + ")"), raw);
    }
  }
  assert.equal(arenaPlayerLabel("JEPAfish 384 (1M)"), "JEPAfish (" + (summary.rated ?? summary).elo + ")");
  assert.equal(arenaPlayerLabel("JEPAfish 384 (1M)",undefined,"speed"), "JEPAfish (" + summary.ratedSpeed.elo + ")");
  assert.equal(arenaPlayerLabel("Stockfish 19 (2400)"), "Stockfish 19 · 2,400 setting (" + (summary.rated ?? summary).ratings["Stockfish 19 (2400)"] + ")");
  assert.equal(arenaPlayerLabel("HQ flex6 foresight"), "JEPAfish");
  assert.equal(engineName("Super JEPAfish"), "JEPAfish · live predictor");
});

test("Match IDs restore their own tournament even when a stale event is present", () => {
  const eventOf = query => arenaEvent(new URLSearchParams(query));
  assert.equal(eventOf("?leaderboard=1"), "long");
  assert.equal(eventOf("?test=632&game=1&ply=24"), "speed");
  assert.equal(eventOf("?games=634&event=long"), "speed");
  assert.equal(eventOf("?test=877&game=1&event=speed"), "long");
  assert.equal(eventOf("?games=arasan-26-1&event=speed"), "speed");
  assert.equal(eventOf("?games=stockfish-19-2400"), "long");
  for (const page of ["games","openbench"]) {
    for (const event of ["long","speed"])
      assert.equal(eventOf(eventLink(page, page === "games" ? "best" : 1, event)), event);
  }
  assert.equal(matchEvent(875), "long");
  assert.equal(matchEvent(952), "long");
});

test("Match routing accepts only listed IDs and keeps legacy and new player links working", () => {
  const ratings = {"Super JEPAfish": 2600};
  const speed = {ratings: {...ratings, "Arasan 26.1": 3000, "LeWM-Chess": 1600}};
  const original = arenaRoutes({ratings, speed});
  const expanded = arenaRoutes({ratings: speed.ratings, speed, matchIds: [875, 952, 953, 1001, 1225]});
  const open = (routes, query) => routes.arenaEvent(new URLSearchParams(query));
  assert.equal(original.matchEvent(953), "speed");
  assert.equal(expanded.matchEvent(953), "long");
  assert.equal(expanded.matchEvent(1000), "speed");
  assert.equal(open(expanded, "?test=1001&game=5&event=speed"), "long");
  assert.equal(open(expanded, "?games=1225"), "long");
  for (const key of ["lewm", "lewm-chess", "arasan-26-1"]) {
    assert.equal(open(original, "?games=" + key), "speed");
    assert.equal(open(expanded, "?games=" + key), "long");
    assert.equal(open(expanded, "?games=" + key + "&event=speed"), "speed");
  }
});

test("Time forfeits use the verified event count, including zero and missing data", () => {
  assert.equal(forfeitLabel(0), "0 time forfeits");
  assert.equal(forfeitLabel(1), "1 time forfeit");
  assert.equal(forfeitLabel(2), "2 time forfeits");
  assert.equal(forfeitLabel(null), "");
});

test("Speed leaderboard links preserve the event and archived match IDs retain their clock", () => {
  for (const key of ["1", "all", "super-jepafish", "lewm"]) {
    assert.equal(eventLink("leaderboard", key, "speed"), "?leaderboard=" + key + "&event=speed");
    assert.equal(arenaEvent(new URLSearchParams("?leaderboard=" + key + "&event=speed")), "speed");
  }
  assert.equal(arenaEvent(new URLSearchParams("?leaderboard=1&test=634")), "speed");
  assert.equal(arenaEvent(new URLSearchParams("?games=best&event=speed")), "speed");
});

test("The Arena renders clock values from nanoseconds without rounding up a second early", () => {
  assert.equal(remainingClock(60e9), "1:00.000");
  assert.equal(remainingClock(59_249_122_374), "0:59.249");
  assert.equal(remainingClock(0), "0:00.000");
  assert.equal(remainingClock(undefined), null);
});

test("supplemental filters use the original PGN labels independently of official entrants", () => {
  const dev = "JEPAfish (supplement)";
  const base = "LeWM-Chess";
  const control = "Benchmark NNUE (supplement)";
  const tests = [
    { id: 7, dev, base },
    { id: 8, dev: control, base },
  ];
  const games = [
    { testId: 7, names: [dev, base], result: "1-0" },
    { testId: 7, names: [base, dev], result: "1/2-1/2" },
    { testId: 8, names: [control, base], result: "1-0" },
    { testId: 8, names: [base, control], result: "0-1" },
  ];
  assert.equal(engineName(dev), "JEPAfish");
  assert.equal(engineName(control), "NNUE Benchmark");
  assert.equal(adaptiveEngine(dev), true);
  assert.equal(adaptiveEngine(control), false);
  assert.notEqual(playerKey(dev), "fish");
  assert.equal(archivePage({ tests, games }, "fish", 0).total, 0);
  assert.equal(archivePage({ tests, games }, "7", 0, "d").total, 1);
  assert.equal(
    archivePage({ tests, games }, "8", 0, playerKey(control) + "-w").total,
    2,
  );
});

test("the two Arena examples reproduce the exact held-out boards used by the paper", () => {
  const { boards } = JSON.parse(
    readFileSync(new URL("./bench/move_quality.json", import.meta.url), "utf8"),
  );
  assert.equal(paperStudies.size, 2);
  for (const [id, ply, on, off, delta] of [
    ["H1800", 15, "f6", "Ne7", 57],
    ["H1184", 28, "Bg5", "Bxd6", -61],
  ]) {
    const row = boards.find((b) => b.source === id && b.ply === ply);
    const fen = paperStudies.get(id);
    assert.equal(fen, row.fen);
    const [, without, withForecast] = row.moves;
    assert.equal(moveFromUci(new Chess(fen), withForecast).san, on);
    assert.equal(moveFromUci(new Chess(fen), without).san, off);
    assert.equal(row.deep[withForecast].cp - row.deep[without].cp, delta);
  }
});

test("explanations use legal SAN and White scores while retaining signed forecast adjustments", () => {
  const board = new Chess();
  board.move("e4");
  const { on, off } = comparisonLines({
    fen: board.fen(),
    withForecast: {
      move: "c7c5",
      info: {
        score: 53,
        depth: 4,
        pv: ["c7c5", "g1f3"],
        forecastBiasCp: -8,
        forecastDeltaCp: -101,
      },
    },
    withoutForecast: {
      move: "e7e5",
      info: { score: -35, depth: 5, pv: ["e7e5", "g1f3"] },
    },
  });
  assert.equal(on.move, "c5");
  assert.equal(off.move, "e5");
  assert.equal(on.pv, "1... c5 2. Nf3");
  assert.equal(off.pv, "1... e5 2. Nf3");
  assert.equal(on.score, "-0.53");
  assert.equal(off.score, "+0.35");
  assert.equal(signedCp(on.bias), "−8 cp");
  assert.equal(signedCp(on.delta), "−101 cp");
  assert.equal(signedCp(0), "0 cp");
  assert.equal(signedCp(undefined), "—");
});

test("heatmap ranks absolute impacts for each metric, including effects opposite to piece color", () => {
  const pieces = [
    { square: "a1", piece: "R", currentCp: 475, forecastCp: 403, swingCp: -72 },
    {
      square: "d8",
      piece: "q",
      currentCp: -812,
      forecastCp: -218,
      swingCp: 594,
    },
    {
      square: "h7",
      piece: "p",
      currentCp: -109,
      forecastCp: -127,
      swingCp: -18,
    },
  ];
  assert.equal(rankPieces(pieces, "currentCp")[0].name, "Black queen");
  assert.equal(rankPieces(pieces, "forecastCp")[0].icon, "wR");
  assert.equal(rankPieces(pieces, "swingCp")[0].icon, "bQ");
  assert.equal(pieces[0].piece, "R");
  assert.equal(squareOrder(false)[0], "a8");
  assert.equal(squareOrder(true)[0], "h1");
  assert.equal(new Set(squareOrder(true)).size, 64);
});

test("each matchup table orients all 17 records to its selected player", () => {
  const names = [
    "JEPAfish",
    "Benchmark NNUE",
    "ChessDux",
    ...Array.from({ length: 15 }, (_, i) => "Engine " + i),
  ];
  const data = {
    rows: [],
    matches: [],
    benchmarkMatches: [],
    rivalMatches: [],
  };
  let id = 1;
  for (const [i, name] of names.entries()) {
    data.rows.push({
      name,
      elo: 2600 - i,
      rank: i + 1,
      games: 1700,
      w: 60 * (17 - i) + 20 * i,
      l: 20 * (17 - i) + 60 * i,
      d: 20 * 17,
    });
    const legs =
      i === 0
        ? data.matches
        : i === 1
          ? data.benchmarkMatches
          : data.rivalMatches;
    for (const opponent of names.slice(i + 1))
      legs.push({
        id: id++,
        dev: name,
        name: opponent,
        games: 100,
        w: 60,
        d: 20,
        l: 20,
      });
  }
  const overall = leaderboardRows(data, "all");
  assert.equal(overall.length, 18);
  assert.equal(id - 1, 153);
  assert.equal(data.matches.length, 17);
  assert.equal(data.benchmarkMatches.length, 16);
  assert.equal(data.rivalMatches.length, 120);
  assert.equal(leaderboardRows(data, "chessdux")[2].name, "ChessDux");
  assert.equal(leaderboardRows(data)[0].name, "JEPAfish");
  assert.equal(leaderboardRows(data)[1].scorePct, 70);
  const seen = new Set();
  for (const entry of overall) {
    const table = leaderboardRows(data, entry.key);
    assert.deepEqual(table.map((r) => r.name), overall.map((r) => r.name));
    const summary = table[entry.rank - 1];
    const rows = table.filter((row) => !row.summary);
    assert.equal(summary.name, entry.name);
    assert(summary.summary);
    assert.equal(summary.replay, entry.key);
    assert.equal(rows.length, 17);
    for (const key of ["w", "d", "l", "games"]) {
      assert.equal(
        summary[key],
        rows.reduce((n, row) => n + row[key], 0),
      );
    }
    for (const row of rows) {
      assert.equal(row.scorePct, row.rank > entry.rank ? 70 : 30);
      assert.equal(row.elo, overall[row.rank - 1].elo);
      seen.add(row.replay);
    }
  }
  assert.equal(seen.size, 153);
});

test("move time and depth use each matchup, reverse with player choice and preserve missing values", () => {
  const data = {
    rows: [
      { name: "JEPAfish", rank: 1, ms: 25, depth: 6.3 },
      { name: "Benchmark NNUE", rank: 2, ms: 23.2, depth: 6.1 },
      { name: "ChessDux", rank: 3, ms: 0.35, depth: null },
    ],
    matches: [
      {
        id: 4,
        name: "Benchmark NNUE",
        ms: 19.4,
        oppMs: 20.3,
        depth: 6,
        oppDepth: 7,
      },
      {
        id: 5,
        name: "ChessDux",
        ms: 22.1,
        oppMs: 0,
        depth: 7.1,
        oppDepth: null,
      },
    ],
    benchmarkMatches: [
      { id: 6, dev: "Benchmark NNUE", name: "ChessDux", ms: 21, oppMs: 0.2 },
    ],
  };
  const stats = (key) =>
    leaderboardRows(data, key).map(({ ms, oppMs, depth, oppDepth }) => [
      ms,
      oppMs,
      depth,
      oppDepth,
    ]);
  assert.deepEqual(stats("fish"), [
    [25, undefined, 6.3, undefined],
    [19.4, 20.3, 6, 7],
    [22.1, 0, 7.1, null],
  ]);
  assert.deepEqual(stats("benchmark")[0], [20.3, 19.4, 7, 6]);
  assert.deepEqual(stats("chessdux")[1], [0.2, 21, null, null]);
  assert.deepEqual(stats("all")[1], [23.2, undefined, 6.1, undefined]);
  const csv = leaderboardCsv(leaderboardRows(data, "benchmark")).split("\r\n");
  assert.equal(csv.length, 3);
  assert.match(csv[0], /msPerMove,oppMsPerMove,depthPlies,oppDepthPlies/);
  assert.match(csv[1], /^"Benchmark NNUE","JEPAfish",.*20\.3,19\.4,7,6,/);
  const full = leaderboardCsv(leaderboardRows(data, "all")).split("\r\n");
  assert.equal(full.length, 4);
  assert.match(full[0], /msPerMove,depthPlies,/);
  assert.match(full[1], /,25,6\.3,1,/);
});

test("All engines puts JEPAfish first across pages and colors without mixing in variants", () => {
  const dev = "JEPAfish 384 (1M)", base = "Arena rival", tiny = "Super JEPAfish";
  const tests = [{id: 1, dev: tiny, base}, {id: 2, dev, base}];
  const other = {testId: 1, names: [tiny,base], result: "1-0"};
  const featured = Array.from({length:31}, (_,i) => ({
    testId: 2, names: i%2 ? [base,dev] : [dev,base], result: "1-0", i,
  }));
  const games = [other,...featured];
  assert.equal([...archivePlayers(tests).values()][0], dev);
  assert.deepEqual(archivePage({tests,games}, "", 30).rows,[featured[30],other]);
  assert.deepEqual(archivePage({tests,games}, "", 0,"white").rows,featured.slice(0,30));
  assert.deepEqual(archivePage({tests,games}, playerKey(base), 0).rows,games.slice(0,30));
  assert.equal(games[0],other);
});

test("games follow each player across colors and both sides of a match, including two external engines", () => {
  const tests = [
    { id: 1, dev: "JEPAfish", base: "Benchmark NNUE" },
    { id: 2, dev: "JEPAfish", base: "Player A" },
    { id: 3, dev: "Benchmark NNUE", base: "Player A" },
    { id: 4, dev: "Player A", base: "Player B" },
  ];
  const games = tests.flatMap(({ id, dev, base }) => [
    { testId: id, names: [dev, base], result: "1-0" },
    { testId: id, names: [base, dev], result: "1-0" },
    { testId: id, names: [dev, base], result: "1/2-1/2" },
    { testId: id, names: [base, dev], result: "0-1" },
  ]);
  const page = (filter, outcome = "") =>
    archivePage({ tests, games }, filter, 0, outcome);
  assert.equal(page("").total, 16);
  assert.equal(page("", "d").total, 4);
  assert.equal(page("", "white").total, 8);
  assert.equal(page("", "black").total, 4);
  assert.equal(page("fish").total, 8);
  assert.equal(page("benchmark").total, 8);
  assert.equal(page("player-a").total, 12);
  assert.equal(page("player-a", "player-a-w").total, 4);
  assert.equal(page("player-b", "player-b-w").total, 1);
  assert.equal(page("", "benchmark-w").total, 3);
  assert.equal(page("", "fish-l").total, 2);
  assert.equal(page("2", "benchmark-w").total, 0);
  assert.equal(page("3", "fish-l").total, 0);
  assert.deepEqual(page("1", "fish-w"), page("1", "benchmark-l"));
  assert.deepEqual(page("4", "player-a-w"), page("4", "player-b-l"));
  assert.equal(page("1", "benchmark-w").total, 1);
  assert.equal(page("82").total, 0);
  const large = Array.from(
    { length: 15300 },
    (_, i) => games[i % games.length],
  );
  const last = archivePage({ tests, games: large }, "", 15290);
  assert.equal(last.total, 15300);
  assert.equal(last.rows.length, 10);
});

test("adaptive player names change only for display and preserve historical PGNs", () => {
  const pgn =
    '[White "HQ flex6 foresight"]\n[Black "HQ flex6 guided"]\n\n1. e4 e5 *';
  const game = parse(pgn);
  assert.deepEqual(game.names.map(engineName), [
    "JEPAfish",
    "JEPA move ordering (4/6/8 plies)",
  ]);
  assert.deepEqual(game.names, ["HQ flex6 foresight", "HQ flex6 guided"]);
  assert.equal(game.pgn, pgn);
  assert.ok(game.names.every(adaptiveEngine));
  assert.ok(game.names.map(engineName).every(adaptiveEngine));
  assert.equal(engineName("HQ flex foresight"), "HQ flex foresight");
  assert.equal(engineName("HQ fixed6 guided"), "HQ fixed6 guided");
  assert.equal(
    engineName("ChessJEPA Difference"),
    "Antix5 ChessJEPA Difference",
  );
});

test("browser play validates moves, preserves history, and exports checkmate", () => {
  const { board, result } = buildGame(["f2f3", "e7e5", "g2g4", "d8h4"], "w");
  assert.equal(outcome(board), "Black wins by checkmate");
  assert.equal(result, "0-1");
  assert.deepEqual(parse(board.pgn()).names, ["You", "JEPAfish"]);
  assert.equal(parse(board.pgn()).result, "0-1");
  assert.throws(() => buildGame(["e2e5"], "w"));
  assert.throws(() => buildGame(["e2e4q"], "w"));
  const cycle = ["g1f3", "g8f6", "f3g1", "f6g8"];
  const draw = buildGame([...cycle, ...cycle], "b");
  assert.equal(outcome(draw.board), "Draw by threefold repetition");
  assert.equal(draw.result, "1/2-1/2");
  assert.equal(whiteScore({ score: 125 }, "b"), "-1.25");
  assert.equal(whiteScore({ score: null, mate: 3 }, "w"), "M3");
});
test("browser play supports four promotions and special moves", () => {
  const board = new Chess("7k/P7/8/8/8/8/8/7K w - - 0 1");
  const choices = legalDestinations(board, "a7").get("a8");
  assert.deepEqual(choices.map((m) => m.promotion).sort(), [
    "b",
    "n",
    "q",
    "r",
  ]);
  assert.equal(moveFromUci(board, "a7a8n").promotion, "n");
  const ep = buildGame(["e2e4", "a7a6", "e4e5", "d7d5", "e5d6"], "b");
  assert.equal(ep.history.at(-1).san, "exd6");
  const castles = buildGame(
    ["e2e4", "e7e5", "g1f3", "b8c6", "f1b5", "a7a6", "e1g1"],
    "w",
  );
  assert.equal(castles.history.at(-1).san, "O-O");
});

test("adaptive horizon explanation uses legal root moves, including en passant", () => {
  assert.equal(horizonReason(demos[0].positions[0]), "No captures");
  assert.equal(horizonReason("7k/8/8/3pP3/8/8/8/K7 w - d6 0 50"), "1 capture");
  assert.equal(
    horizonReason("7k/P7/8/8/8/8/8/K7 w - - 0 12"),
    "Promotion available",
  );
  assert.equal(horizonReason("7k/8/8/8/8/8/8/K6r w - - 0 4"), "In check");
});

test("lookahead follows a search line from its own root, including a Black FEN start", () => {
  const fen = "6k1/8/8/2p5/4P3/3P4/7P/6K1 b - - 0 22";
  const g = parse('[SetUp "1"]\n[FEN "' + fen + '"]\n\n22... c4 *');
  const root = searchFen(g, { ply: 43 });
  assert.equal(root, fen);
  assert.equal(searchFen(g, { ply: 42 }), undefined);
  const frames = searchLine(root, "22... Kf7 23. d4");
  assert.deepEqual(
    frames.slice(1).map((f) => f.move.san),
    ["Kf7", "d4"],
  );
  assert.notEqual(frames[1].fen, g.positions[1]);
  assert.deepEqual(searchLine(root, "22... Kf7 23. Qd7"), []);
  assert.deepEqual(searchLine(root, "22... --"), []);
  const mate = searchLine(demos[0].positions[0], "1. f3 e5 2. g4 Qh4#");
  assert.equal(mate.at(-1).move.san, "Qh4#");
});
test("projections match the source, selected move and actual forecast length", () => {
  const fen = demos[0].positions[0];
  const line = ["g1f3", "g8f6", "f3g1", "f6g8", "e2e4", "e7e5", "d2d4", "e5d4"];
  for (const horizon of [2, 4, 6, 8]) {
    const report = {
      mode: "guided",
      forecast: [],
      ply: 0,
      horizon,
      pv: "1. e4 e5",
    };
    const data = { fen, ply: 0, horizon, moves: line.slice(0, horizon) };
    const frames = projectedLine(fen, report, data);
    assert.equal(frames.length, horizon + 1);
    if (horizon === 4)
      assert.match(projectionNote(frames, data), /same piece placement/);
    assert.deepEqual(projectedLine(fen, report, { ...data, ply: 2 }), []);
    assert.deepEqual(projectedLine(fen, report, { ...data, fen: "other" }), []);
    assert.deepEqual(
      projectedLine(fen, report, {
        ...data,
        moves: line.slice(0, horizon - 1),
      }),
      [],
    );
    const after = {
      ...data,
      candidate: "e2e4",
      expectedCp: 1,
      deltaCp: -5,
      moves: [
        "e7e5",
        "g1f3",
        "b8c6",
        "f1b5",
        "a7a6",
        "b5a4",
        "g8f6",
        "e1g1",
      ].slice(0, horizon),
    };
    assert.equal(projectedLine(fen, report, after, true).length, horizon + 2);
    assert.deepEqual(projectedLine(fen, report, after, false), []);
    assert.deepEqual(
      projectedLine(fen, report, { ...after, candidate: "d2d4" }, true),
      [],
    );
  }
});
test("the displayed static score is the mean truncated toward zero", () => {
  const load = (blendCp) =>
    parse("1. e4 *", false, [{ engines: [{ blendCp }] }]);
  assert.doesNotThrow(() => load([-51, 20, -15]));
  assert.throws(() => load([20, 50, 25]), /blend/);
});
test("computed labels match training formulas and respect a Black-to-move FEN offset", () => {
  const activity = 100 * (4 / 48);
  assert.deepEqual(ruleTargets(demos[0].positions[0]), [
    [39, 39],
    [0, 0],
    [activity, activity],
    [98, 98],
  ]);
  const fen = "6k1/8/8/2p5/4P3/3P4/7P/6K1 b - - 0 22";
  const g = parse('[SetUp "1"]\n[FEN "' + fen + '"]\n\n22... c4 *');
  const current = [
    [0, 0],
    [0, 0],
    [0, 0],
    [0, 0],
  ];
  const r = { current, ply: 43, conceptSet: "structural" };
  assert.deepEqual(rulesAtSearch(g, r), [
    [3, 1],
    [3.125, 3.125],
    [76, 65],
    [84.375, 90.625],
  ]);
  assert.deepEqual(
    rulesAtSearch(g, { current, ply: 44 }),
    ruleTargets(g.positions[1]),
  );
  assert.notDeepEqual(rulesAtSearch(g, { ...r, ply: 44 }), rulesAtSearch(g, r));
  for (const ply of [undefined, 42, 45])
    assert.equal(rulesAtSearch(g, { ...r, ply }), undefined);
  assert.equal(rulesAtSearch(g, { ...r, mode: "external" }), undefined);
});
test("sample replays", () => {
  for (const g of demos) {
    assert.equal(g.positions.length, g.moves.length + 1);
    assert.equal(frame(g, 0).current[0][0], 39);
  }
  assert.equal(demos[0].result, "0-1");
});
test("OpenBench annotations", () => {
  const game = parse("1. e4 {+0.34/20 0.5s, n=5000, sd=27} e5 {-0.15/18} *");
  assert.equal(frame(game, 2).engines[1].eval, 0.15);
  assert.equal(frame(game, 2).engines[0].nps, 10000);
  assert.equal(frame(game, 2).engines[0].estimatedNps, true);
  assert.equal(frame(game, 1).forecast, undefined);
});
test("foresight reports keep White's signed search correction separate from evaluation", () => {
  function load(bias, delta) {
    return frame(
      telemetry({
        pgn: "1. d4 d5 *",
        frames: [
          {},
          {},
          {
            engines: [
              {},
              {
                mode: "foresight",
                eval: 0.31,
                forecastBiasCp: bias,
                forecastDeltaCp: delta,
              },
            ],
          },
        ],
      }),
      2,
    ).engines[1];
  }
  for (const [bias, delta] of [
    [0, -84],
    [-16, -504],
    [16, 192],
    [2, 25],
  ]) {
    const e = load(bias, delta);
    assert.equal(e.forecastBiasCp, bias);
    assert.equal(e.forecastDeltaCp, delta);
    assert.equal(e.eval, 0.31);
    assert.equal(e.staticCp, undefined);
  }
  assert.throws(() => load(17, 250), /forecastBiasCp/);
  assert.throws(() => load(-1, "-12"), /forecastDeltaCp/);
});
test("external UCI reports may omit scores, statistics and concepts in either color", () => {
  const noPly = { mode: "external" };
  assert.equal(
    latestSearch({ engines: [{ ply: 0, eval: 1 }, noPly] }, 0),
    noPly,
  );
  const current = [
    [39, 39],
    [54, 58],
    [55, 44],
    [78, 71],
  ];
  const pgn = "1. d4 d5 *";
  for (const j of [0, 1]) {
    const external = {
      mode: "external",
      ply: 2 - j,
      seldepth: 8,
      tbhits: 0,
      extra: { engine: "uci" },
    };
    const reports = [{}, {}];
    reports[j] = external;
    reports[1 - j] = {
      current,
      forecast: current,
      eval: 1.1,
      depth: 8,
      nps: 123456,
      ply: 1 - j,
    };
    const frames = [{}, {}, { engines: reports }];
    for (const game of [
      telemetry({ pgn, frames }),
      parse(pgn, false, frames),
    ]) {
      const f = frame(game, 2);
      assert.deepEqual(latestSearch(f, 0), external);
      assert.equal(f.engines[j].eval, undefined);
      assert.equal(f.engines[j].depth, undefined);
      assert.equal(f.engines[j].nps, undefined);
      for (const type of ["current", "forecast"]) {
        for (const [, pairs] of conceptRows(f.engines, type)) {
          assert.equal(pairs[j], null);
          assert.ok(pairs[1 - j]);
        }
      }
    }
  }
});
test("mixed depth limits follow color through openings and individual reports", () => {
  const pgn =
    '[SearchLimit "D=3"]\n[WhiteLimit "D=4"]\n[BlackLimit "D=3"]\n\n1. d4 *';
  const g = telemetry({
    pgn,
    frames: [
      { engines: [{}, {}] },
      { engines: [{ limit: "D=5" }, { limit: "D=6" }] },
    ],
  });
  assert.equal(playerLimit(g, frame(g, 0), 0), "D=4");
  assert.equal(playerLimit(g, frame(g, 0), 1), "D=3");
  assert.equal(playerLimit(g, frame(g, 1), 0), "D=5");
  assert.equal(playerLimit(g, frame(g, 1), 1), "D=6");
  assert.equal(playerLimit(parse(pgn), {}, 0), "D=4");
  assert.equal(playerLimit(parse("1. d4 *"), {}, 0, "N=8000"), "N=8000");
  assert.throws(
    () => telemetry({ pgn, frames: [{ engines: [{ limit: [] }] }] }),
    /limit/,
  );
});
test("replay budgets and elapsed values are independent of the Watch default", () => {
  for (const ms of [20, 50, 650, 2000, 5000, 10000]) {
    const g = telemetry({
      pgn: '[SearchLimit "MT=' + ms + '"]\n\n1. d4 d5 *',
      frames: [{}, {}, { engines: [{ timeMs: 0 }, { timeMs: ms - 1 }] }],
    });
    const f = frame(g, 2);
    assert.equal(playerLimit(g, f, 0), "MT=" + ms);
    assert.equal(playerLimit(g, f, 1), "MT=" + ms);
    assert.deepEqual(
      f.engines.map((e) => e.timeMs),
      [0, ms - 1],
    );
  }
});
test("missing PGN fields clear stale readings while preserving partial UCI data", () => {
  const g = parse(
    "1. e4 {+0.50/6} e5 {-0.30/8} 2. Nf3 {unknown/?, sd=7} Nc6 {unknown/9 0.000s, n=15} 3. Bb5 {+0.10/?} *",
  );
  const a = frame(g, 3);
  assert.equal(latestSearch(a, 1).eval, undefined);
  assert.equal(a.engines[0].depth, undefined);
  assert.equal(a.engines[0].seldepth, 7);
  const b = frame(g, 4).engines[1];
  assert.equal(b.depth, 9);
  assert.equal(b.nodes, 15);
  assert.equal(b.timeMs, 0);
  assert.equal(b.nps, undefined);
  assert.equal(b.eval, undefined);
  assert.equal(frame(g, 5).engines[0].eval, 0.1);
  assert.equal(frame(g, 5).engines[0].depth, undefined);
});
test("telemetry replay", () => {
  const data = {
    engines: [{ eval: 0.8 }],
    current: [
      [38, 38],
      [63, 44],
      [55, 43],
      [78, 50],
    ],
  };
  assert.deepEqual(frame(parse("1. d4 *", false, [{}, data]), 1), data);
  assert.throws(() =>
    parse("1. d4 *", false, [{ engines: [{ eval: "oops" }] }]),
  );
});
import { telemetry, estimate } from "./games.js";
test("live telemetry keeps two distinct last-search reports, including forecast horizon", () => {
  const current = [
    [39, 39],
    [78, 56],
    [40, 61],
    [80, 67],
  ];
  const forecast = [
    [38, 37],
    [72, 59],
    [53, 77],
    [67, 52],
  ];
  const white = {
    current,
    forecast,
    horizon: 4,
    ply: 0,
    eval: 0.2,
    pv: "1. e4 e5",
    nodes: 8000,
    tt: 2.4,
  };
  const black = {
    current: forecast,
    ply: 1,
    mate: -3,
    timeMs: 64,
    hashfull: 95,
  };
  const game = telemetry({
    pgn: '[White "JEPA"]\n[Black "Baseline"]\n[Result "*"]\n[SearchLimit "N=8000"]\n\n1. e4 e5 *',
    testId: 11,
    gameNumber: 2,
    frames: [
      { engines: [white, {}] },
      { engines: [white, black] },
      { engines: [white, black] },
    ],
  });
  assert.deepEqual(game.names, ["JEPA", "Baseline"]);
  assert.equal(game.testId, 11);
  assert.equal(game.gameNumber, 2);
  assert.equal(game.limit, "N=8000");
  assert.equal(game.sample, false);
  assert.deepEqual(frame(game, 2).engines, [white, black]);
  assert.equal(frame(game, 2).engines[1].forecast, undefined);
  assert.throws(() =>
    telemetry({
      pgn: "1. e4 *",
      frames: [{ engines: [{ current: [[3, 4]] }] }],
    }),
  );
});
test("mate annotations preserve sign and move search depth", () => {
  const game = parse("1. e4 {M4/13 0.01s, n=8600, sd=19} e5 {M-3/10} *");
  assert.equal(frame(game, 2).engines[0].mate, 4);
  assert.equal(frame(game, 2).engines[1].mate, 3);
  assert.equal(frame(game, 2).engines[1].eval, undefined);
  assert.equal(frame(game, 2).engines[0].seldepth, 19);
});
test("mixed concept sets keep both scores and forecasts aligned in either color", () => {
  const original = {
    current: [
      [35, 38],
      [60, 55],
      [70, 67],
      [80, 77],
    ],
    forecast: [
      [34, 35],
      [56, 49],
      [72, 68],
      [77, 72],
    ],
    breakdown: [-300, 10, 6, 3, 0],
    staticCp: -281,
  };
  const structural = {
    conceptSet: "structural",
    current: [
      [34, 38],
      [64, 63],
      [82, 71],
      [76, 66],
    ],
    forecast: [
      [32, 34],
      [63, 51],
      [71, 73],
      [62, 74],
    ],
    breakdown: [-400, 1, 11, 10, 2],
    staticCp: -376,
  };
  const pgn = "1. d4 d5 *";
  for (const engines of [
    [original, structural],
    [structural, original],
  ]) {
    const frames = [{}, {}, { engines }];
    for (const game of [
      telemetry({ pgn, frames }),
      parse(pgn, false, frames),
    ]) {
      const reports = frame(game, 2).engines;
      const j = reports.indexOf(structural);
      assert.deepEqual(conceptNames(reports[j]), [
        "Material",
        "Activity*",
        "King safety",
        "Structural",
      ]);
      assert.deepEqual(conceptNames(reports[1 - j]), [
        "Material",
        "Space",
        "Activity",
        "King safety",
      ]);
      for (const type of ["current", "forecast"]) {
        const rows = Object.fromEntries(conceptRows(reports, type));
        assert.deepEqual(
          rows.Material,
          reports.map((r) => r[type][0]),
        );
        assert.deepEqual(rows.Space[1 - j], original[type][1]);
        assert.deepEqual(rows.Activity[1 - j], original[type][2]);
        assert.deepEqual(rows["Activity*"][j], structural[type][1]);
        assert.deepEqual(rows["King safety"][j], structural[type][2]);
        assert.deepEqual(rows["King safety"][1 - j], original[type][3]);
        assert.deepEqual(rows.Structural[j], structural[type][3]);
        assert.equal(rows.Space[j], null);
        assert.equal(rows.Activity[j], null);
        assert.equal(rows["Activity*"][1 - j], null);
        assert.equal(rows.Structural[1 - j], null);
      }
    }
  }
  assert.deepEqual(
    conceptRows([{}, structural], "current").map(([label]) => label),
    conceptNames(structural),
  );
  assert.deepEqual(
    conceptRows([original, {}], "forecast").map(([label]) => label),
    conceptNames(original),
  );
  assert.throws(
    () => parse(pgn, false, [{ engines: [{ conceptSet: "other" }] }]),
    /concept set/,
  );
});
test("static evaluation keeps signed White contributions separate from search", () => {
  const white = { eval: 0.52, ply: 0 };
  const black = {
    eval: -0.18,
    ply: 1,
    breakdown: [-100, 8, 17, 14, 33],
    staticCp: -28,
  };
  function load(entry) {
    return telemetry({
      pgn: "1. e4 *",
      frames: [{ engines: [white, {}] }, { engines: [white, entry] }],
    });
  }
  const game = load(black);
  assert.deepEqual(frame(game, 1).engines, [white, black]);
  assert.equal(frame(game, 0).engines[0].breakdown, undefined);
  assert.doesNotThrow(() => load({ breakdown: [0, 0, 0, 0, 0], staticCp: 0 }));
  for (const invalid of [
    { breakdown: [0, 1, 2, 3], staticCp: 6 },
    { breakdown: [0, 0, 0, 0, 0.5], staticCp: 0.5 },
    { breakdown: [0, 0, 0, 0, "0"], staticCp: 0 },
    { ...black, staticCp: 28 },
    { ...black, staticCp: undefined },
  ]) {
    assert.throws(() => load(invalid), /static evaluation/i);
  }
});
test("paired game estimates count opening pairs, not individual games", () => {
  const row = {
    wins: 10,
    draws: 4,
    losses: 6,
    games: 20,
    LL: 1,
    LD: 2,
    DD: 2,
    DW: 2,
    WW: 3,
  };
  const result = estimate(row);
  assert.equal(result.n, 10);
  assert.equal(result.paired, true);
  assert.equal(result.score, 0.6);
  assert.ok(Math.abs(result.delta - 70.4365) < 0.001);
  assert.ok(result.interval[0] < 0 && result.interval[1] > result.delta);
  const split = estimate({
    ...row,
    wins: 10,
    losses: 10,
    draws: 0,
    LL: 0,
    LD: 0,
    DD: 10,
    DW: 0,
    WW: 0,
  });
  assert.equal(split.interval, null);
  assert.equal(split.delta, 0);
  assert.equal(estimate({ wins: 0, losses: 0, draws: 0, games: 0 }), null);
  assert.equal(
    estimate({ wins: 4, losses: 0, draws: 0, games: 4 }).delta,
    null,
  );
});

import config, { availablePresets, matchArgs } from "./vite.config.js";
import {
  mkdirSync,
  mkdtempSync,
  writeFileSync,
  unlinkSync,
  rmdirSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

function request(path, url, method = "GET", overrides = {}) {
  const routes = new Map();
  config.plugins[0].configureServer({
    middlewares: { use: (route, fn) => routes.set(route, fn) },
  });
  const req = {
    method,
    url,
    headers: {
      host: "127.0.0.1:5180",
      origin: "http://127.0.0.1:5180",
      "x-jepa-watch": "1",
    },
    socket: { localPort: 5180, remoteAddress: "127.0.0.1" },
    ...overrides,
  };
  const res = {
    statusCode: 200,
    headers: {},
    setHeader(k, v) {
      this.headers[k] = v;
    },
    end(v) {
      this.data = v ? JSON.parse(v) : null;
    },
  };
  routes.get(path)(req, res);
  return res;
}
test("watch endpoint restricts origin, port, peer and mode before consulting the worker", () => {
  const watch = (mode, args) => request("/api/watch", "/" + mode, "POST", args);
  assert.equal(
    watch("plain", {
      headers: {
        host: "127.0.0.1:5180",
        origin: "http://example.org",
        "x-jepa-watch": "1",
      },
    }).statusCode,
    403,
  );
  assert.equal(
    watch("plain", { socket: { localPort: 5173, remoteAddress: "127.0.0.1" } })
      .statusCode,
    403,
  );
  assert.equal(
    watch("plain", { socket: { localPort: 5180, remoteAddress: "127.0.0.2" } })
      .statusCode,
    403,
  );
  assert.equal(watch("plain?extra=--test").statusCode, 400);
  assert.equal(watch("stockfish?base-engine=unknown").statusCode, 400);
  assert.equal(watch("tinypawn/other.exe").statusCode, 400);
  assert.equal(watch("__proto__").statusCode, 400);
  assert.equal(request("/api/watch", "/plain").statusCode, 405);
});
test("external presets only offer fixed local binaries and UCI options", () => {
  const david = ".rivals/tinypawn-v1/david.exe";
  const stockfish =
    ".rivals/stockfish-sf_19/stockfish-windows-x86-64-universal.exe";
  for (const [key, name, path, options] of [
    ["tinypawn", "TinyPawn David", david, []],
    [
      "stockfish",
      "Stockfish 19 (1900)",
      stockfish,
      ["UCI_LimitStrength=true", "UCI_Elo=1900"],
    ],
  ]) {
    const files = new Set(["models/arena.nnue", path]);
    assert.deepEqual(
      availablePresets((p) => files.has(p)),
      [[key, "HQ tuned", name, false]],
    );
    const argv = matchArgs(key);
    const arg = (name) => argv[argv.indexOf("--" + name) + 1];
    assert.equal(arg("dev-label"), "HQ tuned");
    assert.equal(arg("dev-model"), "models/arena.nnue");
    assert.equal(arg("dev-mode"), "tuned");
    assert.equal(arg("base-engine"), path);
    assert.equal(arg("base-label"), name);
    assert.ok(!argv.includes("--base-model") && !argv.includes("--base-mode"));
    assert.deepEqual(
      argv.flatMap((v, k) => (v === "--base-option" ? [argv[k + 1]] : [])),
      options,
    );
    assert.throws(() => matchArgs(path));
    assert.throws(() => matchArgs(key + " --base-option arbitrary=true"));
  }
  assert.deepEqual(
    availablePresets((p) => p === "models/arena.nnue"),
    [],
  );
});
test("Watch offers only paired games at fixed move times", () => {
  const { moveTimes, defaultMoveTime } = request("/api/watch", "/").data;
  assert.deepEqual(moveTimes, [650, 2000, 5000, 10000]);
  assert.equal(defaultMoveTime, 2000);
  for (const [key] of availablePresets(() => true)) {
    for (const ms of moveTimes) {
      const args = matchArgs(key, ms);
      assert.equal(args[args.indexOf("--movetime") + 1], String(ms));
      assert.equal(args[args.indexOf("--games") + 1], "2");
    }
  }
  for (const ms of [
    0,
    null,
    -1,
    20,
    50,
    500,
    9999,
    10001,
    "2e3",
    " 2000",
    "2000 --games 4",
  ]) {
    assert.throws(() => matchArgs("arena", ms), /move time/i);
  }
});
test("watch presets fix both sides' mode, label, and network without launching a process", () => {
  const all = availablePresets(() => true);
  assert.equal(all.length, 50);
  assert.deepEqual(
    all.find((x) => x[0] === "benchmark"),
    ["benchmark", "JEPAfish v1", "Benchmark NNUE (lab)", false],
  );
  assert.deepEqual(all[0], [
    "flex6-guided",
    "HQ flex6 guided",
    "HQ guided",
    false,
  ]);
  assert.deepEqual(
    all.find((x) => x[0] === "arena"),
    ["arena", "HQ tuned", "JEPA + handcrafted", false],
  );
  assert.deepEqual(
    all.find(([key]) => key === "guided"),
    ["guided", "HQ guided", "HQ tuned", false],
  );
  assert.deepEqual(
    all.find(([key]) => key === "foresight"),
    ["foresight", "HQ foresight", "HQ tuned", false],
  );
  assert.deepEqual(
    all.find(([key]) => key === "control"),
    ["control", "HQ tuned", "HQ supervised", false],
  );
  const noPredictors = availablePresets((p) => !p.endsWith(".pred"));
  assert.ok(!noPredictors.some(([key]) => key === "guided"));
  assert.ok(!noPredictors.some(([key]) => key === "foresight"));
  assert.ok(noPredictors.some(([key]) => key === "control"));
  assert.deepEqual(
    all.find(([key]) => key === "hq"),
    ["hq", "HQ Heuristic JEPA", "JEPA + handcrafted", false],
  );
  const previous = availablePresets(
    (p) =>
      ![
        "models/arena.nnue",
        "models/hq-jepa.nnue",
        "models/flex6.nnue",
        "models/JEPAfish-v1.nnue",
      ].includes(p),
  );
  assert.deepEqual(previous[0], [
    "structural",
    "Structural JEPA",
    "Residual JEPA",
    false,
  ]);
  assert.deepEqual(previous[1], [
    "structural-only",
    "Structural only",
    "Concepts only",
    false,
  ]);
  assert.deepEqual(previous[2], [
    "residual",
    "Residual JEPA",
    "JEPA + handcrafted",
    false,
  ]);
  assert.equal(
    availablePresets(
      (p) =>
        !p.startsWith("models/structural") &&
        !p.startsWith("models/flex6") &&
        !p.startsWith("models/JEPAfish-v1") &&
        !p.includes("arena.nnue") &&
        !p.includes("hq-jepa.nnue"),
    )[0][0],
    "residual",
  );
  assert.deepEqual(
    availablePresets((p) => !p.endsWith(".add")).find(
      ([key]) => key === "structural-trained",
    ),
    [
      "structural-trained",
      "Structural + handcrafted",
      "JEPA + handcrafted",
      false,
    ],
  );
  assert.deepEqual(
    all.filter((p) => p[3]).map((p) => p[0]),
    ["latent", "one-ply"],
  );
  const expected = [
    [
      "benchmark",
      "JEPAfish v1",
      "JEPAfish-v1",
      "foresight",
      "million-baseline",
      "tuned",
    ],
    [
      "flex6-v-baseline",
      "HQ flex6 foresight",
      "flex6",
      "foresight",
      "hq-baseline",
      "tuned",
    ],
    ["flex6-guided", "HQ flex6 guided", "flex6", "guided", "arena", "guided"],
    [
      "flex6-foresight",
      "HQ flex6 foresight",
      "flex6",
      "foresight",
      "arena",
      "foresight",
    ],
    [
      "flex6-control-guided",
      "HQ flex6 guided",
      "flex6",
      "guided",
      "fixed6",
      "guided",
    ],
    [
      "flex6-control-foresight",
      "HQ flex6 foresight",
      "flex6",
      "foresight",
      "fixed6",
      "foresight",
    ],
    ["arena", "HQ tuned", "arena", "tuned", "refined", "heuristic"],
    ["guided", "HQ guided", "arena", "guided", "arena", "tuned"],
    ["foresight", "HQ foresight", "arena", "foresight", "arena", "tuned"],
    ["control", "HQ tuned", "arena", "tuned", "hq-baseline", "tuned"],
    ["hq", "HQ Heuristic JEPA", "hq-jepa", "heuristic", "refined", "heuristic"],
    [
      "structural",
      "Structural JEPA",
      "structural",
      "plain",
      "residual",
      "plain",
    ],
    [
      "structural-only",
      "Structural only",
      "structural-only",
      "plain",
      "concepts",
      "plain",
    ],
    ["residual", "Residual JEPA", "residual", "plain", "refined", "heuristic"],
    [
      "structural-trained",
      "Structural + handcrafted",
      "structural-jepa",
      "heuristic",
      "refined",
      "heuristic",
    ],
    ["refined", "Refined ordering", "refined", "ordering", "baseline", "plain"],
    ["joint", "Future concepts", "joint", "plain", "baseline", "plain"],
    ["frozen", "Frozen JEPA", "unsup", "plain", "baseline", "plain"],
    ["latent", "Latent only", "unsup", "latent", "jepa", "searchless"],
    ["one-ply", "One ply", "jepa", "searchless", "baseline", "searchless"],
    ["multi", "Multi-horizon", "multi", "plain", "baseline", "plain"],
    [
      "matched",
      "JEPA + handcrafted",
      "refined",
      "heuristic",
      "baseline",
      "heuristic",
    ],
    [
      "multiblend",
      "Multi + handcrafted",
      "multi",
      "heuristic",
      "jepa",
      "heuristic",
    ],
  ];
  for (const [key, label, model, mode, base, baseMode] of expected) {
    const argv = matchArgs(key);
    const arg = (name) => argv[argv.indexOf("--" + name) + 1];
    assert.equal(arg("dev-label"), label);
    assert.equal(arg("base-label"), all.find((p) => p[0] === key)[2]);
    assert.equal(arg("dev-model"), "models/" + model + ".nnue");
    assert.equal(arg("dev-mode"), mode);
    assert.equal(arg("base-model"), "models/" + base + ".nnue");
    assert.equal(arg("base-mode"), baseMode);
    assert.equal(arg("games"), "2");
    assert.equal(arg("movetime"), "2000");
  }
  assert.throws(() => matchArgs("refined --dev-model other.nnue"));
  const partial = availablePresets(
    (path) =>
      ![
        "models/refined.nnue.pred",
        "models/multi.nnue",
        "models/unsup.nnue.pred",
      ].includes(path),
  );
  assert.ok(
    !partial.some(([key]) => ["refined", "latent", "multi"].includes(key)),
  );
  assert.ok(partial.some(([key]) => key === "frozen"));
});
test("lab matches require the million-game weights and keep distinct manifest labels", () => {
  const files = new Set([
    "models/JEPAfish-v1.nnue",
    "models/JEPAfish-v1.nnue.pred",
    "models/million-baseline.nnue",
  ]);
  const [[key, dev, base]] = availablePresets((p) => files.has(p));
  assert.equal(key, "benchmark");
  assert.notEqual(dev, "JEPAfish");
  assert.notEqual(base, "Benchmark NNUE");
  assert.equal(engineName(dev), "JEPAfish");
  assert.equal(engineName(base), "NNUE Benchmark");
  for (const missing of files) {
    const enabled = availablePresets((p) => p !== missing).map(([k]) => k);
    assert.ok(!enabled.includes("benchmark"));
    assert.equal(
      enabled.some((k) => k.startsWith("field-")),
      missing.includes("baseline"),
    );
    assert.ok(enabled.includes("flex6-v-baseline"));
  }
});
test("championship matchups share the locked model, whitelist and required weight files", () => {
  const field = availablePresets(() => true).filter(([k]) =>
    k.startsWith("field-"),
  );
  assert.equal(field.length, 16);
  assert.ok(field.some(([, , rival]) => rival === "ChessDux"));
  for (const [key, name, base] of field) {
    const args = matchArgs(key);
    const arg = (k) => args[args.indexOf("--" + k) + 1];
    assert.equal(name, "JEPAfish v1");
    assert.equal(arg("dev-model"), "models/JEPAfish-v1.nnue");
    assert.equal(arg("dev-mode"), "foresight");
    assert.equal(arg("base-label"), base);
    assert.match(
      arg("base-engine"),
      /^\.rivals\/[a-zA-Z0-9][a-zA-Z0-9_.-]+\/[a-zA-Z0-9_.-]+\.exe$/,
    );
    assert.ok(
      !availablePresets((p) => p !== arg("base-engine")).some(
        ([k]) => k === key,
      ),
    );
  }
  assert.ok(
    !availablePresets((p) => !p.endsWith(".bin")).some(
      ([k]) => k === "field-chessjepa-difference" || k === "field-chessdux",
    ),
  );
  assert.ok(matchArgs("flex6-v-sf2300").includes("UCI_Elo=2300"));
});
test("local live and replay endpoints are distinct and no launch is possible without binaries", () => {
  const cwd = process.cwd(),
    dir = mkdtempSync(join(tmpdir(), "chess-dashboard-"));
  const payload = {
    testId: 12,
    gameNumber: 2,
    pgn: '[White "Test A"]\n[Black "Test B"]\n[Result "1-0"]\n\n1. e4 1-0',
    frames: [],
  };
  process.chdir(dir);
  try {
    mkdirSync("runs");
    mkdirSync("runs/replays");
    writeFileSync("runs/replays/12-2.json", JSON.stringify(payload));
    writeFileSync("feed.json", JSON.stringify(payload));
    const archive = request("/api/replays", "/?test=12");
    assert.equal(archive.data.total, 1);
    assert.deepEqual(archive.data.rows[0].names, ["Test A", "Test B"]);
    assert.equal(request("/api/replays", "/?test=2").data.total, 0);
    assert.deepEqual(request("/api/replays", "/12-2").data, payload);
    assert.equal(request("/api/replays", "/feed").statusCode, 404);
    const live = request("/api/feed", "/");
    assert.deepEqual(live.data, payload);
    assert.equal(
      request("/api/feed", "/", "GET", {
        headers: { "if-none-match": live.headers.ETag },
      }).statusCode,
      304,
    );
    assert.equal(request("/api/watch", "/plain", "POST").statusCode, 503);
    for (const ms of [650, 2000, 5000, 10000])
      assert.equal(
        request("/api/watch", "/plain/" + ms, "POST").statusCode,
        503,
      );
    for (const bad of [
      "",
      "20",
      "50",
      "10001",
      "2e3",
      "02000",
      "-650",
      "2000.0",
      "2000/5000",
      "2000?args=x",
      "2000%20--games%204",
    ])
      assert.equal(
        request("/api/watch", "/plain/" + bad, "POST").statusCode,
        400,
      );
    writeFileSync("runs/feed.pid", String(process.pid));
    assert.equal(request("/api/watch", "/plain", "POST").statusCode, 409);
  } finally {
    process.chdir(cwd);
    for (const file of [
      "feed.json",
      "runs/feed.pid",
      "runs/replays/12-2.json",
    ]) {
      try {
        unlinkSync(join(dir, file));
      } catch (err) {
        if (err.code !== "ENOENT") throw err;
      }
    }
    rmdirSync(join(dir, "runs/replays"));
    rmdirSync(join(dir, "runs"));
    rmdirSync(dir);
  }
});

test("The TinyPawn David puzzle starts level and has just one forced mate in two", async () => {
  const { gunzipSync } = await import("node:zlib");
  const archive = readFileSync(new URL("./public/arena384/1079-5.bin", import.meta.url));
  const game = JSON.parse(gunzipSync(archive)).find(g => g.gameNumber === 60);
  const board = new Chess();
  board.loadPgn(game.pgn);
  const history = board.history({verbose:true});
  assert.equal(history[66].before,"r6k/6p1/5p1p/4q3/8/8/5PPP/RQ4K1 w - - 0 34");
  assert.deepEqual(history.slice(66).map(m => m.san),["Rxa8+","Qb8","Rxb8#"]);
  board.load(history[66].before);
  const wins = board.moves().filter(move => {
    board.move(move);
    const replies = board.moves();
    const forced = replies.length > 0 && replies.every(reply => {
      board.move(reply);
      const mate = board.moves().some(san => san.endsWith("#"));
      board.undo();
      return mate;
    });
    board.undo();
    return forced;
  });
  assert.deepEqual(wins,["Rxa8+"]);
  board.move("Rxa8+");
  assert.deepEqual(board.moves().sort(),["Qb8","Qe8"]);
  board.move("Qe8");
  assert.equal(board.move("Rxe8").san,"Rxe8#");
});

test("The homepage puzzle follows JEPAfish’s four winning moves against Leela", async () => {
  const { gunzipSync } = await import("node:zlib");
  const puzzle = JSON.parse(readFileSync(new URL("./featured-game.json", import.meta.url)));
  const archive = readFileSync(new URL("./public/arena384/1051-6.bin", import.meta.url));
  const game = JSON.parse(gunzipSync(archive)).find(g => g.gameNumber === puzzle.game);
  const board = new Chess();
  board.loadPgn(game.pgn);
  const line = board.history({verbose:true}).slice(puzzle.ply);
  assert.equal(board.getHeaders().White,puzzle.opponent);
  assert.equal(line[0].before,puzzle.fen);
  assert.deepEqual(line.map(m=>m.lan),puzzle.moves);
  assert.equal(line.at(-1).san,"Qg2#");
  board.load(puzzle.fen);
  assert.equal(board.turn(),"b");
  assert(board.inCheck());
});
