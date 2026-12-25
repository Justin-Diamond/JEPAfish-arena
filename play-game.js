import { Chess } from "chess.js";
import { challengeEngines, resolveOpponent } from "./browser-engines.js";
import { formatSearch, whiteSearch } from "./search-score.js";

// Start only the selected workers, with independent transposition tables.
export function playWorkers(engineSide, watch, opponent=resolveOpponent(null,watch), challenger=resolveOpponent()) {
  if (!watch) return { [engineSide]: opponent.path };
  return { [engineSide]: challenger.path, [engineSide === "w" ? "b" : "w"]: opponent.path };
}

export function moveFromUci(board, uci) {
  if (typeof uci !== "string" || !/^[a-h][1-8][a-h][1-8][qrbn]?$/.test(uci))
    throw Error("The engine returned an invalid move.");
  const move = board.move({
    from: uci.slice(0, 2),
    to: uci.slice(2, 4),
    promotion: uci[4],
  });
  if (move.lan !== uci) throw Error("The engine returned an illegal move.");
  return move;
}

// The worker varies close root choices for three turns per side. Count plies
// from 1, the same way the move list and replay reports number them.
export function allowsOpeningVariation(watch, engineId, ply) {
  return (watch || challengeEngines.some(p => p.id === engineId)) && ply >= 1 && ply <= 6;
}

export function openingSeed(watch, engineId, ply, random = Math.random) {
  return allowsOpeningVariation(watch, engineId, ply) ? 1 + Math.floor(random() * 0x7fffffff) : 0;
}

// Only draw a color when a random challenge actually starts.
export function challengeColor(choice, random = Math.random) {
  if (choice === "w" || choice === "b") return choice;
  return random() < 0.5 ? "w" : "b";
}

// The worker always owns the complete game. A separate cursor only reads
// immutable move snapshots and the searches rooted at or before that board.
export function reviewPosition(board, history, reports, pending, cursor) {
  const ply = cursor == null ? history.length : Math.max(0, Math.min(cursor, history.length));
  const reviewing = ply < history.length;
  const move = history[ply - 1];
  const fen = reviewing ? history[ply].before : board.fen();
  const last = { w:null, b:null };
  let played = null;
  for (const report of reports) {
    // A move numbered n was evaluated at position n − 1.
    if (report.ply > ply + 1) break;
    last[report.side] = report;
    if (report.ply === ply) played = report;
  }
  const turn = fen.split(" ")[1];
  const next = reviewing ? last[turn] : pending;
  return { ply, reviewing, move, fen, turn, last, played,
    next: next?.ply === ply + 1 ? next : null };
}

// 'side' denotes the human in Challenge or the first engine in Watch.
export function playerNames(side, opponent, challenger="JEPAfish") {
  const first = opponent ? challenger : "You";
  const second = opponent || challenger;
  return side === "w" ? { w: first, b: second } : { w: second, b: first };
}

// Keep the complete line so the browser and the worker agree on repetition.
export function buildGame(moves, color, opponent, challenger="JEPAfish", resigned=false, varied=false) {
  const board = new Chess();
  const players = playerNames(color, opponent, challenger);
  board.setHeader(
    "Event",
    opponent ? "JEPAfish Arena - Unranked exhibition" : "Play " + challenger,
  );
  if (opponent || varied) board.setHeader("OpeningVariation", "Engine selection, plies 1-6");
  board.setHeader("White", players.w);
  board.setHeader("Black", players.b);
  const history = moves.map((uci) => moveFromUci(board, uci));
  // A human can resign on either turn. Keep the actual position and move list.
  if (resigned && (opponent || board.isGameOver())) throw Error("Cannot resign this game.");
  const loser = resigned ? color : board.isCheckmate() ? board.turn() : null;
  const result = loser === "w" ? "0-1" : loser === "b" ? "1-0" : board.isDraw() ? "1/2-1/2" : "*";
  const end = resigned ? (color === "w" ? "Black" : "White") + " wins by resignation" : outcome(board);
  board.setHeader("Result", result);
  if (resigned) board.setHeader("Termination", end);
  return { board, history, result, end };
}

// A reported line starts from the engine's own root, before its chosen move.
export function previewMoves(fen, line) {
  if (!Array.isArray(line)) return "";
  const board = new Chess(fen);
  const parts = [];
  for (const uci of line.slice(0, 8)) {
    try {
      const prefix =
        board.turn() === "w"
          ? board.moveNumber() + ". "
          : parts.length
            ? ""
            : board.moveNumber() + "... ";
      parts.push(prefix + moveFromUci(board, uci).san);
    } catch {
      break;
    }
  }
  return parts.join(" ");
}

export function outcome(board) {
  if (board.isCheckmate())
    return (board.turn() === "w" ? "Black" : "White") + " wins by checkmate";
  if (board.isStalemate()) return "Draw by stalemate";
  if (board.isThreefoldRepetition()) return "Draw by threefold repetition";
  if (board.isInsufficientMaterial()) return "Draw by insufficient material";
  if (board.isDrawByFiftyMoves()) return "Draw by the fifty-move rule";
  return null;
}

export function legalDestinations(board, from) {
  const options = new Map();
  for (const move of from ? board.moves({ square: from, verbose: true }) : []) {
    if (!options.has(move.to)) options.set(move.to, []);
    options.get(move.to).push(move);
  }
  return options;
}

export function whiteScore(info, side) {
  return formatSearch(whiteSearch(info, side));
}
