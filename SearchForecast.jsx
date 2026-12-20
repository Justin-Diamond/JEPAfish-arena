import React, { useEffect, useId, useMemo, useState, useRef } from "react";
import {
  ChevronLeft,
  ChevronRight,
  Maximize2,
  Minimize2,
  Minus,
  Plus,
} from "lucide-react";
import { Chess } from "chess.js";
import { Diagram } from "./Lookahead";
import { principalFrames, searchLine } from "./preview";
import {
  forecastKey,
  forecastView,
  nextView,
  rootPly,
  previewMove,
  readPreview,
} from "./search-forecast";
import "./search-forecast.css";

export const distance = (n) => "+" + n + (n === 1 ? " ply" : " plies");
const value = (n) =>
  Number.isFinite(n) ? (n > 0 ? "+" : "") + (n / 100).toFixed(2) : "—";

// Every board comes from one legal PV rooted at the displayed FEN. Position
// changes invalidate both the worker search and any pending static readout.
export function usePrincipalLine({
  fen,
  ready,
  workers,
  finished,
  recorded,
  played,
  pending,
  compare = true,
}) {
  const counter = useRef(1000000);
  const [line, setLine] = useState(null);
  const [reading, setReading] = useState(null);
  const [cursor, choose] = useState(null);
  useEffect(() => {
    if (!ready || finished) return;
    const worker = workers.current[0],
      id = ++counter.current;
    function accept(frames, source, stats) {
      if (frames.length < 2) return false;
      setLine({
        fen,
        frames,
        source,
        depth: stats?.depth,
        nodes: stats?.nodes,
        recorded,
        played,
        pending,
      });
      return true;
    }
    const failure = () =>
      setLine({ fen, recorded, played, pending, error: true });
    if (
      pending &&
      accept(principalFrames(fen, pending), "Chosen line", pending.info)
    )
      return;
    if (
      played &&
      accept(
        principalFrames(fen, played, true),
        "After " + played.san,
        played.info,
      )
    )
      return;
    if (
      recorded &&
      accept(searchLine(fen, recorded.pv), "Recorded line", recorded)
    )
      return;
    function receive({ data }) {
      if (data.id !== id) return;
      if (data.type === "error") failure();
      if (
        data.type === "bestmove" &&
        !accept(
          principalFrames(fen, { ...data, before: fen }),
          "Fresh search",
          data.info,
        )
      )
        failure();
    }
    worker.addEventListener("message", receive);
    const timer = setTimeout(
      () => worker.postMessage({ type: "go", id, fen, nodes: 16000 }),
      70,
    );
    return () => {
      clearTimeout(timer);
      worker.removeEventListener("message", receive);
    };
  }, [fen, ready, workers, finished, recorded, played, pending]);
  const current =
    !finished &&
    ready &&
    line?.fen === fen &&
    line.recorded === recorded &&
    line.played === played &&
    line.pending === pending
      ? line
      : null;
  const frames = current?.frames;
  const step = frames
    ? cursor?.line === current
      ? cursor.index
      : frames.length - 1
    : 0;
  const position = frames?.[step]?.fen;
  const request = useMemo(() => ({ position, compare }), [position, compare]);
  useEffect(() => {
    if (!request.position) return;
    return readPreview(
      workers.current,
      request.position,
      ++counter.current,
      request.compare,
      (result) => {
        setReading((previous) => ({
          ...result,
          request,
          info:
            result.info ??
            (previous?.position === request.position
              ? previous.info
              : undefined),
        }));
      },
    );
  }, [workers, request]);
  // Only the fish model is unchanged by the comparison toggle. Hide the old
  // opponent and failures immediately, including across off/on/off cycles.
  const read = reading?.request === request ? reading : null;
  return {
    ...current,
    step,
    position,
    info: position && reading?.position === position ? reading.info : undefined,
    baseline: compare ? read?.baseline : undefined,
    readError: read?.error,
    baseError: compare && read?.baseError,
    select: (index) => choose({ line: current, index }),
  };
}

function PreviewScores({ line, compare, recordedOnly, playerName, scores }) {
  if (scores !== undefined) {
    const available = scores?.filter(
      (score) => score?.name && Number.isFinite(score.cp),
    );
    if (!available?.length) return null;
    return (
      <div
        className="pv-values sf-scores"
        aria-live="polite"
        role="group"
        aria-label="Selected board scores in pawns, White’s perspective"
      >
        {available.map(({ name, cp, overlay }, index) => (
          <span key={name + index}>
            <span>
              {name}
              {overlay && <small> (analysis)</small>}
            </span>
            <b>{value(cp)}</b>
          </span>
        ))}
      </div>
    );
  }
  const { frames, step, info, baseline, readError, baseError } = line;
  const showPlayer =
    !recordedOnly || (!readError && Number.isFinite(info?.blendCp?.[2]));
  const showBenchmark =
    compare &&
    (!recordedOnly || (!baseError && Number.isFinite(baseline?.blendCp?.[2])));
  if (!showPlayer && !showBenchmark) return null;
  const terminal = info?.terminal && new Chess(frames[step].fen);
  return (
    <div className="pv-values" aria-live="polite">
      {terminal ? (
        <b>{terminal.isCheckmate() ? "Checkmate" : "Draw"}</b>
      ) : (
        <>
          {showPlayer && (
            <span>
              {recordedOnly ? playerName : "JEPAfish"}{" "}
              <b>{readError ? "Unavailable" : value(info?.blendCp?.[2])}</b>
            </span>
          )}
          {showBenchmark && (
            <span>
              NNUE Benchmark{" "}
              <b>{baseError ? "Unavailable" : value(baseline?.blendCp?.[2])}</b>
            </span>
          )}
        </>
      )}
    </div>
  );
}

// Match views pass a verified principal variation directly. Rendering a replay
// never starts a worker or substitutes a new search for a missing line.
export default function SearchForecast(props) {
  const preference = props.recordedOnly
    ? forecastKey + ".recorded." + props.playerName
    : forecastKey;
  return <ForecastPanel key={preference} {...props} preference={preference} />;
}

function storedView(key) {
  if (key === forecastKey) return forecastView();
  try {
    const saved = localStorage.getItem(key);
    if (["expanded", "minimized-expanded", "minimized-compact"].includes(saved))
      return saved;
  } catch {
    // Independent in-memory controls also work without browser storage.
  }
  return "compact";
}

function ForecastPanel({
  line,
  flip,
  compare = true,
  recordedOnly = false,
  playerName,
  rootLabel,
  scores,
  preference,
  empty,
}) {
  const [view, setView] = useState(() => storedView(preference));
  const panel = useId();
  const { frames, step, source, depth, nodes, error } = line ?? {};
  const select = line?.choose ?? line?.select;
  if (recordedOnly && (!playerName || (!empty && !frames?.[step]?.move))) return null;
  const expanded = view === "expanded";
  const hidden = view.startsWith("minimized-");
  const root = frames ? rootPly(frames[0].fen) : 0;
  const subject = recordedOnly ? "recorded line" : "forecast";
  const resize = (expanded ? "Shrink " : "Expand ") + subject;
  const minimize = (hidden ? "Restore " : "Minimize ") + subject;
  const side = frames?.[step].fen.split(" ")[1] === "w" ? "White" : "Black";
  const stats = [
    !recordedOnly && source,
    Number.isFinite(depth) && "Depth " + depth,
    Number.isFinite(nodes) && nodes.toLocaleString("en-US") + " nodes",
  ]
    .filter(Boolean)
    .join(" · ");
  function change(action) {
    const next = nextView(view, action);
    setView(next);
    try {
      localStorage.setItem(preference, next);
    } catch {
      // Keep the current view even when preferences cannot be written.
    }
  }
  return (
    <article
      className="lookahead pv-forecast"
      data-view={hidden ? "minimized" : view}
      data-recorded={recordedOnly || undefined}
      data-root-label={rootLabel}
    >
      <h2>
        {empty ? <span className="sf-title sf-player">{playerName}
          <small>Search line · {rootLabel}</small>
        </span> : <button
          type="button"
          className="sf-title"
          title={resize}
          aria-expanded={expanded}
          aria-controls={panel}
          onClick={() => change("resize")}
        >
          {recordedOnly && rootLabel ? (
            <span className="sf-player">
              {playerName}
              <small>Recorded line · {rootLabel}</small>
            </span>
          ) : recordedOnly ? (
            <span>
              Recorded line
              <small>{playerName}</small>
            </span>
          ) : (
            "JEPAfish forecast"
          )}
          {expanded ? (
            <Minimize2 size={15} aria-hidden="true" />
          ) : (
            <Maximize2 size={15} aria-hidden="true" />
          )}
        </button>}
        {hidden && frames && !rootLabel && <small>{distance(step)}</small>}
        <button
          type="button"
          className="sf-minimize"
          title={minimize}
          aria-label={minimize}
          aria-expanded={!hidden}
          aria-controls={panel}
          onClick={() => change("minimize")}
        >
          {hidden ? (
            <Plus size={17} aria-hidden="true" />
          ) : (
            <Minus size={17} aria-hidden="true" />
          )}
          <span>{hidden ? "Restore" : "Minimize"}</span>
        </button>
      </h2>
      <div id={panel} hidden={hidden}>
        {empty ? <div className="sf-empty">{empty}</div> : !frames ? (
          <div className="preview-placeholder" role="status">
            {error
              ? "No verified line for this position."
              : "Searching this position…"}
          </div>
        ) : (
          <div className="preview-content">
            <button
              type="button"
              className="mini"
              title={resize}
              aria-expanded={expanded}
              aria-label={
                resize +
                ", " +
                distance(step) +
                ", after " +
                frames[step].move.san +
                ", " +
                side +
                " to move"
              }
              onClick={() => change("resize")}
            >
              <Diagram {...frames[step]} flip={flip} coordinates={expanded} />
            </button>
            <div className="preview-detail">
              <div className="preview-progress">
                <b>{distance(step)}</b>
                <span>of {frames.length - 1}</span>
                <div>
                  <button
                    type="button"
                    aria-label="Previous preview ply"
                    disabled={step <= 1}
                    onClick={() => select(step - 1)}
                  >
                    <ChevronLeft size={16} aria-hidden="true" />
                  </button>
                  <button
                    type="button"
                    aria-label="Next preview ply"
                    disabled={step === frames.length - 1}
                    onClick={() => select(step + 1)}
                  >
                    <ChevronRight size={16} aria-hidden="true" />
                  </button>
                </div>
              </div>
              <div
                className="preview-moves"
                role="group"
                aria-label="Preview moves"
              >
                {frames.slice(1).map(({ move }, i) => (
                  <button
                    type="button"
                    key={i}
                    onClick={() => select(i + 1)}
                    aria-pressed={step === i + 1}
                    title={distance(i + 1)}
                  >
                    {previewMove(root, i, move.san)}
                  </button>
                ))}
              </div>
              <PreviewScores
                {...{ line, compare, recordedOnly, playerName, scores }}
              />
              {expanded && (
                <div className="sf-details">
                  <strong>
                    Ply {root} → {root + step} · {side} to move
                  </strong>
                  {stats && <span>{stats}</span>}
                  {recordedOnly ? (
                    <p>
                      {playerName} reported this line during the game. Each step
                      shows one move by White or Black. The moves played in the
                      game may differ.
                    </p>
                  ) : (
                    <p>
                      JEPAfish found this line with alpha-beta search. Each move
                      advances the preview by one ply.{" "}
                      {compare ? "Both engines score" : "JEPAfish scores"} the
                      selected board from White’s perspective.
                    </p>
                  )}
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </article>
  );
}
