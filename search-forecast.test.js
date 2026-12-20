import { test } from "node:test";
import assert from "node:assert/strict";
import { Chess } from "chess.js";
import {
  readPreview,
  forecastKey,
  forecastView,
  nextView,
  previewMove,
  rootPly,
} from "./search-forecast.js";
import { searchLine } from "./preview.js";

class PreviewWorker extends EventTarget {
  sent = [];
  postMessage(data) {
    this.sent.push(data);
  }
  answer(id, cp) {
    this.dispatchEvent(
      new MessageEvent("message", {
        data:
          cp === null
            ? { id, type: "error" }
            : { id, type: "evaluation", info: { blendCp: [0, 0, cp] } },
      }),
    );
  }
}

test("a selection can switch comparison off and on without stale answers or extra worker traffic", () => {
  const position = new Chess().fen();
  const fish = new PreviewWorker();
  const base = new PreviewWorker();
  const results = [];
  const read = (id, compare, pool = [fish, base]) =>
    readPreview(pool, position, id, compare, (value) => results.push(value));
  const stop = read(1, true);
  fish.answer(1, 10);
  assert.equal(results[0].info.blendCp[2], 10);
  assert.equal(results[0].baseline, undefined);
  stop();
  const stopSingle = read(2, false);
  base.answer(1, -99);
  fish.answer(1, null);
  assert.equal(results.length, 1);
  fish.answer(2, 11);
  assert.deepEqual(results[1], {
    position,
    compare: false,
    info: { blendCp: [0, 0, 11] },
  });
  assert.equal(base.sent.length, 1);
  stopSingle();
  const stopAgain = read(3, true);
  base.answer(1, null);
  fish.answer(2, 12);
  assert.equal(results.length, 2);
  base.answer(3, 5);
  fish.answer(3, 13);
  assert.deepEqual(results.at(-1), {
    position,
    compare: true,
    info: { blendCp: [0, 0, 13] },
    baseline: { blendCp: [0, 0, 5] },
  });
  assert.deepEqual(base.sent[1], { type: "evaluate", id: 3, fen: position });
  stopAgain();
  const end = read(4, false, [fish]);
  fish.answer(4, 14);
  assert.equal(results.at(-1).info.blendCp[2], 14);
  end();
  fish.answer(4, 15);
  assert.equal(results.at(-1).info.blendCp[2], 14);
});

test("opponent errors leave the fish score available", () => {
  const [fish, base] = [new PreviewWorker(), new PreviewWorker()];
  let result;
  const stop = readPreview(
    [fish, base],
    new Chess().fen(),
    42,
    true,
    (value) => (result = value),
  );
  base.answer(42, null);
  fish.answer(42, 8);
  assert.equal(result.baseError, true);
  assert.equal(result.info.blendCp[2], 8);
  assert.equal(result.error, undefined);
  stop();
});

test("ply offset and move numbers follow the selected FEN even with Black first", () => {
  const fen = new Chess().move("e4").after.replace(/ 1$/, " 23");
  const root = rootPly(fen);
  assert.equal(root, 45);
  const frames = searchLine(fen, "23... c5 24. Nf3 d6 25. d4");
  assert.equal(frames.length, 5);
  assert.deepEqual(
    frames.slice(1).map(({ move, fen }, i) => {
      assert.equal(rootPly(fen), root + i + 1);
      return previewMove(root, i, move.san);
    }),
    ["23… c5", "24. Nf3", "d6", "25. d4"],
  );
});

test("preview starts compact and restoring respects the saved size", () => {
  const previous = Object.getOwnPropertyDescriptor(globalThis, "localStorage");
  let saved;
  Object.defineProperty(globalThis, "localStorage", {
    configurable: true,
    value: {
      getItem(key) {
        assert.equal(key, forecastKey);
        return saved;
      },
    },
  });
  try {
    assert.equal(forecastView(), "compact");
    for (const view of ["compact", "expanded"]) {
      saved = nextView(view, "minimize");
      assert.equal(forecastView(), saved);
      assert.equal(nextView(saved, "minimize"), view);
      assert.equal(nextView(saved, "resize"), "expanded");
    }
    assert.equal(nextView("expanded", "resize"), "compact");
    saved = "unrecognized";
    assert.equal(forecastView(), "compact");
  } finally {
    if (previous) Object.defineProperty(globalThis, "localStorage", previous);
    else delete globalThis.localStorage;
  }
});
