import test from "node:test";
import assert from "node:assert/strict";
import { Chess } from "chess.js";
import { ruleScore } from "./rule-score.js";

const at = (result, square) => result.pieces.find((p) => p.square === square);

test("the starting position balances and uses signed native material values", () => {
  const score = ruleScore(new Chess().fen());
  assert.equal(score.endgame, false);
  assert.equal(score.pieces.length, 32);
  assert.deepEqual([score.material, score.placement, score.total], [0, 0, 0]);
  for (const [file, value] of Object.entries({
    a: 500,
    b: 320,
    c: 330,
    d: 900,
    e: 0,
  })) {
    assert.equal(at(score, file + "1").material, value);
    assert.equal(at(score, file + "8").material, -value || 0);
  }
  assert.deepEqual(at(score, "b8"), {
    square: "b8",
    piece: "n",
    material: -320,
    placement: -10,
  });
  assert.deepEqual(at(score, "c1"), {
    square: "c1",
    piece: "B",
    material: 330,
    placement: 8,
  });
  assert.equal(at(score, "d1").placement, 0);
  for (const { material, placement } of score.pieces) {
    assert.ok(!Object.is(material, -0) && !Object.is(placement, -0));
  }
});

test("pawn advances and the seventh-rank rook bonus use each side's perspective", () => {
  const fen = "7k/R7/3p4/8/3P4/8/7r/K7 w - - 0 1";
  const score = ruleScore(fen);
  assert.deepEqual(score, ruleScore(fen.replace(" w ", " b ")));
  assert.equal(at(score, "a7").placement, 20);
  assert.equal(at(score, "h2").placement, -20);
  assert.equal(at(score, "d4").placement, 30);
  assert.equal(at(score, "d6").placement, -18);
  assert.equal(score.total, 12);
});

test("the king placement sign flips below 14 occupied squares including kings", () => {
  const fourteen = ruleScore("7k/pppppp2/8/8/3K4/8/PPPPPP2/8 w - - 0 1");
  const thirteen = ruleScore("7k/1ppppp2/8/8/3K4/8/PPPPPP2/8 w - - 0 1");
  assert.equal(fourteen.endgame, false);
  assert.equal(at(fourteen, "d4").placement, -36);
  assert.equal(fourteen.total, -36);
  assert.equal(thirteen.endgame, true);
  assert.equal(at(thirteen, "d4").placement, 48);
  assert.equal(thirteen.material, 100);
  assert.equal(thirteen.placement, 52);
  assert.equal(thirteen.total, 152);
});

test("the unblended totals match native blendCp[1] for test 627 game 1", () => {
  // Root FEN before each engine move, at plies 11, 12 and 75 of the PGN.
  for (const [fen, expected] of [
    ["r2qkb1r/ppp2ppp/2n2n2/3pp3/6b1/3P1NP1/PPPNPPBP/R1BQ1RK1 b kq - 4 6", -20],
    ["r2qk2r/ppp1bppp/2n2n2/3pp3/6b1/3P1NP1/PPPNPPBP/R1BQ1RK1 w kq - 5 7", -28],
    ["8/4r1k1/8/R1p1p2p/n1P1Bb2/3P1N2/5P2/7K b - - 0 38", -2],
  ]) {
    const score = ruleScore(fen);
    assert.equal(score.total, expected);
    assert.equal(
      score.pieces.reduce((sum, p) => sum + p.material + p.placement, 0),
      expected,
    );
  }
});
