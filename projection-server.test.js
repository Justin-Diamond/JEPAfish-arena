import test from "node:test";
import assert from "node:assert/strict";
import { Chess } from "chess.js";
import {
  projectionSource,
  validateProjection,
  projectionEndpoint,
} from "./projection-server.js";

const forecast = [
  [39, 39],
  [31, 36],
  [68, 72],
  [92, 83],
];
const manifest = {
  config: {
    dev_label: "Dev",
    dev_model: "arena.nnue",
    dev_mode: "guided",
    base_label: "Base",
    base_model: "refined.nnue",
    base_mode: "heuristic",
  },
};

function game(round = 1, reply = "e5") {
  const white = round === 1 ? "Dev" : "Base";
  const black = round === 1 ? "Base" : "Dev";
  return {
    testId: 15,
    gameNumber: round,
    pgn: `[White "${white}"]\n[Black "${black}"]\n\n1. e4 ${reply} 2. Nf3 *`,
    frames: [
      {},
      {
        engines: [
          {},
          {
            ply: 1,
            mode: round === 1 ? "heuristic" : "guided",
            forecast,
            horizon: 4,
          },
        ],
      },
    ],
  };
}

test("projection uses the position before the move, across both colors and different continuations", () => {
  const c = new Chess();
  c.move("e4");
  const original = projectionSource(game(), manifest, 15, 1, 1);
  const reversed = projectionSource(game(2), manifest, 15, 2, 1);
  assert.equal(original.model, "refined.nnue");
  assert.equal(reversed.model, "arena.nnue");
  assert.equal(original.fen, c.fen());
  assert.equal(reversed.fen, c.fen());
  assert.deepEqual(
    projectionSource(game(1, "c5"), manifest, 15, 1, 1),
    original,
  );
});

test("reject misplaced, absent and unsafe projection inputs", () => {
  for (const args of [
    [16, 1, 1],
    [15, 2, 1],
    [15, 1, 0],
  ]) {
    assert.equal(projectionSource(game(), manifest, ...args), null);
  }
  const missing = game();
  delete missing.frames[1].engines[1].forecast;
  assert.equal(projectionSource(missing, manifest, 15, 1, 1), null);
  for (const base_model of [
    "../evil.nnue",
    "net\nquit.nnue",
    "a\\b.nnue",
    "C:net.nnue",
  ]) {
    assert.equal(
      projectionSource(
        game(),
        { config: { ...manifest.config, base_model } },
        15,
        1,
        1,
      ),
      null,
    );
  }
});

test("a projection must match its reported forecast and supply four legal moves", () => {
  const source = projectionSource(game(), manifest, 15, 1, 1);
  const good = {
    moves: ["e7e5", "g1f3", "b8c6", "f1b5"],
    horizon: 4,
    mse: 0.008,
    copyMse: 0.02,
    candidates: 1162,
    forecast,
  };
  assert.equal(validateProjection(good, source).fen, source.fen);
  for (const changed of [
    { moves: ["e7e5"] },
    { moves: ["e7e6", "e6e5", "b8c6", "f1b5"] },
    { moves: ["e7e5q", "g1f3", "b8c6", "f1b5"] },
    { candidates: -1 },
    { mse: NaN },
    { forecast: forecast.toReversed() },
  ])
    assert.equal(validateProjection({ ...good, ...changed }, source), null);
});

test("chosen starts at the PV move and forecasts four further plies", () => {
  const sourceGame = game(2, "c5");
  const report = sourceGame.frames[1].engines[1];
  report.pv = "1... e5 2. Nf3 Nc6";
  const chosen = projectionSource(sourceGame, manifest, 15, 2, 1, true);
  assert.equal(chosen.candidate, "e7e5");
  const native = {
    candidate: "e7e5",
    moves: ["g1f3", "b8c6", "f1b5", "a7a6"],
    expectedCp: 24,
    deltaCp: 7,
    horizon: 4,
    mse: 0.002,
    copyMse: 0.004,
    candidates: 1154,
    forecast: forecast.toReversed(),
  };
  assert.deepEqual(validateProjection(native, chosen), {
    ...native,
    fen: chosen.fen,
    model: "arena.nnue",
    ply: 1,
  });
  const root = projectionSource(sourceGame, manifest, 15, 2, 1);
  assert.equal(validateProjection(native, root), null);
  for (const changed of [
    { candidate: "c7c5" },
    { expectedCp: undefined },
    { moves: ["e7e5", "g1f3", "b8c6", "f1b5"] },
  ]) {
    assert.equal(validateProjection({ ...native, ...changed }, chosen), null);
  }
  report.mode = "foresight";
  report.forecastDeltaCp = -7;
  const config = { ...manifest.config, dev_mode: "foresight" };
  const black = projectionSource(sourceGame, { config }, 15, 2, 1, true);
  assert.equal(validateProjection(native, black).deltaCp, 7);
  assert.equal(validateProjection({ ...native, deltaCp: -7 }, black), null);
});

test("chosen rejects missing or illegal PV moves and non-predictive modes", () => {
  assert.equal(projectionSource(game(), manifest, 15, 1, 1, true), null);
  const source = game(2);
  for (const pv of [undefined, "", "1... Ke8", "1... e4", "quit"]) {
    source.frames[1].engines[1].pv = pv;
    assert.equal(projectionSource(source, manifest, 15, 2, 1, true), null);
  }
});

for (const [model, allowed] of [
  ["flex.nnue", [2, 4, 8]],
  ["flex6.nnue", [4, 6, 8]],
  ["large-fish.nnue", [4, 6, 8]],
  ["JEPAfish-v1.nnue", [4, 6, 8]],
  ["fixed6.nnue", [6]],
  ["arena.nnue", [4]],
]) {
  test(`${model} accepts only ${allowed.join("/")} plies after the root or candidate`, () => {
    const line = [
      "e7e5",
      "g1f3",
      "b8c6",
      "f1b5",
      "a7a6",
      "b5a4",
      "g8f6",
      "e1g1",
      "f8e7",
    ];
    const cfg = { config: { ...manifest.config, dev_model: model } };
    const replay = game(2);
    const report = replay.frames[1].engines[1];
    report.pv = "1... e5 2. Nf3";
    for (const chosen of [false, true]) {
      const source = (config) =>
        projectionSource(replay, config, 15, 2, 1, chosen);
      const raw = (horizon) => ({
        horizon,
        moves: line.slice(+chosen, +chosen + horizon),
        candidates: 50,
        mse: 0.004,
        copyMse: 0.005,
        forecast,
        ...(chosen && { candidate: line[0], expectedCp: 15, deltaCp: 3 }),
      });
      for (const horizon of allowed) {
        report.horizon = horizon;
        const position = source(cfg);
        const valid = raw(horizon);
        const result = validateProjection(valid, position);
        assert.equal(result.horizon, horizon);
        assert.deepEqual(result.moves, valid.moves);
        assert.equal(
          validateProjection(raw(horizon === 4 ? 2 : 4), position),
          null,
        );
        assert.equal(
          validateProjection(
            { ...valid, moves: valid.moves.slice(1) },
            position,
          ),
          null,
        );
      }
      for (const h of ["4", "6", 1, 2, 3, 4, 6, 8, 12, undefined]) {
        if (allowed.includes(h)) continue;
        report.horizon = h;
        assert.equal(source(cfg), null);
      }
    }
  });
}

test("lab and official labels resolve the release forecaster, never the supervised control", () => {
  for (const [dev_label, base_label] of [
    ["JEPAfish v1", "Benchmark NNUE (lab)"],
    ["JEPAfish", "Benchmark NNUE"],
  ]) {
    const config = {
      dev_label,
      base_label,
      dev_mode: "foresight",
      base_mode: "tuned",
      dev_model: "JEPAfish-v1.nnue",
      base_model: "million-baseline.nnue",
    };
    for (const n of [1, 2]) {
      const replay = game(n);
      replay.pgn = replay.pgn
        .replace("Dev", dev_label)
        .replace("Base", base_label);
      const frame = replay.frames[1].engines[1];
      frame.mode = n === 1 ? "tuned" : "foresight";
      frame.pv = "1... e5";
      frame.horizon = n === 1 ? 4 : 6;
      const source = projectionSource(replay, { config }, 15, n, 1);
      if (n === 1) assert.equal(source, null);
      else {
        assert.equal(source.model, "JEPAfish-v1.nnue");
        assert.equal(source.horizon, 6);
        assert.equal(
          projectionSource(replay, { config }, 15, n, 1, true).candidate,
          "e7e5",
        );
      }
    }
  }
});
test("only same-site loopback GET requests with canonical numeric IDs can reach the engine", async () => {
  const req = {
    method: "GET",
    headers: { host: "127.0.0.1:5180" },
    socket: { remoteAddress: "127.0.0.1", localPort: 5180 },
    url: "/1/2/3",
  };
  for (const [change, code] of [
    [{ url: "/1/2/../test" }, 400],
    [{ url: "/1/2/3/e7e5" }, 400],
    [{ url: "/1/2/3/chosen/other" }, 400],
    [{ method: "POST" }, 405],
    [{ headers: { ...req.headers, origin: "https://example.com" } }, 403],
    [{ socket: { ...req.socket, remoteAddress: "192.0.2.1" } }, 403],
  ]) {
    const response = { end: (body) => assert.equal(body, "null") };
    await projectionEndpoint({ ...req, ...change }, response);
    assert.equal(response.statusCode, code);
  }
});
