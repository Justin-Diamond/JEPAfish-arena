import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { resolveOpponent } from "./browser-engines.js";
import { exportArenaGame, exportGame } from "./game-export.js";
import { archiveFrames, parse, telemetry } from "./games.js";
import { buildGame, outcome } from "./play-game.js";
import { forecastFeatures, loadFeaturePredictor, loadForecastWeights, loadMatchWeights, readFeatures } from "./match-weights.js";
import { ruleScore } from "./rule-score.js";

function session(white, black, moves = ["e2e4", "c7c5"]) {
  const engines = { w: white && resolveOpponent(white), b: black && resolveOpponent(black) };
  const names = { w: engines.w?.name ?? "You", b: engines.b?.name ?? "You" };
  const watch = !!white && !!black, side = watch || !white ? "w" : "b";
  const game = buildGame(moves, side, watch ? names.b : null, watch ? names.w : (white ? names.w : names.b));
  const reports = game.history.flatMap(({ before, after, color, lan }, i) => !engines[color] ? [] : [{
    ply: i + 1, before, after, side: color, move: lan, budgetMs: engines[color].timed ? 100 : null,
    info: { depth: 5, score: 32, nps: 10000, nodes: 1000, timeMs: 100, pv: [lan] },
  }]);
  return { ...game, end: outcome(game.board), moves, engines, names, reports, watch, side, ply: 0, ms: 500 };
}

const localWeights = t => t.mock.method(globalThis, "fetch", async path =>
  new Response(readFileSync(new URL("./public" + path, import.meta.url))));

test("offline export preserves recorded scores and never substitutes another evaluator", async t => {
  t.mock.method(globalThis, "fetch", async () => { throw Error("offline"); });
  const game = session(null, "jepafish");
  game.reports[0].info.blendCp = [25, 15, 20];
  game.reports[0].info.current = [[38,39],[40,20],[41,21],[90,80]];
  const { positions, warnings, pgn } = await exportGame(game);
  assert.equal(warnings.length, 2);
  assert.equal(pgn, game.board.pgn());
  assert.equal(positions[0].recorded, null);
  assert.equal(positions[0].evaluations.b.staticCp, null);
  const black = positions[1].evaluations.b;
  assert.equal(black.staticCp, 20);
  assert.equal(black.scoreSource, "recorded");
  assert.equal(black.activations, null);
  assert.equal(black.forecast4, null);
  assert.deepEqual(black.concepts.Material, {unit:"pawns",w:38,b:39});
});

test("Watch includes every root, both checkpoints, analysis forecast and actual PV even when viewing ply zero", async t => {
  const fetch = localWeights(t);
  const game = session("jepafish", "nnue");
  const [first, second] = game.reports;
  first.info.pv = ["e2e4", "e7e5", "g1f3"];
  Object.assign(first.info, { windowCp: 40, retries: 1, openingVariation: true });
  const data = JSON.parse(JSON.stringify(await exportGame(game)));
  assert.deepEqual(fetch.mock.calls.map(call => call.arguments[0]).sort(), [
    "/engine/Benchmark-384.nnue", "/engine/JEPAfish-384.nnue", "/engine/JEPAfish-live.pred",
  ]);
  assert.deepEqual(data.warnings, []);
  assert.equal(data.mode, "watch");
  assert.deepEqual(data.moves, game.moves);
  assert.equal(data.viewedPly, 0);
  assert.equal(data.positions.length, 3);
  assert.equal(data.players.w.namedIndices["King safety"], 191);
  assert.deepEqual(data.players.b.namedIndices, data.players.w.namedIndices);
  const [start, reply, last] = data.positions;
  assert.equal(start.move.san, "e4");
  assert.equal(start.recorded.budgetMs, 100);
  assert.deepEqual(start.recorded.info, first.info);
  assert.deepEqual(start.recorded.lineEnd.san, ["e4", "e5", "Nf3"]);
  assert.equal(start.recorded.lineEnd.plies, 3);
  const weights = await loadMatchWeights("fish");
  const predictor = await loadForecastWeights();
  const end = start.recorded.lineEnd;
  assert.deepEqual(end.evaluation.activations, readFeatures(end.fen, weights));
  assert.equal(reply.recorded.whiteScorePawns, -0.32);
  assert.deepEqual(reply.recorded.info, second.info);
  assert.equal(reply.fen, second.before);
  assert.equal(last.fen, game.board.fen());
  assert.equal(last.recorded, null);
  assert.equal(last.move, null);
  for (const { fen, evaluations: {w,b} } of data.positions) {
    assert.deepEqual(w.activations, readFeatures(fen, weights));
    assert.deepEqual(w.forecast4.activations, forecastFeatures(fen, weights, "fish", predictor));
    assert.equal(w.concepts["King safety"].b, w.activations[383] * 100);

    assert.equal(Object.keys(w.concepts).length, 12);
    assert.equal(Object.keys(b.concepts).length, 12);
    assert.equal(b.activations.length, 384);
    assert.equal(b.forecast4, null);
    assert.equal(w.pieces.length, 32);
    assert.ok(Number.isFinite(w.pieces[0].combined));
  }
});

test("Challenge keeps human moves and external reports free of unrelated model readings", async t => {
  const fetch = localWeights(t);
  const game = session("stockfish", null);
  game.shared = true;
  game.reports[0].info = { mate: -2, pv: ["e2e4"], depth: 10, timeMs: 110 };
  const data = await exportGame(game);
  assert.equal(data.humanSide, "b");
  assert.equal(data.players.w.targetElo, 2400);
  assert.equal(data.shared, true);
  assert.equal(data.positions[0].recorded.whiteMateMoves, -2);
  assert.equal(data.positions[1].recorded, null);
  assert.ok(data.positions.every(row => row.evaluations.w === null && row.evaluations.b === null));
  assert.equal(fetch.mock.callCount(), 0);
});

test("Tiny and Searchless share the evaluator but only the flagship displays a forecast", async t => {
  localWeights(t);
  const game = session("tiny", "searchless");
  Object.assign(game.reports[1].info, { mode: "greedy", depth: 0, chosen: {move:"c7c5",blendedCp:3} });
  const { positions } = await exportGame(game);
  const { w, b } = positions[0].evaluations;
  assert.equal(w.activations.length, 384);
  assert.deepEqual({...w, forecast4:null}, b);
  assert.equal(w.forecast4.activations.length, 384);
  assert.equal(positions[1].recorded.lineEnd, null);
  assert.deepEqual(positions[1].recorded.info.chosen, game.reports[1].info.chosen);
});

test("discard stale reports and bad lines while preserving the game and classical evaluation", async t => {
  localWeights(t);
  const game = session("classical", "jepafish", ["f2f3","e7e5","g2g4","d8h4"]);
  game.reports[0].before = "stale";
  game.reports[1].info.pv = ["e7e5", "a1a8"];
  const { positions, warnings, result, end } = await exportGame(game);
  assert.equal(warnings.length, 2);
  assert.equal(positions[0].recorded, null);
  assert.equal(positions[1].recorded.lineEnd, null);
  assert.deepEqual(positions[1].recorded.info.pv, ["e7e5","a1a8"]);
  assert.equal(positions[1].evaluations.w.staticCp, ruleScore(positions[1].fen).total);
  assert.equal(positions[1].evaluations.w.activations, undefined);
  assert.equal(result, "0-1");
  assert.equal(end, "Black wins by checkmate");
  assert.equal(positions.at(-1).evaluations.b.forecast4, null);
});

// As in official.js, retain earlier readings until a side sends its next one.
// Game 1 always starts the development engine as White. Resolve both names
// from the verified pairing because PGN tags were reused across checkpoints.
function arenaFixture(batch,field="field.json") {
  const read = path => readFileSync(new URL(path, import.meta.url));
  const [item] = JSON.parse(gunzipSync(read(batch)));
  const { matches } = JSON.parse(read("./public/arena384/"+field));
  const match = matches.find(m => m.id === item.testId && m.verified);
  assert.equal(item.gameNumber, 1);
  const frames = archiveFrames(item);
  return { ...telemetry({ ...item, frames }), names: [match.dev, match.base] };
}

test("A time forfeit survives replay and full JSON download without adding a move", async () => {
  const flag = { side:"base", wallNs:60_300_000_000, overNs:300_000_000 };
  const frames = archiveFrames({changes:[[[0, {ply:0, clockNs:59e9}]], []], flag});
  const pgn = '[White "Weiss 2"]\n[Black "Stockfish 19"]\n[Termination "time forfeit"]\n[SearchLimit "60+0.6"]\n[Result "1-0"]\n\n1. e4 1-0';
  const game = telemetry({testId:1001, gameNumber:1, frames, pgn});
  const data = await exportArenaGame(game);
  assert.equal(data.end, "time forfeit");
  assert.equal(data.moves.length, 1);
  assert.equal(data.frames[0].flag, undefined);
  assert.deepEqual(data.frames.at(-1).flag, flag);
  assert.equal(data.positions.at(-1).recorded, null);
});

test("Main Arena downloads retain the 60+0.6 clock, correct checkpoints and original reports", async t => {
  localWeights(t);
  const game = arenaFixture("./public/arena384/877-0.bin","long-field.json");
  const data = JSON.parse(JSON.stringify(await exportArenaGame(game, 24)));
  assert.equal(data.searchLimit, "60+0.6");
  assert.equal(data.players.w.checkpoint, "fish");
  assert.equal(data.players.b.checkpoint, "regularBenchmark");
  assert.equal(data.testId, 877);
  assert.deepEqual(data.frames, game.frames);
  const first = data.positions[16].recorded.info;
  assert.equal(first.clockNs, 60e9 + 600e6 - first.wallNs);
});

test("Arena 632-1 preserves the entire replay and separates search, static scores and forecasts", async t => {
  localWeights(t);
  const game = arenaFixture("./public/arena384/632-0.bin");
  const data = JSON.parse(JSON.stringify(await exportArenaGame(game, 24)));
  assert.equal(data.mode, "arena");
  assert.equal(data.testId, 632);
  assert.equal(data.gameNumber, 1);
  assert.equal(data.viewedPly, 24);
  assert.equal(data.pgn, game.pgn);
  assert.deepEqual(data.frames, game.frames);
  assert.deepEqual(data.moves, game.moves.map(m => m.lan));
  assert.deepEqual(data.positions.map(row => row.fen), game.positions);
  assert.equal(data.players.w.name, "JEPAfish · live predictor");
  assert.equal(data.players.w.checkpoint, "fish");
  assert.equal(data.players.b.name, "NNUE Benchmark (4 labels)");
  assert.equal(data.players.b.checkpoint, "regularBenchmark");
  assert.ok(data.positions.slice(0, 16).every(row => row.recorded === null));
  assert.equal(data.positions[16].recorded.whiteScorePawns, -0.1);
  const root = data.positions[24], reply = data.positions[25];
  assert.equal(root.move.uci, "d4c5");
  assert.deepEqual(root.recorded.info, game.frames[24].engines[0]);
  assert.equal(root.recorded.whiteScorePawns, 0.86);
  assert.equal(root.evaluations.w.scoreSource, "recorded");
  assert.equal(root.evaluations.w.staticCp, -61);
  assert.deepEqual(reply.recorded.info, game.frames[25].engines[1]);
  assert.equal(reply.recorded.whiteScorePawns, 0.98);
  assert.equal(data.positions[141].recorded.whiteMateMoves, 1);
  const weights = await loadMatchWeights("fish"), predictor = await loadForecastWeights();
  const { w, b } = root.evaluations;
  assert.deepEqual(w.activations, readFeatures(root.fen, weights));
  assert.deepEqual(w.forecast4.activations, forecastFeatures(root.fen, weights, "fish", predictor));
  assert.equal(w.concepts["King safety"].w.toFixed(1), "81.3");
  assert.equal(w.forecast4.concepts["King safety"].w.toFixed(1), "76.5");
  assert.equal(b.activations.length, 512);
  assert.equal(b.forecast4, null);
  const end = root.recorded.lineEnd;
  assert.deepEqual(end.san, ["dxc5", "Be7", "Nc3", "Nf6", "b4", "Re8"]);
  assert.equal(end.plies, 6);
  assert.deepEqual(end.evaluation.activations, readFeatures(end.fen, weights));
  assert.equal(data.positions.at(-1).move, null);
  assert.equal(data.positions.at(-1).recorded, null);
});

test("Arena 166-1 exports external telemetry and PV without assigning either engine JEPAfish weights", async t => {
  const fetch = localWeights(t);
  const game = arenaFixture("./official/166-0.bin");
  const { positions } = await exportArenaGame(game, 0);
  assert.deepEqual(positions[16].recorded.info, game.frames[16].engines[0]);
  assert.deepEqual(positions[16].recorded.lineEnd.san, ["Nc3", "c5"]);
  assert.equal(positions[16].recorded.lineEnd.evaluation, null);
  assert.equal(positions[17].recorded.whiteScorePawns, 0.39);
  assert.ok(positions.every(row => row.evaluations.w === null && row.evaluations.b === null));
  assert.equal(fetch.mock.callCount(), 0);
});

test("Imported PGN player names alone do not authorize checkpoint analysis", async t => {
  const fetch = localWeights(t);
  const game = parse('[White "Super JEPAfish"]\n[Black "Classic Benchmark NNUE"]\n\n1. e4 e5 *');
  const { positions, pgn } = await exportArenaGame(game, 1);
  assert.equal(pgn, game.pgn);
  assert.equal(positions.length, 3);
  assert.ok(positions.every(row => row.recorded === null));
  assert.ok(positions.every(row => row.evaluations.w === null && row.evaluations.b === null));
  assert.equal(fetch.mock.callCount(), 0);
});

test("Arena 606-1 preserves all Oracle horizons and predicts from the chosen child only", async t => {
  localWeights(t);
  const game = arenaFixture("./public/arena384/606-0.bin");
  const { positions } = await exportArenaGame(game, 16);
  const root = positions[16], child = positions[17];
  assert.deepEqual(root.recorded.info.chosen, game.frames[16].engines[0].chosen);
  assert.deepEqual(root.recorded.info.horizons, [2, 4, 6, 8, 10, 12]);
  assert.equal(root.recorded.info.chosen.move, root.move.uci);
  assert.equal(root.recorded.lineEnd, null);
  assert.equal(root.evaluations.w.forecast4, null);
  const weights = await loadMatchWeights("fish"), oracle = await loadFeaturePredictor("oracle");
  assert.deepEqual(child.evaluations.w.forecast4.activations,
    forecastFeatures(child.fen, weights, "oracle", oracle));
  // Black is the flagship, with its own four-ply forecast from the current board.
  assert.deepEqual(child.evaluations.b.forecast4.activations,
    forecastFeatures(child.fen, weights, "fish", await loadFeaturePredictor("fish")));
});

test("resigning while the engine thinks ends both downloads at the last played position", async t => {
  localWeights(t);
  const game = session(null, "jepafish", ["e2e4"]);
  const data = await exportGame({...game, ...buildGame(game.moves, "w", null, "JEPAfish", true)});
  assert.equal(data.result, "0-1");
  assert.equal(data.end, "Black wins by resignation");
  assert.match(data.pgn, /\[Result "0-1"\]/);
  assert.match(data.pgn, /\[Termination "Black wins by resignation"\]/);
  assert.match(data.pgn, /1\. e4 0-1$/);
  assert.equal(data.positions.length, 2);
  assert.equal(data.positions.at(-1).recorded, null);
});
