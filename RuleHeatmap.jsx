import React, { useEffect, useId, useMemo, useRef, useState } from "react";
import { ChevronDown, Grid3X3, Minus, Plus } from "lucide-react";
import { defaultPieces } from "react-chessboard";
import { rankPieces, squareOrder } from "./insight.js";
import { pieceImpacts } from "./match-weights.js";
import "./position-insight.css";
import "./rule-heatmap.css";

function explain(piece, endgame) {
  switch (piece.toLowerCase()) {
    case "p":
      return "Pawns earn more for advancing and for occupying central squares.";
    case "n":
      return "Knights earn up to 0.60 pawns for occupying the center.";
    case "b":
      return "Bishops earn up to 0.24 pawns for occupying the center.";
    case "r":
      return "Rooks earn 0.20 pawns on their seventh rank and zero elsewhere.";
    case "q":
      return "Queens receive their material value on every square, with zero placement bonus.";
    case "k":
      return endgame
        ? "With fewer than 14 pieces left, kings earn up to 0.48 pawns for centralization."
        : "With 14 or more pieces left, central kings cost their side up to 0.36 pawns.";
  }
}

function pawns(value, net) {
  const sign = value < 0 ? "−" : net && value > 0 ? "+" : "";
  return sign + (Math.abs(value) / 100).toFixed(2);
}

function Value({ row, field, net }) {
  const value = row[field];
  const effect = !net && row.side === "black" ? -value : value;
  const color = effect > 0 ? "white" : effect < 0 ? "black" : "";
  return <b className={color ? "rh-" + color : ""}>{pawns(value, net)}</b>;
}

const fieldLabels = {
  combined: "Engine value",
  neural: "Neural",
  classical: "Classical",
  material: "Material",
  placement: "Placement",
  total: "Classical",
};
const hints = {
  combined:
    "Full static score minus the score with this piece hidden from both halves. Turn and phase stay fixed. Each blended score is truncated to whole centipawns before subtraction.",
  neural:
    "Full neural value minus the value with this piece hidden from both views of the board.",
  classical: "Material plus placement at the current game phase.",
  material: "Fixed material value.",
  placement: "Square bonus or penalty in the classical score.",
  total: "Material plus placement at the current game phase.",
};
const ruleFields = ["material", "placement", "total"];
const impactFields = ["neural", "classical", "combined"];

// Orient the numbers to the owner in per-side mode. Color always indicates
// which side benefits. Neural effects interact, so only sum the rules.
function pieceRows(score, impacts, metric, net) {
  const totals = ["white", "black"].map((side) => ({
    side,
    label: side === "white" ? "White" : "Black",
    material: 0,
    placement: 0,
    total: 0,
  }));
  const source =
    impacts ??
    score.pieces.map((p) => ({ ...p, total: p.material + p.placement }));
  const ranked = rankPieces(source, metric).map((p) => {
    const black = p.icon[0] === "b";
    const row = totals[Number(black)];
    const sign = black && !net ? -1 : 1;
    const result = {
      ...p,
      side: row.side,
      effect: p[metric],
      total: p.material + p.placement,
    };
    for (const key of ruleFields) {
      result[key] *= sign;
      row[key] += result[key];
    }
    if (impacts) for (const key of impactFields) result[key] *= sign;
    return result;
  });
  return {
    ranked,
    totals: net ? [{ ...score, label: "White − Black" }] : totals,
  };
}

export default function RuleHeatmap({
  fen,
  flip,
  score,
  entries,
  assets,
  net = false,
}) {
  const [engine, setEngine] = useState(null);
  const [view, setView] = useState("combined");
  const [expanded, setExpanded] = useState(false);
  const selected =
    entries.find((p) => p.raw === engine) ??
    entries.find((p) => p.regular && !p.overlay) ??
    entries[0];
  const weights = assets[selected.model];
  const impacts = useMemo(
    () => pieceImpacts(fen, weights, score),
    [fen, weights, score],
  );
  const labels = selected.neuralOnly
    ? { ...fieldLabels, neural: "Engine value" }
    : selected.rulesOnly
      ? { ...fieldLabels, total: "Engine value" }
      : fieldLabels;
  const modes = selected.rulesOnly
    ? ["total", "placement"]
    : selected.neuralOnly
      ? ["neural"]
      : impacts
        ? ["combined", "neural", "placement"]
        : ["placement"];
  const metric = expanded && modes.includes(view) ? view : modes[0];
  const placement = metric === "placement";
  const fields =
    placement || selected.rulesOnly
      ? ruleFields
      : selected.neuralOnly
        ? ["neural"]
        : impactFields;
  const panel = useId();
  const details = useId();
  const [open, setOpen] = useState(true);
  const [picked, pick] = useState(null);
  const list = useRef(null);
  const { ranked, totals } = pieceRows(score, impacts, metric, net);
  const pieces = new Map(ranked.map((p) => [p.square, p]));
  const active =
    (picked?.fen === fen && pieces.get(picked?.square)) || ranked[0];
  const order = squareOrder(flip);
  const peak = Math.abs(ranked[0]?.effect ?? 0);
  useEffect(() => {
    // Scroll only the list, leaving the main replay in place.
    const box = list.current;
    const row = box?.querySelector("tbody [aria-pressed=true]")?.closest("tr");
    if (!row || !open || !expanded) return;
    const heading = box.querySelector("thead").offsetHeight;
    const bottom = row.offsetTop + row.offsetHeight;
    if (row.offsetTop < box.scrollTop + heading)
      box.scrollTop = row.offsetTop - heading;
    else if (bottom > box.scrollTop + box.clientHeight)
      box.scrollTop = bottom - box.clientHeight;
  }, [active?.square, fen, open, expanded, metric, selected.raw]);
  if (!active) return null;

  function select(p) {
    const label =
      p.name +
      " on " +
      p.square +
      " · " +
      labels[metric] +
      " " +
      pawns(p[metric], net) +
      " pawns";
    return {
      type: "button",
      title:
        label +
        " · " +
        (placement ? explain(p.piece, score.endgame) : hints[metric]),
      "aria-label": label,
      "aria-pressed": p.square === active.square,
      tabIndex: p.square === active.square ? 0 : -1,
      onClick: () => pick({ fen, square: p.square }),
    };
  }

  function navigate(event) {
    const keys = { ArrowLeft: -1, ArrowUp: -1, ArrowRight: 1, ArrowDown: 1 };
    const step = keys[event.key];
    if (!step && !["Home", "End"].includes(event.key)) return;
    event.preventDefault();
    event.stopPropagation();
    const nodes = Array.from(event.currentTarget.querySelectorAll("button"));
    const i = nodes.indexOf(event.target.closest("button"));
    let target =
      event.key === "Home"
        ? 0
        : event.key === "End"
          ? nodes.length - 1
          : (i + step + nodes.length) % nodes.length;
    if (
      event.currentTarget !== list.current &&
      ["ArrowUp", "ArrowDown"].includes(event.key)
    ) {
      const cell = Number(nodes[i].dataset.index);
      let best = Infinity;
      nodes.forEach((node, j) => {
        const other = Number(node.dataset.index);
        const ranks = ((other >> 3) - (cell >> 3)) * step;
        const distance = ranks * 8 + Math.abs((other % 8) - (cell % 8));
        if (ranks > 0 && distance < best) {
          target = j;
          best = distance;
        }
      });
    }
    nodes[target].click();
    nodes[target].focus();
  }

  const toggleLabel = (open ? "Minimize" : "Restore") + " piece heatmap";
  return (
    <article
      className={
        "insight rule-heatmap " + (expanded ? "ins-expanded" : "ins-compact")
      }
    >
      <div className="ins-toolbar">
        <button
          type="button"
          className="ins-trigger"
          aria-expanded={open}
          aria-controls={panel}
          title={toggleLabel}
          aria-label={toggleLabel}
          onClick={() => setOpen(!open)}
        >
          <Grid3X3 size={17} aria-hidden="true" />
          <strong>Piece heatmap</strong>
          <ChevronDown size={17} aria-hidden="true" />
        </button>
      </div>
      <div id={panel} hidden={!open}>
        {entries.length > 1 && (
          <div
            className="ins-tabs rh-engines"
            role="group"
            aria-label="Heatmap engine"
          >
            {entries.map((p) => (
              <button
                key={p.raw}
                type="button"
                aria-pressed={p === selected}
                onClick={() => setEngine(p.raw)}
              >
                {p.name}
                {p.overlay && " · analysis"}
              </button>
            ))}
          </div>
        )}
        {selected.neuralOnly && !impacts ? (
          <small>
            {selected.name} ·{" "}
            {weights === null ? "Weights unavailable" : "Loading weights…"}
          </small>
        ) : (
          <>
            <div className="rh-label">
              {entries.length === 1 && (
                <span>
                  {selected.name}
                  {selected.overlay && " · analysis"}
                </span>
              )}
              {expanded && modes.length > 1 && (
                <div
                  className="ins-tabs"
                  role="group"
                  aria-label="Heatmap values"
                >
                  {modes.map((key) => (
                    <button
                      type="button"
                      key={key}
                      aria-pressed={metric === key}
                      title={hints[key]}
                      onClick={() => setView(key)}
                    >
                      {labels[key]}
                    </button>
                  ))}
                </div>
              )}
              <span title={hints[metric]}>
                {placement ? "Classical placement" : "Piece impact"} · pawns
              </span>
            </div>
            <div className="ins-pieces">
              <div>
                <div
                  className="ins-board"
                  role="group"
                  aria-label={
                    selected.name + " · " + labels[metric] + " piece heatmap"
                  }
                  onKeyDown={navigate}
                >
                  {order.map((square, i) => {
                    const p = pieces.get(square);
                    const Piece = p && defaultPieces[p.icon];
                    return (
                      <div
                        key={square}
                        className={(i + (i >> 3)) % 2 ? "ins-dark" : ""}
                      >
                        {i % 8 === 0 && <span>{square[1]}</span>}
                        {i >= 56 && <span>{square[0]}</span>}
                        {p && (
                          <button
                            {...select(p)}
                            data-index={i}
                            style={{
                              "--color":
                                p.effect < 0
                                  ? "var(--ins-black)"
                                  : "var(--ins-white)",
                              "--heat":
                                (peak
                                  ? 100 * Math.sqrt(Math.abs(p.effect) / peak)
                                  : 0) + "%",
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
                  <span className="rh-black">
                    {net ? "− Black" : "Helps Black"}
                  </span>
                  <i aria-hidden="true" />
                  <span className="rh-white">
                    {net ? "+ White" : "Helps White"}
                  </span>
                </div>
              </div>
              <div className="rh-summary">
                <small title={hints[metric]}>
                  {placement || selected.rulesOnly
                    ? "Select a piece"
                    : "With piece − without piece"}
                </small>
                <div aria-live="polite" aria-atomic="true">
                  <strong>
                    {active.name} · {active.square}
                  </strong>
                  <dl>
                    <div className="rh-current" title={placement ? explain(active.piece, score.endgame) : hints[metric]}>
                      <dt>{labels[metric]}</dt>
                      <dd><Value row={active} field={metric} net={net} /></dd>
                    </div>
                  </dl>
                </div>
                <button
                  className="rh-more"
                  type="button"
                  aria-controls={details}
                  aria-expanded={expanded}
                  onClick={() => setExpanded(!expanded)}
                >
                  {expanded ? (
                    <Minus size={14} aria-hidden="true" />
                  ) : (
                    <Plus size={14} aria-hidden="true" />
                  )}
                  {expanded ? "Show less info" : "Show more info"}
                </button>
              </div>
            </div>
            {(placement || selected.rulesOnly) && (
              <div className="rh-totals">
                <span>Board total</span>
                {totals.map((row) => (
                  <span key={row.label}>
                    {row.label} <Value row={row} field="total" net={net} />
                  </span>
                ))}
              </div>
            )}
            <div id={details} hidden={!expanded}>
              {expanded && (
                <>
                  <div className="rh-heading">
                    {placement
                      ? "Ranked by absolute placement"
                      : "Ranked by absolute impact · effects overlap"}{" "}
                    · pawns
                  </div>
                  <div className="rh-list" ref={list} onKeyDown={navigate}>
                    <table
                      aria-label={
                        selected.name +
                        " · " +
                        labels[metric] +
                        " by piece in pawns"
                      }
                    >
                      <thead>
                        <tr>
                          <th>Piece</th>
                          {fields.map((key) => (
                            <th
                              key={key}
                              title={hints[key]}
                              className={key === metric ? "rh-current" : ""}
                            >
                              {labels[key]}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {ranked.map((p) => {
                          const Icon = defaultPieces[p.icon];
                          return (
                            <tr
                              key={p.square}
                              className={
                                p.square === active.square ? "rh-active" : ""
                              }
                            >
                              <th scope="row">
                                <button {...select(p)}>
                                  <Icon />
                                  {p.square}
                                </button>
                              </th>
                              {fields.map((key) => (
                                <td
                                  key={key}
                                  className={key === metric ? "rh-current" : ""}
                                >
                                  <Value row={p} field={key} net={net} />
                                </td>
                              ))}
                            </tr>
                          );
                        })}
                      </tbody>
                      {(placement || selected.rulesOnly) && (
                        <tfoot>
                          {totals.map((row) => (
                            <tr key={row.label}>
                              <th scope="row">{net ? "Net" : row.label}</th>
                              <td>
                                <Value row={row} field="material" net={net} />
                              </td>
                              <td>
                                <Value row={row} field="placement" net={net} />
                              </td>
                              <td>
                                <Value row={row} field="total" net={net} />
                              </td>
                            </tr>
                          ))}
                        </tfoot>
                      )}
                    </table>
                  </div>
                </>
              )}
            </div>
          </>
        )}
      </div>
    </article>
  );
}
