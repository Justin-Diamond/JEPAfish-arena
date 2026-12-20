// Run `node bench/home_example.mjs` to regenerate the homepage's pre-move example.
import assert from "node:assert/strict";
import { readFileSync, writeFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { Chess } from "chess.js";
import { engineName } from "../games.js";
import {
  loadMatchWeights, loadForecastWeights, readMatchWeights, readForecast,
} from "../match-weights.js";
import { previewMove, rootPly } from "../search-forecast.js";

const asset = path => readFileSync(new URL("../public" + path, import.meta.url));
const [record] = JSON.parse(gunzipSync(asset("/arena384/632-0.bin")));
const { testId: match, gameNumber: game } = record;
const ply = 24;
const board = new Chess();
board.loadPgn(record.pgn);
const { White, Black } = board.getHeaders();
const white = engineName(White), black = engineName(Black);
assert.deepEqual([match, game, white, black], [632, 1, "JEPAfish", "NNUE Benchmark"]);
const { before: fen, after, color, san, lan: uci } = board.history({ verbose: true })[ply];
const prior = board.history({ verbose: true })[ply - 1];
assert.deepEqual([prior.color, prior.san, prior.after], ["b", "Bxd7", fen]);
const move = previewMove(ply, 0, san);
assert.deepEqual([rootPly(fen), color, move, uci], [24, "w", "13. dxc5", "d4c5"]);

const [, frame] = record.changes[ply].find(([side]) => side === 0);
const { horizon, windowCp, attempts, retries, depth, nodes, timeMs } = frame;
assert.deepEqual([frame.ply, frame.mode, horizon, frame.predictions], [ply, "super", 4, 1]);
assert.ok(frame.pv.startsWith(move + " "));
const searchCp = Math.round(100 * frame.eval);
const { comment } = board.getComments().find(c => c.fen === after);
const annotation = comment.match(/^([+-][\d.]+)\/(\d+) ([\d.]+)s, n=(\d+)/);
assert.ok(annotation);
assert.deepEqual([searchCp, depth, timeMs, nodes], [
  Math.round(100 * annotation[1]), Number(annotation[2]),
  Math.round(1000 * annotation[3]), Number(annotation[4]),
]);

// Load both published files through the dashboard's size and SHA-256 checks.
const originalFetch = globalThis.fetch;
let weights, predictor;
try {
  globalThis.fetch = async path => new Response(asset(path));
  [weights, predictor] = await Promise.all([loadMatchWeights("fish"), loadForecastWeights()]);
} finally {
  globalThis.fetch = originalFetch;
}
// The export appends eight fixed selector rows to the learned value head.
assert.equal(weights.width, 192);
assert.equal(weights.values.length - 8 * (384 + 1), 148033);
assert.equal(predictor.length, 384 * 64 + 64 + 64 * 384 + 384);
const now = readMatchWeights(fen, weights);
assert.deepEqual(now.blendCp, frame.blendCp);
const [neuralCp, ruleCp, blendCp] = now.blendCp;
assert.deepEqual(now.concepts.slice(0, 4).map(({ fish, key }) =>
  fish.map(x => Math.round(x * (key === "material" ? 0.1 : 10)) / 10)
), frame.current);

// Only drift and window are logged. Reconstruct the vectors and projected
// neural score from the pre-move board without reading any subsequent board.
let current, predicted;
const rounded = vector => Array.from(vector, v => Number(v.toFixed(5)));
const { neuralCp: projectedNeuralCp, driftMse } = readForecast(fen, weights, predictor, (x, y) => {
  for (const v of [x, y]) assert.ok(v.length === 384 && v.every(n => n >= 0 && n <= 1));
  current = rounded(x);
  predicted = rounded(y);
});
assert.ok(Math.abs(driftMse - frame.driftMse) < 1e-12);
assert.equal(windowCp, driftMse <= .0008 ? 20 : driftMse >= .0028 ? 60 : 40);
// Verify both rounded vectors still give the displayed scores under the value head.
const head = 769 * weights.width;
for (const [vector, cp] of [[current, neuralCp], [predicted, projectedNeuralCp]]) {
  const bias = weights.values[head + 9 * vector.length];
  const value = vector.reduce((sum, z, i) => sum + z * weights.values[head + i], bias);
  assert.equal(Math.round(100 * value), cp);
}

const example = {
  match, game, ply, white, black, fen, move, san, uci, horizon,
  neuralCp, ruleCp, blendCp, projectedNeuralCp, driftMse, windowCp,
  attempts, retries, searchCp, depth, nodes, timeMs, current, predicted,
};
writeFileSync(new URL("../home-example.json", import.meta.url), JSON.stringify(example) + "\n");
