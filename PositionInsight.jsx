import React, { useEffect, useId, useMemo, useRef, useState } from "react";
import { ChevronDown, Network } from "lucide-react";
import { defaultPieces } from "react-chessboard";
import {
  comparisonLines,
  rankPieces,
  signedCp,
  squareOrder,
} from "./insight.js";
import "./position-insight.css";

const metrics = {
  currentCp: "Current",
  forecastCp: "Forecast",
  swingCp: "Change",
};

function ForecastTest({ data, study }) {
  const { on, off } = useMemo(() => comparisonLines(data), [data]);
  return (
    <>
      <div className="ins-head">
        <strong>
          {on.move === off.move ? "Same top move" : "Top move changed"}
        </strong>
        <span>Fresh searches · 8,000-node limit each</span>
      </div>
      <div className="ins-lines">
        {[on, off].map((s, i) => (
          <div key={i}>
            <span>Forecast {i ? "off" : "on"}</span>
            <strong>{s.move}</strong>
            <b title="Search score in pawns, White’s perspective">{s.score}</b>
            <small title={s.nodes?.toLocaleString("en-US") + " nodes searched"}>
              Depth {s.depth}
            </small>
            <span className="ins-line">{s.pv}</span>
          </div>
        ))}
      </div>
      <div className="ins-bias">
        <span>
          After {on.move} · predicted change <b>{signedCp(on.delta)}</b>
        </span>
        <span>
          Applied adjustment <b>{signedCp(on.bias)}</b>
        </span>
      </div>
      <p>
        Both searches use JEPAfish’s learned evaluator and alpha-beta search.
        Search scores are in pawns from White’s perspective.{" "}
        {study
          ? "The paper compares these moves using a separate, deeper search."
          : "Fresh analysis can differ from recorded play."}
      </p>
    </>
  );
}

function PieceMap({ data, flip, metric, setMetric }) {
  const [selected, select] = useState(null);
  const list = useRef(null);
  const ranked = rankPieces(data.pieces, metric);
  const pieces = new Map(ranked.map((p) => [p.square, p]));
  const active = pieces.get(selected) ?? ranked[0];
  const peak = Math.abs(ranked[0][metric]);
  const order = squareOrder(flip);
  useEffect(() => {
    // Keep the selected row in view without scrolling the surrounding replay.
    const box = list.current;
    const row = box.querySelector('[aria-pressed="true"]');
    const bottom = row.offsetTop + row.offsetHeight;
    if (row.offsetTop < box.scrollTop) box.scrollTop = row.offsetTop;
    else if (bottom > box.scrollTop + box.clientHeight)
      box.scrollTop = bottom - box.clientHeight;
  }, [active.square, metric]);
  const label = (p) =>
    p.name +
    " on " +
    p.square +
    " · " +
    metrics[metric] +
    " " +
    signedCp(p[metric]);

  // One tab stop per group. Arrow keys stay inside the explanation and
  // never change the main replay position.
  function navigate(event) {
    const keys = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -1, ArrowDown: 1 };
    const step = keys[event.key];
    if (!step && !["Home", "End"].includes(event.key)) return;
    event.preventDefault();
    event.stopPropagation();
    const nodes = Array.from(event.currentTarget.querySelectorAll("button"));
    const i = nodes.indexOf(event.target.closest("button"));
    let next =
      nodes[
        event.key === "Home"
          ? 0
          : event.key === "End"
            ? nodes.length - 1
            : (i + step + nodes.length) % nodes.length
      ];
    // On the board, up/down seek the closest piece on the next occupied rank.
    if (
      event.currentTarget !== list.current &&
      ["ArrowUp", "ArrowDown"].includes(event.key)
    ) {
      const cell = order.indexOf(nodes[i].dataset.cell);
      let distance = Infinity;
      for (const node of nodes) {
        const other = order.indexOf(node.dataset.cell);
        const rows = ((other >> 3) - (cell >> 3)) * step;
        if (rows <= 0) continue;
        const d = 8 * rows + Math.abs((other % 8) - (cell % 8));
        if (d < distance) {
          distance = d;
          next = node;
        }
      }
    }
    select(next.dataset.cell);
    next.focus();
  }
  function control(p) {
    const chosen = p.square === active.square;
    return {
      "data-cell": p.square,
      "aria-pressed": chosen,
      "aria-label": label(p),
      tabIndex: chosen ? 0 : -1,
      type: "button",
      title: label(p),
      onClick: () => select(p.square),
    };
  }

  return (
    <>
      <div className="ins-head">
        <strong>Piece impact</strong>
        <div className="ins-tabs" role="group" aria-label="Heatmap values">
          {Object.entries(metrics).map(([key, title]) => (
            <button
              key={key}
              type="button"
              aria-pressed={metric === key}
              onClick={() => setMetric(key)}
            >
              {title}
              {key === "forecastCp" && " +" + data.horizon}
            </button>
          ))}
        </div>
      </div>
      <div className="ins-pieces">
        <div>
          <div
            className="ins-board"
            role="group"
            aria-label="Piece heatmap"
            onKeyDown={navigate}
          >
            {order.map((square, i) => {
              const p = pieces.get(square);
              const Piece = p && defaultPieces[p.icon];
              const val = p?.[metric];
              return (
                <div
                  key={square}
                  className={(i + (i >> 3)) % 2 ? "ins-dark" : ""}
                >
                  {i % 8 === 0 && <span>{square[1]}</span>}
                  {i >= 56 && <span>{square[0]}</span>}
                  {p && (
                    <button
                      {...control(p)}
                      style={{
                        "--color":
                          val < 0 ? "var(--ins-black)" : "var(--ins-white)",
                        "--heat":
                          (peak ? 100 * Math.sqrt(Math.abs(val) / peak) : 0) +
                          "%",
                      }}
                    >
                      <Piece />
                    </button>
                  )}
                </div>
              );
            })}
          </div>
          <div className="ins-scale">
            <span>− Black</span>
            <i aria-hidden="true" />
            <span>+ White</span>
          </div>
        </div>
        <div className="ins-list">
          <div aria-live="polite" className="ins-selection">
            <strong>
              {active.name} · {active.square}
            </strong>
            <div>
              {Object.entries(metrics).map(([key, title]) => (
                <span key={key} className={metric === key ? "ins-active" : ""}>
                  {title}
                  <b>{signedCp(active[key])}</b>
                </span>
              ))}
            </div>
          </div>
          <small>
            Ranked by absolute {metric === "swingCp" ? "change" : "impact"}
          </small>
          <div
            className="ins-rank"
            ref={list}
            role="group"
            aria-label="Ranked pieces"
            onKeyDown={navigate}
          >
            {ranked.map((p, i) => (
              <button key={p.square} {...control(p)}>
                <small>{i + 1}</small>
                <span>{p.name}</span> {p.square}
                <b className={p[metric] < 0 ? "ins-negative" : ""}>
                  {signedCp(p[metric])}
                </b>
              </button>
            ))}
          </div>
        </div>
      </div>
      <p>
        Select a piece to inspect its impact on the neural value. Change is
        forecast minus current impact. 100 cp equals one pawn.
      </p>
      <details className="scoring">
        <summary>How the heatmap works</summary>
        <p>
          JEPAfish hides one piece at a time from the network’s inputs. Each
          value is the full neural score minus the score with that piece hidden.
          The forecast starts from this board and stays at {data.horizon} plies.
          Brighter colors indicate a larger effect within the selected view.
        </p>
        <p>
          These altered inputs can represent impossible boards. The engine
          searches only the original position. Piece effects interact, so they
          cannot be added together or used to prove why a move was chosen.
        </p>
      </details>
    </>
  );
}

export default function PositionInsight({
  fen,
  flip,
  workers,
  ready,
  finished,
  problem,
  study,
}) {
  const [open, setOpen] = useState(
    () => new URLSearchParams(location.search).get("explain") === "1",
  );
  const [record, setRecord] = useState(null);
  const [metric, setMetric] = useState("swingCp");
  const sequence = useRef(0);
  const panel = useId();
  const current = record?.fen === fen ? record : null;
  const section = useRef(null);
  const linked = useRef(!study && open && location.hash === "#explain");
  useEffect(() => {
    if (linked.current && current && open) {
      linked.current = false;
      section.current.scrollIntoView({ block: "start" });
    }
  }, [current, open]);
  useEffect(() => {
    if (!open || !ready || finished || problem || current) return;
    // Negative IDs isolate these messages from PositionEval's positive IDs.
    // Never use either of the workers that are actually playing a game.
    const worker = workers.current[0];
    const id = --sequence.current;
    const listener = ({ data }) => {
      if (data.id !== id) return;
      if (data.type === "error") setRecord({ fen, error: data.message });
      if (data.type === "explanation" && data.fen === fen) setRecord(data);
    };
    worker.addEventListener("message", listener);
    const delay = setTimeout(
      () => worker.postMessage({ type: "explain", fen, id }),
      420,
    );
    const limit = setTimeout(
      () => setRecord({ fen, error: "Analysis timed out." }),
      15000,
    );
    return () => {
      clearTimeout(delay);
      clearTimeout(limit);
      worker.removeEventListener("message", listener);
    };
  }, [open, ready, finished, problem, fen, current, workers]);

  return (
    <article
      className="insight"
      id={study ? undefined : "explain"}
      ref={section}
    >
      <button
        className="ins-trigger"
        type="button"
        aria-expanded={open}
        aria-controls={panel}
        onClick={() => setOpen(!open)}
      >
        <Network size={17} aria-hidden="true" />
        <strong>Explain this position</strong>
        <small>Forecast test · Piece heatmap</small>
        <ChevronDown size={17} aria-hidden="true" />
      </button>
      <div id={panel} hidden={!open}>
        {open &&
          (finished ? (
            <p role="status">
              Game over. Select an earlier position to inspect it.
            </p>
          ) : problem || current?.error ? (
            <p role="alert">
              {problem || current.error}
              {!problem && (
                <button type="button" onClick={() => setRecord(null)}>
                  Retry
                </button>
              )}
            </p>
          ) : !current || !ready ? (
            <p role="status">
              Comparing moves with and without forecast scoring…
            </p>
          ) : (
            <>
              <ForecastTest data={current} study={study} />
              <PieceMap
                key={fen}
                data={current}
                flip={flip}
                metric={metric}
                setMetric={setMetric}
              />
            </>
          ))}
      </div>
    </article>
  );
}
