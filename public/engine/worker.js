// One WASM search and transposition table per worker. Default to the historical
// v1 engine so archived studies retain their original forecast comparisons.
"use strict";

const requestModel = new URL(self.location.href).searchParams.get("model");
const guppy = requestModel === "guppy";
const minnow = guppy || ["minnow","nnue-minnow","nnue-guppy"].includes(requestModel);

const compact384 = self.jepaOpponent !== "baseline" &&
  ["384","benchmark384","jepafish","benchmark"].includes(requestModel);
let engine;
let output = "";
const utf8 = new TextDecoder();
const encode = new TextEncoder();
const view = () => new DataView(engine.memory.buffer);
const noFile = () => 8; // WASI EBADF. The engine gets no filesystem access.
const wasi = {
  environ_get: () => 0,
  environ_sizes_get(count, size) {
    const mem = view();
    mem.setUint32(count, 0, true);
    mem.setUint32(size, 0, true);
    return 0;
  },
  clock_time_get(clock, precision, result) {
    const ms = clock === 0 ? Date.now() : performance.now();
    view().setBigUint64(result, BigInt(Math.floor(ms * 1e6)), true);
    return 0;
  },
  fd_close: noFile,
  fd_prestat_get: noFile,
  fd_prestat_dir_name: noFile,
  fd_read: noFile,
  fd_seek: noFile,
  fd_fdstat_get(fd, ptr) {
    if (fd !== 1 && fd !== 2) return noFile();
    const bytes = new Uint8Array(engine.memory.buffer, ptr, 24);
    bytes.fill(0);
    bytes[0] = 2; // Character device
    return 0;
  },
  fd_write(fd, vectors, count, written) {
    if (fd !== 1 && fd !== 2) return noFile();
    const mem = view();
    let total = 0;
    for (let i = 0; i < count; ++i) {
      const ptr = mem.getUint32(vectors + 8 * i, true);
      const len = mem.getUint32(vectors + 8 * i + 4, true);
      const text = utf8.decode(new Uint8Array(mem.buffer, ptr, len));
      if (fd === 1) output += text;
      total += len;
    }
    mem.setUint32(written, total, true);
    return 0;
  },
  proc_exit(code) { throw Error("JEPAfish stopped with code " + code); },
};

async function loadFile(name, expected) {
  const response = await fetch(new URL(name, self.location.href));
  if (!response.ok) throw Error("Could not load " + name + " (" + response.status + ")");
  const bytes = new Uint8Array(await response.arrayBuffer());
  if (expected && bytes.length !== expected) throw Error("Unexpected size for " + name);
  return bytes;
}

async function start() {
  const baseline = self.jepaOpponent === "baseline";
  const model = requestModel === "nnue-minnow" ? "../minnow/NNUEminnow.nnue" :
    requestModel === "nnue-guppy" ? "../minnow/NNUEguppy.nnue" : guppy ? "../minnow/JEPAguppy.nnue" : minnow ? "../minnow/JEPAminnow.nnue" : compact384
    ? (["benchmark384","benchmark"].includes(requestModel) ? "Benchmark-384.nnue" : "JEPAfish-384.nnue")
    : (baseline ? "hq-baseline.nnue" : "JEPAfish-v1.nnue");
  const wasm = minnow ? "../minnow/JEPAminnow.wasm?opening=1" : compact384 ? "JEPAfish-384.wasm" : baseline ? "../engine/JEPAfish-v1.wasm" : "JEPAfish-v1.wasm";
  const [module, net, pred] = await Promise.all([
    loadFile(wasm),
    loadFile(model, minnow ? 37812 : compact384 ? 604452 : 805924),

      minnow || baseline || compact384 ? null : loadFile(model + ".pred", 793344),
  ]);
  const { instance } = await WebAssembly.instantiate(module, { wasi_snapshot_preview1: wasi });
  engine = instance.exports;
  engine._initialize();
  const addr = engine.setup(Number(!pred));
  const memory = new Uint8Array(engine.memory.buffer);
  memory.set(net, addr);
  if (pred) memory.set(pred, engine.predictors());
}

function validFen(fen) {
  if (typeof fen !== "string" || fen.length > 128 || /[\r\n]/.test(fen)) return false;
  const parts = fen.split(" ");
  if (parts.length !== 6) return false;
  const [placement, turn, castles, ep, half, full] = parts;
  const ranks = placement.split("/");
  if (ranks.length !== 8 || !/^[wb]$/.test(turn) || !castles ||
      !/^(?:-|K?Q?k?q?)$/.test(castles) || !/^(?:-|[a-h][36])$/.test(ep) ||
      !/^\d{1,3}$/.test(half) || !/^[1-9]\d{0,3}$/.test(full)) return false;
  if (ranks.some(rank => !/^[pnbrqkPNBRQK1-8]+$/.test(rank) || /\d\d/.test(rank) ||
      rank.replace(/\d/g, n => ".".repeat(Number(n))).length !== 8)) return false;
  const squares = placement.replaceAll("/", "").replace(/\d/g, n => ".".repeat(Number(n)));
  if (/[pP]/.test(ranks[0] + ranks[7]) ||
      (squares.match(/[A-Z]/g) || []).length > 16 ||
      (squares.match(/[a-z]/g) || []).length > 16) return false;
  for (const piece of "Kk") if (squares.split(piece).length !== 2) return false;
  for (const piece of "Pp") if (squares.split(piece).length > 9) return false;
  for (const [flag, king, rook, square] of [["K",60,"R",63],["Q",60,"R",56],["k",4,"r",7],["q",4,"r",0]]) {
    if (castles.includes(flag) && (squares[square] !== rook || squares[king] !== (king === 4 ? "k" : "K"))) return false;
  }
  if (ep !== "-") {
    const white = turn === "w";
    const index = (8 - Number(ep[1])) * 8 + ep.charCodeAt(0) - 97;
    if (ep[1] !== (white ? "6" : "3") || squares[index] !== "." ||
        squares[index + (white ? 8 : -8)] !== (white ? "p" : "P")) return false;
  }
  return true;
}

function validateRequest({ fen = "", moves = [], ms = 500, nodes = 0 }) {
  if (fen !== "" && !validFen(fen)) throw Error("Invalid position.");
  if (!Array.isArray(moves) || moves.length > 2500 ||
      moves.some(m => typeof m !== "string" || !/^[a-h][1-8][a-h][1-8][qrbn]?$/.test(m))) {
    throw Error("Invalid move list.");
  }
  if (!Number.isFinite(ms) || !Number.isInteger(nodes) || nodes < 0 || nodes > 1000000) {
    throw Error("Invalid search limit.");
  }
  return { fen, moves, ms: Math.max(20, Math.min(10000, Math.round(ms))), nodes };
}

// UCI scores have the point of view of the engine about to play.
function parseInfo(summary) {
  const fields = summary.split(/\s+/);
  const number = key => fields.includes(key) ? Number(fields[fields.indexOf(key) + 1]) : null;
  return {
    depth: number("depth"), seldepth: number("seldepth"), nodes: number("nodes"),
    nps: number("nps"), timeMs: number("time"), score: number("cp"), mate: number("mate"),
    pv: fields.includes("pv") ? fields.slice(fields.indexOf("pv") + 1) : [],
  };
}

// Watch and challenges opt in at the start of a game. Never perturb evaluations or replays.
function exhibitionSeed(data) {
  return data.type === "go" && data.moves?.length < 6 &&
    Number.isInteger(data.openingSeed) && data.openingSeed > 0 && data.openingSeed <= 0x7fffffff
    ? data.openingSeed : 0;
}

// Operation numbers match Request in engine/web.cpp.
const PLAY = 0, EVALUATE = 1, OCCLUSION = 2, CONTROL = 3;
function run(operation, ms, nodes, seed=0) {
  output = "";
  const error = engine.think(ms, nodes, operation, seed);
  if (error) throw Error(["", "Illegal position.", "Illegal move in history.",
    "Move history does not match the position.", "The game is already over.",
    "Forecast diagnostics require JEPAfish."][error]);
  if (operation === EVALUATE || operation === OCCLUSION) return JSON.parse(output);
  const lines = output.trim().split(/\r?\n/);
  const summary = lines.findLast(line => line.startsWith("info depth "));
  const telemetry = lines.find(line => line.startsWith("info string jepa "));
  const move = lines.find(line => line.startsWith("bestmove "))?.split(" ")[1];
  if (!summary || (!minnow && !telemetry) || !move || move === "0000") throw Error("No legal search result.");
  return { move, info: {
    ...(minnow ? {mode:"minnow"} : JSON.parse(telemetry.slice("info string jepa ".length))),
    ...parseInfo(summary),
  }};
}

function search(data) {
  const { fen, moves, ms, nodes } = validateRequest(data);
  const bytes = encode.encode(fen + "\n" + moves.join(" ") + "\0");
  if (bytes.length > 16384) throw Error("Position is too long.");
  new Uint8Array(engine.memory.buffer).set(bytes, engine.inputBuffer());
  if (data.type === "evaluate") return { type: "evaluation", info: run(EVALUATE, ms, nodes) };
  if (data.type === "explain") {
    const report = run(OCCLUSION, 0, 0);
    if (compact384 || minnow) {
      return { type: "explanation", model: requestModel, ...report, fen: fen || report.fen };
    }
    // Each call replays the same input buffer. A fixed budget isolates the
    // forecast correction without changing the evaluator or using the clock.
    const budget = 8000;
    return {
      type: "explanation", ...report, fen: fen || report.fen, nodes: budget,
      withForecast: run(PLAY, 0, budget),
      withoutForecast: run(CONTROL, 0, budget),
    };
  }
  const varyMini = data.challenge === true && (guppy || requestModel === "minnow");
  const seed = !minnow || varyMini ? exhibitionSeed(data) : 0;
  const result=run(PLAY, ms, nodes, seed);
  if (seed) result.info.openingVariation=true;
  return {type:"bestmove", ...result};
}

const ready = start();
ready.then(() => self.postMessage({ type: "ready" }),
  error => self.postMessage({ type: "error", message: error.message }));
self.onmessage = async ({ data }) => {
  if (!["go", "evaluate", "explain"].includes(data?.type)) return;
  try {
    await ready;
    const { type, ...result } = search(data);
    self.postMessage({ type, id: data.id, ...result });
  } catch (error) {
    self.postMessage({ type: "error", id: data.id, message: error.message });
  }
};
