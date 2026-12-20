import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { resolveOpponent } from "./browser-engines.js";
import { exportGame } from "./game-export.js";
import { buildGame, outcome } from "./play-game.js";
import { forecastFeatures, loadForecastWeights, loadMatchWeights, readFeatures } from "./match-weights.js";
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

test("Watch includes every root, both checkpoints, forecast and actual PV even when viewing ply zero", async t => {
  const fetch = localWeights(t);
  const game = session("jepafish", "nnue");
  const [first, second] = game.reports;
  first.info.pv = ["e2e4", "e7e5", "g1f3"];
  Object.assign(first.info, { windowCp: 40, retries: 1, openingVariation: true });
  const data = JSON.parse(JSON.stringify(await exportGame(game)));
  assert.deepEqual(fetch.mock.calls.map(call => call.arguments[0]).sort(), [
    "/engine/JEPAfish-384.nnue", "/engine/JEPAfish-live.pred", "/opponents/hq-baseline.nnue",
  ]);
  assert.deepEqual(data.warnings, []);
  assert.equal(data.mode, "watch");
  assert.deepEqual(data.moves, game.moves);
  assert.equal(data.viewedPly, 0);
  assert.equal(data.positions.length, 3);
  assert.equal(data.players.w.namedIndices["King safety"], 191);
  assert.equal(data.players.b.namedIndices, null);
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
    assert.equal(w.forecast4.concepts.Material.w, w.forecast4.activations[188] * 40);
    assert.equal(Object.keys(w.concepts).length, 12);
    assert.equal(Object.keys(b.concepts).length, 4);
    assert.equal(b.activations.length, 512);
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

test("Tiny and Searchless share the evaluator without acquiring a predictor", async t => {
  localWeights(t);
  const game = session("tiny", "searchless");
  Object.assign(game.reports[1].info, { mode: "greedy", depth: 0, chosen: {move:"c7c5",blendedCp:3} });
  const { positions } = await exportGame(game);
  const { w, b } = positions[0].evaluations;
  assert.equal(w.activations.length, 384);
  assert.deepEqual(w, b);
  assert.equal(w.forecast4, null);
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
