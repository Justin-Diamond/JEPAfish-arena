// The archive stores signed pawns and mate distances from White's perspective.
// A plotted mate touches the chart edge. Its label keeps the actual distance.
export function searchValue(report, mateEdge) {
  if (Number.isFinite(report?.mate)) {
    return mateEdge == null ? null : (report.mate < 0 ? -mateEdge : mateEdge);
  }
  const value = typeof report === "number" ? report : report?.eval;
  return Number.isFinite(value) ? value : null;
}

export function formatSearch(report) {
  const mate = report?.mate;
  if (Number.isFinite(mate)) return (mate < 0 ? "−M" : "M") + Math.abs(mate);
  const value = searchValue(report);
  if (value == null) return "—";
  if (Math.abs(value) < 0.005) return "0.00";
  return (value > 0 ? "+" : "") + value.toFixed(2);
}

// Browser workers give centipawns and mate distances for the player to move.
export function whiteSearch(info, side) {
  const sign = side === "b" ? -1 : 1;
  return {
    eval: Number.isFinite(info?.score) ? sign * info.score / 100 : null,
    mate: Number.isFinite(info?.mate) ? sign * info.mate : null,
  };
}

// Keep search telemetry and the readable principal variation alongside the
// normalized White score. The worker's raw UCI line is still used for replay.
export function liveReport(entry) {
  return {
    ...entry.info, ply: entry.ply - 1, pv: entry.pv,
    ...whiteSearch(entry.info, entry.side),
  };
}

export function liveSearchHistory(reports, moveCount) {
  const points = Array.from({ length: moveCount + 1 }, () => [null, null]);
  for (const entry of reports) {
    const ply = entry.ply - 1;
    if (!points[ply]) continue;
    points[ply][entry.side === "b" ? 1 : 0] = liveReport(entry);
  }
  // Score the board before the move and carry each report, including its
  // original ply, until the next report from that player. A gap stays a gap.
  for (let i = 1; i < points.length; i++) {
    for (let j = 0; j < 2; j++) points[i][j] ??= points[i - 1][j];
  }
  return points;
}
