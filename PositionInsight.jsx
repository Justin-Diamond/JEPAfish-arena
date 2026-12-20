import React, { useEffect, useId, useMemo, useRef, useState } from "react";
import { ChevronDown, Maximize2, Minimize2, Network } from "lucide-react";
import { defaultPieces } from "react-chessboard";
import {
  comparisonLines,
  rankPieces,
  signedCp,
  squareOrder,
} from "./insight.js";
import "./position-insight.css";

const archiveMetrics = {
  currentCp: "Current",
  forecastCp: "Forecast",
  swingCp: "Change",
};

const modeKey = "jepafish:piece-heatmap";

function initialView() {
  if (
    new URLSearchParams(globalThis.location?.search).get("explain") === "1" ||
    globalThis.location?.hash === "#explain"
  ) {
    return { expanded: true, minimized: false };
  }
  try {
    const view = JSON.parse(globalThis.localStorage.getItem(modeKey));
    return {
      expanded: view?.expanded === true,
      minimized: view?.minimized === true,
    };
  } catch {
    return { expanded: false, minimized: false };
  }
}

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

function PieceMap({ data, flip, metric, setMetric, compact }) {
  const metrics = !!data.model ? { currentCp: "Current" } : archiveMetrics;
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
    const row = box?.querySelector('[aria-pressed="true"]');
    if (!row) return;
    const bottom = row.offsetTop + row.offsetHeight;
    if (row.offsetTop < box.scrollTop) box.scrollTop = row.offsetTop;
    else if (bottom > box.scrollTop + box.clientHeight)
      box.scrollTop = bottom - box.clientHeight;
  }, [active.square, metric, compact]);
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
      {!compact && (
        <div className="ins-head">
          <strong>Piece impact</strong>
          {!data.model && (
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
          )}
        </div>
      )}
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
        {compact ? (
          <div className="ins-brief" aria-live="polite" aria-atomic="true">
            <small>Neural impact</small>
            <strong>
              {active.name} · {active.square}
            </strong>
            <b className={active[metric] < 0 ? "ins-negative" : ""}>
              {signedCp(active[metric])}
            </b>
            <span>
              {active[metric] === 0
                ? "Neutral"
                : active[metric] > 0
                  ? "Favors White"
                  : "Favors Black"}
            </span>
            <small>Select a piece to inspect it.</small>
          </div>
        ) : (
          <div className="ins-list">
            <div aria-live="polite" className="ins-selection">
              <strong>
                {active.name} · {active.square}
              </strong>
              <div>
                {Object.entries(metrics).map(([key, title]) => (
                  <span
                    key={key}
                    className={metric === key ? "ins-active" : ""}
                  >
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
        )}
      </div>
      {!compact && (
        <>
          <p>
            Select a piece to inspect its impact on the neural value.{" "}
            {!data.model && "Change is forecast minus current impact."} 100 cp
            equals one pawn.
          </p>
          <details className="scoring">
            <summary>How the heatmap works</summary>
            <p>
              The heatmap hides one piece at a time from the network’s inputs.
              Each value is the full neural score minus the score with that
              piece hidden. A piece can affect many activations. Each side’s
              material reading estimates its total material. The heatmap
              includes all features used by the neural value head and excludes
              search and the separate rules score.{" "}
              {!data.model && (
                <>
                  The forecast starts from this board and stays at{" "}
                  {data.horizon} plies.
                </>
              )}
              Brighter colors indicate a larger effect within the selected view.
            </p>
            <p>
              These altered inputs can represent impossible boards. The engine
              searches only the original position. Piece effects interact, so
              they cannot be added together or used to prove why a move was
              chosen.
            </p>
          </details>
        </>
      )}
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
  compare = true,
}) {
  const [studyOpen, setStudyOpen] = useState(
    () =>
      new URLSearchParams(globalThis.location?.search).get("explain") === "1",
  );
  const [view, setView] = useState(initialView);
  const open = study ? studyOpen : !view.minimized;
  const expanded = study || view.expanded;
  function changeView(next) {
    setView(next);
    try {
      globalThis.localStorage.setItem(modeKey, JSON.stringify(next));
    } catch {
      // Keep the controls usable if a private browsing session blocks storage.
    }
  }
  const [record, setRecord] = useState(null);
  const [metric, setMetric] = useState(study ? "swingCp" : "currentCp");
  const [selectedSide, setSide] = useState(0);
  const side = !study && compare ? selectedSide : 0;
  const sequence = useRef(0);
  const panel = useId();
  const current =
    record &&
    record.fen === fen &&
    record.side === side &&
    record.study === study &&
    record.compare === compare
      ? record
      : null;
  const section = useRef(null);
  const linked = useRef(
    !study && open && globalThis.location?.hash === "#explain",
  );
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
    let worker;
    const id = --sequence.current;
    const context = { fen, side, study, compare };
    const listener = ({ data }) => {
      if (data.id !== id) return;
      if (data.type === "error") setRecord({ ...context, error: data.message });
      if (data.type === "explanation" && data.fen === fen)
        setRecord({ ...data, ...context });
    };
    const delay = setTimeout(
      () => {
        // The parent replaces its workers when comparison is toggled. Subscribe
        // after those effects run, even when the displayed FEN stays the same.
        worker = workers.current?.[side];
        if (!worker) {
          setRecord({ ...context, error: "Evaluation worker unavailable." });
          return;
        }
        worker.addEventListener("message", listener);
        worker.postMessage({ type: "explain", fen, id });
      },
      study ? 420 : 90,
    );
    const limit = setTimeout(
      () => setRecord({ ...context, error: "Analysis timed out." }),
      15000,
    );
    return () => {
      clearTimeout(delay);
      clearTimeout(limit);
      worker?.removeEventListener("message", listener);
    };
  }, [
    open,
    ready,
    finished,
    problem,
    fen,
    current,
    workers,
    side,
    compare,
    study,
  ]);

  const mode = !open ? "minimized" : expanded ? "expanded" : "compact";
  const toggleLabel = open ? "Minimize piece heatmap" : "Restore piece heatmap";
  const headerLabel =
    open && expanded ? "Show compact piece heatmap" : "Expand piece heatmap";
  return (
    <article
      className={study ? "insight" : "insight ins-" + mode}
      id={study ? undefined : "explain"}
      ref={section}
    >
      {study ? (
        <button
          className="ins-trigger"
          type="button"
          aria-expanded={open}
          aria-controls={panel}
          onClick={() => setStudyOpen(!open)}
        >
          <Network size={17} aria-hidden="true" />
          <strong>Explain this position</strong>
          <small>Historical forecast test</small>
          <ChevronDown size={17} aria-hidden="true" />
        </button>
      ) : (
        <div className="ins-toolbar">
          <button
            className="ins-trigger"
            type="button"
            aria-label={headerLabel}
            title={headerLabel}
            aria-expanded={open && expanded}
            aria-controls={panel}
            onClick={() =>
              changeView({ expanded: !open || !expanded, minimized: false })
            }
          >
            <Network size={17} aria-hidden="true" />
            <strong>Piece heatmap</strong>
            {open && (
              <small>
                {expanded ? (
                  <Minimize2 size={13} aria-hidden="true" />
                ) : (
                  <Maximize2 size={13} aria-hidden="true" />
                )}
                {expanded ? "Compact" : "Expand"}
              </small>
            )}
          </button>
          <button
            className="ins-toggle"
            type="button"
            aria-controls={panel}
            aria-expanded={open}
            aria-label={toggleLabel}
            title={toggleLabel}
            onClick={() => changeView({ ...view, minimized: open })}
          >
            <ChevronDown size={17} aria-hidden="true" />
          </button>
        </div>
      )}
      <div id={panel} hidden={!open}>
        {open && !study && compare && !problem && !finished && (
          <div
            className="ins-tabs ins-models"
            role="group"
            aria-label="Heatmap engine"
          >
            {["JEPAfish", "NNUE Benchmark"].map((name, i) => (
              <button
                type="button"
                onClick={() => setSide(i)}
                key={name}
                aria-pressed={side === i}
              >
                {name}
              </button>
            ))}
          </div>
        )}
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
            <p className="ins-wait" role="status">
              Reading piece impacts…
            </p>
          ) : (
            <>
              {study && <ForecastTest data={current} study={study} />}
              <PieceMap
                key={fen}
                data={current}
                flip={flip}
                metric={study ? metric : "currentCp"}
                setMetric={setMetric}
                compact={!expanded}
              />
            </>
          ))}
      </div>
    </article>
  );
}
