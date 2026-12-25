import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import {
  buildGame,
  openingSeed,
  outcome,
  playWorkers,
  playerNames,
  previewMoves,
  whiteScore,
} from "./play-game.js";
import { parse } from "./games.js";
import { formatSearch, liveSearchHistory, searchValue } from "./search-score.js";

test("search labels use the recorded score even when a board-only value is present", () => {
  const root = { ply: 28, eval: 4.79, blendCp: [-17, 106, 44] };
  assert.equal(formatSearch(root), "+4.79");
  assert.equal(searchValue(root, 15), 4.79);
  assert.equal(formatSearch({ eval: 0 }), "0.00");
  assert.equal(formatSearch(-0.0001), "0.00");
  assert.equal(formatSearch({ blendCp: root.blendCp }), "—");
  assert.equal(formatSearch({ eval: 16.85 }), "+16.85");
  assert.equal(formatSearch({ mate: 3 }), "M3");
  assert.equal(formatSearch({ mate: -2 }), "−M2");
  assert.equal(searchValue({ mate: 3 }), null);
  assert.equal(searchValue({ mate: 3 }, 1.5), 1.5);
  assert.equal(searchValue({ mate: -2 }, 15), -15);
});

test("browser history preserves the source ply, missing scores, and actual mate distance", () => {
  const history = liveSearchHistory([
    { side: "b", ply: 2, info: { score: -57 } },
    { side: "w", ply: 3, info: { score: 479 } },
    { side: "b", ply: 4, info: { mate: 2 } },
    { side: "w", ply: 5, info: {} },
  ], 5);
  assert.deepEqual(history.map(row => row.map(formatSearch)), [
    ["—", "—"], ["—", "+0.57"], ["+4.79", "+0.57"],
    ["+4.79", "−M2"], ["—", "−M2"], ["—", "−M2"],
  ]);
  assert.equal(history[3][0].ply, 2);
  assert.equal(history[5][1].ply, 3);
});

test("Watch starts the million-game 384 NNUE on either side, Play loads only JEPAfish", () => {
  for (const side of ["w", "b"]) {
    const fish = { [side]: "engine/worker.js?model=384" };
    assert.deepEqual(playWorkers(side, false), fish);
    assert.deepEqual(playWorkers(side, true), {
      ...fish,
      [side === "w" ? "b" : "w"]: "engine/worker.js?model=benchmark384",
    });
  }
  const weights = readFileSync(new URL("./public/engine/Benchmark-384.nnue", import.meta.url));
  assert.equal(weights.length, 151113 * 4);
  assert.equal(
    createHash("sha256").update(weights).digest("hex"),
    "41123c864870403fb20d2f9e14c38a35b889a71b4223e3f8848868f4b06ca855",
  );
});

test("watch exports a legal unranked PGN with Benchmark NNUE on either side", () => {
  const opponent = "Benchmark NNUE";
  for (const side of ["w", "b"]) {
    const line = ["f2f3", "e7e5", "g2g4", "d8h4"];
    const { board, result } = buildGame(line, side, opponent);
    const replay = parse(board.pgn());
    assert.equal(outcome(board), "Black wins by checkmate");
    assert.equal(result, "0-1");
    assert.equal(replay.result, result);
    assert.deepEqual(
      replay.names,
      side === "w" ? ["JEPAfish", opponent] : [opponent, "JEPAfish"],
    );
    assert.match(replay.opening, /Unranked exhibition/);
    assert.deepEqual(
      replay.moves.map((m) => m.lan),
      line,
    );
  }
});

test("human names are preserved in Play and engine scores use White's perspective", () => {
  assert.deepEqual(playerNames("w"), { w: "You", b: "JEPAfish" });
  assert.deepEqual(playerNames("b"), { w: "JEPAfish", b: "You" });
  assert.equal(whiteScore({ score: -23 }, "b"), "+0.23");
  assert.equal(whiteScore({ mate: 2 }, "b"), "−M2");
  assert.equal(whiteScore({}, "b"), "—");
});

test("each displayed principal variation starts at its own search position", () => {
  const { board } = buildGame(["e2e4"], "b", "Benchmark NNUE");
  assert.equal(
    previewMoves(board.fen(), ["e7e5", "g1f3", "b8c6"]),
    "1... e5 2. Nf3 Nc6",
  );
  assert.equal(previewMoves(board.fen(), ["d7d5", "a1a8"]), "1... d5");
  assert.equal(previewMoves(board.fen(), undefined), "");
  assert.equal(board.turn(), "b");
});

test("all challenge choices resolve to local workers with the correct Watch sides",async()=>{
  const { browserEngines, resolveOpponent }=await import("./browser-engines.js");
  assert.equal(resolveOpponent().id,"jepafish");
  assert.equal(resolveOpponent("jepafish",true).id,"nnue");
  assert.equal(resolveOpponent("../url").id,"jepafish");
  assert.equal(resolveOpponent("stockfish",false,-1).target,2400);
  assert.equal(resolveOpponent("stockfish",false,0).path,"opponents/stockfish/worker.js");
  const ids = new Set(browserEngines.map(p=>p.id));
  assert.equal(ids.size,browserEngines.length);
  for(const key of ["jepafish","minnow","guppy","nnue-minnow","nnue-guppy","searchless","nnue","classical","stockfish"])assert.ok(ids.has(key));
  for(const key of ["50k","500k","classic","latent","tiny-latent","tiny-nnue","tiny-latent-nnue"])assert.ok(!ids.has(key));
  for(const {id} of browserEngines){
    const player=resolveOpponent(id);
    assert.match(player.path,/^(engine|opponents)\//);
    assert.ok(readFileSync(new URL("./public/"+player.path,import.meta.url)).length>0);
    for(const side of ["w","b"]){
      assert.deepEqual(playWorkers(side,false,player),{[side]:player.path});
      if (id!=="jepafish") {
        const first=resolveOpponent();
        assert.deepEqual(playWorkers(side,true,player),{
          [side]:first.path,[side==="w"?"b":"w"]:player.path
        });
      }
    }
  }
});

test("Watch and all challenges vary only the first three turns per side",async()=>{
  const { challengeEngines } = await import("./browser-engines.js");
  const never=()=>assert.fail("Move choice should stay unchanged");
  for (const [watch,id] of [[true,"nnue"],[true,"jepafish"],...challengeEngines.map(p=>[false,p.id])]) {
    for (let ply=0;ply<20;ply++) {
      for (const control of ["nnue-minnow","nnue-guppy"]) assert.equal(openingSeed(false,control,ply,never),0);
      if (ply===0 || ply>6) assert.equal(openingSeed(watch,id,ply,never),0);
      else {
        assert.equal(openingSeed(watch,id,ply,()=>0),1);
        assert.equal(openingSeed(watch,id,ply,()=>1-Number.EPSILON),0x7fffffff);
      }
    }
  }
  const exhibition=buildGame([], "w", "NNUE Benchmark");
  const human=buildGame([], "w", null);
  assert.equal(exhibition.history.length,0);
  assert.equal(exhibition.board.fen(),human.board.fen());
  assert.match(exhibition.board.pgn(),/OpeningVariation/);
  assert.doesNotMatch(human.board.pgn(),/OpeningVariation/);
  const varied=buildGame(["e2e4","c7c5"],"w",null,"JEPAfish",false,true);
  assert.match(varied.board.pgn(),/OpeningVariation/);
});

test("both Watch seats round-trip through URLs, workers, PGN and player names",async()=>{
  const {browserEngines, browserMatch, setMatchParams, resolveOpponent}=await import("./browser-engines.js");
  for(const {id:w} of browserEngines)for(const {id:b} of browserEngines){
    if (w===b)continue;
    const challenger=resolveOpponent(w,false,1900);
    const opponent=resolveOpponent(b,false,0);
    const params=new URLSearchParams("watch=1&white=stale&whiteElo=99&opponent=missing&elo=888");
    setMatchParams(params,{challenger,opponent});
    const resolved=browserMatch(params,true);
    assert.deepEqual(resolved,{challenger,opponent});
    assert.deepEqual(playWorkers("w",true,opponent,challenger),{w:challenger.path,b:opponent.path});
    const {board}=buildGame([], "w", opponent.name, challenger.name);
    assert.equal(board.getHeaders().White,challenger.name);
    assert.equal(board.getHeaders().Black,opponent.name);
  }
  assert.equal(browserMatch(new URLSearchParams("white=nnue&opponent=nnue"),true).opponent.id,"jepafish");
  assert.equal(browserMatch(new URLSearchParams("opponent=500k"),false).opponent.id,"jepafish");
});

test("Challenge draws only when Random is selected and honors both requested sides",async()=>{
  const {challengeColor}=await import("./play-game.js");
  const never=()=>assert.fail("A chosen color must not be randomized");
  assert.equal(challengeColor("w",never),"w");
  assert.equal(challengeColor("b",never),"b");
  assert.equal(challengeColor("random",()=>0.49),"w");
  assert.equal(challengeColor("random",()=>0.5),"b");
});

test("review uses reports from the selected position and preserves the live game",async()=>{
  const {reviewPosition}=await import("./play-game.js");
  const {board,history}=buildGame(["e2e4","e7e5","g1f3","b8c6","f1b5"],"w","NNUE Benchmark");
  const pgn=board.pgn();
  const reports=history.map((move,i)=>({ply:i+1,before:move.before,after:move.after,side:move.color})).slice(2);
  const pending={ply:6,side:"b",before:board.fen()};
  const frame=cursor=>reviewPosition(board,history,reports,pending,cursor);
  const opening=frame(0);
  assert.equal(opening.fen,history[0].before);
  assert.equal(opening.move,undefined);
  assert.equal(opening.next,null);
  assert.deepEqual(opening.last,{w:null,b:null});
  const selected=frame(3);
  assert.equal(selected.fen,history[2].after);
  assert.equal(selected.turn,"b");
  assert.equal(selected.move.san,"Nf3");
  assert.equal(selected.reviewing,true);
  assert.equal(selected.played,reports[0]);
  assert.equal(selected.next,reports[1]);
  assert.deepEqual(selected.last,{w:reports[0],b:reports[1]});
  assert.equal(frame(2).played,null);
  assert.equal(frame(2).next,reports[0]);
  assert.equal(frame(null).next,pending);
  assert.equal(frame(null).played,reports.at(-1));
  assert.equal(frame(null).fen,board.fen());
  assert.equal(frame(null).reviewing,false);
  assert.equal(board.pgn(),pgn);
});

test("only the main NNUE is challengeable while Watch retains all controls", async () => {
  const { challengeEngines, browserMatch } = await import("./browser-engines.js");
  assert.deepEqual(challengeEngines.map(p=>p.id).filter(id=>id.startsWith("nnue")),["nnue"]);
  for (const id of ["nnue-minnow","nnue-guppy"]) {
    const params=new URLSearchParams({opponent:id});
    assert.equal(browserMatch(params,false).opponent.id,"nnue");
    assert.equal(browserMatch(params,true).opponent.id,id);
  }
});
