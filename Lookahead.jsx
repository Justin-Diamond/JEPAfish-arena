import React, { useState, useEffect, useMemo } from "react";
import { Chess } from "chess.js";
import { official, getProjection, hasProjection } from "./official";
import { defaultPieces } from "react-chessboard";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { adaptiveEngine, engineName, searchFen } from "./games";
import {
  horizonReason,
  searchLine,
  projectedLine,
  projectionNote,
} from "./preview";

export function Diagram({ fen, move, flip, coordinates = false }) {
  const cells = new Chess(fen).board().flat();
  return (
    <div className="board">
      {(flip ? cells.reverse() : cells).map((p, k) => {
        const n = flip ? 63 - k : k,
          s = "abcdefgh"[n % 8] + (8 - (n >> 3)),
          Piece = p && defaultPieces[p.color + p.type.toUpperCase()];
        return (
          <div
            key={s}
            className={[
              ((n % 8) + (n >> 3)) % 2 ? "dark" : "",
              move && [move.from, move.to].includes(s) ? "last" : "",
            ].join(" ")}
          >
            {coordinates && k % 8 === 0 && <em>{s[1]}</em>}
            {coordinates && k >= 56 && <u>{s[0]}</u>}
            {p && <Piece />}
          </div>
        );
      })}
    </div>
  );
}

function Variation({ fen, report, url, flip, chosen }) {
  const [offset, setOffset] = useState(null);
  const [data, setData] = useState();
  useEffect(() => {
    if (!url) return;
    const abort = new AbortController();
    getProjection(url, abort.signal)
      .then((value) => {
        if (!abort.signal.aborted) setData(value);
      })
      .catch(() => {
        if (!abort.signal.aborted) setData(null);
      });
    return () => abort.abort();
  }, [url]);
  const pv = useMemo(
    () => (url ? [] : searchLine(fen, report.pv)),
    [url, fen, report.pv],
  );
  const frames = url ? projectedLine(fen, report, data, chosen) : pv;
  if (!frames.length) {
    return (
      <div className="preview-placeholder" role="status">
        {url
          ? data === undefined
            ? "Matching the " + report.horizon + "-ply forecast…"
            : "No verified projection for this position. Try the search line."
          : "No legal search line recorded for this position."}
      </div>
    );
  }

  const end = frames.length - 1;
  const step = Math.min(offset ?? end, end);
  const asWhite = (score) => {
    const cp = report.ply % 2 ? -score : score;
    return (cp > 0 ? "+" : "") + cp + " cp";
  };
  return (
    <div className="preview-content">
      <div
        className="mini"
        role="img"
        aria-label={
          "Position at ply " + (report.ply + step) + ", " + frames[step].fen
        }
      >
        <Diagram {...frames[step]} flip={flip} />
      </div>
      <div className="preview-detail">
        <div className="preview-progress">
          <b>
            {step === 0
              ? "Start"
              : "+" + step + (step === 1 ? " ply" : " plies")}
          </b>
          <span>
            Ply {report.ply} → {report.ply + step}
          </span>
          <div>
            <button
              aria-label="Previous preview ply"
              disabled={!step}
              onClick={() => setOffset(step - 1)}
            >
              <ChevronLeft size={16} />
            </button>
            <button
              aria-label="Next preview ply"
              disabled={step === end}
              onClick={() => setOffset(step + 1)}
            >
              <ChevronRight size={16} />
            </button>
          </div>
        </div>
        <div className="preview-moves" role="group" aria-label="Preview moves">
          {frames.map(({ move }, i) => {
            const ply = report.ply + i - 1;
            const prefix =
              ply % 2
                ? i === 1
                  ? Math.floor(ply / 2 + 1) + "… "
                  : ""
                : ply / 2 + 1 + ". ";
            return (
              <button
                key={i}
                onClick={() => setOffset(i)}
                aria-pressed={i === step}
              >
                {i === 0 ? "Start" : prefix + move.san}
              </button>
            );
          })}
        </div>
        {chosen && (
          <p className="candidate-value">
            {report.mode === "guided" ? "Move ordering" : "Move scoring"} ·
            White’s view
            <br />
            After {frames[1].move.san}{" "}
            <strong>{asWhite(data.expectedCp - data.deltaCp)}</strong> →
            forecast <strong>{asWhite(data.expectedCp)}</strong>
          </p>
        )}
        {url ? (
          <p
            title={
              data.candidates.toLocaleString() +
              " positions examined. Forecast error " +
              data.mse.toPrecision(3) +
              " vs " +
              data.copyMse.toPrecision(3) +
              " at the start."
            }
          >
            One possible match for JEPA’s {report.horizon}-ply forecast
            {chosen ? " after " + frames[1].move.san : " from the board"}.{" "}
            {projectionNote(frames, data)}
          </p>
        ) : (
          <p>
            The engine’s preferred line over {end} {end === 1 ? "ply" : "plies"}{" "}
            at depth {report.depth ?? "—"}.
          </p>
        )}
      </div>
    </div>
  );
}

export function Lookahead({ game, reports, flip }) {
  const [choice, setChoice] = useState("auto");
  const [projection, setProjection] = useState(
    () => new URLSearchParams(location.search).get("view") === "projection",
  );
  const [afterMove, setAfterMove] = useState(
    () => new URLSearchParams(location.search).get("overview") !== "1",
  );
  if (game.sample) return null;
  const sides = [0, 1].filter((j) => {
    const e = reports?.[j];
    return (e?.pv || e?.forecast) && searchFen(game, e);
  });
  if (!sides.length) return null;
  const forecastSides = sides.filter(
    (j) =>
      game.testId &&
      game.gameNumber &&
      reports[j].forecast &&
      [2, 4, 6, 8].includes(reports[j].horizon),
  );
  const predictive = forecastSides.filter((j) =>
    ["guided", "foresight"].includes(reports[j].mode),
  );
  const adaptive = predictive.filter((j) => adaptiveEngine(game.names[j]));
  const preferred = adaptive.length
    ? adaptive
    : predictive.length
      ? predictive
      : forecastSides.length
        ? forecastSides
        : sides;
  const latest = preferred.reduce((a, b) =>
    reports[b].ply > reports[a].ply ? b : a,
  );
  const selected = sides.includes(Number(choice)) ? choice : "auto";
  const side = selected === "auto" ? latest : Number(selected);
  const report = reports[side];
  const fen = searchFen(game, report);
  const available = forecastSides.includes(side) && hasProjection(game, report.ply);
  const showProjection = projection && available;
  const canChoose = showProjection && predictive.includes(side) && report.pv;
  const chosen = Boolean(canChoose && afterMove);
  const url = showProjection
    ? "/archive/projection/" +
      game.testId +
      "/" +
      game.gameNumber +
      "/" +
      report.ply +
      (chosen ? "/chosen" : "")
    : null;
  const label = (j) =>
    (j ? "Black" : "White") + " · " + engineName(game.names[j]);

  return (
    <article className="lookahead">
      <h2 className="concept-title">
        Lookahead
        <div className="tabs">
          <button
            className={!showProjection ? "on" : ""}
            aria-pressed={!showProjection}
            onClick={() => setProjection(false)}
          >
            Search line
          </button>
          <button
            className={showProjection ? "on" : ""}
            aria-pressed={showProjection}
            onClick={() => setProjection(true)}
            disabled={!available}
            title={
              available
                ? "Match the forecast from the search position to a legal board"
                : official
                  ? "Legal projections are available in the opening replay and featured games where a legal continuation could be matched."
                  : "Requires a recorded JEPA forecast"
            }
          >
            JEPA projection
          </button>
        </div>
      </h2>
      <div className="preview-source">
        <i className={"c" + side} />
        <select
          aria-label="Lookahead engine"
          value={selected}
          onChange={(e) => setChoice(e.target.value)}
        >
          <option value="auto">Auto · {label(latest)}</option>
          {sides.map((j) => (
            <option key={j} value={j}>
              {label(j)}
            </option>
          ))}
        </select>
        <small>
          {adaptive.includes(side)
            ? horizonReason(fen) + " · " + report.horizon + " plies"
            : "From ply " + report.ply}
        </small>
      </div>
      {canChoose && (
        <div
          className="projection-origin"
          role="group"
          aria-label="Forecast starting point"
        >
          <button aria-pressed={chosen} onClick={() => setAfterMove(true)}>
            After chosen move · +{report.horizon + 1}
          </button>
          <button aria-pressed={!chosen} onClick={() => setAfterMove(false)}>
            From board · +{report.horizon}
          </button>
        </div>
      )}
      <Variation
        key={[game.testId, game.gameNumber, report.ply, fen, url].join("/")}
        {...{ fen, report, url, flip, chosen }}
      />
    </article>
  );
}
