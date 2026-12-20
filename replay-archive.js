// OpenBench used the short name JEPAfish for two different checkpoints.
// Keep the source PGN intact. Resolve the two sides by match, then use the
// original color tags so the same names appear in the filters and the replay.
export function archivedName(name) {
  if (name === "JEPAfish" || name === "JEPAfish (supplement)")
    return "Classic JEPAfish";
  if (name === "Benchmark NNUE" || name === "Benchmark NNUE (supplement)")
    return "Classic Benchmark NNUE";
  return name;
}

export function archiveEntry(raw, source, match) {
  const fallback = (name) =>
    source === "arena384" && name === "JEPAfish"
      ? "JEPAfish 384 (1M)"
      : archivedName(name);
  const dev = match?.dev ?? fallback(raw.dev);
  const base = match?.base ?? fallback(raw.base);
  const test = {
    ...raw,
    dev,
    base,
    max_games: raw.max_games ?? raw.games,
    scope: match ? "tournament" : raw.scope,
  };
  const resolve = (name) =>
    name === raw.dev ? dev : name === raw.base ? base : fallback(name);
  return { test, source, resolve };
}

export function gameNames(pgn, entry) {
  const headers = new Map(
    Array.from(pgn.matchAll(/^\[(White|Black) "([^"]+)"\]/gm), ([, k, v]) => [
      k,
      v,
    ]),
  );
  const names = ["White", "Black"].map((key) => headers.get(key));
  if (names.includes(undefined)) throw Error("Missing replay player");
  return names.map(entry?.resolve ?? archivedName);
}

// A pilot can become a rated match without moving its compressed batches.
// IDs in the verified field control admission, independent of storage location.
export function arenaCatalogue(original, supplement, pool, pilots, matches) {
  const rated = matches && new Map(matches.map((m) => [m.id, m]));
  const entries = new Map();
  function add(raw, source, games) {
    if (entries.has(raw.id)) return;
    const match = rated?.get(raw.id);
    const entry = archiveEntry(raw, source, match);
    entry.rated = rated
      ? Boolean(match)
      : source !== "arena384" || raw.scope === "tournament";
    entry.games = games;
    entries.set(raw.id, entry);
  }
  for (const t of original) add(t, "official");
  for (const t of supplement) add(t, "supplement");
  for (const { test, games } of [...pool, ...pilots])
    add(test, "arena384", games);
  // Publication can trail a completed match by several minutes. Include its
  // pairing in the picker without fabricating a single replay row.
  for (const m of matches ?? []) {
    if (entries.has(m.id)) continue;
    add(
      {
        id: m.id,
        dev: m.dev,
        base: m.base,
        games: m.games,
        wins: m.w,
        draws: m.d,
        losses: m.l,
        finished: true,
        pending: true,
      },
      "arena384",
    );
  }
  const tests = Array.from(entries.values())
    .filter((e) => e.rated)
    .map((e) => e.test)
    .sort((a, b) => b.id - a.id);
  return { entries, tests };
}

export function gameListing(entries, games) {
  return games.map((game) => {
    const entry = entries.get(game.testId);
    if (!entry) throw Error("Missing replay match");
    return { ...game, names: game.names.map(entry.resolve) };
  });
}
