import React, { useState } from "react";
import { initialsFor, logoFor } from "./badges";
import { formatSearch, searchValue } from "./search-score";
import "./evaluation-history.css";
import { ChevronDown, ChevronRight } from "lucide-react";

export function usePreference(key, fallback) {
  const [value, setValue] = useState(() => {
    try {
      const saved = localStorage.getItem(key);
      return saved == null ? fallback : saved === "true";
    } catch {
      return fallback;
    }
  });
  return [value, (next) => {
    setValue(next);
    try {
      localStorage.setItem(key, String(next));
    } catch {
      // Preferences still work when storage is disabled.
    }
  }];
}

export function FoldPanel({ title, className, extra, children }) {
  const [open, setOpen] = usePreference("jepafish.panel." + className, true);
  const Icon = open ? ChevronDown : ChevronRight;
  return (
    <article className={className + " fold-panel" + (open ? "" : " folded")}>
      <h2>
        <button className="fold-title" type="button" aria-expanded={open} onClick={() => setOpen(!open)}>
          {title} <Icon size={16} aria-hidden="true" />
        </button>
        {extra}
      </h2>
      {open && children}
    </article>
  );
}

export function EvaluationHistory({ points: reports, names, i, seek, variation, live = false }) {
  const [preview, setPreview] = useState(null);
  const help = React.useId();
  const last = reports.length - 1;
  const clamp = (ply) => Math.max(0, Math.min(last, ply));
  const current = clamp(i);
  // Preserve source gaps. A disabled engine must not contribute to the scale,
  // the labels, or the screen reader's description of the selected position.
  const sides = ["White", "Black"];
  const visible = [0, 1].filter((j) => names[j] && reports.some((row) => searchValue(row?.[j], 1) != null));
  const focus = preview?.current === current && preview.last === last ? preview.ply : current;
  const peak = reports.reduce(
    (high, row) =>
      visible.reduce((v, j) => Math.max(v, Math.abs(searchValue(row?.[j]) ?? 0)), high),
    0,
  );
  const max = [1, 1.5, 2, 3, 4, 5, 6, 8, 10, 12, 15].find((v) => v >= peak) ?? 15;
  const points = reports.map(row => row?.map(report => searchValue(report, max)));
  const x = (k) => (100 * k) / (last || 1);
  const y = (v) => 50 - (50 * Math.max(-max, Math.min(max, v))) / max;
  const at = (ply) => ({ left: x(ply) + "%" });
  const intervals = Math.min(4, last);
  const ticks = Array.from({ length: intervals + 1 }, (_, n) =>
    Math.round((last * n) / (intervals || 1)),
  );
  const describeScore = j => {
    const report = reports[focus]?.[j];
    const label = formatSearch(report);
    if (label === "—") return "no evaluation";
    const value = Number.isFinite(report?.mate)
      ? (report.mate < 0 ? "Black" : "White") + " mates in " + Math.abs(report.mate)
      : label + " pawns for White";
    return value + (report?.ply != null ? " at ply " + report.ply : "");
  };
  const describe = [
    "Ply " + focus + " of " + last,
    ...visible.map((j) => [sides[j], names[j], describeScore(j)].join(", ")),
  ].join(". ");
  const path = (j) =>
    points
      .map((p, k) => {
        if (!Number.isFinite(p?.[j])) return "";
        const start = !Number.isFinite(points[k - 1]?.[j]);
        const isolated = start && !Number.isFinite(points[k + 1]?.[j]);
        return (
          (start ? "M" : "L") +
          (x(k) * 10).toFixed(2) +
          " " +
          y(p[j]).toFixed(2) +
          (isolated ? "h0.01" : "")
        );
      })
      .join("");

  function pointAt(event) {
    const box = event.currentTarget.getBoundingClientRect();
    return box.width
      ? clamp(Math.round(((event.clientX - box.left) / box.width) * last))
      : current;
  }
  function inspect(ply) {
    setPreview((old) =>
      old?.ply === ply && old.current === current && old.last === last
        ? old
        : { ply, current, last },
    );
  }
  function select(ply) {
    if (!seek) return inspect(ply);
    setPreview(null);
    seek(ply);
  }
  function key(event) {
    const targets = {
      ArrowLeft: focus - 1,
      ArrowDown: focus - 1,
      ArrowRight: focus + 1,
      ArrowUp: focus + 1,
      PageDown: focus - 10,
      PageUp: focus + 10,
      Home: 0,
      End: last,
      Enter: focus,
      " ": focus,
      Escape: current,
    };
    if (!Object.hasOwn(targets, event.key)) return;
    // The Arena also has page-wide arrow keys. Handle each press just once.
    event.stopPropagation();
    event.preventDefault();
    if (event.key === "Escape") setPreview(null);
    else select(clamp(targets[event.key]));
  }
  const badge = visible.length ? (
    <span className="eh-ply" data-preview={focus !== current || undefined}>
      <span className="eh-units">White’s view</span>
      {focus !== current && <span>Preview</span>}
      Ply <b>{focus}</b> / {last}
    </span>
  ) : null;

  return (
    <FoldPanel title={variation ? "History · Recorded game" : "Evaluation history"} className="history" extra={badge}>
      {!visible.length && live ? (
        <div className="eh-empty">Waiting for the first evaluation</div>
      ) : !visible.length ? (
        <p>
          {!names.some(Boolean)
            ? "Choose a player to show evaluations."
            : seek
              ? "No recorded evaluations for this game."
              : "Waiting for the first engine evaluation…"}
        </p>
      ) : (
        <div className="eh">
          <div className="eh-legend">
            {visible.map((j) => (
              <div
                key={j}
                className={"eh-side eh-" + j}
                title={sides[j] + " · " + names[j] + " · " + describeScore(j)}
              >
                <span className="eh-color">{sides[j]}</span>
                <span className="eh-name">{names[j]}</span>
                <span className="eh-score">
                  {points[focus]?.[j] != null && reports[focus]?.[j]?.ply != null &&
                    <small>Ply {reports[focus][j].ply}</small>}
                  <b>{formatSearch(reports[focus]?.[j])}</b>
                </span>
              </div>
            ))}
          </div>
          <div
            className="graph eh-plot"
            role={last ? "slider" : "img"}
            aria-label={last ? "Evaluation history by ply" : describe}
            aria-valuemin={last ? 0 : undefined}
            aria-valuemax={last || undefined}
            aria-valuenow={last ? focus : undefined}
            aria-valuetext={last ? describe : undefined}
            aria-describedby={help}
            tabIndex={last ? 0 : undefined}
            onKeyDown={last ? key : undefined}
            onPointerMove={(e) => inspect(pointAt(e))}
            onPointerDown={(e) => {
              if (e.isPrimary) inspect(pointAt(e));
            }}
            onPointerLeave={(e) => {
              if (e.pointerType !== "touch") setPreview(null);
            }}
            onPointerCancel={() => setPreview(null)}
            onBlur={() => setPreview(null)}
            onClick={(e) => select(e.detail ? pointAt(e) : focus)}
          >
            <div className="eh-axis" aria-hidden="true">
              <span>+{max}</span>
              <span>0</span>
              <span>−{max}</span>
            </div>
            <svg viewBox="0 0 1000 100" preserveAspectRatio="none" aria-hidden="true">
              {ticks.map((k) => (
                <path key={k} className="eh-grid" d={"M" + x(k) * 10 + " 0v100"} />
              ))}
              <path className="eh-grid" d="M0 0H1000M0 25H1000M0 75H1000M0 100H1000" />
              <path className="eh-zero" d="M0 50H1000" />
              {visible.map((j) => (
                <path key={j} className={"eh-line eh-" + j} d={path(j)} />
              ))}
            </svg>
            {focus !== current && <span className="eh-marker eh-selection" style={at(current)} />}
            <span className="eh-marker" style={at(focus)} />
            {visible.map(
              (j) =>
                Number.isFinite(points[focus]?.[j]) && (
                  <span
                    key={j}
                    className={"eh-dot eh-" + j}
                    style={{ ...at(focus), top: y(points[focus][j]) + "%" }}
                  />
                ),
            )}
            <div className="eh-ticks" aria-hidden="true">
              {ticks.map((k) => (
                <span key={k} style={at(k)}>
                  {k}
                </span>
              ))}
            </div>
          </div>
          <span id={help} className="eh-help">
            Latest reported scores in pawns from White’s perspective. M indicates mate at the edge of the chart. A dash means no evaluation.
            {peak > max &&
              " The chart clips scores beyond 15 pawns. The labels show the full scores."}
            {last > 0 &&
              (seek
                ? " Click or tap to select a ply. Use arrow keys to step, or Home and End to jump."
                : " Use the arrow keys or touch the chart to inspect a ply without moving the board.")}
          </span>
        </div>
      )}
    </FoldPanel>
  );
}

export const short = (n) =>
  n == null
    ? "—"
    : Intl.NumberFormat("en", {
        notation: "compact",
        maximumFractionDigits: 2,
      }).format(n);
const signedCp = (value) => (value > 0 ? "+" : "") + value + " cp";

export function EngineBadge({ name, compact = false }) {
  const src = logoFor(name);
  const [failed, fail] = useState("");
  return (
    <span
      className={"engine-badge" + (compact ? " compact" : "")}
      aria-hidden="true"
    >
      {src && failed !== src ? (
        <img src={src} loading="lazy" alt="" onError={() => fail(src)} />
      ) : (
        initialsFor(name)
      )}
    </span>
  );
}

export function RecordedSearch({names, reports, visible, sample}) {
  if (!visible.some(Boolean)) return null;
  return (
    <FoldPanel className="recorded-search" title="Recorded search"
      extra={<small>{sample ? "Simulated" : visible.every(Boolean) ? "Last search by each side" : "Selected player"}</small>}>
      <div className="duo">
        {visible.map((name, j) => {
          if (!name) return null;
          const e = reports?.[j] || {};
          const policy = name === "LeWM-Chess";
          const onePly = ["oracle", "multioracle", "greedy"].includes(e.mode);
          return (
            <div className="engine" key={j}>
              <strong>
                <EngineBadge name={names[j]} compact />
                <span title={name}>{name}</span>
                {e.ply != null && <small>Ply {e.ply}</small>}
              </strong>
              {!reports?.[j] ?
                <div className="search-empty">Awaiting a move</div> : <>
                  <div className="stats">
                      {(onePly
                        ? [
                            ["Candidates", e.candidates],
                            ["Replies", 0],
                            ["Forecasts", e.predictions],
                            ["Move score", formatSearch(e)],
                          ]
                        : policy
                      ? [
                          ["Policy calls", short(e.nodes)],
                          ["Time", e.timeMs != null ? e.timeMs + " ms" : null],
                        ]
                      : [
                          ["Search", formatSearch(e)],
                          [
                            "Depth",
                            e.seldepth != null
                              ? (e.depth ?? "—") + "/" + e.seldepth
                              : e.depth,
                          ],
                          ["Nodes", short(e.nodes)],
                          [e.estimatedNps ? "≈NPS" : "NPS", short(e.nps)],
                          [
                            "TT hits",
                            e.tt != null ? +e.tt.toFixed(1) + "%" : null,
                          ],
                          ["Time", e.timeMs != null ? e.timeMs + " ms" : null],
                          ...(e.predictions > 0
                            ? [["Forecasts", short(e.predictions)]]
                            : []),
                          ...(e.horizon && e.predictions
                            ? [["Horizon", e.horizon + " plies"]]
                            : []),
                          ...(e.hashfull != null
                            ? [["Hash", +(e.hashfull / 10).toFixed(1) + "%"]]
                            : []),
                          ...(e.tbhits != null
                            ? [["TB hits", short(e.tbhits)]]
                            : []),
                        ]
                    ).filter(([,v])=>v!=null && v!=="—").map(([label, v]) => (
                      <span key={label}>
                        {label}
                        <b>{v ?? "—"}</b>
                      </span>
                    ))}
                    {e.forecastBiasCp != null && (
                      <span
                        className="forecast-bias"
                        title={
                          "Chosen move’s search adjustment from White’s perspective." +
                          (e.forecastDeltaCp == null
                            ? ""
                            : " Predicted change over " +
                              e.horizon +
                              " plies after the move is " +
                              signedCp(e.forecastDeltaCp) +
                              ".")
                        }
                      >
                        Forecast bias (White)
                        <b>{signedCp(e.forecastBiasCp)}</b>
                      </span>
                    )}
                  </div>
                  <div className="pv" title={e.pv}>
                      {policy || onePly ? "Move" : "PV"}　{e.pv || "—"}
                  </div>
              </>}
            </div>
          );
        })}
      </div>
    </FoldPanel>
  );
}
