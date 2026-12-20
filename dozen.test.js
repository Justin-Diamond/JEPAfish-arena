import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { Chess } from "chess.js";
import { evaluateDozen, loadDozen } from "./dozen.js";

const start = new Chess().fen();
const empty = () => new Float32Array(151113);
const asset = new URL("./public/engine/JEPAfish-384.nnue", import.meta.url);
const byKey = (fen, weights) =>
  Object.fromEntries(evaluateDozen(fen, weights).map(row => [row.key, row]));

test("loading the shipped evaluator preserves row order, units and symmetry", async t => {
  const bytes = readFileSync(asset);
  t.mock.method(globalThis, "fetch", async path => {
    assert.equal(path, "/engine/JEPAfish-384.nnue");
    return new Response(bytes);
  });
  const rows = evaluateDozen(start, await loadDozen());
  assert.deepEqual(rows.map(r => r.label), [
    "Material", "Space", "Activity", "King safety", "Doubled pawns", "Isolated pawns",
    "Passed pawns", "Exposed pieces", "Bishop pair", "Rook file access", "Knight centrality",
    "Queen mobility",
  ]);
  assert.deepEqual(rows.map(r => r.unit), [
    "pawns", "points", "points", "points", "pawns", "pawns", "pawns", "pieces",
    "pair", "files", "points", "points",
  ]);
  for (const {model, rule, description} of rows) {
    assert.ok(description && model.every(Number.isFinite));
    assert.ok(Math.abs(model[0] - model[1]) < 1e-7);
    assert.equal(rule[0], rule[1]);
  }
  assert.deepEqual(rows[0].rule, [39, 39]);
  assert.deepEqual(rows[3].rule, [98, 98]);
});

test("the black view mirrors ranks regardless of side to move", () => {
  const weights = empty();
  weights[12 * 192 + 188] = 0.75; // own pawn on e2
  weights[(384 + 52) * 192 + 188] = 0.5; // enemy pawn on e7
  for (const side of ["w","b"]) {
    const fen = `4k3/8/8/8/8/8/4P3/4K3 ${side} - - 0 1`;
    const rows = byKey(fen, weights);
    assert.deepEqual(rows.material.model, [30, 20]);
    assert.deepEqual(rows.passed.rule, [1, 0]);
  }
});

test("offset count channels decode independently of the uncapped exact counts", () => {
  const weights = empty();
  weights[768 * 192 + 182] = 0.49;
  weights[768 * 192 + 185] = 1;
  const rows = byKey("r1r1r1r1/1r1r1r1k/8/8/8/PPPPPPP1/8/7K w - - 0 1", weights);
  assert.ok(Math.abs(rows.doubled.model[0] - 2) < 1e-6);
  assert.deepEqual(rows.exposed.model, [6.25, 6.25]);
  assert.equal(rows.exposed.rule[0], 7);
  assert.equal(byKey(start, empty()).doubled.model[0], 0);
});

test("failed requests, truncated files and invalid floats fail explicitly", async t => {
  const mock = t.mock.method(globalThis, "fetch", async () => new Response(null,{status:404}));
  await assert.rejects(loadDozen(), /404/);
  mock.mock.mockImplementation(async () => new Response("index.html"));
  await assert.rejects(loadDozen(), /size/);
  const broken = empty();
  broken[1] = NaN;
  mock.mock.mockImplementation(async () => new Response(broken));
  await assert.rejects(loadDozen(), /weights/);
});

test("all 12 slots use the 192-wide training layout in each perspective", () => {
  const weights = empty();
  for (let i = 0; i < 12; i++) weights[768 * 192 + 180 + i] = (i + 1) / 16;
  const rows = evaluateDozen(start, weights);
  // Slot order in the export is knight, queen, six extra labels, original four.
  const expected = [22.5, 62.5, 68.75, 75, 0, 2, 2.5, 0.125 / 0.12, 7/16, 1, 6.25, 12.5];
  assert.deepEqual(rows.map(r => r.model), expected.map(x => [x,x]));
  assert.throws(() => evaluateDozen(start, new Float32Array(204629)), /evaluator/);
});

test("inspecting a search line and replaying moves leaves the current board unchanged", () => {
  const bytes = readFileSync(asset);
  const weights = new Float32Array(bytes.buffer, bytes.byteOffset, bytes.byteLength / 4);
  const game = new Chess();
  const display = () => evaluateDozen(game.fen(), weights);
  const initial = display();
  for (const san of ["e4","d5","exd5"]) game.move(san);
  const after = display();
  assert.deepEqual(after[0].rule, [39,38]);
  assert.deepEqual(after[4].rule, [1,0]);
  assert.notDeepEqual(after[0].model, initial[0].model);
  assert.ok(after.every(row => !("forecast" in row)));
  assert.deepEqual(evaluateDozen(start, weights), initial);
  game.move("Qxd5");
  assert.deepEqual(display()[4].rule, [0,0]);
  game.undo();
  assert.deepEqual(display(), after);
  while (game.undo()) {}
  assert.deepEqual(display(), initial);
});
