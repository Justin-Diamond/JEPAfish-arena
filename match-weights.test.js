import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { Chess } from "chess.js";
import { featurePredictor, forecastFeatures, loadFeaturePredictor, loadForecastWeights,
  loadMatchWeights, pieceImpacts, readFeatures, readForecast, readMatchWeights } from "./match-weights.js";
import { displayedConcepts } from "./dozen.js";
import { matchPlayer, reportConcepts } from "./match-view.js";
import { searchLine } from "./preview.js";

const french = "rnbq1rk1/pp3pp1/2pb1n1p/3pN3/3P4/3B1Q2/PPP2PPP/RNB2RK1 w - - 4 9";
const black = "r2qkb1r/ppp2ppp/2n2n2/3pp3/6b1/3P1NP1/PPPNPPBP/R1BQ1RK1 b kq - 4 6";
const asset = path => readFileSync(new URL("./public" + path, import.meta.url));
const fromDisk = t => t.mock.method(globalThis, "fetch", async path => new Response(asset(path)));

function recordedMove(testId, gameNumber, ply) {
  const batch = Math.floor((gameNumber - 1) / 10);
  const games = JSON.parse(gunzipSync(asset("/arena384/" + testId + "-" + batch + ".bin")));
  const row = games.find(g => g.gameNumber === gameNumber);
  const board = new Chess();
  board.loadPgn(row.pgn);
  const move = board.history({verbose:true})[ply];
  const [, report] = row.changes[ply].find(([side]) => side === Number(move.color === "b"));
  assert.equal(report.ply, ply);
  return { move, report };
}

const drift = (a, b) => a.reduce((sum, x, i) => sum + (x - b[i]) ** 2, 0) / 384;

test("Arasan game 37 separates the current board, JEPA at +4 and the searched line at +7", async t => {
  fromDisk(t);
  const { move, report } = recordedMove(634, 37, 28);
  assert.equal(move.san, "Qg6");
  const w = await loadMatchWeights("fish");
  const p = await loadFeaturePredictor("fish");
  assert.equal(p, await loadForecastWeights());
  const current = readFeatures(move.before, w);
  const future = forecastFeatures(move.before, w, "fish", p);
  const pv = searchLine(move.before, report.pv);
  assert.equal(pv.length - 1, 7);
  const mobility = v => +(100 * v[181]).toFixed(1);
  assert.equal(mobility(current), 41.1);
  assert.equal(mobility(future), 41.5);
  assert.equal(mobility(readFeatures(pv[7].fen, w)), 55.4);
  assert.ok(Math.abs(report.driftMse - drift(current, future)) < 1e-12);
});

test("white-first maps preserve all 384 values for both sides to move", async t => {
  fromDisk(t);
  const p = await loadFeaturePredictor("fish"), w = await loadMatchWeights("fish");
  for (const fen of [french, black]) {
    const now = readFeatures(fen, w), next = forecastFeatures(fen, w, "fish", p);
    readForecast(fen, w, p, (x, y) => {
      for (const [raw, map] of [[x, now], [y, next]]) {
        assert.ok(Array.isArray(map) && map.length === 384 && map.every(n => n >= 0 && n <= 1));
        for (let i = 0; i < 384; i++) assert.equal(map[i], raw[(i + (fen === black ? 192 : 0)) % 384]);
      }
    });
  }
  for (const key of ["benchmark", "blindBenchmark", "fish48", "blind48", "benchmark48"])
    assert.equal(readFeatures(black, await loadMatchWeights(key)).length, 384);
  for (const key of ["regularBenchmark", "large", "largeBenchmark", "missing"])
    assert.equal(readFeatures(black, await loadMatchWeights(key)), null);
});

test("Latent uses its own predictor, Oracle uses its +4 offset from the chosen child", async t => {
  fromDisk(t);
  const blind = await loadMatchWeights("blind"), b = await loadFeaturePredictor("blind");
  const {move, report} = recordedMove(672, 1, 16);
  const x = readFeatures(move.before, blind), y = forecastFeatures(move.before, blind, "blind", b);
  assert.equal(blind.named, null);
  assert.ok(Math.abs(drift(x, y) - report.driftMse) < 1e-12);
  const fish = await loadMatchWeights("fish"), o = await loadFeaturePredictor("oracle");
  const oracle = recordedMove(606, 93, 10);
  assert.equal(oracle.move.lan, oracle.report.chosen.move);
  const z = forecastFeatures(oracle.move.after, fish, "oracle", o);
  const pairs = [188,189,190,191].map(i => [i,i+192].map(k =>
    +(z[k] * (i === 188 ? 40 : 100)).toFixed(1)));
  assert.deepEqual(pairs, oracle.report.chosen.forecasts[oracle.report.horizons.indexOf(4)]);
  const p = await loadFeaturePredictor("fish");
  for (const [w,key,head] of [[blind,"blind",p], [fish,"fish",b], [fish,"oracle",p],
    [fish,"fish",o], [blind,"fish",p], [fish,"blind",b], [fish,"fish",null]])
    assert.equal(forecastFeatures(black, w, key, head), null);
  assert.equal(readForecast(french, fish, b), null);
});

test("feature forecasts follow the actual policy, not the shared static checkpoint", async () => {
  for (const [raw,key] of [["Super JEPAfish","fish"],["Super Blind JEPAfish","blind"],["Oracle JEPAfish","oracle"]]) {
    assert.equal(featurePredictor(matchPlayer(raw,true)), key);
    assert.equal(featurePredictor(matchPlayer(raw,false)), null);
  }
  assert.equal(featurePredictor({...matchPlayer("JEPAfish",true),overlay:true}), "fish");
  for (const raw of ["Blind JEPAfish", "Searchless JEPAfish", "Fixed window",
    "Classic Benchmark NNUE", "Arasan 26.1", "JEPAfish Large", "Oracle Benchmark NNUE"])
    assert.equal(featurePredictor(matchPlayer(raw,true)), null);
  assert.equal(await loadFeaturePredictor("toString"), null);
});

test("four-ply forecast reproduces native drift and all twelve predicted White/Black pairs", async t => {
  fromDisk(t);
  const weights = await loadMatchWeights("fish");
  const predictor = await loadForecastWeights();
  // Drift from super384.exe Mode=super. Independently decoded neural score
  // and named channels from test_engine.py embed/forecast in double precision.
  for (const [fen, cp, mse, white, black] of [
    [french, -37, 0.000391244401293,
      [3649.43899, 39.734095, 68.691267, 89.526821, .033419, .007318, 0, .030880, .894027, .063069, 49.261698, 38.509931],
      [3701.634348, 27.048568, 55.243247, 62.738155, .044101, .009390, .001120, .026102, 1, .061955, 35.437831, 27.487376]],
    [french.replace(" w ", " b "), -83, 0.000389503540439,
      [3683.865281, 40.484731, 70.075934, 91.222439, .033964, .009697, .001381, .031863, 1, .068766, 42.687342, 37.725052],
      [3656.517146, 26.134623, 52.011737, 62.575706, .045639, .007927, .002017, .026185, 1, .054542, 36.534037, 24.833201]],
  ]) {
    const result = readForecast(fen, weights, predictor);
    assert.equal(result.neuralCp, cp);
    assert.ok(Math.abs(result.driftMse - mse) < 1e-12);
    assert.equal(result.blendCp, undefined);
    const metadata = rows => rows.map(({ fish, ...other }) => other);
    assert.deepEqual(metadata(result.concepts), metadata(readMatchWeights(fen, weights).concepts));
    result.concepts.forEach(({key, fish, range}, i) => {
      const tolerance = range === "centipawns" ? .001 : range === "0–100" ? .0001 : .000002;
      assert.ok(Math.abs(fish[0] - white[i]) < tolerance, key + " White");
      assert.ok(Math.abs(fish[1] - black[i]) < tolerance, key + " Black");
    });
  }
  assert.equal(readForecast(french, weights, null), null);
  assert.equal(readForecast(french, null, predictor), null);
  assert.equal(readForecast(french, await loadMatchWeights("benchmark"), predictor), null);
  assert.equal(readForecast(french, await loadMatchWeights("fish48"), predictor), null);
});

test("the live predictor rejects malformed files, retries and shares one verified download", async t => {
  const { loadForecastWeights: load } = await import("./match-weights.js?forecast-check");
  const file = "/engine/JEPAfish-live.pred";
  const fetch = t.mock.method(globalThis, "fetch", async () => new Response("short"));
  await assert.rejects(load(), /size/);
  const corrupted = asset(file);
  corrupted[0] ^= 1;
  fetch.mock.mockImplementation(async () => new Response(corrupted));
  await assert.rejects(load(), /mismatch/);
  fetch.mock.mockImplementation(async path => new Response(asset(path)));
  const [a, b] = await Promise.all([load(), load()]);
  assert.equal(a, b);
  assert.equal(a.length, 49600);
  assert.equal(fetch.mock.callCount(), 3);
  assert.equal(fetch.mock.calls[2].arguments[0], file);
});

test("piece masks reproduce the WASM occlusion report for each side and checkpoint", async t => {
  fromDisk(t);
  const squares = ["f3", "d8", "e5", "g1"];
  // Current-value output of engine/web.cpp pieceReport() on the same board
  // with each side to move, including the king and both queens.
  for (const [model, turn, expected] of [
    ["fish", "w", [998, -1129, 345, 112]],
    ["fish", "b", [1109, -937, 387, 169]],
    ["regularBenchmark", "w", [1130, -1162, 353, 178]],
    ["regularBenchmark", "b", [1188, -1113, 387, 218]],
  ]) {
    const weights = await loadMatchWeights(model);
    const fen = french.replace(" w ", " " + turn + " ");
    const before = readMatchWeights(fen, weights);
    const map = pieceImpacts(fen, weights);
    assert.deepEqual(squares.map(s => map.find(p => p.square === s).neural), expected);
    assert.deepEqual(readMatchWeights(fen, weights), before);
    const [neural, rules, full] = before.blendCp;
    for (const p of map) {
      assert.equal(p.classical, p.material + p.placement);
      assert.equal(p.combined, full - Math.trunc((neural - p.neural + rules - p.classical) / 2));
    }
  }
  assert.equal(pieceImpacts(french, null), null);
});

test("the classical queen bonus stays zero while the model responds to its square", async t => {
  fromDisk(t);
  const weights = await loadMatchWeights("fish");
  const queen = pieceImpacts(french, weights).find(p => p.square === "f3");
  assert.deepEqual([queen.placement, queen.classical, queen.neural, queen.combined], [0, 900, 998, 949]);
  const after = french.replace(" w - - 4 9", " b - - 5 9");
  const qg3 = after.replace("3B1Q2", "3B2Q1");
  const qe4 = after.replace("3P4/3B1Q2", "3PQ3/3B4");
  assert.deepEqual(readMatchWeights(qg3, weights).blendCp, [-80, 4, -38]);
  assert.deepEqual(readMatchWeights(qe4, weights).blendCp, [-474, 4, -235]);
});

test("regular NNUE Benchmark reproduces the four learned outputs in White/Black order", async t => {
  const request = fromDisk(t);
  const { loadMatchWeights: load } = await import("./match-weights.js?regular");
  const weights = await load("regularBenchmark");
  assert.equal(request.mock.calls[0].arguments[0], "/opponents/hq-baseline.nnue");
  assert.equal(weights.width, 256);
  assert.equal(weights.values.length, 201481);
  // engine/jepa.exe, models/million-baseline.nnue, Mode=tuned. Last two
  // positions straddle the king-placement phase change at 14 pieces.
  for (const [fen, blendCp, current] of [
    [french, [-23, 4, -9], [[38, 38], [41.9, 23], [75.5, 53.9], [98.6, 57.4]]],
    [french.replace(" w ", " b "), [-83, 4, -39], [[38, 38], [41.7, 22.8], [75.3, 54.2], [98.3, 57.8]]],
    [black, [-32, -20, -26], [[38.9, 39], [5.8, 28.8], [28.1, 61.5], [85.9, 76.8]]],
    ["8/pp4k1/2p1R2p/1n4p1/2Pp4/7P/PP5K/8 b - - 2 31", [-16, -112, -64],
      [[9, 8.9], [30.1, 19.4], [28.7, 8.6], [69.5, 40.6]]],
    ["4k3/pppppp2/8/8/2p5/1P6/2PPP3/4K3 w - - 0 1", [-498, -346, -422],
      [[4, 7], [1.5, 7.5], [0, 0], [86.5, 100]]],
    ["4k3/pppppp2/8/8/2p5/1P6/2PPPP2/4K3 w - - 0 1", [-94, -238, -166],
      [[5, 7], [2.2, 7.8], [0, 0], [97.5, 99.2]]],
  ]) {
    assert.deepEqual(readMatchWeights(fen, weights), { blendCp, concepts: reportConcepts(current) }, fen);
  }
});

test("the White-oriented blend matches native reports from games 1 and 2", async t => {
  fromDisk(t);
  // Taken from pre-move frames in #544, #552, #520 and #627 respectively.
  for (const [key, fen, expected] of [
    ["fish", french, [-40, 4, -18]],
    ["benchmark", french, [4, 4, 4]],
    ["benchmark", "2r3k1/1p1b1p2/6pp/pP1pr3/n7/2PB3P/P3N1P1/2R2RK1 b - - 1 31", [-258, -102, -180]],
    ["fish", "rnbq1rk1/pp3pp1/2pb1n1p/3pN3/3P4/3B2Q1/PPP2PPP/RNB2RK1 b - - 5 9", [-80, 4, -38]],
    ["fish", "8/pp4k1/2p1R2p/1n4p1/2Pp4/7P/PP5K/8 b - - 2 31", [141, -112, 14]],
    ["fish48", black, [-20, -20, -20]],
    ["benchmark48", black, [-31, -20, -25]],
    ["benchmark48", "4r1k1/6p1/p4p1p/1p6/3p1Q2/3q1PP1/PP3PKP/2R5 w - - 0 29", [75, -70, 2]],
    ["blind48", black, [-22, -20, -21]],
    ["blind48", "8/5p2/6p1/2ppk2p/p1P1p3/P1N3PP/1r2PP2/6K1 w - - 0 29", [-684, -332, -508]],
  ]) {
    const result = readMatchWeights(fen, await loadMatchWeights(key));
    assert.deepEqual(result.blendCp, expected, key);
    if (key === "blind48") assert.equal(result.concepts, null);
    else {
      assert.equal(result.concepts.length, 12);
      assert.ok(result.concepts.every(c => c.fish.length === 2 && c.benchmark === null));
    }
  }
  const original = await new Response(asset("/engine/JEPAfish-384.nnue")).arrayBuffer();
  const result = readMatchWeights(french, await loadMatchWeights("fish"));
  assert.deepEqual(result.concepts, displayedConcepts(french, new Float32Array(original)));
});

test("blind checkpoints expose no concept readings for either side to move", async t => {
  fromDisk(t);
  // Native jepa-384.exe with Mode=tuned and the same opening as #544.
  for (const [key, white, black] of [
    ["blind", [14, 4, 9], [-60, 4, -28]],
    ["blindBenchmark", [-30, 4, -13], [-101, 4, -48]],
    ["blind48", [3, 4, 3], [-62, 4, -29]],
  ]) {
    const weights = await loadMatchWeights(key);
    assert.deepEqual(readMatchWeights(french, weights), { blendCp: white, concepts: null });
    assert.deepEqual(readMatchWeights(french.replace(" w ", " b "), weights), { blendCp: black, concepts: null });
  }
});

test("the 1040-wide export retains its own last 12 channels and White-oriented scores", async t => {
  fromDisk(t);
  const large = await loadMatchWeights("large");
  const { blendCp, concepts } = readMatchWeights(french, large);
  // Native jepa-1040.exe on the same opening, white then black to move.
  assert.deepEqual(blendCp, [-32, 4, -14]);
  assert.deepEqual(readMatchWeights(french.replace(" w ", " b "), large).blendCp, [-62, 4, -29]);
  assert.equal(concepts.length, 12);
  assert.deepEqual(concepts.slice(0, 4).map(({ fish }, i) =>
    fish.map(value => Math.round(value * (i ? 10 : 0.1)) / 10)),
  [[37.9, 37.9], [36.7, 21.2], [68.7, 49.8], [92.2, 63.2]]);
});

test("unknown or unavailable models never substitute the default evaluator", async t => {
  const { loadMatchWeights: load } = await import("./match-weights.js?missing");
  const fetch = t.mock.method(globalThis, "fetch", async () => new Response(null, { status: 404 }));
  assert.equal(await load("toString"), null);
  assert.equal(await load("large"), null);
  assert.equal(readMatchWeights(french, null), null);
  await assert.rejects(load("fish"), /404/);
  fetch.mock.mockImplementation(async () => new Response("truncated"));
  await assert.rejects(load("fish"), /size/);
  fetch.mock.mockImplementation(async () => new Response(asset("/engine/Benchmark-384.nnue")));
  await assert.rejects(load("fish"), /mismatch/);
  fetch.mock.mockImplementation(async path => new Response(asset(path)));
  const [a, b] = await Promise.all([load("fish"), load("fish")]);
  assert.equal(a, b);
  assert.equal(fetch.mock.callCount(), 5);
});

test("Minnow and Guppy display their own 12 activations per side in White-first order", async t=>{
  fromDisk(t);
  // White-oriented cp from engine/headless.mjs --evaluate after 1.e4 and 1...c5.
  const {staticReading}=await import("./match-view.js");
  const {featureLabels}=await import("./dozen.js");
  for (const [name,scores,named] of [
    ["JEPAminnow",[3,35],false], ["NNUE Minnow Benchmark",[-6,45],false],
    ["JEPAguppy",[-6,18],true], ["NNUE Guppy Benchmark",[-6,18],true],
  ]) {
    const player=matchPlayer(name,true);
    assert.equal(matchPlayer(name,false).model,null);
    assert.equal(player.neuralOnly,true);
    assert.equal(player.blind,!named);
    assert.equal(featurePredictor(player),name.startsWith("JEPA") ? player.model : null);
    const weights=await loadMatchWeights(player.model);
    assert.equal(weights.width,12);
    const board=new Chess();
    for (const moves of [["e2e4"],["e2e4","c7c5"]]) {
      board.move(moves.at(-1));
      const fen=board.fen(), values=readFeatures(fen,weights);
      assert.equal(values.length,24);
      assert.ok(values.every(x=>x>=0 && x<=1));
      const reading=readMatchWeights(fen,weights,x=>{
        for(let i=0;i<24;i++)assert.equal(values[i],x[(i+(board.turn()==="b"?12:0))%24]);
      });
      assert.equal(staticReading(player,null,reading)[2],scores[moves.length-1]);
      if(!named)assert.equal(reading.concepts,null);
      else {
        assert.equal(reading.concepts.length,12);
        for(const [slot,unit] of featureLabels) {
          const row=reading.concepts.find(c=>c.label===unit.label);
          assert.ok(row);
          if (unit.unit==="points") for (let side=0;side<2;side++)
            assert.ok(Math.abs(row.fish[side]-unit.decode(values[side*12+slot-180]))<.001);
        }
      }
    }
  }
});

test("recovered seed-42 predictors match PyTorch and stay paired to their evaluator", async t => {
  fromDisk(t);
  assert.equal(featurePredictor(matchPlayer("JEPAfish 384 (1M)", true)), "fish");
  const refs = {
    minnow: [[.0410593,0,.4321103,.3582699,.0515684,0,.15868,.376996],[.0606327,.0251555,.4198477,.3751389,.0295948,0,.1029912,.3579581]],
    guppy: [[.2332638,.2699815,.0118675,.8267332,.256019,0,.9339269,.820027],[.2628034,.2843771,.0154861,.8165331,.2176202,0,.9332651,.8042762]]
  };
  for (const [key, expected] of Object.entries(refs)) {
    const w = await loadMatchWeights(key), p = await loadFeaturePredictor(key);
    const board = new Chess();
    for (const row of expected) {
      const map = forecastFeatures(board.fen(), w, key, p);
      assert.equal(map.length, 24);
      [0,2,7,11,12,16,20,23].forEach((i,j) => assert.ok(Math.abs(map[i]-row[j]) < .000002, key+" "+i));
      assert.equal(forecastFeatures(board.fen(), await loadMatchWeights(key+"Benchmark"), key, p), null);
      assert.equal(forecastFeatures(board.fen(), w, key, await loadFeaturePredictor(key==="guppy"?"minnow":"guppy")), null);
      if (board.turn()==="w") board.move("e4");
    }
  }
});
