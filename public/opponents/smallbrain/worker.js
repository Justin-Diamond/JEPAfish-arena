// SPDX-License-Identifier: GPL-3.0-only
// Smallbrain 7 browser adapter by JEPAfish Arena, December 2026.
// See index.html for source, weights, notices and build instructions.
"use strict";
let Chess, engine;
let output = "";
const movePattern = /^[a-h][1-8][a-h][1-8][qrbn]?$/;
const startFen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
let history = [], board;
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
  proc_exit(code) { throw Error("Smallbrain stopped with code " + code); },
};

async function loadFile(name, expected) {
  const response = await fetch(new URL(name, self.location.href));
  if (!response.ok) throw Error("Could not load " + name + " (" + response.status + ")");
  const bytes = new Uint8Array(await response.arrayBuffer());
  if (expected && bytes.length !== expected) throw Error("Unexpected size for " + name);
  return bytes;
}

async function start() {
  const [module, net, chess] = await Promise.all([
    loadFile("smallbrain.wasm"),
    loadFile("nn-dfb6dafd17fab88-380.nnue", 789508),
    import("./chess.mjs"),
  ]);
  Chess = chess.Chess;
  const { instance } = await WebAssembly.instantiate(module, { wasi_snapshot_preview1: wasi });
  engine = instance.exports;
  engine._initialize();
  new Uint8Array(engine.memory.buffer).set(net, engine.weights());
  engine.setup();
}

// chess.js checks FEN syntax. Smallbrain also expects a possible position,
// including castling pieces and a safe king for the side that just moved.
function customBoard(fen) {
  const custom = new Chess(fen);
  const pieces = custom.board().flat().filter(Boolean);
  const previous = custom.turn() === "w" ? "b" : "w";
  const king = pieces.find(p => p.type === "k" && p.color === previous);
  if (!king || custom.isAttacked(king.square, custom.turn())) throw Error("Illegal position.");
  for (const color of ["w", "b"]) {
    const side = pieces.filter(p => p.color === color);
    if (side.length > 16 || side.filter(p => p.type === "p").length > 8) throw Error("Illegal material.");
    const rank = color === "w" ? 1 : 8;
    const has = (file, type) => side.some(p => p.square === file + rank && p.type === type);
    const rights = custom.getCastlingRights(color);
    if ((rights.k && !has("h", "r")) || (rights.q && !has("a", "r")) ||
        ((rights.k || rights.q) && !has("e", "k"))) throw Error("Invalid castling rights.");
  }
  return custom;
}

// The Arena supplies moves from the starting board plus the resulting FEN.
// Preserve repetition history in UCI, and accept custom positions by FEN alone.
function position(fen = "", moves = []) {
  if (typeof fen !== "string" || fen.length > 128 || /[\r\n\0]/.test(fen)) throw Error("Invalid FEN.");
  if (!Array.isArray(moves) || moves.length > 2500 ||
      moves.some(m => typeof m !== "string" || !movePattern.test(m))) {
    throw Error("Invalid move list.");
  }
  if (!moves.length || !history.length || !history.every((move, i) => moves[i] === move)) {
    board = !moves.length && fen ? customBoard(fen) : new Chess();
    history = [];
  }
  for (const uci of moves.slice(history.length)) {
    const move = board.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] });
    history.push(move.lan);
    if (move.lan !== uci) throw Error("Invalid move in history.");
  }
  if (fen && moves.length && board.fen() !== fen) throw Error("Moves do not match this position.");
  if (board.isGameOver()) throw Error("The game is already over.");
  return moves.length ? startFen + "\n" + moves.join(" ") : board.fen() + "\n";
}

// UCI scores have the point of view of the engine about to play.
function parseInfo(summary) {
  const fields = summary.split(/\s+/);
  const number = key => fields.includes(key) ? Number(fields[fields.indexOf(key) + 1]) : null;
  return {
    depth: number("depth"), seldepth: number("seldepth"), nodes: number("nodes"),
    nps: number("nps"), hashfull: number("hashfull"), timeMs: number("time"), score: number("cp"), mate: number("mate"),
    pv: fields.includes("pv") ? fields.slice(fields.indexOf("pv") + 1) : [],
  };
}

// One repeatable draw per position in the first three moves of each side.
// A missing, invalid or expired seed leaves normal play untouched.
function openingDraw(seed, moves) {
  if (!Number.isInteger(seed) || seed < 1 || seed > 0x7fffffff || !moves || moves.length >= 6) return -1;
  let x = (seed + Math.imul(moves.length + 1, 0x9e3779b9)) | 0;
  x = Math.imul(x ^ (x >>> 16), 0x85ebca6b);
  x = Math.imul(x ^ (x >>> 13), 0xc2b2ae35);
  return ((x ^ (x >>> 16)) >>> 0) / 4294967296;
}

function search({fen, moves, ms = 500, nodes = 0, openingSeed}) {
  if (!Number.isFinite(ms) || !Number.isInteger(nodes) || nodes < 0 || nodes > 1000000) {
    throw Error("Invalid search limit.");
  }
  const bytes = encode.encode(position(fen, moves) + "\0");
  if (bytes.length > 16384) throw Error("Position is too long.");
  new Uint8Array(engine.memory.buffer).set(bytes, engine.inputBuffer());
  output = "";
  const draw = openingDraw(openingSeed, moves);
  engine.think(Math.max(20, Math.min(10000, Math.round(ms))), nodes, draw);
  const lines = output.trim().split(/\r?\n/);
  const move = lines.findLast(s => s.startsWith("bestmove "))?.split(" ")[1];
  const summary = lines.findLast(s => s.startsWith("info depth ") && s.includes(" pv " + move));
  if (!move || !summary || !board.moves({verbose:true}).some(m => m.lan === move)) {
    throw Error("Smallbrain returned no completed legal move.");
  }
  const info = {mode:"external", engine:"Smallbrain 7", ...parseInfo(summary)};
  if (draw >= 0) info.openingVariation = true;
  return {type:"bestmove", move, info};
}

const ready = start();
ready.then(() => self.postMessage({ type: "ready" }),
  error => self.postMessage({ type: "error", message: error.message }));
self.onmessage = async ({ data }) => {
  if (data?.type !== "go") return;
  try {
    await ready;
    const { type, ...result } = search(data);
    self.postMessage({ type, id: data.id, ...result });
  } catch (error) {
    self.postMessage({ type: "error", id: data.id, message: error.message });
  }
};
