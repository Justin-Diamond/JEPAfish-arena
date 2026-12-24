// One-shot local host for the exact WebAssembly worker used in the Arena.
import { readFileSync } from "node:fs";
import { parseArgs } from "node:util";

const usage = `JEPAfish • offline position analysis

  node engine/headless.mjs [--nodes N | --ms N | --evaluate | --explain] [e2e4 e7e5 ...]
  node engine/headless.mjs [--nodes N | --ms N | --evaluate | --explain] --fen "FEN"

Moves use UCI coordinates from the initial board. Omit them for the initial board.
Search defaults to 8,000 nodes. Choose --model jepafish for live prediction,
--model benchmark (alias fixed384) for the matched 12-label NNUE, --model archived201 for the old
201k full-window control, --model 384 or --model benchmark384 for
the Tiny players, --model minnow for JEPAminnow, --model guppy for labeled JEPAguppy, or --model classic for the legacy default. Use --evaluate for a static reading. The classic model also supports
--explain for forecast scoring and piece sensitivity. Output is JSON.`;

function limit(name, raw, min, max) {
  if (!/^\d+$/.test(raw) || Number(raw) < min || Number(raw) > max) {
    throw Error(`--${name} must be an integer between ${min} and ${max}.`);
  }
  return Number(raw);
}

async function main() {
  const { values, positionals: moves } = parseArgs({
    allowPositionals: true,
    options: {
      help: { type: "boolean", short: "h" },
      model: { type: "string", default: "classic" },
      evaluate: { type: "boolean" },
      explain: { type: "boolean" },
      fen: { type: "string" },
      nodes: { type: "string" },
      ms: { type: "string" },
    },
  });
  if (values.help) return console.log(usage);
  if (!["jepafish","benchmark","archived201","fixed384","classic","384","minnow","guppy","benchmark384"].includes(values.model))
    throw Error("Choose --model jepafish, benchmark, archived201, fixed384, classic, minnow, guppy, 384 or benchmark384.");
  if (values.model !== "classic" && values.explain)
    throw Error("--explain requires the classic model's live predictor.");
  if (values.fen !== undefined && (!values.fen.trim() || moves.length)) {
    throw Error("Supply a nonempty FEN or a sequence of moves.");
  }
  const modes = [values.nodes, values.ms, values.evaluate, values.explain];
  if (modes.filter((v) => v !== undefined).length > 1) {
    throw Error("Choose one of --nodes, --ms, --evaluate and --explain.");
  }
  const type = values.evaluate ? "evaluate" : values.explain ? "explain" : "go";
  const request = { type, fen: values.fen, moves };
  if (values.ms !== undefined) request.ms = limit("ms", values.ms, 20, 10000);
  else if (type === "go") request.nodes = limit("nodes", values.nodes ?? "8000", 128, 1000000);

  // Supply the worker's two browser APIs locally. All assets are local
  // and the engine never makes a network request.
  const worker = new URL("../public/engine/worker.js", import.meta.url);
  const regular = values.model === "archived201";
  const location = regular ? new URL("../opponents/worker.js?engine=baseline",worker) : worker;
  if (!regular && values.model !== "classic")
    location.searchParams.set("model", values.model === "fixed384" ? "benchmark" : values.model);
  let response;
  globalThis.self = { location, postMessage: (msg) => { response = msg; } };
  if (regular) self.jepaOpponent = "baseline";
  // The worker only needs these two fields. Skip Node's HTTP stack and avoid
  // copying the larger network buffers on machines with limited RAM.
  globalThis.fetch = async (url) => ({
    ok: true,
    arrayBuffer() {
      const { buffer, byteOffset, byteLength } = readFileSync(url);
      return byteLength === buffer.byteLength ? buffer : buffer.slice(byteOffset, byteOffset + byteLength);
    },
  });
  await import(worker.href);
  await self.onmessage({ data: request });
  if (response.type === "error") throw Error(response.message);
  console.log(JSON.stringify(response, null, 2));
}

try {
  await main();
} catch (error) {
  console.error("JEPAfish:", error.message);
  process.exitCode = 1;
}
