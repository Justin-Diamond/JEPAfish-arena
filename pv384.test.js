import test from "node:test";
import assert from "node:assert/strict";
import { Chess } from "chess.js";
import { readFileSync } from "node:fs";
import { principalFrames,searchLine } from "./preview.js";
import { displayedConcepts } from "./dozen.js";

const root=new Chess().fen();
const played={before:root,after:new Chess().move("e4").after,move:"e2e4",info:{pv:["e2e4","c7c5","g1f3"]}};
test("step zero always matches the main board and the chosen move is only counted once",()=>{
  const a=principalFrames(root,played);
  const b=principalFrames(played.after,played,true);
  assert.equal(a.length-1,3);
  assert.equal(b.length-1,2);
  assert.deepEqual(a.slice(1).map(f=>f.fen),b.map(f=>f.fen));
  assert.equal(a.at(-1).fen,searchLine(root,"1. e4 c5 2. Nf3").at(-1).fen);
  assert.equal(a[1].move.san,"e4");
});
test("discard stale positions and unverified PV data",()=>{
  assert.deepEqual(principalFrames(root,played,true),[]);
  assert.deepEqual(principalFrames(played.after,played),[]);
  for(const pv of [["d2d4"],["e2e4","a1a8"],["e2e4","--"]]){
    assert.deepEqual(principalFrames(root,{...played,info:{pv}}),[]);
  }
  assert.equal(principalFrames(root,{...played,info:{pv:[]}}).length,2);
  assert.deepEqual(principalFrames(played.after,{...played,info:{pv:["e2e4"]}},true),[]);
});
test("both 384 networks supply their own measurements in the displayed units",()=>{
  const weights=["JEPAfish","Benchmark"].map(name=>new Float32Array(Uint8Array.from(readFileSync(new URL("./public/engine/"+name+"-384.nnue",import.meta.url))).buffer));
  const view=displayedConcepts(played.after,...weights);
  const swapped=displayedConcepts(played.after,...weights.reverse());
  assert.equal(view.length,12);
  assert.equal(view[0].range,"centipawns");
  assert.ok(view[0].fish.every(n=>n>3500&&n<=4000));
  assert.notDeepEqual(view.map(r=>r.fish),view.map(r=>r.benchmark));
  for(const [i,row] of view.entries()){
    assert.deepEqual(row.fish,swapped[i].benchmark);
    assert.deepEqual(row.benchmark,swapped[i].fish);
    assert.ok(!("rule" in row));
    const limit={"centipawns":4000,"0–100":100,"0–1":1}[row.range];
    assert.ok([...row.fish,...row.benchmark].every(v=>v>=0&&v<=limit));
  }
});
