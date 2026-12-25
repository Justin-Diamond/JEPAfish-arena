import { arenaName, FISH, rankedStockfish, STOCKFISH_2400 } from "./four-leaderboard.js";
import arena from "./arena-summary.json" with { type: "json" };

export const fieldRoles = {
  "Classical Benchmark": "How well does the rule score play on its own? The research study also compares this engine with a supervised 50/50 blend under the same fixed search window.",
  "Stockfish 19": "This entry measures full-strength Stockfish 19. The Arena ranks its 2,400 setting separately.",
  [STOCKFISH_2400]: "This entry tests how Stockfish’s requested strength of 2,400 translates to tournament play. Its Arena rating comes from the games it played under the selected time control.",
  "Stockfish 16": "An earlier generation of the same engine. Comparing the two unrestricted releases helps show how a short clock can favor different tradeoffs between speed and evaluation.",
  "Smallbrain 7": "A compact NNUE benchmark. At 394,753 parameters, it shows how strong a small incremental evaluator can be when paired with well-tuned search.",
  "Weiss 2": "A classical baseline for what a search engine can achieve with explicit evaluation rules and zero neural weights.",
  "TinyPawn David": "A compact transformer policy. Its direct move predictions provide a useful comparison for the Searchless and Oracle engines.",
  "TinyPawn Goliath": "The larger companion to David. This pair shows how much strength can come from increasing model size while retaining a single move prediction.",
  "ChessDux": "A chess language model that treats moves as a sequence. It tests a different way to choose a move without a search tree.",
  "Lc0 0.32.1": "A comparison with neural policy and value predictions guiding Monte Carlo tree search. These results reflect a CPU-only configuration.",
  "ChessJEPA Difference": "A direct comparison with another JEPA-trained representation. This checkpoint ranks moves by their effect on the representation without searching replies.",
  "LeWM-Chess": "A visual world model trained to anticipate the effect of actions. The tested policy chooses a move directly. Its separate planning variant is outside this comparison.",
  "Koivisto 9": "A bridge between compact evaluators and the strongest engines. Its simple output head reads a richer representation conditioned on king locations.",
  "RubiChess 20240817": "A larger NNUE with king-relative features. It tests whether a much larger evaluator pays off on this short clock.",
  "Reckless 0.9.0": "A strong opponent with explicit attack and defense inputs. It gives context for JEPAfish’s simpler piece-square inputs.",
  "PlentyChess 8": "An engine with explicit threat and pawn-pair inputs. It illustrates another way to incorporate chess knowledge alongside a learned evaluator.",
  "Arasan 26.1": "An independent high-strength opponent using a wide evaluator with nine king-location groups. It broadens the test beyond the Stockfish family.",
  "Berserk 14": "A strong NNUE with a deeper scoring head. It adds another test against opponents that combine features differently from JEPAfish’s linear readout.",
  "Stormphrax 8": "A second strong opponent with a 640-wide transform. It broadens coverage of king-conditioned evaluators alongside PlentyChess.",
};

const stockfish19Eval = "Its feature set includes which pieces attack or defend other pieces. Eight output stacks specialize the score for different amounts of material.";
const specs = {
  "NNUE Guppy Benchmark": ["Labeled NNUE · 12 units per side","This supervised evaluator learns the same score and twelve chess concepts as JEPAguppy from the same 10,000 games. Both use the same search."],
  "JEPAguppy": ["Labeled NNUE · 12 units per side","Like JEPAfish, JEPAguppy learns named chess concepts. All 12 neurons per side are labeled. JEPAminnow uses only latent neurons.","Trained on 10,000 games. Its 1,800 games include 100 against its matched NNUE and 100 against each of 17 external opponents."],
  "JEPAminnow": ["Latent NNUE · 12 units per side","All 12 neurons per side are latent. JEPAminnow trained on 20,000 games with position scores and four-ply feature prediction. Unlike JEPAfish and the playable JEPAguppy, it used no heuristic labels.","The Guppy search uses the 9,253-parameter evaluator. The predictor and target encoder are removed for play."],
  "NNUE Minnow Benchmark": ["Latent NNUE · 12 units per side","The same 9,253-parameter architecture trained on the same 20,000 games with only annotated scores. There are no concept targets or predictive loss.","Uses exactly the same Guppy search as JEPAminnow."],
  "Classical Benchmark": [
    "Material and placement · Alpha-beta",
    "The entire static score comes from the same piece values and square bonuses used in JEPAfish. King placement changes below 14 pieces. There are no neural weights, concept labels or training games.",
    "Alpha-beta checks replies and tactical continuations. From depth four it starts with a fixed ±40 centipawn window around the previous score. A failed bound triggers another search with full bounds.",
  ],
  "Stockfish 19": [
    "NNUE · Alpha-beta",
    stockfish19Eval,
    "There is no Elo cap. Stockfish searches legal continuations and plays its preferred move. The four calibration settings stay outside the standings.",
  ],
  [STOCKFISH_2400]: [
    "NNUE · Alpha-beta · Strength limited",
    stockfish19Eval,
    "The Arena uses the same Stockfish 19 binary and network as the uncapped entry. It enables UCI_LimitStrength and sets UCI_Elo to 2,400 so Stockfish can choose a weaker move.",
  ],
  "Stockfish 16": [
    "NNUE · Alpha-beta",
    "HalfKAv2_hm features describe each piece relative to a king. The input is mirrored to share weights across the board.",
    "There is no Elo cap. The target is 20 ms per move. A 1,536-wide feature transform feeds eight output stacks. The engine updates the representation as pieces move.",
  ],
  "Arasan 26.1": [
    "NNUE · Alpha-beta",
    "The evaluator groups king locations into nine buckets. The bucket selects the feature weights used to encode piece placement.",
    "A 1,792-wide transform feeds eight output stacks. The search uses the neural value to compare continuations.",
  ],
  "Berserk 14": [
    "NNUE · Alpha-beta",
    "Sixteen king buckets condition the representation on king placement. The engine combines two 1,024-wide views.",
    "The final layers reduce 2,048 inputs to 16 activations, then 32 and one position score.",
  ],
  "Koivisto 9": [
    "NNUE · Alpha-beta",
    "Sixteen king buckets feed a 512-wide incremental representation for each perspective.",
    "A single linear output reads both views, giving a score from 1,024 inputs.",
  ],
  "Smallbrain 7": [
    "NNUE · Alpha-beta",
    "A 768 × 512 feature table represents the twelve piece colors and types across 64 squares. Both perspectives reuse the table.",
    "The 1,024-input value head produces a scalar score. This makes Smallbrain a useful comparison at roughly the size of JEPAfish Large.",
  ],
  "TinyPawn David": [
    "Policy transformer · No tree search",
    "Eight transformer blocks with four attention heads and a width of 96 predict a move directly.",
    "David makes one policy pass. More thinking time does not trigger deeper search, and a reported depth would be misleading.",
  ],
  "TinyPawn Goliath": [
    "Policy transformer · No tree search",
    "The larger TinyPawn variant uses 16 transformer blocks, six attention heads and a width of 192.",
    "Goliath predicts a move in one pass. A larger network replaces the extra search work that a tree-based opponent can do with more time.",
  ],
  "PlentyChess 8": [
    "NNUE · Alpha-beta",
    "Threats and pawn pairs supplement king-relative placement features. The engine groups king locations into twelve buckets.",
    "A 640-wide transformation feeds eight output stacks, selected by the position.",
  ],
  "Reckless 0.9.0": [
    "NNUE · Alpha-beta",
    "The network sees attacks and defenses between pieces in addition to their squares. A rook defending a pawn supplies information beyond the two pieces’ locations.",
    "Ten king buckets, a 768-wide transform and eight output stacks make up the neural evaluator. Alpha-beta searches the legal continuations.",
  ],
  "Stormphrax 8": [
    "NNUE · Alpha-beta",
    "The network shares king features and divides king positions into sixteen buckets.",
    "A 640-wide transformation feeds eight output stacks. Scores guide the search through possible continuations.",
  ],
  "RubiChess 20240817": [
    "NNUE · Alpha-beta",
    "HalfKAv2_hm features encode pieces relative to king locations, with horizontal mirroring to share weights.",
    "The network uses a 1,024-wide transform and eight output stacks. The engine updates accumulators incrementally during search.",
  ],
  "Weiss 2": [
    "Classical evaluation · Alpha-beta",
    "Weiss scores material, piece placement, pawn structure, mobility and king safety using explicit evaluation terms. It blends the middlegame and endgame scores according to the material remaining.",
    "Weiss has zero neural weights. Its evaluation contains numerical coefficients and tables. The parameter column counts only neural weights and biases, so those coefficients are excluded. Alpha-beta and tactical search still do substantial work.",
  ],
  "Lc0 0.32.1": [
    "Residual network · Monte Carlo tree search",
    "The Arena uses the bundled 791556 network, with fifteen squeeze-and-excitation residual blocks of width 192. It predicts move preferences, win/draw/loss probabilities and moves remaining.",
    "This run uses CPU DNNL and a short move budget. Its depth and node counts measure a different search process from alpha-beta.",
  ],
  "ChessJEPA Difference": [
    "JEPA · One-ply move policy",
    "Antix5’s Difference model encodes each legal successor. A learned probe estimates each side’s distance to mate. The policy compares those estimates.",
    "The Arena uses update 1,750. The parameter count includes the encoder and probe. The training predictor stays out of the playing policy.",
  ],
  "LeWM-Chess": [
    "Vision transformer · One-pass policy",
    "LeWM-Chess v2 draws the pieces on a 128 × 128 image. A vision transformer and projection layers encode it as 256 numbers. During training, a predictor uses moves to anticipate future representations.",
    "The published policy scores the legal moves in one pass and selects the highest score. It uses 27,678,656 of the checkpoint’s 50,861,761 parameters. The action encoder, predictor and value head stay idle. The policy always finishes its pass, even when that takes longer than the requested move time.",
  ],
  ChessDux: [
    "GPT-style transformer · No tree search",
    "ChessDux models a sequence of chess moves. The Arena adapter restricts its predictions to legal moves.",
    "It picks a continuation directly from the model. It has no alpha-beta evaluator or expanding search tree.",
  ],
};

const pilots = [
  ["Super JEPAfish", 197633, arena.engineBytes, "Super Benchmark NNUE"],
  ["Super Blind JEPAfish", 197633, 1570852],
  ["Searchless JEPAfish", 148033, 1301284, "Searchless Benchmark NNUE"],
  ["Searchless Benchmark NNUE", 148033, 1301284],
  ["Oracle JEPAfish", 198017, 1503780, "Oracle Benchmark NNUE"],
  ["Oracle Benchmark NNUE", 198017, 1503780],
  ["Benchmark NNUE Large", 400921, 2401412],
  ["Four-ply Oracle", 197633, 1499684],
  ["Super JEPAfish (48k)", 197633, 1570852],
  ["Neural JEPAfish (48k)", 197633, 1570852],
  ["Neural JEPAfish (1M)", 197633, 1570852],
  ["Grid CNN 384 named (48k)", 148033, 1337132, "Incremental 384 named (48k)"],
  ["Grid CNN 384 blind (48k)", 148033, 1337132, "Incremental 384 blind (48k)"],
  ["Incremental 384 named (48k)", 148033, 1371428],
  ["Incremental 384 blind (48k)", 148033, 1371428],
];
const counterparts = [
  [FISH, "Benchmark NNUE 384 (1M)"],
  ["Blind JEPAfish", "Blind Benchmark NNUE"],
  ["JEPAfish Large", "Benchmark NNUE Large"],
  ...pilots.filter((x) => x[3]).map((x) => [x[0], x[3]]),
];
// The two 48k match series used different labels for the same blind weights.
const pilotName = (key) =>
  key === "Blind JEPAfish (48k)" ? "Incremental 384 blind (48k)" : key;
export const displayProfile = (key) => arenaName(pilotName(key));
// Preserve existing Stockfish profile links independently of display punctuation.
export const profileKey = (key) =>
  (rankedStockfish(key) ? key : displayProfile(key))
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/-$/, "");
const normalize = (key) =>
  key === "JEPAfish"
    ? FISH
    : key === "Benchmark NNUE"
      ? "Benchmark NNUE 384 (1M)"
      : pilotName(key);
const matchesKey = (key, leg) =>
  normalize(leg.dev) === key || normalize(leg.base) === key;
// These search controls remain replayable from the paper and game archive.
const studyOnly = new Set(["Fixed window", "Blind fixed window", "JEPAfish four-ply correction", "Super Benchmark NNUE"]);
export function recordsFor(key, matches = []) {
  key = normalize(key);
  return matches
    .filter((m) => !studyOnly.has(m.dev) && !studyOnly.has(m.base))
    .map(m=>m.dev==="Benchmark NNUE" ? {...m,dev:"Classic Benchmark NNUE"} :
      m.base==="Benchmark NNUE" ? {...m,base:"Classic Benchmark NNUE"} : m)
    .filter((m) => matchesKey(key, m))
    .map((m) => {
      const dev = normalize(m.dev) === key;
      return {
        id: m.id,
        opponent: displayProfile(normalize(dev ? m.base : m.dev)),
        tc: m.tc ?? "MT=20",
        w: dev ? m.w : m.l,
        d: m.d,
        l: dev ? m.l : m.w,
        games: m.games,
        stats: dev ? m.devStats : m.baseStats,
      };
    });
}
export function pilotRows(profiles = {}) {
  return pilots.map(([name, parameters, bytes]) => {
    const legs = recordsFor(name, profiles?.matches);
    const sum = (k) => legs.reduce((a, m) => a + m[k], 0);
    const avg = (k) => {
      const measured = legs.filter(
        (m) => Number.isFinite(m.stats?.[k]) && m.stats.moves > 0,
      );
      const count = measured.reduce((a, m) => a + m.stats.moves, 0);
      return count
        ? measured.reduce((a, m) => a + m.stats[k] * m.stats.moves, 0) / count
        : null;
    };
    const games = sum("games"),
      w = sum("w"),
      d = sum("d");
    return {
      name,
      parameters,
      mb: bytes / 1e6,
      games,
      w,
      d,
      l: sum("l"),
      scorePct: games ? ((w + d * 0.5) / games) * 100 : null,
      pilot: true,
      ms: avg("ms"),
      nodes: avg("nodes"),
      depth: avg("depth"),
      phase: profiles?.states?.[name] ?? (games ? "Trained" : "Pending"),
    };
  });
}

export function describeEngine(key) {
  const name = pilotName(key);
  if (specs[key]) {
    const [architecture, description, play] = specs[key];
    return { architecture, description, play };
  }
  const pair = counterparts.find((p) => p.includes(name));
  const peer = pair?.find((n) => n !== name);
  const classic = name.startsWith("Classic"),
    blind = /blind/i.test(name),
    large = name.endsWith("Large");
  const cnn = name.startsWith("Grid CNN"),
    small = name.includes("(48k)");
  const supervised = name.includes("Benchmark");
  const direct = name.startsWith("Searchless");
  const oracle = name.startsWith("Oracle ") || name === "Four-ply Oracle";
  const width = large ? 1040 : classic ? 512 : 384;
  const task = name === "Super Benchmark NNUE"
    ? "The same 148,033 evaluator parameters, 12 concept labels per side and annotated scores as JEPAfish were trained on the same million games. There is no predictive task."
    : supervised
    ? "The encoder learns annotated position values without a JEPA objective."
    : "During training a masked representation predicts the embedding four plies later. A moving average of the encoder supplies the target. The encoder also learns annotated position values.";
  const architecture = cnn
    ? "Spatial CNN"
    : supervised
      ? "Supervised NNUE"
      : "JEPA-trained NNUE";
  const concepts = blind
    ? "No concept labels"
    : classic
      ? "4 concepts per side"
      : "12 concepts per side";
  const encoding = cnn
    ? "Two spatial convolutions and a 1 × 1 layer process twelve piece planes, then project 368 features to 384 activations."
    : "Each perspective uses " +
      width / 2 +
      " activations. They share one piece-square table, and a value head reads both views.";
  const description = encoding + " " + task +
    (blind ? " Latent models learn without named concept targets. They retain the material and placement rules." : "");
  let play =
    "Iterative deepening and alpha-beta search select the move. The evaluator averages the neural value and a material and piece-placement score. No live prediction runs.";
  let live = "Training only";
  if (name === "Classic Benchmark NNUE")
    play = "Alpha-beta uses full score bounds at each new depth. The neural head predicts a value and four concepts per side. This four-label competitor belongs to the original archive. The current benchmark matches all 12 labels per side.";
  if (supervised) live = "No JEPA";
  if (direct)
    play =
      "Every legal move gets one score from its resulting board, averaging the neural value and material and placement rules. The highest score wins. There are no reply checks, tactical extensions or forecasts.";
  if (oracle) {
    const single = name === "Four-ply Oracle";
    play = single
      ? "For each legal move, forecast the embedding four plies after that move. Average its neural value with the immediate board’s material and placement score. No replies are searched."
      : "For each legal move, predict six representations at 2, 4, 6, 8, 10 and 12 plies beyond the candidate. Average their neural values, then blend equally with the candidate’s material and placement score. The engine never generates a reply.";
    if (supervised)
      play +=
        " This historical comparison also changed predictor initialization. Only the JEPA side started with a pretrained predictor.";
    else
      live = single
        ? "One forecast per candidate"
        : "Six forecasts per candidate";
  }
  const neuralOnly = name === "Neural JEPAfish (48k)" || name === "Neural JEPAfish (1M)";
  if (name === "Super JEPAfish" || name === "Super JEPAfish (48k)" || name === "Super Blind JEPAfish" || neuralOnly) {
    live = "One forecast per turn";
    play =
      "The predicted four-ply change in the representation sets a search window of ±20, ±40 or ±60 centipawns around the previous score from depth four onward. If the score falls outside it, alpha-beta searches again with the full window. The forecast never adds points to a move.";
  }
  if (name === "Fixed window" || name === "Blind fixed window" || name === "Super Benchmark NNUE")
    play =
      "Alpha-beta starts each iteration from depth four with a fixed ±40 centipawn window and retries with the full window on failure. No live forecast runs.";
  if (name === "Classic JEPAfish" || name === "JEPAfish four-ply correction") {
    live = "One forecast per candidate";
    play =
      (classic
        ? "The engine chooses a four-, six- or eight-ply predictor according to checks, captures and promotions."
        : "The engine uses the four-ply predictor from training.") +
      " Each legal candidate’s forecast can shift its root score by up to 16 centipawns. Alpha-beta still searches actual replies.";
  }
  if (neuralOnly) {
    play = "The entire static score comes from the learned neural value. This pilot removes the material and placement contribution from the matched JEPAfish while retaining its weights, 12 learned concepts per side and alpha-beta search. " + play;
  } else if ((!direct && !oracle) && !play.includes("material and piece-placement")) {
    play += " The static score gives equal weight to the neural value and to material plus piece placement.";
  }
  return {
    architecture:
      architecture +
      " · " +
      (direct || oracle ? "One-ply policy" : "Alpha-beta"),
    description,
    play,
    peer,
    live,
    training: small ? "48,000 games" : "1,000,000 games",
    concepts,
    width,
  };
}
