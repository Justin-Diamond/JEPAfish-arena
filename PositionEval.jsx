import React, { useEffect, useRef, useState } from "react";
import { ruleTargets } from "./games";
import { horizonReason } from "./preview";
import PositionInsight from "./PositionInsight";
import "./position-eval.css";

const labels = ["Material", "Space", "Activity", "King safety"];
const cp = (n) =>
  Number.isFinite(n) ? (n > 0 ? "+" : "") + (n / 100).toFixed(2) : "—";
const workers = ["engine/worker.js", "opponents/worker.js?engine=baseline"];

function Pair({ pair }) {
  if (!pair) return <span>—</span>;
  const [a, b] = pair;
  const pct = a + b ? Math.min(100, Math.max(0, (100 * a) / (a + b))) : 50;
  return (
    <div
      className="pe-pair"
      aria-label={"White " + a.toFixed(1) + ", Black " + b.toFixed(1)}
    >
      <div>
        <b>{a.toFixed(1)}</b>
        <b>{b.toFixed(1)}</b>
      </div>
      <span>
        <i style={{ width: pct + "%" }} />
      </span>
    </div>
  );
}
function StaticScore({ title, data }) {
  const [neural, rules, total] = data.blendCp;
  return (
    <div className="pe-static">
      <div>
        <strong>{title}</strong>
        <b>{cp(total)}</b>
      </div>
      <small>
        NNUE {cp(neural)} · Rules {cp(rules)}
      </small>
    </div>
  );
}

// Re-evaluate both networks on the very same FEN, even during third-party replays.
// A request id prevents delayed worker messages from carrying across positions.
export default function PositionEval({
  fen,
  gameOver = false,
  flip = false,
  study = false,
}) {
  const [record, setRecord] = useState(null);
  const [problem, setProblem] = useState("");
  const current = useRef(null);
  const job = useRef(0);
  useEffect(() => {
    const pool = workers.map(
      (path) => new Worker(import.meta.env.BASE_URL + path),
    );
    current.current = pool;
    pool.forEach((w) => {
      w.onerror = () =>
        setProblem(
          "The evaluation worker could not start. Refresh to try again.",
        );
    });
    return () => {
      pool.forEach((w) => w.terminate());
      current.current = null;
    };
  }, []);
  useEffect(() => {
    const id = ++job.current,
      values = [];
    setProblem("");
    current.current.forEach((worker, i) => {
      worker.onmessage = ({ data }) => {
        if (id !== job.current || data.type === "ready") return;
        if (data.type === "error" && (data.id == null || data.id === id)) {
          setProblem("Unable to evaluate this position. " + data.message);
          return;
        }
        if (data.id !== id || data.type !== "evaluation") return;
        values[i] = data.info;
        if (values[0] && values[1])
          setRecord({ fen, fish: values[0], base: values[1] });
      };
      worker.postMessage({ type: "evaluate", fen, id });
    });
  }, [fen]);
  const { fish, base } = record?.fen === fen ? record : {};
  const finished = gameOver || fish?.terminal;
  const forecast = !finished && fish?.forecast;
  const ply = fish?.horizon;
  const side = fen.split(" ")[1] === "w" ? "White" : "Black";
  const rules = fish && ruleTargets(fen);
  const insight = (
    <PositionInsight
      fen={fen}
      flip={flip}
      workers={current}
      ready={!!fish}
      finished={finished}
      problem={problem}
      study={study}
    />
  );
  return (
    <>
      {study && insight}
      <article className="position-eval">
        <h2>
          Positional Concepts <small>{side} to move</small>
        </h2>
        {problem ? (
          <p role="alert">{problem}</p>
        ) : !fish ? (
          <p role="status">Evaluating this board…</p>
        ) : (
          <>
            <div className="pe-evals">
              <StaticScore title="JEPAfish" data={fish} />
              <StaticScore title="Benchmark NNUE" data={base} />
            </div>
            <div className="pe-key">
              <span>Static eval · White’s perspective</span>
              <span>
                <b>White</b> / <b>Black</b>
              </span>
            </div>
            <div className="pe-grid">
              <span>Concept</span>
              <span>
                Benchmark
                <br />
                NNUE now
              </span>
              <span>
                JEPAfish
                <br />
                now
              </span>
              <span className="pe-focus">
                JEPA forecast
                <br />
                {forecast ? "+" + ply + " plies" : "Game over"}
              </span>
              {labels.map((label, i) => (
                <React.Fragment key={label}>
                  <strong>{label}</strong>
                  <Pair pair={base.current[i]} />
                  <Pair pair={fish.current[i]} />
                  <Pair pair={forecast?.[i]} />
                </React.Fragment>
              ))}
            </div>
            {forecast && (
              <div className="pe-forecast">
                <span>
                  <b>+{ply} plies</b> · {horizonReason(fen)}
                </span>
                <span>
                  Neural value {cp(fish.blendCp[0])} →{" "}
                  <b>{cp(fish.forecastValueCp)}</b>
                </span>
              </div>
            )}
            <details className="scoring">
              <summary>How to read these numbers</summary>
              <p>
                Both evaluators read the displayed position, whichever engines
                played the game. Benchmark NNUE is the matched supervised
                network. Both average their current neural value with the same
                rule-based chess score. Positive values favor White. Search
                scores appear separately.
              </p>
              <p>
                JEPA predicts from this board. A ply is one move by one player.
                The default is six plies. Check, a promotion choice or four or
                more captures shorten it to four. With no tactical trigger and
                no captures it extends to eight. The projected value is neural
                only.
              </p>
              <p>
                For play, JEPAfish also forecasts from each candidate, starting
                one move later. The root adjustment is capped at ±16 centipawns.
                The four concepts are learned readouts and are not added to the
                score.
              </p>
              <p>
                Material is measured in pawns. Space, activity and king safety
                use 0–100. The training targets for this board, shown as White /
                Black, are below.
              </p>
              {rules.map((pair, i) => (
                <div className="pe-target" key={i}>
                  <b>{labels[i]}</b> {pair.map((v) => v.toFixed(1)).join(" / ")}
                </div>
              ))}
              <a href="./Championship.html#review">
                Evaluation formulas and results ↗
              </a>
            </details>
          </>
        )}
      </article>
      {!study && insight}
    </>
  );
}
