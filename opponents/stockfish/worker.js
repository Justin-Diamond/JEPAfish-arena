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
let multiPV = 1;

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

// One repeatable draw per position in the first three moves of each side.
// A missing, invalid or expired seed leaves normal play untouched.
function openingDraw(seed, moves) {
  if (!Number.isInteger(seed) || seed < 1 || seed > 0x7fffffff || !moves || moves.length >= 6) return -1;
  let x = (seed + Math.imul(moves.length + 1, 0x9e3779b9)) | 0;
  x = Math.imul(x ^ (x >>> 16), 0x85ebca6b);
  x = Math.imul(x ^ (x >>> 13), 0xc2b2ae35);
  return ((x ^ (x >>> 16)) >>> 0) / 4294967296;
}

// For unrestricted play, draw only among exact, same-depth MultiPV scores.
// The primary line has weight 42. Close alternatives have weight 21 minus
// their deficit in centipawns. Never replace a mate or a strength-limited pick.
function selectLine(move) {
  const best = active.lines.get(move) ?? { pv: [], score: null, mate: null, depth: null, seldepth: null };
  if (elo !== null || active.draw < 0 || best !== active.ranked[0] || best.score === null) return best;
  const choices = active.ranked.filter(line => line && line.depth === best.depth && line.score !== null
    && line.score <= best.score && line.score >= best.score - 20);
  const weight = line => line === best ? 42 : 21 + line.score - best.score;
  let draw = active.draw * choices.reduce((sum, line) => sum + weight(line), 0);
  return choices.find(line => (draw -= weight(line)) < 0) ?? best;
}

function next() {
  while (ready && !active && queue.length) {
    const { id, fen, moves, ms = 500, nodes = 0, openingSeed } = queue.shift();
    try {
      if (!Number.isFinite(ms) || !Number.isInteger(nodes) || nodes < 0 || nodes > 1000000) {
        throw Error("Invalid search limit.");
      }
      const setup = position(fen, moves);
      const draw = openingDraw(openingSeed, moves);
      active = { id, draw, lines: new Map(), ranked: [] };
      const count = elo !== null ? 4 : draw >= 0 ? 3 : 1;
      if (count !== multiPV) {
        engine.postMessage("setoption name MultiPV value " + count);
        multiPV = count;
      }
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
      multiPV = 4;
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
    const report = {
      depth: number("depth"), seldepth: number("seldepth"), score: number("cp"), mate: number("mate"), pv,
    };
    active.lines.set(pv[0], report);
    if (elo === null && active.draw >= 0) {
      const rank = number("multipv");
      if (rank === 1) active.ranked = [];
      if (rank && !fields.includes("upperbound") && !fields.includes("lowerbound")) {
        active.ranked[rank - 1] = report;
      }
    }
  } else if (active && line.startsWith("bestmove ")) {
    const winner = line.split(/\s+/)[1];
    const chosen = selectLine(winner);
    const move = chosen.pv[0] ?? winner;
    if (!movePattern.test(move) || !board.moves({ verbose: true }).some(m => m.lan === move)) {
      return fail("Stockfish returned no legal move.");
    }
    const info = { mode: "external", engine: "Stockfish 19 Lite", elo, ...active.stats, ...chosen };
    if (active.draw >= 0) info.openingVariation = true;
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
