import { usePreference } from "./ArenaPanels";
import React, { useEffect, useId, useRef, useState } from "react";
import { ChevronDown } from "lucide-react";
import { fishWorker, benchmarkWorker, active384 } from "./active384";
import SearchForecast, { usePrincipalLine, distance } from "./SearchForecast";
import PositionInsight from "./PositionInsight";
import ConceptComparison, {
  ConceptGrid,
  useModelReadings,
} from "./ConceptComparison";
import "./position-eval.css";

const labels = ["Material", "Space", "Activity", "King safety"];
const cp = (n) =>
  Number.isFinite(n) ? (n > 0 ? "+" : "") + (n / 100).toFixed(2) : "—";
const activeWorkers = [fishWorker, benchmarkWorker];
const archiveWorkers = [
  "engine/worker.js",
  "opponents/worker.js?engine=baseline",
];

// Changing the comparison leaves the JEPAfish worker and its line intact.
// Each reader accepts only the latest evaluation for its own model and FEN.
function useEvaluation(workers, index, path, fen) {
  const [result, setResult] = useState(null);
  const sequence = useRef(0);
  useEffect(() => {
    if (!path) return;
    const worker = new Worker(import.meta.env.BASE_URL + path);
    workers.current[index] = worker;
    return () => {
      worker.terminate();
      workers.current.splice(index, 1);
    };
  }, [workers, index, path]);
  useEffect(() => {
    if (!path) return;
    const worker = workers.current[index];
    const id = ++sequence.current;
    function failed() {
      setResult({
        fen,
        path,
        problem: "The evaluation worker could not start. Refresh to try again.",
      });
    }
    function receive({ data }) {
      if (data.type === "error" && (data.id == null || data.id === id)) {
        setResult({
          fen,
          path,
          problem: "Unable to evaluate this position. " + data.message,
        });
      } else if (data.type === "evaluation" && data.id === id) {
        setResult({ fen, path, info: data.info });
      }
    }
    worker.addEventListener("message", receive);
    worker.addEventListener("error", failed);
    worker.postMessage({ type: "evaluate", fen, id });
    return () => {
      worker.removeEventListener("message", receive);
      worker.removeEventListener("error", failed);
    };
  }, [fen, workers, index, path]);
  return path && result?.path === path && result.fen === fen ? result : {};
}

function StaticScore({ title, data, next, plies }) {
  return (
    <div className="pe-static">
      <div>
        <strong>{title}</strong>
        <b>{cp(data?.blendCp?.[2])}</b>
      </div>
      <small>
        {next
          ? distance(plies) + " · " + cp(next.blendCp?.[2])
          : "Current evaluation"}
      </small>
    </div>
  );
}

// JS readings retain unrounded values. Worker fallback is also used by archived studies.
function core(rows, fish, benchmark) {
  return labels.map((label, i) => {
    function pair(data) {
      const v = data?.current?.[i];
      return i === 0 ? v?.map((n) => n * 100) : v;
    }
    return {
      key: label,
      label,
      range: i === 0 ? "centipawns" : "0–100",
      fish: rows?.[i]?.fish ?? pair(fish),
      benchmark: rows?.[i]?.benchmark ?? pair(benchmark),
    };
  });
}

function Toggle({ label, checked, change }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      onClick={() => change(!checked)}
    >
      <i aria-hidden="true" />
      {label}
    </button>
  );
}

export default function PositionEval({
  fen,
  played,
  pending,
  recorded,
  gameOver = false,
  flip = false,
  study = false,
  compare: controlled,
  setCompare: changeCompare,
}) {
  const [savedCompare, saveCompare] = usePreference(
    "jepafish.compareBenchmark",
    true,
  );
  const [net, setNet] = usePreference("jepafish.netValues", false);
  const [open, setOpen] = useState(true);
  const panel = useId();
  const compare = controlled ?? savedCompare;
  const setCompare = changeCompare ?? saveCompare;
  const workers = useRef([]);
  const paths = study ? archiveWorkers : activeWorkers;
  const { info: fish, problem } = useEvaluation(workers, 0, paths[0], fen);
  const { info: base, problem: baseProblem } = useEvaluation(
    workers,
    1,
    compare ? paths[1] : null,
    fen,
  );
  const finished = gameOver || fish?.terminal;
  const line = usePrincipalLine({
    fen,
    workers,
    ready: !!fish && !study,
    finished,
    played,
    recorded,
    pending,
    compare,
  });
  const future = line.info;
  const baseline = compare ? line.baseline : null;
  const showLine = !study && !finished;
  const ahead = line.position ? distance(line.step) : "—";
  const readings = useModelReadings(
    fen,
    line.position,
    !study && open,
    compare,
  );
  const side = fen.split(" ")[1] === "w" ? "White" : "Black";
  const insight = (
    <PositionInsight
      fen={fen}
      flip={flip}
      workers={workers}
      ready={!!fish}
      finished={finished}
      problem={problem}
      study={study}
      compare={compare}
    />
  );
  return (
    <>
      {study && insight}
      <article className="position-eval">
        <h2>
          <button
            type="button"
            className="pe-title"
            aria-expanded={open}
            aria-controls={panel}
            onClick={() => setOpen((v) => !v)}
          >
            <span>Position concepts</span>
            <small>
              {study ? "Classic JEPAfish" : active384} · {side} to move
            </small>
            <ChevronDown size={17} aria-hidden="true" />
          </button>
        </h2>
        <div id={panel} hidden={!open}>
          <div className="pe-options" role="group" aria-label="Concept display">
            <Toggle label="Net Values" checked={net} change={setNet} />
            <Toggle
              label="Compare NNUE Benchmark"
              checked={compare}
              change={setCompare}
            />
          </div>
          {problem ? (
            <p role="alert">{problem}</p>
          ) : !fish ? (
            <p role="status">Evaluating this board…</p>
          ) : (
            <>
              <div className={"pe-evals" + (compare ? "" : " pe-single")}>
                <StaticScore
                  title="JEPAfish"
                  data={fish}
                  next={future}
                  plies={line.step}
                />
                {compare && (
                  <StaticScore
                    title="NNUE Benchmark"
                    data={base}
                    next={baseline}
                    plies={line.step}
                  />
                )}
              </div>
              {baseProblem && <p role="alert">{baseProblem}</p>}
              <div className="pe-key">
                <span>Static eval · White’s perspective</span>
                <span>
                  <b>White</b> {net ? "−" : "/"} <b>Black</b>
                </span>
              </div>
              <ConceptGrid
                current={core(readings.current, fish, base)}
                line={showLine ? core(readings.line, future, baseline) : null}
                {...{ compare, net, showLine, ahead }}
              />
              {!study && (
                <ConceptComparison
                  {...readings}
                  {...{ compare, net, showLine, ahead }}
                  unavailable={line.error || line.readError}
                />
              )}
              <details className="scoring">
                <summary>How to read these numbers</summary>
                <p>
                  The static score in pawns combines the learned value and the
                  material and piece placement rules in equal parts. Positive
                  scores favor White.
                </p>
                <p>
                  Net values subtract Black’s estimate from White’s before
                  rounding. A positive number means White has more of that
                  feature, including weaknesses such as doubled pawns.
                </p>
                {!study && (
                  <p>
                    The small board follows JEPAfish’s preferred line in
                    alpha-beta search. Select a move to see the concepts at that
                    position. Each move by either side counts as one ply. Search
                    depth can differ from the line length.
                  </p>
                )}
              </details>
            </>
          )}
        </div>
      </article>
      {!study && !finished && !problem && (
        <SearchForecast line={line} flip={flip} compare={compare} />
      )}
      {!study && insight}
    </>
  );
}
