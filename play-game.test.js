import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import {
  buildGame,
  outcome,
  playWorkers,
  playerNames,
  previewMoves,
  whiteScore,
} from "./play-game.js";
import { parse } from "./games.js";

test("Watch starts the million-game 512 NNUE on either side, Play loads only JEPAfish", () => {
  for (const side of ["w", "b"]) {
    const fish = { [side]: "engine/worker.js?model=jepafish" };
    assert.deepEqual(playWorkers(side, false), fish);
    assert.deepEqual(playWorkers(side, true), {
      ...fish,
      [side === "w" ? "b" : "w"]: "opponents/worker.js?engine=baseline",
    });
  }
  const weights = readFileSync(new URL("./public/opponents/hq-baseline.nnue", import.meta.url));
  assert.equal(weights.length, 201481 * 4);
  assert.equal(
    createHash("sha256").update(weights).digest("hex"),
    "c7cf51e7c0c516d4c253f23f4123f0628123dd266ac3519780f76adecd7a4802",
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
  for(const key of ["jepafish","tiny","searchless","nnue","classical","stockfish"])assert.ok(ids.has(key));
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

test("only exhibitions include a book line, preserving board and PGN history", async()=>{
  const {nextOpening}=await import("./watch-openings.js");
  const line=nextOpening();
  const human=buildGame([], "w", null);
  assert.equal(human.history.length,0);
  assert.doesNotMatch(human.board.pgn(),/Opening/);
  for(const side of ["w","b"]){
    const {board,history}=buildGame(line.moves,side,"NNUE Benchmark","JEPAfish",line);
    assert.equal(board.getHeaders().Opening,line.name);
    assert.equal(board.getHeaders().OpeningId,line.id);
    assert.equal(+board.getHeaders().BookPlyCount,history.length);
    assert.deepEqual(history.map(m=>m.lan),line.moves);
    assert.equal(board.getHeaders()[side==="w"?"White":"Black"],"JEPAfish");
    assert.ok(board.pgn().includes(line.line));
  }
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
