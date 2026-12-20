import { Chess } from "chess.js";
import { fishWorker } from "./active384.js";

// Watch uses the 512-activation, four-concept supervised control. The
// archived 384 benchmark has a different checkpoint and aspiration policy.
export function playWorkers(fishSide, watch) {
  const sources = { [fishSide]: fishWorker };
  if (watch)
    sources[fishSide === "w" ? "b" : "w"] = "opponents/worker.js?engine=baseline";
  return sources;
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

// In a human game 'side' is the human's color. In an exhibition it is JEPAfish's.
export function playerNames(side, opponent) {
  const first = opponent ? "JEPAfish" : "You";
  const second = opponent || "JEPAfish";
  return side === "w" ? { w: first, b: second } : { w: second, b: first };
}

// Keep the complete line so the browser and the worker agree on repetition.
export function buildGame(moves, color, opponent) {
  const board = new Chess();
  const players = playerNames(color, opponent);
  board.setHeader(
    "Event",
    opponent ? "JEPAfish Arena - Unranked exhibition" : "Play JEPAfish",
  );
  board.setHeader("White", players.w);
  board.setHeader("Black", players.b);
  const history = moves.map((uci) => moveFromUci(board, uci));
  const result = board.isCheckmate()
    ? board.turn() === "w"
      ? "0-1"
      : "1-0"
    : board.isDraw()
      ? "1/2-1/2"
      : "*";
  board.setHeader("Result", result);
  return { board, history, result };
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
  const sign = side === "w" ? 1 : -1;
  if (Number.isFinite(info?.mate))
    return (sign * info.mate < 0 ? "−M" : "M") + Math.abs(info.mate);
  if (!Number.isFinite(info?.score)) return "—";
  const value = (sign * info.score) / 100;
  return (value > 0 ? "+" : "") + value.toFixed(2);
}
