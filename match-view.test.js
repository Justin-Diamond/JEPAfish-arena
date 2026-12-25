import test from "node:test";
import assert from "node:assert/strict";
import { Chess } from "chess.js";
import { firstDecision, liveRoots, matchPlayer, recordedRoot, reportConcepts, staticReading } from "./match-view.js";

test("Super JEPAfish and its 48k control read identical weights with distinct static scores",()=>{
  const neural=matchPlayer("Neural JEPAfish (48k)",true);
  const blend=matchPlayer("Super JEPAfish (48k)",true);
  assert.equal(neural.name,"Super JEPAfish · 48k");
  const million=matchPlayer("Neural JEPAfish (1M)",true);
  assert.equal(million.name,"Super JEPAfish");
  assert.equal(million.model,"fish");
  assert.equal(million.neuralOnly,true);
  assert.equal(neural.model,blend.model);
  assert.equal(neural.rules,false);
  assert.equal(blend.rules,true);
  const computed={blendCp:[41,-10,15]};
  assert.deepEqual(staticReading(neural,null,computed),[41,null,41]);
  assert.deepEqual(staticReading(neural,{neuralOnlyCp:0},computed),[0,null,0]);
  assert.deepEqual(staticReading(blend,null,computed),computed.blendCp);
  assert.equal(matchPlayer("Neural JEPAfish (48k)",false).neuralOnly,false);
});

function replay() {
  const board = new Chess();
  const positions=[board.fen()];
  for(const m of ["e4", "e5", "Nf3", "Nc6"]) {
    board.move(m);
    positions.push(board.fen());
  }
  const frames=positions.map(()=>({engines:[{},{}]}));
  return {positions,frames,moves:board.history()};
}

test("book moves are skipped for an archived root or a report received after the move",()=>{
  const game=replay();
  assert.equal(firstDecision(game),0);
  for(const index of [3,2]) {
    game.frames[index].engines[0]={ply:2,pv:"2. Nf3 Nc6",depth:2};
    assert.equal(firstDecision(game),2);
    assert.equal(recordedRoot(game,2).frames.at(-1).fen,game.positions[4]);
    assert.equal(recordedRoot(game,4).report,undefined);
  }
});

test("one-ply policies have a real static scorer but no principal variation",()=>{
  for(const [mode,name] of [["greedy","Searchless JEPAfish"],["multioracle","Oracle JEPAfish"]]) {
    const game=replay();
    game.frames[2].engines[0]={ply:2,pv:"2. Nf3",mode,depth:1,candidates:29};
    assert.equal(recordedRoot(game,2).report.mode,mode);
    assert.deepEqual(recordedRoot(game,2).frames,[]);
    assert.equal(matchPlayer(name,true).model,"fish");
    assert.equal(matchPlayer(name,false).rules,false);
  }
});

test("live panels show verified lines for the selected board and preserve the search telemetry",()=>{
  const {positions}=replay();
  const white={side:"w",ply:1,move:"e2e4",before:positions[0],after:positions[1],
    pv:"1. e4 e5",info:{depth:2,pv:["e2e4","e7e5"],nodes:352,score:21}};
  const black={side:"b",ply:2,move:"e7e5",before:positions[1],after:positions[2],
    pv:"1... e5 2. Nf3",info:{depth:2,pv:["e7e5","g1f3"],score:35,tt:4,timeMs:20}};
  assert.deepEqual(liveRoots(positions[0],null,null),[]);
  const [a,b]=liveRoots(positions[1],black,white);
  assert.equal(a.previous,true);
  assert.equal(a.frames[0].fen,positions[1]);
  assert.equal(a.frames[1].fen,positions[2]);
  assert.equal(a.report.nodes,352);
  assert.equal(b.report.pv,black.pv);
  assert.equal(b.report.ply,1);
  assert.equal(b.report.eval,-.35);
  assert.equal(b.report.timeMs,20);
  assert.equal(b.report.tt,4);
  assert.equal(b.frames.at(-1).fen,positions[3]);
  assert.deepEqual(liveRoots(positions[3],null,white)[0].frames,[]);
  const single={...white,info:{...white.info,mode:"greedy",pv:["e2e4"],candidates:20}};
  assert.deepEqual(liveRoots(positions[0],single,null)[0].frames,[]);
  assert.equal(liveRoots(positions[0],single,null)[0].report.candidates,20);
});

test("player profiles enforce archive identity even for a familiar name",()=>{
  for(const name of ["Blind JEPAfish","Super Blind JEPAfish","Blind fixed window"]) {
    assert.equal(matchPlayer(name,true).blind,true);
    assert.equal(matchPlayer(name,true).model,"blind");
  }
  for(const name of ["Stockfish 19","LeWM-Chess","Weiss 2"]) {
    assert.equal(matchPlayer(name,true).rules,false);
  }
  assert.equal(matchPlayer("JEPAfish",false).model,null);
  assert.equal(matchPlayer("Oracle Benchmark NNUE",true).model,"benchmark");
  assert.equal(reportConcepts(null),null);
  assert.deepEqual(reportConcepts([[1,0],[0,0],[0,0],[0,0]])[0].fish,[100,0]);
});

test("flagship controls and Tiny players keep their own names and score sources",()=>{
  const checks=[
    ["Super JEPAfish","JEPAfish · live predictor","fish"],
    ["Classic Benchmark NNUE","NNUE Benchmark (4 labels)","regularBenchmark"],
    ["Super Benchmark NNUE","NNUE · fixed window","benchmark"],
    ["Super Blind JEPAfish","Latent JEPAfish · live predictor","blind"],
    ["JEPAfish 384 (1M)","JEPAfish","fish"],
    ["Benchmark NNUE 384 (1M)","NNUE Benchmark","benchmark"],
    ["Blind Benchmark NNUE","Latent NNUE","blindBenchmark"],
    ["Searchless JEPAfish","Tiny Searchless JEPAfish","fish"],
  ];
  for(const [raw,publicName,model] of checks){
    const p=matchPlayer(raw,true);
    assert.equal(p.name,publicName);
    assert.equal(p.model,model);
    assert.equal(p.rules,true);
    assert.equal(p.rulesOnly,false);
  }
  const pure=matchPlayer("Classical Benchmark",true);
  assert.equal(pure.name,"Classical Eval Benchmark");
  assert.equal(pure.rulesOnly,true);
  assert.equal(pure.model,undefined);
  assert.equal(matchPlayer("Classical Benchmark",false).rules,false);
});
