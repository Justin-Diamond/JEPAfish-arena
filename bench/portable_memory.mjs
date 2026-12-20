// node bench/portable_memory.mjs          Recheck the published probe without writing.
// node bench/portable_memory.mjs --write  Refresh from the verified native probe.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { release } from "node:os";

const root = new URL("../", import.meta.url);
const source = new URL("runs/single/flagship-memory.json", root);
const target = new URL("public/study-data/portable-memory.json", root);
const write = process.argv[2] === "--write";
assert.deepEqual(process.argv.slice(2), write ? ["--write"] : []);
const saved = write ? null : JSON.parse(readFileSync(target));
const parts = ["public/engine/JEPAfish-live.wasm", "public/engine/JEPAfish-384.nnue",
  "public/engine/JEPAfish-live.pred", "public/engine/worker.js", "engine/headless.mjs"];
const files = parts.map(path => {
  const data = readFileSync(new URL(path, root));
  return { path, bytes: data.length, sha256: createHash("sha256").update(data).digest("hex") };
});
const packageBytes = files.slice(0, 3).reduce((n, f) => n + f.bytes, 0);
const withHostBytes = files.reduce((n, f) => n + f.bytes, 0);
const nodes = 8000;
const hashMiB = 16;

// A source checkout can use the embedded native cases without private run files.
let native = saved?.native;
if (write || existsSync(source)) {
  const probe = JSON.parse(readFileSync(source));
  const model = probe.models["Super JEPAfish"]; // OpenBench key for current JEPAfish.
  assert.deepEqual([probe.nodes, probe.hash_mib, probe.threads, model.mode], [nodes, hashMiB, 1, "super"]);
  assert.equal(model.sha256[model.model], files[1].sha256);
  assert.equal(model.sha256[model.predictor], files[2].sha256);
  native = {
    source: "bench/flagship_memory.py", platform: probe.os, arch: probe.architecture,
    executableSha256: model.sha256[model.engine], packageBytes: model.package_bytes,
    peakWorkingSetBytes: model.peak_working_set_bytes, cases: model.results,
  };
}
assert.equal(native.cases.length, 8);
assert.equal(new Set(native.cases.map(row => row.fen)).size, 8);

function search(row) {
  // Only the child is measured. Import the shipped CLI without loading the
  // controller or the other seven boards into its process.
  const child = spawnSync(process.execPath, ["--input-type=module", "-e",
    "await import('./engine/headless.mjs'); console.error(process.resourceUsage().maxRSS)",
    "--", "--model", "jepafish", "--nodes", String(nodes), "--fen", row.fen],
    { cwd: root, encoding: "utf8", windowsHide: true, timeout: 60000 });
  if (child.error) throw child.error;
  assert.equal(child.status, 0, child.stderr);
  const { type, move, info } = JSON.parse(child.stdout);
  const maxRSSKiB = Number(child.stderr.trim());
  assert.ok(Number.isSafeInteger(maxRSSKiB) && maxRSSKiB > 0);
  assert.deepEqual([type, info.mode, info.nodes, info.predictions, info.horizon],
    ["bestmove", "super", nodes, 1, 4]);
  const actual = { fen: row.fen, move, nodes: info.nodes, depth: info.depth,
    predictions: info.predictions, horizon: info.horizon, windowCp: info.windowCp };
  assert.deepEqual(actual, row);
  return maxRSSKiB;
}

const peakMiB = samples => Math.max(...samples) / 1024;
const maxRSSKiB = native.cases.map(search);
const result = {
  schema: 1, engine: "JEPAfish", parameters: 197633, nodes, hashMiB, searchThreads: 1,
  method: "One fresh headless Node.js process per native case, in listed order. Each process reports process.resourceUsage().maxRSS in KiB after search. Includes Node, WebAssembly and the hash table. Excludes the controller, OS and graphical interface.",
  checks: "Matched native best move, nodes, completed depth, forecast count, horizon and window width in every case.",
  platform: process.platform, release: release(), arch: process.arch, node: process.version, v8: process.versions.v8,
  packageBytes, withHostBytes, files, maxRSSKiB, peakMiB: peakMiB(maxRSSKiB), native,
};
if (write) {
  writeFileSync(target, JSON.stringify(result, null, 2) + "\n");
} else {
  for (const key of ["files", "packageBytes", "withHostBytes", "parameters", "nodes", "hashMiB", "searchThreads"])
    assert.deepEqual(saved[key], result[key]);
  assert.deepEqual(saved.native.cases, native.cases);
  assert.equal(saved.maxRSSKiB.length, native.cases.length);
  assert.equal(saved.peakMiB, peakMiB(saved.maxRSSKiB));
}
console.log("Matched 8 native searches. Peak including Node:", result.peakMiB.toFixed(2), "MiB");
