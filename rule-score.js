import { Chess } from "chess.js";

// See pieceValue and pieceSquare in engine/nnue.hpp. Only the king's
// placement changes with phase. Count all pieces on the board, including kings.
const value = { p: 100, n: 320, b: 330, r: 500, q: 900, k: 0 };

function bonus(type, square, white, endgame) {
  const file = square.charCodeAt(0) - 97;
  const rank = white ? Number(square[1]) - 1 : 8 - Number(square[1]);
  const center = 14 - Math.abs(2 * file - 7) - Math.abs(2 * rank - 7);
  switch (type) {
    case "p":
      return 2 * rank * rank + center;
    case "n":
      return 5 * center;
    case "b":
      return 2 * center;
    case "r":
      return rank === 6 ? 20 : 0;
    case "k":
      return (endgame ? 4 : -3) * center;
    default:
      return 0; // Queens have no placement bonus.
  }
}

/** White-oriented centipawns before the 50/50 blend with the neural value. */
export function ruleScore(fen) {
  const board = new Chess(fen).board().flat().filter(Boolean);
  const endgame = board.length < 14;
  let material = 0,
    placement = 0;
  const pieces = board.map(({ square, color, type }) => {
    const white = color === "w";
    const sign = white ? 1 : -1;
    const base = sign * value[type] || 0;
    const extra = sign * bonus(type, square, white, endgame) || 0;
    material += base;
    placement += extra;
    return {
      square,
      piece: white ? type.toUpperCase() : type,
      material: base,
      placement: extra,
    };
  });
  return { material, placement, total: material + placement, endgame, pieces };
}
