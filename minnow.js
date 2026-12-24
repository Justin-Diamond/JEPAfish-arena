const label = (name) =>
  name === "NNUEminnow" ? "NNUE Minnow Benchmark" : name;

export function withMinnows(field, study) {
  if (
    !field.variants ||
    study.games !== 3500 ||
    study.matches.length !== 35 ||
    study.players.length !== 2 ||
    Object.keys(study.fixed).length !== 17 ||
    !Object.entries(study.fixed).every(([name, rating]) =>
      field.rows.some((row) => row.name === name && (field.replacement ? row.originalEstimate : row.estimate) === rating),
    )
  )
    throw Error("Incompatible Minnow field");
  const matches = study.matches.map((m, i) => ({
    id: "minnow-" + i,
    dev: label(m.player),
    base: label(m.opponent),
    games: 100,
    w: m.w,
    d: m.d,
    l: m.l,
    scorePct: m.score[0],
    tc: study.clock,
    devStats: m.devStats,
    baseStats: m.baseStats,
  }));
  const rows = study.players.map((p, i) => ({
    name: label(p.name),
    counterpart: label(study.players[1 - i].name),
    minnow: true,
    supplemental: true,
    group: i ? "Control" : "Candidate",
    parameters: 9253,
    weightMB: 0.037812,
    mb: 0.179,
    games: 1800,
    source:
      "https://github.com/Justin-Diamond/JEPAfish-arena/tree/main/engine/minnow",
    w: p.w,
    d: p.d,
    l: p.l,
    scorePct: (p.w + p.d / 2) / 18,
    estimate: p.elo[0],
    elo: Math.round(p.elo[0]),
    eloLo: Math.round(p.elo[1]),
    eloHi: Math.round(p.elo[2]),
    ...p.stats,
  }));
  return {
    ...field,
    minnow: study,
    variants: [...field.variants, ...rows],
    variantMatches: [...field.variantMatches, ...matches],
  };
}
