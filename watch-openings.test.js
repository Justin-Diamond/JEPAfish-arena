import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { Chess } from "chess.js";
import book from "./watch-openings.json" with { type: "json" };

const official = readFileSync(new URL("./bench/final50.txt", import.meta.url), "utf8").trim().split(/\r?\n/);
const ids = new Set(book.map(row => row.id));
let reload = 0;
const fresh = async () => (await import("./watch-openings.js?load=" + ++reload)).nextOpening;

function storage(t, descriptor) {
  const original = Object.getOwnPropertyDescriptor(globalThis, "sessionStorage");
  Object.defineProperty(globalThis, "sessionStorage", { configurable: true, ...descriptor });
  t.after(() => {
    if (original) Object.defineProperty(globalThis, "sessionStorage", original);
    else delete globalThis.sessionStorage;
  });
}

function verifyCycles(sequence) {
  assert.equal(sequence.length % book.length, 0);
  for (let i = 0; i < sequence.length; i += book.length) {
    assert.deepEqual(new Set(sequence.slice(i, i + book.length).map(o => o.id)), ids);
  }
  for (let i = 1; i < sequence.length; ++i) {
    assert.notEqual(sequence[i - 1].name, sequence[i].name, "family repeated at index " + i);
  }
}

test("all 50 book lines match the rated openings and give distinct legal positions", async t => {
  storage(t, { value: undefined });
  assert.equal(book.length, 50);
  assert.equal(ids.size, 50);
  assert.deepEqual(book.map(row => row.id + " " + row.name + " | " + row.line), official);
  const next = await fresh();
  const positions = new Set();
  for (let i = 0; i < 50; ++i) {
    const { id, name, moves, line } = next();
    const board = new Chess();
    const san = [];
    for (const uci of moves) {
      assert.match(uci, /^[a-h][1-8][a-h][1-8][nbrq]?$/);
      const move = board.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] });
      san.push(move.san);
    }
    assert.equal(board.isGameOver(), false);
    assert.equal(id + " " + name + " | " + san.join(" "), official.find(v => v.startsWith(id + " ")));
    assert.equal(line, san.map((s, j) => j % 2 ? s : (j / 2 + 1) + ". " + s).join(" "));
    positions.add(board.fen().split(" ").slice(0, 4).join(" "));
  }
  assert.equal(positions.size, 50);
});

test("a tab reload continues the saved order, even on the final line of a cycle", async t => {
  const store = new Map();
  storage(t, { value: { getItem: k => store.get(k), setItem: (k, v) => store.set(k, v) } });
  const sequence = [];
  let next = await fresh();
  for (let i = 0; i < 150; ++i) {
    if ([1, 17, 49, 50, 51, 100, 121, 148].includes(i)) next = await fresh();
    const expected = i && JSON.parse([...store.values()][0]);
    const opening = next();
    if (i % 50) assert.equal(opening.id, expected.order[expected.index]);
    sequence.push(opening);
    assert.equal(store.size, 1);
    const saved = JSON.parse([...store.values()][0]);
    assert.deepEqual(Object.keys(saved).sort(), ["index", "order"]);
    assert.equal(saved.index, i % 50 + 1);
    assert.deepEqual(new Set(saved.order), ids);
  }
  verifyCycles(sequence);
});

test("storage denied, unavailable or full still gives complete in-memory cycles", async t => {
  const fail = () => { throw new Error("Storage unavailable"); };
  let access;
  storage(t, { get: () => access() });
  for (access of [
    fail,
    () => undefined,
    () => ({ getItem: fail, setItem: fail }),
    () => ({ getItem: () => null, setItem: fail }),
  ]) {
    const next = await fresh();
    verifyCycles(Array.from({ length: 150 }, () => next()));
  }
});

test("bad JSON, stale IDs, duplicate lines and broken cursors reset safely", async t => {
  const order = [...ids];
  let raw;
  storage(t, { value: { getItem: () => raw, setItem: () => {} } });
  for (const input of [
    "not JSON", "null", "[]", { order, index: -1 }, { order, index: 51 },
    { order, index: 1.25 }, { order, index: 1 },
    { order: ["H9999", ...order.slice(1)], index: 0 },
    { order: [order[1], ...order.slice(1)], index: 0 },
  ]) {
    raw = typeof input === "string" ? input : JSON.stringify(input);
    const next = await fresh();
    verifyCycles(Array.from({ length: 100 }, () => next()));
  }
});

test("extreme random choices cannot strand a family or mutate the book", async t => {
  storage(t, { value: null });
  const random = t.mock.method(Math, "random");
  for (const value of [0, 0.999999999]) {
    random.mock.mockImplementation(() => value);
    const next = await fresh();
    const sequence = Array.from({ length: 200 }, () => next());
    verifyCycles(sequence);
    const source = book.find(v => v.id === sequence[0].id);
    const original = source.moves.slice();
    sequence[0].moves.push("a1a1");
    assert.deepEqual(source.moves, original);
  }
});
