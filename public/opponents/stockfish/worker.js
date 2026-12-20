// SPDX-License-Identifier: GPL-3.0-or-later
// JEPAfish Arena adapter for the unmodified Stockfish.js 19.0.2 Lite worker.
// See ./index.html for the license, authors, matching sources and embedded net.
"use strict";

const requested = new URL(self.location.href).searchParams.get("elo");
const elo = requested === null ? null : Number(requested);
const movePattern = /^[a-h][1-8][a-h][1-8][qrbn]?$/;
let engine, Chess, active, ready = false;
let history = [], board;
const queue = [];

function fail(message) {
  ready = false;
  engine?.terminate();
  self.postMessage({ type: "error", id: active?.id, message });
  self.close();
}

// chess.js checks FEN syntax. Stockfish also expects a possible position,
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
  return moves.length ? "position startpos moves " + moves.join(" ") : "position fen " + board.fen();
}

function next() {
  while (ready && !active && queue.length) {
    const { id, fen, moves, ms = 500, nodes = 0 } = queue.shift();
    try {
      if (!Number.isFinite(ms) || !Number.isInteger(nodes) || nodes < 0 || nodes > 1000000) {
        throw Error("Invalid search limit.");
      }
      const setup = position(fen, moves);
      active = { id, lines: new Map() };
      engine.postMessage(setup);
      engine.postMessage(nodes ? "go nodes " + nodes : "go movetime " + Math.max(20, Math.min(10000, Math.round(ms))));
    } catch (error) {
      active = null;
      self.postMessage({ type: "error", id, message: error.message });
    }
  }
}

function receive({ data: line }) {
  if (line === "uciok") {
    if (elo !== null) {
      engine.postMessage("setoption name UCI_LimitStrength value true");
      engine.postMessage("setoption name UCI_Elo value " + elo);
      // Skill mode considers at least four lines. Request their scores so the
      // UI can show the chosen move's line even when it wasn't ranked first.
      engine.postMessage("setoption name MultiPV value 4");
    }
    engine.postMessage("ucinewgame");
    engine.postMessage("isready");
  } else if (line === "readyok") {
    ready = true;
    self.postMessage({ type: "ready" });
    next();
  } else if (active && line.startsWith("info depth ") && line.includes(" pv ")) {
    const fields = line.split(/\s+/);
    const number = key => fields.includes(key) ? Number(fields[fields.indexOf(key) + 1]) : null;
    const pv = fields.slice(fields.indexOf("pv") + 1);
    active.stats = { nodes: number("nodes"), timeMs: number("time"), nps: number("nps"), hashfull: number("hashfull") };
    active.lines.set(pv[0], {
      depth: number("depth"), seldepth: number("seldepth"), score: number("cp"), mate: number("mate"), pv,
    });
  } else if (active && line.startsWith("bestmove ")) {
    const move = line.split(/\s+/)[1];
    const chosen = active.lines.get(move) ?? { pv: [], score: null, mate: null, depth: null, seldepth: null };
    if (!movePattern.test(move) || !board.moves({ verbose: true }).some(m => m.lan === move)) {
      return fail("Stockfish returned no legal move.");
    }
    const info = { mode: "external", engine: "Stockfish 19 Lite", elo, ...active.stats, ...chosen };
    self.postMessage({ type: "bestmove", id: active.id, move, info });
    active = null;
    next();
  }
}

self.onmessage = ({ data }) => {
  if (data?.type === "go") {
    queue.push(data);
    next();
  }
};

async function start() {
  if (requested !== null && (!/^\d{4}$/.test(requested) || elo < 1320 || elo > 3190)) {
    throw Error("Choose a Stockfish strength from 1,320 to 3,190.");
  }
  ({ Chess } = await import("./chess.mjs"));
  engine = new Worker("./stockfish-19-lite-single.js");
  engine.onerror = () => fail("Could not load Stockfish 19 Lite.");
  engine.onmessage = receive;
  engine.postMessage("uci");
}
start().catch(error => fail(error.message));
