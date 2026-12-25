import {Chess} from "chess.js";
import {browserEngines, resolveOpponent, stockfishLevels} from "./browser-engines.js";
import {allowsOpeningVariation, moveFromUci, previewMoves} from "./play-game.js";

// Only the URL fragment carries game data. Save the moves and worker output
// once, then reconstruct boards, SAN and overlays locally on replay.
const prefix="#replay=";
const maxChars=96*1024, maxBytes=512*1024, maxPlies=768, maxLine=128;
const budgets=[20,100,500,2000];
const invalid="This replay link is invalid or incomplete.";
const tooLong="This game is too long for a link. Download the full game instead.";

function check(ok){
  if(!ok)throw new Error(invalid);
}

function encode(bytes){
  let data="";
  for(let i=0;i<bytes.length;i+=8192)data+=String.fromCharCode(...bytes.subarray(i,i+8192));
  return btoa(data).replaceAll("+","-").replaceAll("/","_").replace(/=+$/,"");
}

async function unpack(fragment){
  check(typeof fragment==="string" && fragment.startsWith(prefix) && fragment.length<=maxChars);
  const value=fragment.slice(prefix.length);
  check(/^[A-Za-z0-9_-]+$/.test(value));
  const bytes=Uint8Array.from(atob(value.replaceAll("-","+").replaceAll("_","/")),c=>c.charCodeAt(0));
  check(encode(bytes)===value);
  // Enforce a limit as the stream inflates, before parsing any JSON.
  const reader=new Blob([bytes]).stream().pipeThrough(new DecompressionStream("deflate")).getReader();
  const chunks=[];
  let size=0;
  while(true){
    const {value:chunk,done}=await reader.read();
    if(done)break;
    size+=chunk.byteLength;
    if(size>maxBytes){
      await reader.cancel();
      throw new Error(invalid);
    }
    chunks.push(chunk);
  }
  return JSON.parse(await new Blob(chunks).text());
}

const playerKey=engine=>engine ? [engine.id,engine.target??null] : null;
function player(key){
  if(key===null)return null;
  check(Array.isArray(key) && key.length===2);
  const [id,level]=key;
  check(browserEngines.some(engine=>engine.id===id));
  check(id==="stockfish" ? stockfishLevels.includes(level) : level===null);
  return resolveOpponent(id,false,level);
}

export async function gameLink(game,base=location.href){
  const {watch,engines,moves,reports,ms,ply}=game;
  if(moves.length>maxPlies)throw new Error(tooLong);
  check(moves.length>0 || (game.resigned && !watch));
  const byPly=new Map(reports.map(r=>[r.ply,r]));
  const rows=moves.map((move,i)=>{
    const engine=engines[i%2 ? "b" : "w"];
    if(!engine)return [move];
    const report=byPly.get(i+1);
    check(report?.info && report.move===move);
    return [move,engine.timed ? report.budgetMs??ms : null, report.info];
  });
  // Older links derive the result entirely from the moves. Only resignations
  // need a separate marker, and the human's color follows from the players.
  const data=[1,playerKey(engines.w),playerKey(engines.b),ms,ply,rows];
  if(game.resigned){
    check(!watch);
    data[0]=2;
    data.push("resigned");
  }
  const payload=new Blob([JSON.stringify(data)]);
  if(payload.size>maxBytes)throw new Error(tooLong);
  const stream=payload.stream().pipeThrough(new CompressionStream("deflate"));
  const fragment=prefix+encode(new Uint8Array(await new Response(stream).arrayBuffer()));
  if(fragment.length>maxChars)throw new Error(tooLong);
  const url=new URL(base);
  url.search=watch ? "?watch=1" : "?play=1";
  url.hash=fragment;
  return url.href;
}

const modes={
  minnow:"minnow",guppy:"minnow",jepafish:"super",tiny:"tuned",nnue:"tuned",classical:"classical",
  searchless:"greedy",stockfish:"external",smallbrain:"external",
};
const counts=new Set(["nodes","depth","seldepth","nps","hashfull","attempts","retries",
  "failLow","failHigh","predictions","horizon","candidates","ties","legalMoves","windowCp"]);
const cp=n=>Number.isSafeInteger(n) && Math.abs(n)<=1_000_000;
const concepts=values=>Array.isArray(values) && values.length===4 &&
  values.every(pair=>Array.isArray(pair) && pair.length===2 && pair.every(n=>Number.isFinite(n) && Math.abs(n)<=1000));

// The sender controls the entire fragment. Only accept a bounded set of
// numeric measurements, known flags and labels for the actual browser engine.
function checkInfo(info,engine,move,watch,ply){
  check(info && typeof info==="object" && !Array.isArray(info));
  for(const [key,value] of Object.entries(info)){
    if(counts.has(key)){
      check(value===null || (Number.isSafeInteger(value) && value>=0));
      continue;
    }
    switch(key){
      case "mode": check(value===modes[engine.id]); break;
      case "engine": check(value===(engine.id==="stockfish" ? "Stockfish 19 Lite" : "Smallbrain 7")); break;
      case "elo": check(engine.id==="stockfish" && value===(engine.target || null)); break;
      case "score": case "mate": case "rulesCp": check(value===null || cp(value)); break;
      case "tt": case "timeMs": case "driftMse": case "winProbability":
        check(value===null || (Number.isFinite(value) && value>=0 && value<=1e9)); break;
      case "current": check(concepts(value)); break;
      case "blendCp": check(Array.isArray(value) && value.length===3 && value.every(cp)); break;
      case "openingVariation": check(allowsOpeningVariation(watch,engine.id,ply) && value===true); break;
      case "forced": check(value===true); break;
      case "chosen":
        check(engine.id==="searchless" && value?.move===move && value.originPly===1 &&
          concepts(value.current) && cp(value.currentCp) && cp(value.rulesCp) && cp(value.blendedCp) &&
          Object.keys(value).length===6);
        break;
      case "pv": break;
      default: throw new Error(invalid);
    }
  }
  check(Array.isArray(info.pv) && info.pv.length<=maxLine && (!info.pv.length || info.pv[0]===move));
}

function restore(payload,watch){
  check(Array.isArray(payload));
  const resigned=payload.length===7 && payload[0]===2 && payload[6]==="resigned" && !watch;
  check(resigned || (payload.length===6 && payload[0]===1));
  const [,white,black,ms,ply,rows]=payload;
  const engines={w:player(white),b:player(black)};
  check(engines.w?.id!==engines.b?.id && Boolean(engines.w && engines.b)===watch);
  check(budgets.includes(ms) && Array.isArray(rows) && (rows.length>0 || resigned) && rows.length<=maxPlies);
  check(Number.isInteger(ply) && ply>=0 && ply<=rows.length);
  const moves=[], reports=[], board=new Chess();
  let lineMoves=0;
  for(const row of rows){
    const side=board.turn(),engine=engines[side];
    check(Array.isArray(row) && row.length===(engine?3:1) && !board.isGameOver());
    const [move,budgetMs,info]=row;
    const {before,after,san}=moveFromUci(board,move);
    moves.push(move);
    if(!engine)continue;
    check(engine.timed ? budgets.includes(budgetMs) : budgetMs===null);
    checkInfo(info,engine,move,watch,moves.length);
    lineMoves+=info.pv.length;
    check(lineMoves<=8192);
    if(info.pv.length>1){
      const line=new Chess(after);
      for(const uci of info.pv.slice(1))moveFromUci(line,uci);
    }
    reports.push({move,side,ply:moves.length,budgetMs,before,after,san,info,pv:previewMoves(before,info.pv)});
  }
  check(!resigned || !board.isGameOver());
  return {watch,ms,ply,moves,reports,engines,side:watch || !engines.w ? "w" : "b",
    ...(resigned ? {resigned:true} : {})};
}

export async function readGameLink(fragment,watch){
  try{
    return restore(await unpack(fragment),watch);
  }catch{
    throw new Error(invalid);
  }
}
