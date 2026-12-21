import assert from "node:assert/strict";
import test from "node:test";
import {deflateSync} from "node:zlib";
import {resolveOpponent} from "./browser-engines.js";
import {buildGame,reviewPosition} from "./play-game.js";
import {liveSearchHistory} from "./search-score.js";
import {gameLink,readGameLink} from "./share-game.js";

const base="https://example.org/JEPAfish/?play=1&opponent=stockfish&foo=1#old";
const fish=resolveOpponent();
const moves=["f2f3","e7e5","g2g4","d8h4"];
const current=[[39.1,39.1],[11.3,11.3],[24.2,24.2],[91.8,91.8]];
const info={
  mode:"super", current, blendCp:[17,0,8], driftMse:0.000801142296424, windowCp:40,
  attempts:2, retries:0, failLow:0, failHigh:0, horizon:4, tt:37.715, predictions:1,
  depth:4, seldepth:10, nodes:3500, nps:350000, timeMs:10, score:14, mate:null,
};

test("Challenge preserves both colors, move clocks, history, mate and the selected earlier board",async()=>{
  for(const side of ["w","b"]){
    const engines=side==="w" ? {w:null,b:fish} : {w:fish,b:null};
    const reports=moves.flatMap((move,i)=>engines[i%2?"b":"w"] ? [{
      move,ply:i+1,budgetMs:i<2 ? 100 : 500,info:{
        ...info,pv:moves.slice(i),...(i===3 ? {mate:1,score:null} : {}),
      },
    }] : []);
    const input={watch:false,ms:500,moves,reports,engines,ply:2};
    const link=new URL(await gameLink(input,base));
    assert.equal(link.pathname,"/JEPAfish/");
    assert.equal(link.search,"?play=1");
    assert.match(link.hash,/^#replay=[\w-]+$/);
    const game=await readGameLink(link.hash,false);
    assert.deepEqual(game.engines,engines);
    assert.equal(game.side,side);
    assert.equal(game.ms,500);
    assert.deepEqual(game.moves,moves);
    const {board,history,result}=buildGame(game.moves,game.side,null);
    assert.equal(result,"0-1");
    const view=reviewPosition(board,history,game.reports,null,game.ply);
    assert.equal(view.fen,history[1].after);
    assert.deepEqual(game.reports.map(({move,ply,info,budgetMs})=>({move,ply,info,budgetMs})),reports);
    for(const report of game.reports){
      const played=history[report.ply-1];
      assert.equal(report.before,played.before);
      assert.equal(report.after,played.after);
      assert.equal(report.san,played.san);
      assert.equal(report.side,played.color);
    }
    if(side==="w"){
      assert.equal(game.reports.at(-1).pv,"2... Qh4#");
      assert.equal(liveSearchHistory(game.reports,4)[3][1].mate,-1);
    }
    assert.deepEqual(await readGameLink(new URL(await gameLink(game,base)).hash,false),game);
  }
});

test("a challenge snapshot may end on an engine turn before it has replied",async()=>{
  const game={watch:false,ms:20,moves:["e2e4"],reports:[],engines:{w:null,b:fish},ply:0};
  const link=new URL(await gameLink(game,base));
  assert.deepEqual(await readGameLink(link.hash,false),{...game,side:"w"});
  await assert.rejects(readGameLink(link.hash,true));
});

test("Challenge replays preserve JEPAfish opening choices only during the opening",async()=>{
  const moves=["e2e4","e7e5","g1f3","b8c6","f1c4","g8f6","d2d3","f8c5"];
  const reports=moves.flatMap((move,i)=>i%2 ? [{ply:i+1,move,budgetMs:500,
    info:{...info,pv:[move],...(i<6 ? {openingVariation:true} : {})}}] : []);
  const game={watch:false,ms:500,moves,engines:{w:null,b:fish},reports,ply:8};
  const restore=async()=>readGameLink(new URL(await gameLink(game,base)).hash,false);
  const restored=await restore();
  assert.deepEqual(restored.reports.map(r=>r.info.openingVariation),[true,true,true,undefined]);
  reports.at(-1).info.openingVariation=true;
  await assert.rejects(restore());
  delete reports.at(-1).info.openingVariation;
  game.engines.b=resolveOpponent("tiny");
  for(const r of reports) r.info.mode="tuned";
  await assert.rejects(restore());
});

test("Watch retains Stockfish strength, searchless move details, timing and opening variation",async()=>{
  const engines={w:resolveOpponent("stockfish",false,1900),b:resolveOpponent("searchless")};
  const reports=[
    {move:"e2e4",ply:1,budgetMs:20,info:{mode:"external",engine:"Stockfish 19 Lite",
      elo:1900,pv:["e2e4","c7c5"],hashfull:1,depth:8,score:42,openingVariation:true}},
    {move:"c7c5",ply:2,budgetMs:null,info:{mode:"greedy",score:22,current,pv:["c7c5"],
      timeMs:2.35,candidates:20,ties:1,openingVariation:true,
      chosen:{move:"c7c5",originPly:1,current,currentCp:-25,rulesCp:-20,blendedCp:-22}}},
  ];
  const link=new URL(await gameLink({watch:true,ms:20,moves:["e2e4","c7c5"],reports,engines,ply:2},base));
  assert.equal(link.search,"?watch=1");
  const game=await readGameLink(link.hash,true);
  assert.deepEqual(game.engines,engines);
  assert.equal(game.reports[1].budgetMs,null);
  assert.deepEqual(game.reports.map(r=>r.info),reports.map(r=>r.info));
  await assert.rejects(readGameLink(link.hash,false));
});

const fragment=data=>"#replay="+deflateSync(JSON.stringify(data)).toString("base64url");
test("resignation survives sharing and review for either color, including before the first reply",async()=>{
  for(const side of ["w","b"]){
    for(const line of [[],["e2e4"],["e2e4","e7e5"]]){
      const engines=side==="w" ? {w:null,b:fish} : {w:fish,b:null};
      const reports=line.flatMap((move,i)=>engines[i%2?"b":"w"]
        ? [{ply:i+1,move,budgetMs:20,info:{...info,pv:[move]}}] : []);
      const game={watch:false,ms:20,engines,moves:line,reports,ply:0,resigned:true};
      const restored=await readGameLink(new URL(await gameLink(game,base)).hash,false);
      assert.equal(restored.resigned,true);
      assert.equal(restored.side,side);
      assert.deepEqual(restored.moves,line);
      assert.equal(restored.reports.length,reports.length);
      const final=buildGame(restored.moves,restored.side,null,fish.name,restored.resigned);
      assert.equal(final.result,side==="w" ? "0-1":"1-0");
      assert.equal(final.end,(side==="w" ? "Black":"White")+" wins by resignation");
      assert.equal(final.board.fen(),buildGame(line,side).board.fen());
      assert.ok(final.board.pgn().trim().endsWith(final.result));
    }
  }
});

test("resignation cannot override a finished board or be added to Watch replays",async()=>{
  const played=moves.map((m,i)=>i%2 ? [m,20,{...info,pv:[m]}] : [m]);
  const engine=["jepafish",null];
  await assert.rejects(readGameLink(fragment([2,null,engine,20,4,played,"resigned"]),false));
  await assert.rejects(readGameLink(fragment([2,engine,["tiny",null],20,0,[],"resigned"]),true));
  await assert.rejects(readGameLink(fragment([2,null,engine,20,0,[],"won"]),false));
  assert.throws(()=>buildGame(moves,"b",null,"JEPAfish",true));
  assert.throws(()=>buildGame([],"w","Tiny JEPAfish","JEPAfish",true));
});

test("only legal moves, known engines, valid settings and bounded telemetry can be restored",async()=>{
  const first=["e2e4",20,{...info,pv:["e2e4"]}];
  const source=[1,["jepafish",null],null,20,1,[first]];
  const brokenInfo=[
    {pv:["d2d4"]},{pv:["e2e4","e2e3"]},{pv:Array(129).fill("e2e4")},
    {depth:{}},{timeMs:-1},{blendCp:[1]}, {mode:"greedy"},{engine:"<div>"},
    {path:"https://example.org/"},{current:[[3],[2]]},{openingVariation:1},
  ];
  const invalid=[
    "", "#replay=!", "#replay="+"a".repeat(100_000),fragment(source).slice(0,-3),
    fragment("x".repeat(600_000)),fragment({}),fragment([2,...source.slice(1)]),
    fragment([1,["../worker.js",null],...source.slice(2)]),
    fragment([1,["stockfish",9999],...source.slice(2)]),
    fragment([1,...source.slice(1,3),-1,1,[first]]),
    fragment([...source.slice(0,4),2,[first]]),
    fragment([...source.slice(0,5),[["e2e5"]]]),
    fragment([...source.slice(0,5),[first,["e7e5",20,info]]]),
    fragment([...source.slice(0,5),Array(769).fill(first)]),
    ...brokenInfo.map(bad=>fragment([...source.slice(0,5),[["e2e4",20,{...first[2],...bad}]]])),
  ];
  for(const hash of invalid)await assert.rejects(readGameLink(hash,false),/invalid or incomplete/);
  await assert.rejects(readGameLink(fragment([1,source[1],source[1],20,1,[first]]),true));
});
