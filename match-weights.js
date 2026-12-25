import { displayedConcepts, forecastConcepts } from "./dozen.js";
import { reportConcepts } from "./match-view.js";
import { ruleScore } from "./rule-score.js";

// Exact exported checkpoints. Super JEPAfish uses the same static value head as fish.
const assets = {
  minnow: ["JEPAminnow", "52b3f3aade839a8934eabd83845c0bceb1a5759a5822d4e3e911158c82492f83", 12],
  minnowBenchmark: ["NNUEminnow", "7016e65acd30cfc013bd00e5cdc2950fda2ae4f7bf937d38f58c08d38ad648fe", 12],
  guppy: ["JEPAguppy", "32446771109ff42147017a24e1943b05dce6c7305502c31e55bc6b7e1d913d4b", 12],
  guppyBenchmark: ["NNUEguppy", "126492abf007a157bee2727a35db8f98c8bc830f4864cb80442648578fc080d5", 12],
  fish: ["JEPAfish-384", "eb4f793b425fae2bb870492566019baeb6d95aaa044798e1a0a176f96df2c5b1"],
  benchmark: ["Benchmark-384", "41123c864870403fb20d2f9e14c38a35b889a71b4223e3f8848868f4b06ca855"],
  regularBenchmark: ["hq-baseline", "c7cf51e7c0c516d4c253f23f4123f0628123dd266ac3519780f76adecd7a4802"],
  blind: ["Blind-384", "76a9ff26ca0efa557856ce9041880aac943717fadb62ed048b1fa76593bc96a4"],
  blindBenchmark: ["Blind-Benchmark-384", "348e0798e8e4ed3a1bd2d6f6229de46271ada9583d8730bab71d88f81c073eb1"],
  fish48: ["JEPAfish-384-48k", "2b06d5953216dbaae0aa63ed55ed95861f37fb7648843f3dbc3b042dd26a99a0"],
  blind48: ["Blind-384-48k", "bf4413c3e5c00aaa02db2401e29b51f3c101ed02b930e8dd34880c2edcf47738"],
  benchmark48: ["Benchmark-384-48k", "7a5a296e88375c13905ad8dd06213f99516af2bd0fecb0c20b5e99636d4f8612"],
  large: ["JEPAfish-1040", "58eaa5332b0aa76ab2366b9fb2c02ba6359ec26ebcbc4efe703e9cf853b5c305"],
  largeBenchmark: ["Benchmark-1040", "3982c37d4847840b87285079a4dfca736295422918afb8392227ed9db238bc14"],
};
const pending = new Map();
const size = 384, hidden = 64;
const headSize = channels => 2 * hidden * channels + hidden + channels;
const predictorSize = headSize(size);
const featureHeads = {
  minnow: ["minnow", "JEPAminnow", "c0ddc990684633980e1fb4538b7e9be0a51332a1365cad7d30f0e89cb139a53e", 24],
  guppy: ["guppy", "JEPAguppy", "6b6309360a559d98acfcd5491c33a4f203dded590b38d9b4f462d00e4ca9677b", 24],
  fish: ["fish", "JEPAfish-live", "af6a53e20b376334ec679b16ca818ebfd91938eb1d166358dbe4a7248eb927a8"],
  blind: ["blind", "JEPAfish-latent", "ebf9c814b0a13c8ba50b04c1ee5b183b5aa87b396187739990a3431dd37db619"],
  oracle: ["fish", "JEPAfish-oracle", "efae7a140c17d4cc19793cf165a5cd064fdd7c3d1772d58a3b9810b712d98d57"],
};
// The named and latent networks have identical dimensions but different weights.
const predictorKeys = new WeakMap();

// The last 12 channels of each perspective use identical supervision and units
// at every width. Pack just those columns for the shared dashboard decoder.
function conceptWeights(key, values, width) {
  if (key.startsWith("minnow") || key.startsWith("blind") || key === "regularBenchmark") return null;
  if (width === 192) return values;
  const compact = new Float32Array(787 * 192 + 9);
  for (let i = 1; i <= 769; i++) {
    compact.set(values.subarray(i * width - 12, i * width), i * 192 - 12);
  }
  return compact;
}

async function checkpoint(file, sha, count, optional = false) {
  const url = (import.meta.env?.BASE_URL ?? "/") + file;
  const response = await fetch(url);
  if (optional && (response.status === 404 || response.headers.get("content-type")?.includes("text/html"))) return null;
  if (!response.ok) throw new Error(`Could not load ${file} (HTTP ${response.status}).`);
  const bytes = await response.arrayBuffer();
  if (bytes.byteLength !== count * 4) throw new Error(`Invalid size for ${file}.`);
  if (globalThis.crypto?.subtle) {
    const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
    if (Array.from(hash, b => b.toString(16).padStart(2, "0")).join("") !== sha) {
      throw new Error(`Checkpoint mismatch for ${file}.`);
    }
  }
  const values = new Float32Array(bytes);
  if (!values.every(Number.isFinite)) throw new Error(`Invalid weights for ${file}.`);
  return values;
}

async function fetchWeights(key) {
  const [file, sha, compactWidth] = assets[key];
  const regular = key === "regularBenchmark";
  const width = compactWidth ?? (regular ? 256 : key.startsWith("large") ? 520 : 192);
  const folder = compactWidth ? "minnow/" : regular ? "opponents/" : "engine/";
  const values = await checkpoint(folder + file + ".nnue", sha, 787 * width + 9, key === "large");
  return values && { key, width, values, regular, named: conceptWeights(key, values, width) };
}

/** Share a single verified download per checkpoint. Retry missing files on later calls. */
async function cached(key, load) {
  if (!pending.has(key)) pending.set(key, load());
  const request = pending.get(key);
  let result;
  try {
    result = await request;
    return result;
  } finally {
    if (!result && pending.get(key) === request) pending.delete(key);
  }
}

export async function loadMatchWeights(key) {
  if (!Object.hasOwn(assets, key)) return null;
  return cached(key, () => fetchWeights(key));
}

/** Load the fixed four-ply predictor paired with loadMatchWeights("fish"). */
export async function loadForecastWeights() {
  return loadFeaturePredictor("fish");
}

/** Sharing an encoder does not imply the player used its predictor. */
export function featurePredictor(player) {
  if (!player?.model) return null;
  switch (player.raw) {
    case "JEPAfish": // The short name was also used by historical players.
      return player.overlay && player.model === "fish" ? "fish" : null;
    case "JEPAminnow": return player.model === "minnow" ? "minnow" : null;
    case "JEPAguppy": return player.model === "guppy" ? "guppy" : null;
    case "JEPAfish 384 (1M)":
    case "Super JEPAfish":
    case "JEPAfish ladder (1000k)":
    case "Neural JEPAfish (1M)":
      return player.model === "fish" ? "fish" : null;
    case "Super Blind JEPAfish":
      return player.model === "blind" ? "blind" : null;
    case "Oracle JEPAfish":
      return player.model === "fish" ? "oracle" : null;
    default:
      return null;
  }
}

export async function loadFeaturePredictor(key) {
  if (!Object.hasOwn(featureHeads, key)) return null;
  return cached("forecast:" + key, async () => {
    const [, file, sha, channels = size] = featureHeads[key];
    const folder = channels === 24 ? "minnow/" : "engine/";
    const count = headSize(channels) + (key === "oracle" ? 6 * hidden : 0);
    const predictor = await checkpoint(folder + file + ".pred", sha, count);
    predictorKeys.set(predictor, key);
    return predictor;
  });
}

// Acc::score and readout in engine/nnue.hpp use the same eight-lane reduction.
function dot(values, embedding, offset, sums = new Float32Array(8)) {
  sums.fill(0);
  for (let j = 0; j < embedding.length; j++) {
    sums[j % 8] += embedding[j] * values[offset + j];
  }
  for (let stride = 4; stride; stride >>= 1) {
    for (let i = 0; i < stride; i++) sums[i] += sums[i + stride];
  }
  return sums[0];
}

function output(values, embedding, row) {
  const start = 769 * (embedding.length / 2);
  const result = dot(values, embedding, start + row * embedding.length);
  return Math.fround(result + values[start + 9 * embedding.length + row]);
}

function whiteCp(values, embedding, turn) {
  const value = output(values, embedding, 0);
  const cp = Math.min(20000, Math.round(Math.abs(Math.fround(value * 100))));
  return (turn ? -1 : 1) * Math.sign(value) * cp || 0;
}

// This checkpoint learns eight dense concept readouts in mover/opponent
// order. Match the native tenth-unit display and return White/Black pairs.
function regularConcepts(values, embedding, turn) {
  return reportConcepts([40, 100, 100, 100].map((scale, i) =>
    [0, 1].map(side => {
      const raw = output(values, embedding, 1 + 2 * i + (turn ^ side));
      const clipped = Math.max(0, Math.min(100, Math.fround(raw * scale)));
      return Math.round(Math.fround(clipped * 10)) / 10;
    }),
  ));
}

// Acc::reset visits occupied squares in increasing bit order. Keep both
// accumulators unclipped until after any feature masking, as in web.cpp.
function encode(fen, pieces, { width, values }) {
  const turn = Number(fen.trim().split(/\s+/)[1] === "b");
  const occupied = pieces.map(item => {
    const p = "PNBRQKpnbrqk".indexOf(item.piece);
    const s = (Number(item.square[1]) - 1) * 8 + item.square.charCodeAt(0) - 97;
    const rows = [turn, turn ^ 1].map(view =>
      (((p + view * 6) % 12) * 64 + (s ^ (view * 56))) * width);
    return { item, s, rows };
  }).sort((a, b) => a.s - b.s);
  const head = 769 * width;
  const sums = [0, 1].map(v => {
    const acc = values.slice(768 * width, head);
    for (const { rows } of occupied) {
      const row = rows[v];
      for (let j = 0; j < width; j++) acc[j] += values[row + j];
    }
    return acc;
  });
  const embedding = new Float32Array(width * 2);
  function embed(mask) {
    for (let v = 0; v < 2; v++) {
      const acc = sums[v];
      for (let j = 0; j < width; j++) {
        const x = mask ? acc[j] - values[mask[v] + j] : acc[j];
        embedding[v * width + j] = Math.max(0, Math.min(1, x));
      }
    }
    return embedding;
  }
  const evaluate = mask => whiteCp(values, embed(mask), turn);
  return { occupied, embedding, turn, evaluate, embed };
}

// Accumulators and the predictor run mover-first. Both maps display White
// first, even after four plies, and are plain arrays for JSX mapping.
export function whiteFirst(x, turn) {
  const half = x.length / 2;
  return turn ? [...x.subarray(half), ...x.subarray(0, half)] : Array.from(x);
}

export function readFeatures(fen, weights) {
  if (![12, size / 2].includes(weights?.width)) return null;
  const { turn, embed } = encode(fen, ruleScore(fen).pieces, weights);
  return whiteFirst(embed(), turn);
}

function predictFour(x, predictor, oracle = false) {
  const size = x.length;
  const inputBias = hidden * size, outputMatrix = inputBias + hidden;
  const outputBias = outputMatrix + size * hidden;
  const h = new Float32Array(hidden);
  const y = new Float32Array(size);
  const sums = new Float32Array(8);
  // Oracle appends six hidden bias vectors for 2/4/6/8/10/12 plies. The
  // second offset applies before ReLU, never to the output (oracle384.py).
  for (let i = 0; i < hidden; i++) {
    const first = Math.fround(dot(predictor, x, i * size, sums) + predictor[inputBias + i]);
    h[i] = Math.max(0, first + (oracle ? predictor[predictorSize + hidden + i] : 0));
  }
  for (let i = 0; i < size; i++) {
    const residual = dot(predictor, h, outputMatrix + i * hidden, sums);
    y[i] = Math.min(1, Math.max(0, Math.fround(x[i] + residual) + predictor[outputBias + i]));
  }
  return y;
}

/** Supply the root board for live search, the chosen child board for Oracle. */
export function forecastFeatures(fen, weights, key, predictor) {
  if (!Object.hasOwn(featureHeads, key) || weights?.width * 2 !== (featureHeads[key][3] ?? size) ||
      weights.key !== featureHeads[key][0] || predictorKeys.get(predictor) !== key) return null;
  const { turn, embed } = encode(fen, ruleScore(fen).pieces, weights);
  return whiteFirst(predictFour(embed(), predictor, key === "oracle"), turn);
}

/**
 * Reconstruct JEPAfish's root forecast from the matching million-game weights.
 * Only driftMse feeds search. The White-oriented neuralCp and twelve concept
 * pairs decode that prediction for inspection. It implies no board or rule score.
 * Optional observe receives current and predicted mover-first activations.
 */
export function readForecast(fen, weights, predictor, observe) {
  if (weights?.key !== "fish" || predictor?.length !== predictorSize ||
      (predictorKeys.has(predictor) && predictorKeys.get(predictor) !== "fish")) return null;
  const { turn, embed } = encode(fen, ruleScore(fen).pieces, weights);
  const x = embed(), y = predictFour(x, predictor);
  let drift = 0;
  for (let i = 0; i < size; i++) drift += (y[i] - x[i]) ** 2;
  const result = {
    neuralCp: whiteCp(weights.values, y, turn),
    concepts: forecastConcepts(y, turn),
    driftMse: drift / size,
  };
  observe?.(x, y);
  return result;
}

const blend = (neural, rules) => Math.trunc((neural + rules) / 2) || 0;

/** Mirror Acc::reset and Acc::score. As in readForecast, observe receives mover-first activations. */
export function readMatchWeights(fen, weights, observe) {
  if (!weights) return null;
  const { values, named, regular } = weights;
  const { pieces, total: ruleCp } = ruleScore(fen);
  const { embedding, turn, evaluate } = encode(fen, pieces, weights);
  const neuralCp = evaluate();
  observe?.(embedding);
  return {
    blendCp: [neuralCp, ruleCp, blend(neuralCp, ruleCp)],
    concepts: regular ? regularConcepts(values, embedding, turn) : named ? displayedConcepts(fen, named) : null,
  };
}

// Diagnostic only. Mask one piece in both views without changing the board,
// side to move or phase used for king placement. The engine truncates each
// static score to whole cp before we take the difference. Effects can overlap.
export function pieceImpacts(fen, weights, score = ruleScore(fen)) {
  if (!weights) return null;
  const { occupied, evaluate } = encode(fen, score.pieces, weights);
  const full = evaluate();
  const current = blend(full, score.total);
  return occupied.map(({ item, rows }) => {
    const hidden = evaluate(rows);
    const classical = item.material + item.placement;
    return {
      ...item,
      neural: full - hidden,
      classical,
      combined: current - blend(hidden, score.total - classical),
    };
  });
}
