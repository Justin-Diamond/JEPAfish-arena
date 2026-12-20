import { Chess } from "chess.js";

export function horizonReason(fen) {
  const board = new Chess(fen);
  if (board.inCheck()) return "In check";
  const moves = board.moves({ verbose: true });
  if (moves.some((m) => m.promotion)) return "Promotion available";
  const n = moves.filter((m) => m.captured).length;
  return n === 0 ? "No captures" : n === 1 ? "1 capture" : n + " captures";
}

// Reconstruct entirely from the engine's root. No later game moves are inputs.
function play(fen, moves, uci) {
  if (!moves.length) return [];
  try {
    const board = new Chess(fen);
    const frames = [{ fen }];
    for (const token of moves) {
      if (!token || token === "--" || board.isGameOver()) return [];
      const move = uci
        ? board.move({
            from: token.slice(0, 2),
            to: token.slice(2, 4),
            promotion: token[4],
          })
        : board.move(token, { strict: true });
      if (uci && token !== move.lan) return [];
      frames.push({ fen: move.after, move });
    }
    return frames;
  } catch {
    return [];
  }
}

// Use only the search result. A malformed PV must never turn into a plausible
// but unrelated board. After a live move the main board already includes it.
export function principalFrames(fen, result, played = false) {
  if (!fen || !result?.move || !Array.isArray(result.info?.pv)) return [];
  const line = result.info.pv;
  if (line.length && line[0] !== result.move) return [];
  if (played && result.after !== fen) return [];
  if (!played && result.before !== fen) return [];
  const moves = played ? line.slice(1) : line.length ? line : [result.move];
  return play(fen, moves, true);
}

export function searchLine(fen, pv) {
  if (typeof pv !== "string" || !fen) return [];
  const moves = pv
    .replace(/\d+\.(?:\.\.)?/g, " ")
    .trim()
    .split(/\s+/);
  return play(fen, moves, false);
}

export function projectedLine(fen, report, data, chosen = false) {
  if (
    !fen ||
    !report?.forecast ||
    data?.fen !== fen ||
    data.ply !== report.ply ||
    ![2, 4, 6, 8].includes(data.horizon) ||
    report.horizon !== data.horizon ||
    !Array.isArray(data.moves) ||
    data.moves.length !== data.horizon
  )
    return [];
  if (chosen) {
    if (
      !["guided", "foresight"].includes(report.mode) ||
      !data.candidate ||
      !Number.isSafeInteger(data.expectedCp) ||
      !Number.isSafeInteger(data.deltaCp) ||
      searchLine(fen, report.pv)[1]?.move.lan !== data.candidate
    )
      return [];
    return play(fen, [data.candidate, ...data.moves], true);
  }
  if (data.candidate != null) return [];
  return play(fen, data.moves, true);
}

export function projectionNote(frames, data) {
  const start = frames[data.candidate ? 1 : 0];
  const same = start.fen.split(" ")[0] === frames.at(-1).fen.split(" ")[0];
  if (same) return "The line returns to the same piece placement.";
  if (data.mse >= data.copyMse)
    return "The starting board fits at least as closely.";
  return "The endpoint fits the forecast better than the starting board.";
}
