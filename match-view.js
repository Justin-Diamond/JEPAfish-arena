import { engineName, searchFen } from "./games.js";
import { principalFrames, searchLine } from "./preview.js";
import { liveReport } from "./search-score.js";

// A checkpoint is only assigned to an identified Arena player. Imported PGN
// names alone don't establish the engine build, weights or search options.
const models = new Map([
  ["JEPAminnow","minnow"], ["NNUE Minnow Benchmark","minnowBenchmark"],
  ["JEPAguppy","guppy"], ["NNUE Guppy Benchmark","guppyBenchmark"],
  ["JEPAfish ladder (1000k)", "fish"],
  ["JEPAfish 384 (1M)", "fish"], ["JEPAfish", "fish"],
  ["Benchmark NNUE 384 (1M)", "benchmark"], ["Benchmark NNUE", "benchmark"],
  ["Classic Benchmark NNUE", "regularBenchmark"],
  ["Blind JEPAfish", "blind"], ["Blind Benchmark NNUE", "blindBenchmark"],
  ["Super Blind JEPAfish","blind"], ["Blind fixed window","blind"], ["Super JEPAfish", "fish"], ["Super Benchmark NNUE", "benchmark"],
  ["Fixed window", "fish"], ["JEPAfish four-ply correction", "fish"],
  ["JEPAfish Large", "large"],
  ["Benchmark NNUE Large","largeBenchmark"],
  ["Searchless JEPAfish","fish"], ["Searchless Benchmark NNUE","benchmark"],
  ["Oracle JEPAfish","fish"], ["Oracle Benchmark NNUE","benchmark"],
  ["Four-ply Oracle","fish"],
  ["Super JEPAfish (48k)", "fish48"], ["Blind JEPAfish (48k)", "blind48"],
  ["Neural JEPAfish (48k)", "fish48"], ["Neural JEPAfish (1M)", "fish"],
  ["Incremental 384 named (48k)", "fish48"], ["Incremental 384 blind (48k)", "blind48"],
  ["384 without concept labels", "blind48"], ["JEPAfish 384 (48k)", "fish48"],
  ["Benchmark NNUE 384 (48k)", "benchmark48"],
]);
export function matchPlayer(raw, trusted) {
  const name = engineName(raw);
  const model = trusted ? models.get(raw) : null;
  const blind = Boolean(model?.startsWith("minnow") || model?.startsWith("blind") || /\bblind\b|without (?:concept )?labels/i.test(raw));
  const classic = raw==="Classic JEPAfish";
  const grid = /^Grid CNN 384 (named|blind) \(48k\)$/.test(raw);
  const rulesOnly = !!trusted && raw==="Classical Benchmark";
  const neuralOnly = !!trusted && (model?.startsWith("minnow") || model?.startsWith("guppy") || raw === "Neural JEPAfish (48k)" || raw === "Neural JEPAfish (1M)");
  const ladder = /^JEPAfish ladder \((50|500)k\)$/.test(raw);
  const rules = !!trusted && !neuralOnly && !!(rulesOnly || model || classic || grid || ladder || raw === "Benchmark NNUE Large");
  const regular = model === "fish" && name === "JEPAfish";
  return {name, raw, model, blind, rules, rulesOnly, neuralOnly, regular, classic};
}

export function staticReading(player, stored, calculated) {
  if (!player.neuralOnly) return stored?.blendCp || calculated?.blendCp;
  const neural = stored?.neuralOnlyCp ?? calculated?.blendCp?.[0];
  return Number.isFinite(neural) ? [neural, null, neural] : null;
}

export function firstDecision(game) {
  const at = game.frames?.findIndex(frame=>frame?.engines?.some(report=>
    Number.isInteger(report?.ply) && (report.pv || report.nodes!=null || report.eval!=null || report.candidates)
  ));
  if (!(at >= 0)) return 0;
  const previous=Math.max(0,at-1);
  return recordedRoot(game,previous).report ? previous : Math.min(at,game.moves.length);
}

function hasSearch(report) {
  return report?.depth > 0 && !["greedy","oracle","multioracle"].includes(report.mode);
}

export function liveRoots(fen, current, played) {
  return [current,played].filter(Boolean).map(entry=>{
    const previous=entry===played;
    const report=liveReport(entry);
    return {side:Number(entry.side==="b"), previous, report,
      frames:hasSearch(report) ? principalFrames(fen,entry,previous) : []};
  }).sort((a,b)=>a.side-b.side);
}

export function recordedRoot(game, index) {
  const fen = game.positions[index];
  const side = Number(fen.split(" ")[1] === "b");
  // The search is reported when the chosen move arrives. Never take a
  // carried-forward score from an earlier occurrence of the position.
  const start = game.positions[0].split(" ");
  const ply = index + 2 * (Number(start[5]) - 1) + Number(start[1] === "b");
  const report = [game.frames[index + 1],game.frames[index]]
    .map((frame) => frame?.engines?.[side])
    .find((item) => item?.ply === ply && searchFen(game,item) === fen);
  const frames = report?.pv && hasSearch(report) ? searchLine(fen, report.pv) : [];
  return {side, report, frames};
}

// Keep offline analysis separate from the original report and evaluation.
export function replayRoot(game,index) {
  const root=recordedRoot(game,index);
  const data=game.recomputed;
  if(root.frames.length || data?.side!==root.side || !game.moves[index]) return root;
  const entry=data.lines?.[Math.floor(index/2)];
  if(!entry) return root;
  const [depth,nodes,...pv]=entry.split(" ");
  const before=game.positions[index];
  const frames=principalFrames(before,{before,move:pv[0],info:{pv}});
  if(frames.length<2) return root;
  return {...root,frames,analysis:{depth:+depth,nodes:+nodes,pv,ply:index,saved:true,matched:data.matched?.[Math.floor(index/2)]==="1"}};
}

export function reportConcepts(current) {
  if (!Array.isArray(current) || current.length !== 4) return null;
  return ["Material", "Space", "Activity", "King safety"].map((label,i) => ({
    label, key:label, range:i===0 ? "centipawns" : "0–100",
    fish:i===0 ? current[i].map(n=>n*100) : current[i], benchmark:null,
  }));
}
