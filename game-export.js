import { featureLabels } from "./dozen.js";
import { matchPlayer, recordedRoot, reportConcepts, staticReading } from "./match-view.js";
import { ratedLabel } from "./games.js";
import {
  featurePredictor, forecastFeatures, loadFeaturePredictor, loadMatchWeights, pieceImpacts,
  readForecast, readMatchWeights, whiteFirst,
} from "./match-weights.js";
import { principalFrames } from "./preview.js";
import { ruleScore } from "./rule-score.js";
import { whiteSearch } from "./search-score.js";

const sides = ["w", "b"];
const bySide = fn => Object.fromEntries(sides.map(side => [side, fn(side)]));

const guide = {
  positions: "Ply 0 is the starting board. Each FEN precedes its move and recorded decision. The final board has neither.",
  recorded: "info is the original worker output. score (centipawns) and mate (moves) favor the mover when positive. whiteScorePawns and whiteMateMoves favor White. info.pv contains UCI moves.",
  timing: "budgetMs is the target for that decision when saved. info.timeMs is engine time in milliseconds. Depth counts plies and nps means nodes per second.",
  evaluations: "Current board scores use the player's recorded blendCp or rulesCp when available. Remaining board scores and model readings are recomputed locally. No search is rerun.",
  units: "Cp means centipawns from White’s perspective. info.blendCp lists neural, classical and combined scores. Concept pairs are White and Black. Raw info.current pairs are material in pawns, then space, activity and king safety in points.",
  activations: "Values range from 0 to 1, White half first regardless of turn. Named indices start at zero within each half. Remaining units are latent.",
  forecast4: "Recomputed four-ply prediction of activations. The decoded neural score excludes classical scoring. Only the recorded player's search can use driftMse to set its window. Opponent-turn predictions are analysis.",
  lineEnd: "Replayed endpoint of the recorded principal variation, with the mover’s recomputed static evaluation when available. It can differ from the actual continuation.",
  pieces: "Recomputed White-oriented centipawns. Neural and combined impacts mask each piece separately at fixed turn and phase. These impacts can overlap.",
  missing: "Null means unavailable or inapplicable. External engines supply only their recorded reports. Human moves have no engine report.",
};

async function loadPlayer(game, side, warnings, trusted = true) {
  const engine = game.engines[side];
  const name = game.names[side];
  if (!engine) return { player: { name, human: true } };
  const policy = matchPlayer(engine.raw, trusted);
  const head = featurePredictor(policy);
  const load = async (key, loader, label) => {
    if (!key) return null;
    const data = await loader(key).catch(() => null);
    if (!data) warnings.push(name + " " + label + " unavailable. Recorded data is preserved.");
    return data;
  };
  const [weights, predictor] = await Promise.all([
    load(policy.model, loadMatchWeights, "evaluator"),
    load(head, loadFeaturePredictor, "predictor"),
  ]);
  return {
    policy, weights, predictor,
    player: {
      name, human: false, id: engine.id, targetElo: engine.target || null,
      timed: engine.timed, checkpoint: policy.model ?? null, predictor: head,
      unitsPerSide: weights?.width ?? null,
      namedIndices: weights?.named ? Object.fromEntries(
        Array.from(featureLabels, ([i, { label }]) => [label, i + weights.width - 192]),
      ) : null,
    },
  };
}

// Use the same decoder as the neuron inspector. Counts such as doubled
// pawns have an offset and must be decoded before computing differences.
function concepts(values, named, rows) {
  if (named && values) {
    const width = values.length / 2;
    return Object.fromEntries(Array.from(featureLabels, ([index, { label, unit, decode }]) => {
      const k = index + width - 192;
      return [label, { unit, w: decode(values[k]), b: decode(values[k + width]) }];
    }));
  }
  if (!rows) return null;
  return Object.fromEntries(rows.map(({ label, fish, range }) => {
    const cp = range === "centipawns";
    const scale = cp ? 100 : 1;
    return [label, { unit: cp ? "pawns" : "points", w: fish[0] / scale, b: fish[1] / scale }];
  }));
}

function evaluate(fen, model, info, detailed, allowForecast) {
  const { policy, weights, predictor } = model;
  if (!policy?.rules && !policy?.neuralOnly) return null;
  const rules = ruleScore(fen);
  if (policy.rulesOnly) {
    return {
      staticCp: info?.rulesCp ?? rules.total,
      scoreSource: Number.isFinite(info?.rulesCp) ? "recorded" : "recomputed",
      ...(detailed && { pieces: rules.pieces }),
    };
  }
  const blackTurn = fen.split(" ")[1] === "b";
  let activations = null;
  const reading = readMatchWeights(fen, weights, x => { activations = whiteFirst(x, blackTurn); });
  const recorded = staticReading(policy, info);
  const [neuralCp, classicalCp, staticCp] = staticReading(policy, info, reading)
    ?? [null, policy.neuralOnly ? null : rules.total, null];
  let forecast4 = null;
  if (allowForecast && predictor && weights) {
    let predicted;
    const key = model.player.predictor;
    const prediction = key === "fish" && readForecast(fen, weights, predictor,
      (_, y) => { predicted = whiteFirst(y, blackTurn); });
    predicted ??= forecastFeatures(fen, weights, key, predictor);
    if (predicted) forecast4 = {
      neuralCp: prediction?.neuralCp ?? null, driftMse: prediction?.driftMse ?? null,
      activations: predicted, concepts: concepts(predicted, weights.named, prediction?.concepts),
    };
  }
  return {
    staticCp, neuralCp, classicalCp,
    scoreSource: recorded ? "recorded" : reading ? "recomputed" : null,
    activations, concepts: policy.blind ? null : concepts(activations, weights?.named, reading?.concepts ?? reportConcepts(info?.current)),
    ...(detailed && { forecast4, pieces: policy.neuralOnly ? null : pieceImpacts(fen, weights, rules) ?? rules.pieces }),
  };
}

function lineEnd(frames, model) {
  if (frames.length < 2) return null;
  const fen = frames.at(-1).fen;
  return {
    plies: frames.length - 1, fen,
    san: frames.slice(1).map(frame => frame.move.san),
    evaluation: evaluate(fen, model, null, false, false),
  };
}

function describeMove(move) {
  return move ? { uci: move.lan, san: move.san, piece: move.piece,
    captured: move.captured ?? null, promotion: move.promotion ?? null } : null;
}

// A report is attached to the ply that was played, one later than its root.
// Never carry scores across turns or reuse reports left behind after an undo.
function decision(entry, move, model, warnings) {
  if (!move || model.player.human) return null;
  if (!entry?.info || entry.side !== move.color || entry.move !== move.lan ||
      entry.before !== move.before || entry.after !== move.after) {
    warnings.push("Missing or mismatched engine report for " + move.san + " at " + move.before + ".");
    return null;
  }
  const { info, side, budgetMs } = entry;
  const score = whiteSearch(info, side);
  const result = {
    side, budgetMs: budgetMs ?? null, info,
    whiteScorePawns: score.eval, whiteMateMoves: score.mate, lineEnd: null,
  };
  if (info.depth > 0 && info.pv?.length) {
    const frames = principalFrames(move.before, entry);
    result.lineEnd = lineEnd(frames, model);
    if (!result.lineEnd) warnings.push("Could not replay the recorded line at ply " + (entry.ply - 1) + ".");
  }
  return result;
}

/** Export the entire played line, including when the viewer has scrubbed back.
 * Only the selected engines' fixed weight files are fetched. Game state stays local.
 */
export async function exportGame(game) {
  const warnings = [];
  const history = game.history ?? game.board.history({ verbose: true });
  const reports = new Map((game.reports ?? []).map(entry => [entry.ply, entry]));
  const models = Object.fromEntries(await Promise.all(sides.map(async side =>
    [side, await loadPlayer(game, side, warnings)])));
  const positions = [];
  let yielded = Date.now();
  for (let ply = 0; ply <= history.length; ply++) {
    const move = history[ply];
    const fen = move?.before ?? game.board.fen();
    const turn = fen.split(" ")[1];
    const recorded = decision(reports.get(ply + 1), move, models[turn], warnings);
    const evaluations = bySide(side => evaluate(fen, models[side],
      side === turn ? recorded?.info : null, true, !!move || !game.end));
    positions.push({
      ply, fen, turn,
      move: describeMove(move),
      recorded, evaluations,
    });
    // Let the board and the download indicator repaint during long games.
    if (Date.now() - yielded > 24) {
      await new Promise(resolve => setTimeout(resolve, 0));
      yielded = Date.now();
    }
  }
  return {
    schema: "jepafish.game.v1", exportedAt: new Date().toISOString(),
    mode: game.watch ? "watch" : "challenge", shared: !!game.shared,
    players: bySide(side => models[side].player), humanSide: game.watch ? null : game.side,
    selectedBudgetMs: sides.some(side => game.engines[side]?.timed) ? game.ms : null,
    viewedPly: game.ply ?? history.length, result: game.result, end: game.end ?? null,
    pgn: game.board.pgn(), moves: game.moves, guide, warnings, positions,
  };
}

// Arena archives retain the latest report for each player in every frame.
// Keep those exact frames for import, but attribute each decision only once,
// at the board where the engine actually searched. Unlike worker output,
// archived scores already favor White and PVs are SAN text.
export async function exportArenaGame(game, viewedPly = game.moves.length) {
  const trusted = !!game.testId && !game.sample;
  const identity = {
    engines: bySide(side => {
      const raw = game.names[Number(side === "b")];
      return { id: raw, raw };
    }),
    names: bySide(side => {
      const name = game.names[Number(side === "b")];
      return trusted ? ratedLabel(name) : name;
    }),
  };
  const warnings = [];
  const models = Object.fromEntries(await Promise.all(sides.map(async side =>
    [side, await loadPlayer(identity, side, warnings, trusted)])));
  const positions = [];
  let yielded = Date.now();
  for (const [ply, fen] of game.positions.entries()) {
    const turn = fen.split(" ")[1], move = game.moves[ply];
    const root = move && recordedRoot(game, ply);
    const info = root?.report;
    const recorded = info ? {
      side: turn, info, whiteScorePawns: info.eval ?? null, whiteMateMoves: info.mate ?? null,
      lineEnd: lineEnd(root.frames, models[turn]),
    } : null;
    const evaluations = bySide(side => {
      const model = models[side];
      const previous = positions[ply - 1]?.recorded;
      // Oracle predicts from the board after each candidate, not the root.
      const forecast = model.player.predictor === "oracle"
        ? previous?.side === side && previous.info.mode === "multioracle" &&
          previous.info.chosen?.move === game.moves[ply - 1]?.lan
        : !!move;
      return evaluate(fen, model, side === turn ? info : null, true, forecast);
    });
    positions.push({ ply, fen, turn, move: describeMove(move), recorded, evaluations });
    if (Date.now() - yielded > 24) {
      await new Promise(resolve => setTimeout(resolve, 0));
      yielded = Date.now();
    }
  }
  return {
    schema: "jepafish.game.v1", mode: "arena", exportedAt: new Date().toISOString(),
    ...(game.recomputed && {recomputed:game.recomputed}),
    testId: game.testId ?? null, gameNumber: game.gameNumber ?? null,
    opening: game.opening, result: game.result, end: game.termination ?? null,
    searchLimit: game.limit ?? null, limits: game.limits ?? null, viewedPly,
    players: bySide(side => models[side].player),
    pgn: game.pgn, frames: game.frames, moves: game.moves.map(move => move.lan),
    guide: {
      ...guide,
      ...(game.recomputed && {recomputed: "Reconstructed search. A 1 in matched marks agreement on the played move, score, depth, selective depth and node count. A 0 indicates independent analysis. Side 0 is White, 1 is Black. Entry i starts at ply 2*i + side and contains depth, nodes and UCI moves."}),
      recorded: "frames preserves the replay snapshots, including carried reports. positions[].recorded.info is the report for that decision only. eval is in pawns and mate in moves, both from White’s perspective. pv is SAN. Book moves may have no report.",
      timing: "searchLimit and limits are the original game and player limits. MT is a target in milliseconds. 60+0.6 gives each side 60 seconds plus 600 ms per move. wallNs is charged time and clockNs is remaining time after the increment, in nanoseconds where available. timeMs is reported engine time. Depth is in plies, nps in nodes per second.",
      forecast4: "Recomputed four-ply activations from matching weights. Oracle uses the child after its chosen move. Other forecasts on the opponent’s turn or before the first decision are analysis. Only info contains recorded search decisions.",
    },
    warnings, positions,
  };
}
