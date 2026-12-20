export const forecastKey = "jepafish.searchForecast";

export function forecastView() {
  try {
    const saved = localStorage.getItem(forecastKey);
    if (["expanded", "minimized-expanded", "minimized-compact"].includes(saved))
      return saved;
  } catch {
    // The preview still works in memory when local preferences are disabled.
  }
  return "compact";
}

export function nextView(view, action) {
  if (action === "resize") return view === "expanded" ? "compact" : "expanded";
  return view.startsWith("minimized-") ? view.slice(10) : "minimized-" + view;
}

// Fullmove numbers in a FEN increase only after Black moves.
export function rootPly(fen) {
  const [, turn, , , , number] = fen.split(" ");
  return 2 * (Number(number) - 1) + Number(turn === "b");
}

export function previewMove(root, offset, san) {
  const ply = root + offset;
  const move = Math.floor(ply / 2) + 1;
  if (ply % 2) return offset === 0 ? move + "… " + san : san;
  return move + ". " + san;
}

// The caller owns both workers. Each preview gets a fresh request ID even
// when only the comparison changed and the selected board stayed the same.
export function readPreview(pool, position, id, compare, receive) {
  const result = { position, compare };
  let active = true;
  const stops = [];
  for (const index of compare ? [0, 1] : [0]) {
    const worker = pool[index];
    const key = index === 0 ? "info" : "baseline";
    function fail() {
      if (!active) return;
      result[index === 0 ? "error" : "baseError"] = true;
      receive({ ...result });
    }
    if (!worker) {
      fail();
      continue;
    }
    function message({ data }) {
      if (!active || data.id !== id) return;
      if (data.type === "error") return fail();
      if (data.type !== "evaluation") return;
      result[key] = data.info;
      receive({ ...result });
    }
    worker.addEventListener("message", message);
    worker.addEventListener("error", fail);
    worker.postMessage({ type: "evaluate", id, fen: position });
    stops.push(() => {
      worker.removeEventListener("message", message);
      worker.removeEventListener("error", fail);
    });
  }
  return () => {
    active = false;
    stops.forEach((stop) => stop());
  };
}
