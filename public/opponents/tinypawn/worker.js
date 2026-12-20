// TinyPawn v1 by Xavier Tardy, adapted for the Arena. See README.txt and LICENSE.txt.
"use strict";

const models = new Map([
  ["david", ["david.wasm", "david.bin", "06b2283e65685de669eacff19967eadf9f04c2625e374a9853a2760072e46017"]],
  ["goliath", ["goliath.wasm", "goliath.bin", "7e92022c73b86647407eebef59f2979704fb57ff8c02ad0a598997c37ce729dd"]],
]);
const model = new URL(self.location.href).searchParams.get("model");
const encoder = new TextEncoder(), decoder = new TextDecoder();

async function load(file) {
  const response = await fetch(new URL(file, self.location.href));
  if (!response.ok) throw Error("Cannot load TinyPawn " + file);
  return new Uint8Array(await response.arrayBuffer());
}

async function start() {
  if (!models.has(model)) throw Error("Unknown TinyPawn model.");
  const [wasm, binary, digest] = models.get(model);
  const [module, weights] = await Promise.all([load(wasm), load(binary)]);
  if (self.crypto?.subtle) {
    const sha = new Uint8Array(await crypto.subtle.digest("SHA-256", weights));
    if (Array.from(sha, n => n.toString(16).padStart(2, "0")).join("") !== digest)
      throw Error("TinyPawn weight mismatch.");
  }
  const { instance } = await WebAssembly.instantiate(module, {
    arena: { milliseconds: () => Math.floor(performance.now()) },
  });
  const engine = instance.exports;
  engine._initialize();
  const addr = engine.reserve_weights(weights.length);
  if (!addr) throw Error("Wrong TinyPawn model size.");
  new Uint8Array(engine.memory.buffer).set(weights, addr);
  const input = engine.start();
  if (!input) throw Error("TinyPawn initialization failed.");
  return (text, openingSeed = 0) => {
    const bytes = encoder.encode(text + "\0");
    if (bytes.length > 16384) throw Error("Move history is too long.");
    new Uint8Array(engine.memory.buffer).set(bytes, input);
    const ptr = engine.command(openingSeed);
    const result = new Uint8Array(engine.memory.buffer, ptr, 512);
    const output = decoder.decode(result.subarray(0, result.indexOf(0)));
    if (output.includes("info string error:")) throw Error(output.trim());
    return output;
  };
}

const movePattern = /^[a-h][1-8][a-h][1-8][qrbn]?$/;
function position(command, { fen = "", moves = [] }) {
  if (!Array.isArray(moves) || moves.length > 2500 ||
      moves.some(m => typeof m !== "string" || !movePattern.test(m))) throw Error("Invalid moves.");
  if (typeof fen !== "string" || fen.length > 98) throw Error("Invalid position.");
  if (fen) {
    const [board, turn, rights, ep, half, full, extra] = fen.split(" ");
    const ranks = board.split("/");
    if (extra !== undefined || !/^[wb]$/.test(turn) || !rights || !/^(?:-|K?Q?k?q?)$/.test(rights) ||
        !/^(?:-|[a-h][36])$/.test(ep) || !/^\d{1,3}$/.test(half) || !/^[1-9]\d{0,3}$/.test(full) ||
        ranks.length !== 8 || ranks.some(r => !/^[pnbrqkPNBRQK1-8]+$/.test(r) ||
          /\d\d/.test(r) || r.replace(/\d/g, n => ".".repeat(+n)).length !== 8) ||
        board.split("k").length !== 2 || board.split("K").length !== 2 ||
        /[pP]/.test(ranks[0] + ranks[7]) || (board.match(/[a-z]/g) || []).length > 16 ||
        (board.match(/[A-Z]/g) || []).length > 16) throw Error("Invalid position.");
  }
  // Replaying the entire history preserves TinyPawn's repetition avoidance.
  if (moves.length) {
    command("position startpos moves " + moves.join(" "));
    if (fen && command("d").trim() !== "info string fen " + fen)
      throw Error("Move history does not match the position.");
  } else {
    command(fen ? "position fen " + fen : "position startpos");
  }
}

function choose(command, data) {
  position(command, data);
  const seed = Number.isInteger(data.openingSeed) && data.openingSeed > 0 &&
    data.openingSeed <= 0x7fffffff && data.moves?.length < 6 ? data.openingSeed : 0;
  // Native TinyPawn always runs one policy pass, irrespective of the clock.
  const before = performance.now();
  const output = command("go", seed);
  const move = output.match(/^bestmove (\S+)$/m)?.[1];
  if (!movePattern.test(move)) throw Error("No legal TinyPawn move.");
  const info = { pv: [move], timeMs: Math.round(performance.now() - before) };
  if (output.includes("info string forced move")) {
    info.forced = true;
  } else {
    const score = output.match(/info depth (\d+) score cp (-?\d+) nodes (\d+)/);
    const policy = output.match(/info string winprob (\d+) legal (\d+)/);
    if (!score || !policy) throw Error("Incomplete TinyPawn response.");
    Object.assign(info, {
      depth: +score[1], score: +score[2], nodes: +score[3],
      winProbability: +policy[1] / 1000, legalMoves: +policy[2],
    });
    if (seed) info.openingVariation = true;
  }
  return { type: "bestmove", id: data.id, move, info };
}

const ready = start();
ready.then(() => self.postMessage({ type: "ready" }),
  error => self.postMessage({ type: "error", message: error.message }));
self.onmessage = async ({ data }) => {
  if (data?.type !== "go") return;
  try {
    self.postMessage(choose(await ready, data));
  } catch (error) {
    self.postMessage({ type: "error", id: data.id, message: error.message });
  }
};
