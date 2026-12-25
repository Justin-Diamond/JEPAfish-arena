import { trainingGames } from "./training-games.js";
import React, { useRef, useEffect } from "react";
import { ArrowUpRight, ArrowLeftRight, X, CirclePlay } from "lucide-react";
import { logoFor, initialsFor } from "./badges.js";
import {
  describeEngine,
  displayProfile,
  fieldRoles,
  recordsFor,
} from "./engine-profiles.js";
import "./engine-profile.css";

const num = (value) =>
  Number.isFinite(value) ? value.toLocaleString("en-US") : "—";
export function ParamCount({ engine }) {
  return engine.name === "Weiss 2" ? (
    <span title="No neural network. Evaluation coefficients are excluded.">
      Classical
    </span>
  ) : (
    num(engine.parameters)
  );
}
function Matches({ matches, filterGames }) {
  return (
    <div className="ep-matches">
      {matches.map((r) => (
        <button
          key={r.id}
          type="button"
            title={"View games against " + r.opponent}
          onClick={() => filterGames(String(r.id))}
        >
          <span>
            {r.opponent}
            <small>
              {r.tc === "60+0.6" ? "60 s + 600 ms" :
                r.tc.replace("MT=", "").replace("N=", "") +
                (r.tc.startsWith("MT=") ? " ms target" : " nodes")}
            </small>
          </span>
          <span>
            {r.w}W · {r.d}D · {r.l}L
          </span>
          <CirclePlay size={16} aria-label="View games" />
        </button>
      ))}
    </div>
  );
}
export default function EngineProfile({
  engine,
  event,
  data,
  profiles,
  legacy,
  close,
  navigate,
  showField,
  filterGames,
}) {
  const dialog = useRef(null);
  const name = displayProfile(engine.name);
  const spec = describeEngine(engine.name);
  const logo = logoFor(name);
  const matches = recordsFor(engine.name, engine.frozen ? legacy?.matches : engine.supplemental ? data.variantMatches : data.matches);
  const ranked = new Set(matches.map((record) => String(record.id)));
  const history = new Map([...(profiles?.matches ?? []),...(legacy?.matches ?? [])].map(m=>[m.id,m]));
  const pilots = recordsFor(engine.name, [...history.values()]).filter(
    (record) => !ranked.has(String(record.id)),
  );
  const training = data.training?.find((r) => r.name === engine.name);
  const state = training?.state ?? engine.phase;
  const trained=trainingGames(engine.name,state);
  const replay = (id) => {
    close();
    filterGames(id);
  };
  useEffect(() => {
    const el = dialog.current;
    el.showModal();
    return () => el.close();
  }, []);
  useEffect(() => {
    dialog.current.scrollTop = 0;
  }, [name]);
  return (
    <dialog
      ref={dialog}
      className="engine-profile"
      aria-labelledby="ep-title"
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) close();
      }}
    >
      <div className="ep-body">
        <header className="ep-heading">
          <span className="ep-icon">
            {logo ? <img src={logo} alt="" /> : initialsFor(name)}
          </span>
          <div>
            <h2 id="ep-title">{name}</h2>
            <span>{spec.architecture}</span>
          </div>
          <button type="button" aria-label="Close profile" onClick={close}>
            <X size={19} />
          </button>
        </header>
        <dl className="ep-metrics">
          <div>
            <dt>Neural params</dt>
            <dd>
              <ParamCount engine={engine} />
            </dd>
          </div>
          <div>
            <dt>Engine + weights</dt>
            <dd>
              {Number.isFinite(engine.mb) ? (engine.minnow ? "179 kB (Linux)" : engine.mb.toFixed(2) + " MB") : "—"}
            </dd>
          </div>
          <div>
            <dt>{engine.frozen ? "Archived games" : engine.pilot ? "Pilot games" : "Arena games"}</dt>
            <dd>{num(engine.games)}</dd>
          </div>
          <div>
            <dt>{engine.provisionalGuppy ? "* Provisional Elo" : engine.frozen ? "Frozen Elo" : engine.pilot ? "Tentative Elo" : data.provisional ? "Provisional Elo" : "Est. Elo"}</dt>
            <dd>
              {engine.provisionalGuppy ? num(engine.elo)+"*" : engine.pilot && !engine.frozen
                ? Number.isFinite(engine.elo) ? "≈" + num(engine.elo) : engine.games ? "Unrated" : state
                : num(engine.elo)}
            </dd>
          </div>
        </dl>
        {!engine.pilot && data.calibration && (
          <p className="ep-corpus">
            <b>{event === "long" ? "Main Arena · 60 s + 600 ms" : "Speed Chess · 20 ms target"}</b>{" "}
            {event === "long" ? "CCI-aligned estimate" : "Provisional Elo · Stockfish 19 (2400) fixed at 2,400"}
            {event === "speed" && engine.name === "Stockfish 19 (2400)" ? " · Assigned reference" : <>{" · "}95% opening interval {num(engine.eloLo)}–{num(engine.eloHi)}</>}
            {engine.supplemental && <><br />Separate rating against 17 external entries{engine.counterpart ? " and " + displayProfile(engine.counterpart) : " only"}.</>}
          </p>
        )}
        {engine.frozen && <p className="ep-corpus">Preserved from the earlier field · 95% interval {num(engine.eloLo)}–{num(engine.eloHi)}. These games are excluded from the main field’s totals and ratings.</p>}
        {engine.pilot && engine.estimate?.tc && (
          <div className="ep-corpus">
            <b>{engine.estimate.method}</b>{" · "}{engine.estimate.games} games at {engine.estimate.tc.replace("MT=","")} ms
            {Number.isFinite(engine.estimate.lo) && Number.isFinite(engine.estimate.hi) &&
              <span> · 95% interval {num(engine.estimate.lo)}–{num(engine.estimate.hi)}</span>}
            <p>{engine.estimate.note}</p>
          </div>
        )}
        {spec.training && (
          <div className="ep-training">
            <span>{spec.width} activations</span>
            <span>{spec.concepts}</span>

            {state && state !== "Trained" && <strong>{state}</strong>}
          </div>
        )}
        <div className="ep-corpus"><b>Training games</b> {trained.label}
        {!trained.total && <p>{trained.note} {trained.url&&<a href={trained.url} target="_blank" rel="noreferrer">Source</a>}</p>}</div>
        {fieldRoles[engine.name] && <>
          <h3>Why it’s in the Arena</h3>
          <p>{fieldRoles[engine.name]}</p>
        </>}
        <h3>How it evaluates</h3>
        <p>{spec.description}</p>
        <h3>How it chooses a move</h3>
        <p>{spec.play}</p>
        {spec.live && (
          <p className="ep-live">
            <b>JEPA during play</b>{" "}
            {spec.live === "Training only"
              ? "None · used in training"
              : spec.live}
          </p>
        )}
        {engine.name === "Weiss 2" && (
          <a
            className="ep-link"
            href="https://github.com/TerjeKir/weiss/blob/v2.0/src/evaluate.c"
            target="_blank"
            rel="noreferrer"
          >
            Read evaluation code <ArrowUpRight size={14} />
          </a>
        )}
        {engine.name==="JEPAguppy" && <p><a className="ep-primary" href="./?play=1&opponent=guppy">Challenge JEPAguppy</a></p>}
        {engine.name==="JEPAminnow" && <p><a className="ep-primary" href="./?play=1&opponent=minnow">Play JEPAminnow</a></p>}
        {engine.minnow && <p><a href={import.meta.env.BASE_URL+"minnow/"+(engine.name==="JEPAminnow"?"JEPAminnow":"Minnow")+"-Linux.zip"} download>{engine.name==="JEPAminnow" ? "Download Linux engine" : "Download Linux pair"}</a></p>}
        {engine.source?.startsWith("https://") && (
          <a
            className="ep-link"
            href={engine.source}
            target="_blank"
            rel="noreferrer"
          >
            Engine source <ArrowUpRight size={14} />
          </a>
        )}
        <div className="ep-actions">
          {!engine.pilot && (
            <button
              className="ep-primary"
              type="button"
              onClick={() => {
                close();
                showField(engine.name);
              }}
            >
              View head-to-head results <ArrowUpRight size={15} />
            </button>
          )}
          {spec.peer && [...data.rows, ...(data.variants ?? [])].some(r => r.name === spec.peer) && (
            <button type="button" onClick={() => navigate(spec.peer)}>
              <ArrowLeftRight size={14} /> {displayProfile(spec.peer)}
            </button>
          )}
        </div>
        {!!pilots.length && (
          <>
            <h3>Experimental matches</h3>
            <Matches matches={pilots} filterGames={replay} />
          </>
        )}
        {!!matches.length && (
          <>
            <h3>{engine.frozen ? "Archived standings" : "Round robin"}</h3>
            <Matches matches={matches} filterGames={replay} />
          </>
        )}
        {!matches.length && !pilots.length && (
          <p>Match records will appear after verification.</p>
        )}
      </div>
    </dialog>
  );
}
