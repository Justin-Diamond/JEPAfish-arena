import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { initialsFor, logoFor } from "./badges.js";

const file = (name) => readFileSync(new URL(name, import.meta.url));
const json = (name) => JSON.parse(file(name).toString("utf8"));

test("Super Blind JEPAfish shares the fish logo and stays distinct from Smallbrain", () => {
  assert.equal(logoFor("Super Blind JEPAfish"), "./jepafish-320.webp");
  const badge = file("./public/" + logoFor("JEPAfish").slice(2));
  assert.ok(badge.length < 50_000);
  assert.equal(badge.toString("ascii", 8, 12), "WEBP");
  assert.equal(initialsFor("Super Blind JEPAfish"), "JF");
});

test("each external player has a distinct local image or readable monogram", () => {
  const field = json("./bench/field.json");
  const expectedFallbacks = new Set(["BE", "PC", "SB", "SP", "WE"]);
  const docs = file("./public/logos/README.md").toString("utf8");
  for (const name of Object.keys(field)) {
    const path = logoFor(name);
    assert.match(initialsFor(name), /^[A-Z]{2}$/, name);
    if (!path) {
      assert.ok(expectedFallbacks.delete(initialsFor(name)), name);
      continue;
    }
    assert.match(path, /^\.\/logos\/[a-z0-9-]+\.(png|gif|svg)$/);
    const bytes = file("./public/" + path.slice(2));
    assert.ok(bytes.length > 50);
    assert.ok(docs.includes(path.split("/").at(-1)), name);
    if (path.endsWith(".svg")) {
      assert.match(bytes.toString(), /<svg\b/);
      assert.doesNotMatch(
        bytes.toString(),
        /<script|<foreignObject|onload=|javascript:/i,
      );
    }
  }
  assert.equal(expectedFallbacks.size, 0);
  assert.notEqual(logoFor("TinyPawn David"), logoFor("TinyPawn Goliath"));
});

test("Benchmark NNUE and its historical labels have a distinct rook", () => {
  const mark = "./logos/benchmark-nnue.svg";
  assert.notEqual(mark, logoFor("JEPAfish"));
  const svg = file("./public/logos/benchmark-nnue.svg").toString();
  assert.match(svg, /<svg\b/);
  assert.doesNotMatch(svg, /<script|<foreignObject|onload=|javascript:/i);
  for (const name of [
    "Benchmark NNUE",
    " Benchmark  NNUE 7.98M ",
    "HQ supervised",
    "NNUE Baseline",
    "Baseline NNUE",
    "Baseline + handcrafted",
  ]) {
    assert.equal(logoFor(name), mark, name);
    assert.equal(initialsFor(name), "BN", name);
  }
});

test("live, historical and public engine labels agree", () => {
  for (const { name, group } of json("./championship.json").rows) {
    const path = logoFor(name);
    if (group === "Benchmark") {
      assert.equal(path, "./logos/benchmark-nnue.svg", name);
    } else if (group === "Candidate") {
      assert.equal(path, "./jepafish-320.webp", name);
    } else if (group === "Reference") {
      assert.equal(path, "./logos/stockfish.png", name);
    } else {
      assert.notEqual(path, "./jepafish-320.webp", name);
    }
  }
  for (const name of [
    "JEPAfish v1",
    "HQ flex6 foresight",
    "HQ flex6 guided",
    "HQ adaptive guided",
    "One ply",
    "JEPA Micro",
    "JEPA NNUE",
  ]) {
    assert.equal(logoFor(name), "./jepafish-320.webp", name);
  }
  for (const name of [
    "Stockfish 19 Lite",
    "Stockfish 19 (1900)",
    "SF16",
    "stockfish-19",
    " Stockfish  16 ",
  ]) {
    assert.equal(logoFor(name), "./logos/stockfish.png", name);
  }
  assert.equal(logoFor("ChessJEPA Difference"), "./logos/chessjepa.png");
  assert.equal(logoFor("ChessDux"), "./logos/chessgpt.svg");
  assert.equal(initialsFor("ChessDux"), "CD");
  assert.notEqual(logoFor("ChessDux"), logoFor("ChessJEPA Difference"));
  assert.equal(logoFor("LeWM-Chess"), "./logos/lewm.svg");
  assert.equal(initialsFor("LeWM-Chess"), "LW");
  assert.match(file("./public/logos/lewm.svg").toString(), /<svg\b/);
  assert.equal(logoFor("JEPAfish (supplement)"), "./jepafish-320.webp");
  assert.equal(
    logoFor("Benchmark NNUE (supplement)"),
    "./logos/benchmark-nnue.svg",
  );
  assert.equal(logoFor("Leela Chess Zero"), "./logos/lc0.svg");
  assert.equal(logoFor("../../malicious.png"), null);
  assert.equal(logoFor("https://example.com/x.png"), null);
  assert.equal(initialsFor("Unknown Player"), "UP");
  assert.equal(initialsFor(undefined), "?");
});

test("renamed engines preserve the correct family marks",()=>{
  for(const name of ["Tiny JEPAfish","Latent JEPAfish","Tiny Latent JEPAfish","Tiny Searchless JEPAfish"])
    assert.equal(logoFor(name),logoFor("JEPAfish"));
  for(const name of ["NNUE Benchmark","Tiny Latent NNUE Benchmark","Tiny NNUE Benchmark","Oracle NNUE Benchmark"])
    assert.equal(logoFor(name),logoFor("Benchmark NNUE"));
  assert.equal(initialsFor("Classical Eval Benchmark"),"CB");
});

test("JEPAminnow and all JEPAfish aliases share the family artwork", () => {
  const names = ["JEPAguppy", "JEPAminnow", "JEPAminnow (2403)", "Oracle JEPAfish", "JEPAfish Large"];
  for (const [raw, label] of Object.entries(json("./arena-names.json"))) {
    if (label.includes("JEPAfish")) names.push(raw, label);
  }
  for (const name of names) {
    assert.equal(logoFor(name), "./jepafish-320.webp", name);
    assert.equal(initialsFor(name), "JF", name);
  }
  for (const name of ["NNUE Minnow Benchmark", "NNUEminnow"])
    assert.equal(logoFor(name), logoFor("NNUE Benchmark"));
  assert.notEqual(logoFor("ChessJEPA Difference"), logoFor("JEPAminnow"));
});
