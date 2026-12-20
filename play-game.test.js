import test from "node:test";
import assert from "node:assert/strict";
import {
  buildGame,
  outcome,
  playerNames,
  previewMoves,
  whiteScore,
} from "./play-game.js";
import { parse } from "./games.js";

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
