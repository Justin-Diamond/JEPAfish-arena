import { Chess } from "chess.js";
import { moveFromUci, previewMoves, whiteScore } from "./play-game.js";

// Held-out boards from bench/move_quality.json. Only the input FENs ship with
// the Arena. Recompute both search lines in the browser for each visit.
export const paperStudies = new Map([
  [
    "H1800",
    "r2qkbnr/2p2ppp/p2pb3/2p1p3/4P3/2NP1N1P/PPP2PP1/R1BQ1RK1 b kq - 1 8",
  ],
  [
    "H1184",
    "r1b2rk1/pp3ppp/1q1bpn2/3p4/1P3B2/2PB2P1/P3QP1P/RN2R1K1 w - - 1 15",
  ],
]);

const pieceNames = {
  P: "pawn",
  R: "rook",
  N: "knight",
  B: "bishop",
  Q: "queen",
  K: "king",
};
export const signedCp = (n) =>
  Number.isFinite(n)
    ? (n > 0 ? "+" : n < 0 ? "−" : "") + Math.abs(n) + " cp"
    : "—";

export function squareOrder(flip) {
  const squares = Array.from(
    { length: 64 },
    (_, k) => "abcdefgh"[k % 8] + (8 - (k >> 3)),
  );
  return flip ? squares.reverse() : squares;
}

export function rankPieces(pieces, metric) {
  return pieces
    .map((p) => {
      const type = p.piece.toUpperCase();
      const white = p.piece === type;
      return {
        ...p,
        icon: (white ? "w" : "b") + type,
        name: (white ? "White " : "Black ") + pieceNames[type],
      };
    })
    .sort(
      (a, b) =>
        Math.abs(b[metric]) - Math.abs(a[metric]) ||
        a.square.localeCompare(b.square),
    );
}

export function comparisonLines(data) {
  const { fen } = data;
  const side = fen.split(" ")[1];
  function line({ move, info }) {
    return {
      move: moveFromUci(new Chess(fen), move).san,
      pv: previewMoves(fen, info.pv) + (info.pv?.length > 8 ? " …" : ""),
      score: whiteScore(info, side),
      depth: info.depth,
      nodes: info.nodes,
      // Unlike the search score, both values already use White's perspective.
      bias: info.forecastBiasCp,
      delta: info.forecastDeltaCp,
    };
  }
  return { on: line(data.withForecast), off: line(data.withoutForecast) };
}
