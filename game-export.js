import { featureLabels } from "./dozen.js";
import { matchPlayer, reportConcepts } from "./match-view.js";
import {
  featurePredictor, loadFeaturePredictor, loadMatchWeights, pieceImpacts,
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

async function loadPlayer(game, side, warnings) {
  const engine = game.engines[side];
  const name = game.names[side];
  if (!engine) return { player: { name, human: true } };
  const policy = matchPlayer(engine.raw, true);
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
        Array.from(featureLabels, ([i, { label }]) => [label, i]),
      ) : null,
    },
  };
}

// Use the same decoder as the neuron inspector. Counts such as doubled
// pawns have an offset and must be decoded before computing differences.
function concepts(values, named, rows) {
  if (named && values) {
    return Object.fromEntries(Array.from(featureLabels, ([index, { label, unit, decode }]) =>
      [label, { unit, w: decode(values[index]), b: decode(values[index + values.length / 2]) }]));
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
  if (!policy?.rules) return null;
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
  const recorded = info?.blendCp;
  const [neuralCp, classicalCp, staticCp] = recorded ?? reading?.blendCp ?? [null, rules.total, null];
  let forecast4 = null;
  if (allowForecast && predictor && weights) {
    let predicted;
    const prediction = readForecast(fen, weights, predictor, (_, y) => { predicted = whiteFirst(y, blackTurn); });
    if (prediction) forecast4 = {
      neuralCp: prediction.neuralCp, driftMse: prediction.driftMse,
      activations: predicted, concepts: concepts(predicted, weights.named, prediction.concepts),
    };
  }
  return {
    staticCp, neuralCp, classicalCp,
    scoreSource: recorded ? "recorded" : reading ? "recomputed" : null,
    activations, concepts: concepts(activations, weights?.named, reading?.concepts ?? reportConcepts(info?.current)),
    ...(detailed && { forecast4, pieces: pieceImpacts(fen, weights, rules) ?? rules.pieces }),
  };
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
    if (frames.length > 1) {
      const fen = frames.at(-1).fen;
      result.lineEnd = {
        plies: frames.length - 1, fen,
        san: frames.slice(1).map(frame => frame.move.san),
        evaluation: evaluate(fen, model, null, false, false),
      };
    } else warnings.push("Could not replay the recorded line at ply " + (entry.ply - 1) + ".");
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
      move: move ? { uci: move.lan, san: move.san, piece: move.piece,
        captured: move.captured ?? null, promotion: move.promotion ?? null } : null,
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
