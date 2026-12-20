import React, { useEffect, useId, useMemo, useState } from "react";
import { ChevronDown, Layers3 } from "lucide-react";
import { loadDozen, displayedConcepts } from "./dozen";
import "./concept-comparison.css";

function useWeights(enabled, benchmark) {
  const [weights, setWeights] = useState(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    if (!enabled || weights) return;
    let active = true;
    setFailed(false);
    loadDozen(benchmark)
      .then((result) => {
        if (active) setWeights(result);
      })
      .catch(() => {
        if (active) setFailed(true);
      });
    return () => {
      active = false;
    };
  }, [enabled, benchmark, weights]);
  return enabled ? { weights, failed } : {};
}

function readBoard(fen, fish, benchmark) {
  if (!fish || !fen) return null;
  try {
    return displayedConcepts(fen, fish, benchmark);
  } catch {
    return [];
  }
}

export function useModelReadings(fen, futureFen, enabled, compare = true) {
  const { weights: fish, failed } = useWeights(enabled, false);
  const { weights: benchmark, failed: benchmarkFailed } = useWeights(
    enabled && compare,
    true,
  );
  const current = useMemo(
    () => readBoard(fen, fish, benchmark),
    [fen, fish, benchmark],
  );
  const line = useMemo(
    () => readBoard(futureFen, fish, benchmark),
    [futureFen, fish, benchmark],
  );
  return { failed, benchmarkFailed, current, line };
}

function Pair({ pair, range, net }) {
  if (!pair || !pair.every(Number.isFinite)) return <span>—</span>;
  const [white, black] = pair;
  const digits = range === "pawns" ? 2 : range === "centipawns" ? 0 : range === "0–100" ? 1 : 3;
  if (net) {
    const delta = white - black;
    const magnitude = Math.abs(delta).toFixed(digits);
    const sign = Number(magnitude) === 0 ? "" : delta > 0 ? "+" : "−";
    return (
      <b className="pe-net" data-sign={sign}>
        {sign}
        {magnitude}
      </b>
    );
  }
  const total = white + black;
  const pct = total ? Math.min(100, Math.max(0, (100 * white) / total)) : 50;
  return (
    <div
      className="pe-pair"
      aria-label={
        "White " + white.toFixed(digits) + ", Black " + black.toFixed(digits)
      }
    >
      <div>
        <b>{white.toFixed(digits)}</b>
        <b>{black.toFixed(digits)}</b>
      </div>
      <span aria-hidden="true">
        <i style={{ width: pct + "%" }} />
      </span>
    </div>
  );
}

export function ConceptGrid({
  current,
  line,
  compare,
  net,
  showLine,
  ahead,
  extra = false,
  playerLabel = "JEPAfish",
  comparisonLabel,
  futureLabel,
  prediction,
}) {
  const models = compare ? ["fish", "benchmark"] : ["fish"];
  const columns = models.flatMap(model=>[
    {model,rows:current,label:"Now",title:model==="fish"?playerLabel:comparisonLabel||"NNUE Benchmark"},
    ...(prediction && model==="fish" ? [{model,rows:prediction,label:"+4 plies",title:"JEPA",style:"pe-predict"}] : []),
    ...(showLine ? [{model,rows:line,label:ahead,title:futureLabel||"Search",style:"pe-focus"}] : []),
  ]);
  const grouped=compare && (showLine || !!prediction);
  return (
    <table
      className={"pe-grid pe-cols-" + columns.length}
      aria-label={
        (extra ? "Additional concepts" : "Position concepts") +
        (net ? ", White minus Black" : ", White and Black")
      }
    >
      <thead>
        {grouped && <tr className="pe-models">
          <th rowSpan={2} scope="col">Concept</th>
          <th colSpan={1+Number(!!showLine)+Number(!!prediction)} scope="colgroup">{playerLabel}</th>
          <th colSpan={1+Number(!!showLine)} scope="colgroup">{comparisonLabel || "NNUE Benchmark"}</th>
        </tr>}
        <tr>
          {!grouped && <th scope="col">Concept</th>}
          {columns.map(({label,title,style},j)=><th scope="col" className={style} key={j}>
            {!grouped ? <>{title}<br/>{label}</> :
              style==="pe-predict" ? "JEPA +4" : style==="pe-focus" ? "Line "+label.split(" ")[0] : label}
          </th>)}
        </tr>
      </thead>
      <tbody>
        {current.map(({ key, label, range }, i) => (
          <tr key={key}>
            <th scope="row">
              {label}
              <small>({range==="centipawns" ? "pawns" : net ? range.replace("0–", "±") : range})</small>
            </th>
            {columns.map(({rows,model,style},j)=>{
              const pair=rows?.[i]?.[model];
              return <td className={style} key={j}>
                <Pair pair={range==="centipawns" ? pair?.map(v=>v/100) : pair} range={range==="centipawns" ? "pawns" : range} net={net}/>
              </td>;
            })}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export default function ConceptComparison({
  current,
  line,
  failed,
  benchmarkFailed,
  compare,
  net,
  showLine,
  ahead,
  unavailable,
  playerLabel,
  comparisonLabel,
  futureLabel,
  prediction,
}) {
  const [open, setOpen] = useState(false);
  const panel = useId();
  return (
    <section className="concept-compare">
      <button
        type="button"
        className="cc-toggle"
        aria-controls={panel}
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
      >
        <Layers3 size={16} aria-hidden="true" />
        {open ? "Hide 8 more concepts" : "Show 8 more concepts"}
        <ChevronDown size={16} aria-hidden="true" />
      </button>
      <div className="cc-contents" id={panel} hidden={!open}>
        {open &&
          (failed ? (
            <p role="alert">Model unavailable. Refresh to retry.</p>
          ) : !current ? (
            <p role="status">Loading additional concepts…</p>
          ) : !current.length ? (
            <p role="alert">This position could not be scored.</p>
          ) : (
            <>
              {benchmarkFailed && (
                <p role="alert">Benchmark concepts unavailable.</p>
              )}
              {showLine && !line?.length && (
                <p role="status">
                  {line || unavailable
                    ? "The search position could not be scored."
                    : "Waiting for the search line…"}
                </p>
              )}
              <ConceptGrid
                current={current.slice(4)}
                line={line?.slice(4)}
                prediction={prediction?.slice(4)}
                {...{ compare, net, showLine, ahead, playerLabel, comparisonLabel, futureLabel }}
                extra
              />
            </>
          ))}
      </div>
    </section>
  );
}
