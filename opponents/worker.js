// Benchmark NNUE shares the worker protocol. Its supervised evaluator has no
// predictor, so the worker rejects explain requests on this engine.
"use strict";
const opponent = new URL(self.location.href).searchParams.get("engine") || "baseline";
if (opponent !== "baseline") {
  self.postMessage({ type: "error", message: "Unknown Watch opponent." });
} else {
  self.jepaOpponent = opponent;
  importScripts("../engine/worker.js");
}
