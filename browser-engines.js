import arena from "./family-summary.json" with { type: "json" };
import { arenaPlayerLabel, engineName } from "./games.js";
import { fishWorker } from "./active384.js";

// Only fixed, locally hosted entry points are eligible. A query parameter
// selects a key, never a path to user-provided code or weights.
const model = id => "engine/worker.js?model=" + id;
const compact = id => "opponents/compact/worker.js?model=" + id;
const players = [
  ["jepafish","JEPAfish 384 (1M)",fishWorker,"JEPAfish"],
  ["minnow","JEPAminnow",model("minnow"),"JEPAfish"],
  ["guppy","JEPAguppy",model("guppy"),"JEPAfish"],
  ["searchless","Searchless JEPAfish",compact("searchless"),"JEPAfish"],
  ["nnue","Benchmark NNUE 384 (1M)",model("benchmark384"),"Benchmarks"],
  ["nnue-minnow","NNUE Minnow Benchmark",model("nnue-minnow"),"Benchmarks"],
  ["nnue-guppy","NNUE Guppy Benchmark",model("nnue-guppy"),"Benchmarks"],
  ["classical","Classical Benchmark",compact("classical"),"Benchmarks"],
  ["stockfish","Stockfish 19 Lite","opponents/stockfish/worker.js","Other engines"],
  ["smallbrain","Smallbrain 7","opponents/smallbrain/worker.js","Other engines"],
  ["david","TinyPawn David","opponents/tinypawn/worker.js?model=david","Other engines"],
  ["goliath","TinyPawn Goliath","opponents/tinypawn/worker.js?model=goliath","Other engines"],
];

export const browserEngines = players.map(([id,raw,path,group]) => ({
  id, raw, name:id==="searchless" || id==="classical" ? raw : engineName(raw), path, group,
  elo:id==="minnow" ? 2403 : arena.rated?.ratings[raw] ?? arena.rated?.variantRatings[raw] ?? arena.ratings[raw] ?? arena.speed?.ratings[raw],
  timed:!["searchless","david","goliath"].includes(id),
}));
export const challengeEngines = browserEngines.filter(p => !["nnue-minnow", "nnue-guppy"].includes(p.id));
export function challengeOpponent(player) {
  return challengeEngines.some(p => p.id === player.id) ? player : resolveOpponent("nnue");
}

export const stockfishLevels = [1320,1500,1700,1900,2100,2200,2300,2400,2500,2600,2800,3000,3190,0];

export function resolveOpponent(id, watch=false, level=2400, otherId="jepafish") {
  const fallback=watch && otherId==="jepafish" ? "nnue" : "jepafish";
  const base=browserEngines.find(p=>p.id===id && (!watch || p.id!==otherId))
    ?? browserEngines.find(p=>p.id===fallback);
  if(base.id !== "stockfish") return base;
  const target=stockfishLevels.includes(level) ? level : 2400;
  const name=base.name+" · "+(target ? target.toLocaleString("en-US")+" target" : "Full strength");
  return {...base, target, name, raw:name, path:base.path+(target ? "?elo="+target : "")};
}

// Existing Watch URLs use opponent/elo for Black. A custom White player
// is optional, so all previously shared links keep the same pairing.
export function browserMatch(params, watch) {
  const challenger=watch ? resolveOpponent(params.get("white"), false, Number(params.get("whiteElo") ?? 2400)) : null;
  const opponent=resolveOpponent(params.get("opponent") ?? (watch ? "nnue" : "jepafish"),
    watch, Number(params.get("elo") ?? 2400), challenger?.id);
  return {challenger,opponent: watch ? opponent : challengeOpponent(opponent)};
}

export function setMatchParams(params, {challenger, opponent}) {
  for(const [key,rating,player,defaultId] of [
    ["white","whiteElo",challenger,"jepafish"],
    ["opponent","elo",opponent,challenger?"nnue":"jepafish"],
  ]){
    if(!player || player.id===defaultId) params.delete(key);
    else params.set(key,player.id);
    if(player?.id==="stockfish")params.set(rating,String(player.target));
    else params.delete(rating);
  }
}

export function opponentLabel(engine) {
  if(engine.id==="guppy" || engine.id.startsWith("nnue-"))return arenaPlayerLabel(engine.raw);
  if(engine.id==="minnow")return "JEPAminnow (2403)";
  if(engine.id==="stockfish")return "Stockfish 19 Lite · Adjustable";
  if(!arena.ratings[engine.raw] && arena.speed?.ratings[engine.raw])
    return arenaPlayerLabel(engine.raw, engine.name, "speed") + " · 20 ms";
  return arenaPlayerLabel(engine.raw, engine.name);
}
