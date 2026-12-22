import { usePreference } from "./ArenaPanels";
import { forfeitLabel } from "./games.js";
import { trainingGames } from "./training-games.js";
import EngineProfile, { ParamCount } from "./EngineProfile";
import { displayProfile, pilotRows, profileKey } from "./engine-profiles.js";
import React, { useEffect, useRef, useState } from "react";
import { ArrowDown, ArrowUp, ChevronsUpDown, ChevronDown, ChevronRight, CirclePlay } from "lucide-react";
import { initialsFor, logoFor } from "./badges.js";
import {
  arenaName,
  isVariant,
  FLAGSHIP,
  nextOrder,
  rankedStockfish,
  sortStandings,
  STOCKFISH_2400,
  standings,
} from "./four-leaderboard.js";
import "./leaderboard.css";
import "./four-leaderboard.css";

const integer = new Intl.NumberFormat("en-US");
const compact = new Intl.NumberFormat("en-US", {
  notation: "compact",
  maximumFractionDigits: 1,
});
const count = (n) => (Number.isFinite(n) ? integer.format(n) : "—");
const fixed = (n, places = 1) => (Number.isFinite(n) ? n.toFixed(places) : "—");
const time = (n) => (n > 0 && n < 0.01 ? "<0.01" : fixed(n, n < 1 ? 2 : 1));
const score = (n) => (Number.isFinite(n) ? fixed(n) + "%" : "—");
const record = (r) =>
  r?.games ? r.w + "W · " + r.d + "D · " + r.l + "L" : "Pending";
const nodes = (n) => (Number.isFinite(n) ? compact.format(n) : "—");
const acpl = (n, player) =>
  fixed(n, 2) +
  (Number.isFinite(n) && player.acplComplete === false ? "*" : "");
const metrics = [
  [
    "ms",
    "ms/move",
    time,
    "Average wall time in milliseconds per move, including engine communication",
  ],
  [
    "depth",
    "Depth",
    (n) => fixed(n),
    "Average completed search depth in plies",
  ],
  ["nodes", "Nodes", nodes, "Average nodes searched per reported move"],
  [
    "acpl",
    "ACPL",
    acpl,
    "Average centipawn loss on sampled moves. Lower is better.",
  ],
];

function ColumnHeaders({ order, setOrder, complete, name, moveMetrics }) {
  const columns = [
    ["rank", "#", "lb-rank", "Official Elo rank", "Rank"],
    ["name", name ? "Opponent" : "Engine", "four-name"],
    ["elo", "Est. Elo", "lb-elo", complete ? "Arena estimate aligned to the Computer Chess Index" : "Provisional local Elo"],
    ["w", "W", "lb-record", "Wins", "Wins"],
    ["d", "D", "lb-record", "Draws", "Draws"],
    ["l", "L", "lb-record", "Losses", "Losses"],
    ["scorePct", "Score", "lb-score"],
    ["games", "Games", "lb-replay"],
    ...moveMetrics.map(([key, label, , title]) => [
      key, label, "lb-mean", name ? title + " · Sort by " + name + " (first number)" : title,
    ]),
    ["mb", "MB", "", "Engine file size including weights, in decimal megabytes"],
    ["parameters", "Neural params", "", "Neural weights and biases used during play"],
    ["training", "Training games", "", "Reported games, including labeled caps and pool sizes"],
  ];
  return (
    <tr>
      {columns.map(([key, label, className, title, fullName = label]) => {
        const direction = order.key === key ? order.direction : undefined;
        const next = nextOrder(order, key);
        const Icon = !direction ? ChevronsUpDown : direction === "ascending" ? ArrowUp : ArrowDown;
        return (
          <th key={key} scope="col" className={className} aria-sort={direction}>
            <button
              type="button"
              className="lb-sort"
              title={(title || label) + " · Sort " + next.direction}
              aria-label={"Sort by " + fullName + ", " + next.direction}
              onClick={() => setOrder(next)}
              onFocus={({ currentTarget }) => {
                // Reverse tabbing can otherwise leave focus behind the sticky name.
                if (currentTarget.matches(":focus-visible"))
                  currentTarget.scrollIntoView({ block: "nearest", inline: "nearest" });
              }}
            >
              {label}
              <Icon size={12} aria-hidden="true" />
            </button>
          </th>
        );
      })}
    </tr>
  );
}

function ViewGames({ result, filterGames, label }) {
  if (!result?.id) return null;
  const title = "View games · " + label + " (" + count(result.games) + ")";
  return (
    <button
      type="button"
      aria-label={title}
      title={title}
      onClick={() => filterGames(String(result.id))}
    >
      <CirclePlay size={15} aria-hidden="true" /> {count(result.games)}
    </button>
  );
}

function Stat({ metric, engine, subject, result }) {
  const [key, , format] = metric;
  const main = subject ? result?.player : engine;
  const opponent = result?.other;
  const value = (r) => format(r?.[key], r);
  const description = (name, r) => {
    const base = arenaName(name) + " " + value(r);
    if (key === "acpl" && r?.n)
      return (
        base +
        " · " +
        count(r.n) +
        " moves from " +
        count(r.judgedGames) +
        " games"
      );
    if (key === "nodes" && Number.isFinite(r?.nps))
      return base + " · " + count(r.nps) + " nodes/s";
    return base;
  };
  const label = subject
    ? description(subject.name, main) +
      " / " +
      description(engine.name, opponent)
    : description(engine.name, main);
  return (
    <td className="lb-mean" aria-label={label} title={label}>
      {subject && result ? (
        <span className="lb-pair">
          <span>{value(main)}</span>
          <span aria-hidden="true">/</span>
          <span>{value(opponent)}</span>
        </span>
      ) : (
        value(main)
      )}
    </td>
  );
}

function EngineRow({
  engine,
  result,
  complete,
  subject,
  summary = false,
  select,
  filterGames,
  openProfile,
  moveMetrics = metrics,
}) {
  const name = displayProfile(engine.name);
  const [title, setting] = rankedStockfish(engine.name) ? name.split(" · ") : [name];
  const trained=trainingGames(engine.name,engine.phase);
  const identity = name.replace(/^(Classic |Blind )/, "");
  const logo = logoFor(identity);
  const featured = summary || (!subject && engine.name === FLAGSHIP);
  const versus = subject && arenaName(subject.name) + " vs " + name;
  const action = subject
    ? "View games · " + versus
    : "View " + name + " vs the field";
  const contents = (
    <>
      <span className="engine-badge compact" aria-hidden="true">
        {logo ? <img src={logo} alt="" /> : initialsFor(identity)}
      </span>
      <span>
        {title}{" "}
        {setting && (
          <span className={engine.name === STOCKFISH_2400 ? "strength-mark limited" : "strength-mark"}>
            {setting}
          </span>
        )}
        {summary && <> <small className="lb-total">Overall</small></>}
        {engine.frozen && <span className="strength-mark">Frozen Elo</span>}
        <small className="lb-mini-record">{record(result)}</small>
      </span>
    </>
  );
  const pct = result?.scorePct;
  return (
    <tr className={[featured && "lb-featured", summary && "lb-summary"].filter(Boolean).join(" ")}>
      <td className="lb-rank">
        <span>{engine.supplemental ? "—" : engine.rank ?? "—"}</span>
      </td>
      <th scope="row" className="four-name">
        <div className="lb-identity">
          <button
            type="button"
            className="lb-engine"
            aria-haspopup="dialog"
            title={"View " + name + " profile"}
            aria-label={"View " + name + " profile"}
            onClick={() => openProfile(engine.name)}
          >
            {contents}
          </button>
          {!summary && !engine.pilot && (!subject || result?.id) && (
            <button
              type="button"
              className="lb-open"
              aria-label={action}
              title={action}
              onClick={() =>
                subject ? filterGames(String(result.id)) : select(engine.name)
              }
            >
              <ChevronRight size={14} aria-hidden="true" />
            </button>
          )}
        </div>
      </th>
      <td
        className="lb-elo"
        title={
          engine.frozen ? "Frozen from previous standings · 95% interval "+count(engine.eloLo)+"–"+count(engine.eloHi) :
          engine.pilot ? engine.estimate?.note || "Awaiting timed matches" :
          !Number.isFinite(engine.elo) ? "Awaiting rated matches" :
          (complete ? "CCI-aligned estimate" : "Provisional local Elo") +
            " · 95% opening interval " + count(engine.eloLo) + "–" + count(engine.eloHi)
        }
      >
        {engine.pilot && !engine.frozen && Number.isFinite(engine.elo) ? "≈" : ""}{fixed(engine.elo, 0)}{engine.estimate?.sparse && "†"}
      </td>
      <td className="lb-record">{count(result?.w)}</td>
      <td className="lb-record">{count(result?.d)}</td>
      <td className="lb-record">{count(result?.l)}</td>
      <td className="lb-score">
        {Number.isFinite(pct) ? (
          <span>
            <i aria-hidden="true">
              <i style={{ width: pct + "%" }} />
            </i>
            {score(pct)}
          </span>
        ) : (
          "—"
        )}
      </td>
      <td className="lb-replay">
        {subject ? (
          result ? (
            <ViewGames {...{ result, filterGames }} label={versus} />
          ) : (
            <small>Pending</small>
          )
        ) : engine.pilot && !engine.games ? (
          <small className="lb-wait">
            {engine.phase === "Trained" ? "Pending" : engine.phase}
          </small>
        ) : (
          count(engine.games)
        )}
      </td>
      {moveMetrics.map((metric) => (
        <Stat key={metric[0]} {...{ metric, engine, subject, result }} />
      ))}
      <td
        title={
          Number.isFinite(engine.weightMB)
            ? "Weights · " + fixed(engine.weightMB, 2) + " MB"
            : undefined
        }
      >
        {fixed(engine.mb, 2)}
      </td>
      <td><ParamCount engine={engine} /></td>
      <td title={trained.note} className={trained.label==="Unknown"?"ep-unknown":""}>{trained.label}</td>
    </tr>
  );
}

function FourLeaderboard({ data, event, filterGames, profiles, legacy, showExperiments = false }) {
  const standard = event === "long";
  const moveMetrics = standard ? metrics.filter(([key])=>key!=="acpl") : metrics;
  const [active, setActive] = useState(
    () => new URLSearchParams(location.search).get("profile") || "",
  );
  const [family, setFamily] = useState(false);
  const [showVariants, saveVariants] = usePreference(
    standard ? "jepafish.leaderboard.comparison.variants" : "jepafish.leaderboard.variants", false);
  const [chosenOrder, setOrder] = useState(null);
  const archived=(legacy?.rows ?? []).filter(r=>!data?.rows.some(other=>r.name===other.name))
    .map(r=>({...r,rank:null,pilot:true,frozen:true}));
  const pilots = !showExperiments ? [] : pilotRows(profiles)
    .filter((p) => !data?.rows.some((row) => row.name === p.name))
    .map((p) => {
      const estimate=data?.pilotRatings?.[p.name];
      return {...p, estimate, elo:estimate?.elo};
    })
    .concat(archived)
    .sort((a,b)=>(b.elo ?? -Infinity)-(a.elo ?? -Infinity));
  const profile = [...(data?.rows ?? []), ...(data?.variants ?? []), ...pilots].find(
    (r) => profileKey(r.name) === active,
  );
  function openProfile(name) {
    const query = new URL(location.href);
    if (event === "speed" && !showExperiments) query.searchParams.set("event", "speed");
    const id = name ? profileKey(name) : "";
    if (id) query.searchParams.set("profile", id);
    else query.searchParams.delete("profile");
    history.replaceState(null, "", query);
    setActive(id);
  }
  const close = () => openProfile("");
  useEffect(() => {
    const restore = () =>
      setActive(new URLSearchParams(location.search).get("profile") || "");
    window.addEventListener("popstate", restore);
    return () => window.removeEventListener("popstate", restore);
  }, []);
  const [field, setField] = useState(() =>
    new URLSearchParams(location.search).get("leaderboard") === "super-jepafish"
      ? FLAGSHIP
      : "",
  );
  const panel = useRef(null);
  const frame = useRef(null);
  useEffect(() => {
    // A profile or row arrow can switch the view from far down the table.
    if (frame.current) frame.current.scrollLeft = 0;
    if (field && panel.current?.getBoundingClientRect().top < 0)
      panel.current.scrollIntoView({ block: "start" });
  }, [field]);
  const select = (name) => {
    setFamily(false);
    setField(name);
  };
  // Direct profile links can open an otherwise hidden engine without changing
  // the saved preference. The same is true for its head-to-head view.
  const expanded = showVariants || (data?.variants ? data.variants.some(r => r.name === field || r.name === profile?.name) : isVariant(field) || isVariant(profile?.name));
  const toggleVariants = () => {
    if (expanded) {
      setFamily(false);
      if (isVariant(field)) setField("");
      if (isVariant(profile?.name)) close();
    }
    saveVariants(!expanded);
  };
  if (!data?.rows?.length)
    return (
      <section className="lb-panel four-lb" aria-busy="true">
        Loading match results…
      </section>
    );
  const { subject, complete, rows, visible } = standings(data, field, expanded);
  const order = chosenOrder ?? nextOrder(null, complete || data.provisional ? "elo" : "name");
  const rankedRows = sortStandings(rows, order);
  const pilotRowsByColumn = sortStandings(
    pilots.map((engine) => ({ engine, result: engine.games ? engine : null })),
    order,
  );
  const withPhase = (engine) => ({
    ...engine,
    phase: data.training?.find((t) => t.name === engine.name)?.state,
  });
  const { counts } = data;
  const forfeits = standard && complete && forfeitLabel(data.flags ?? counts.flags);
  const name = subject && arenaName(subject.name);
  const logo = name && logoFor(name);
  return (
    <section className="lb-panel four-lb" aria-labelledby="four-title" ref={panel}>
      <div className="lb-top">
        <h2 id="four-title">
          Elo leaderboard
        </h2>
        <span className="four-progress" role="status">
          {count(counts.games)} games · {count(counts.pairings)}{!complete && "/" + count(counts.expectedPairings)} matches
          {forfeits && " · " + forfeits}
        </span>
        <div className="lb-switch" role="group" aria-label="Results view">
          <button
            type="button"
            aria-pressed={!subject && !family}
            onClick={() => select("")}
          >
            {complete ? "Full leaderboard" : "All engines"}
          </button>
          {expanded && (
            <button
              type="button"
              aria-pressed={family}
              onClick={() => {
                setField("");
                setFamily(true);
              }}
            >
              JEPAfish models
            </button>
          )}
          {!subject && (
            <button type="button" className="four-field" onClick={() => select(FLAGSHIP)}>
              <img src={logoFor("JEPAfish")} width="17" height="17" alt="" />
              JEPAfish vs field
            </button>
          )}
          <label className={subject ? "four-selector is-active" : "four-selector"}>
            {subject && (
              <span aria-hidden="true">
                {logo && <img src={logo} width="17" height="17" alt="" />}
                <strong>{name} vs field</strong>
                {Number.isFinite(subject.elo) && <b>{fixed(subject.elo, 0)} Elo</b>}
                <ChevronDown size={15} />
              </span>
            )}
            <select
              aria-label="Select engine for head-to-head results"
              value={subject?.name ?? ""}
              onChange={(e) => select(e.target.value)}
            >
              <option value="">{subject ? "Full leaderboard" : "Choose engine"}</option>
              {visible
                .slice()
                .sort((a, b) =>
                  arenaName(a.name).localeCompare(arenaName(b.name), "en"),
                )
                .map((r) => (
                  <option key={r.name} value={r.name}>
                    {arenaName(r.name)}
                  </option>
                ))}
            </select>
          </label>
        </div>
      </div>
      <div className="four-caption" id="four-caption">
        {subject ? (
          <>
            <strong>{name} vs the field</strong>
            <span>
              Records and scores are for {name}. Move averages show{" "}
              <b>{name} / opponent</b> and sort by the first value. Select a game count to view games.
            </span>
          </>
        ) : (
          <>
            <strong>
              {family
                ? "JEPAfish and controls"
                : data.variants ? (expanded ? "19 engines + 8 comparisons" : "19 rated engines") : expanded ? data.rows.length + " tournament engines"
                : visible.length + " of " + data.rows.length + " engines"}
            </strong>
            <span>
              {standard && data.rows.length === 19 ? "JEPAfish ratings use games against 17 external entries and the matching non-JEPA benchmark, when available." : "Select a column to sort, a name for its profile or the arrow for head-to-head records."}
            </span>
          </>
        )}
        {!complete && (
          <span><b>Provisional Elo</b> · Rankings update as matches finish.</span>
        )}
        <div className="pe-options four-models">
          <button type="button" role="switch" aria-checked={expanded} onClick={toggleVariants}>
            <i aria-hidden="true" />
            <span>{data.variants ? "Show variants and controls" : "Show benchmarks and other modes of JEPAfish"}</span>
          </button>
        </div>
      </div>
      <div
        className="lb-frame"
        ref={frame}
        tabIndex={0}
        role="region"
        aria-label="Tournament statistics"
      >
        <table
          aria-labelledby="four-title"
          aria-describedby="four-caption four-note"
        >
          <thead>
            <ColumnHeaders {...{ order, setOrder, complete, name, moveMetrics }} />
          </thead>
          <tbody>
            {subject && (
              <EngineRow
                summary
                key={subject.name}
                engine={withPhase(subject)}
                result={subject}
                {...{ complete, openProfile, moveMetrics }}
              />
            )}
            {rankedRows
              .filter(
                ({ engine }) =>
                  !family || engine.name === FLAGSHIP || isVariant(engine.name),
              )
              .map(({ engine, result }) => (
                <EngineRow
                  key={engine.name}
                  engine={withPhase(engine)}
                  {...{
                    result,
                    subject,
                    complete,
                    filterGames,
                    select,
                    openProfile,
                    moveMetrics,
                  }}
                />
              ))}
          </tbody>
          {showExperiments && expanded && !subject && (
            <tbody>
              <tr className="pilot-heading">
                <th colSpan={15}>
                  Experimental matches
                  <span>
                    Excluded from main ratings and game counts · Frozen Elo keeps the previous rating · ≈ Timed estimate · † Limited evidence
                  </span>
                </th>
              </tr>
              {pilotRowsByColumn.filter(({ engine }) => !family || /JEPAfish|Benchmark/.test(displayProfile(engine.name))).map(({ engine, result }) => (
                <EngineRow
                  key={engine.name}
                  engine={engine}
                  result={result}
                  {...{ complete, filterGames, select, openProfile }}
                />
              ))}
            </tbody>
          )}
        </table>
      </div>
      {profile && (
        <EngineProfile
          engine={profile}
          event={event}
          data={data}
          profiles={showExperiments ? profiles : null}
          legacy={showExperiments ? legacy : null}
          close={close}
          navigate={openProfile}
          showField={select}
          filterGames={filterGames}
        />
      )}
      <div id="four-note" className="lb-note">
        {data.calibration && (
          <details className="rating-method">
            <summary>How the Arena estimates Elo</summary>
            <p>Each rating pool uses only games between its members. The main pool contains 17 external entries plus JEPAfish and NNUE Benchmark. The Arena adds the
              average difference between {data.calibration.anchors.length} matched releases and their{" "}
              <a href={data.calibration.url} target="_blank" rel="noreferrer">
                Computer Chess Index (CCI) {standard ? "LTC" : "STC"} ratings
              </a>{" "}
              (main pool {Number(data.calibration.offset) >= 0 ? "+" : ""}{fixed(Number(data.calibration.offset))} Elo).
              The shift preserves every rank and rating gap.</p>
            <p>{standard
              ? "CCI uses the same clock and one thread. Hardware and openings differ."
              : "The speed event targets 20 ms per move. CCI’s shortest clock gives 8 seconds per side plus 80 ms per move, so this comparison is approximate."}{" "}
              All reference engines ranked above JEPAfish. The 95% intervals in profiles measure opening
              variation and exclude uncertainty in the reference scale. These are Arena estimates.</p>
            <ul>{data.calibration.anchors.map(a =>
              <li key={a.name}>{arenaName(a.name)} <b>{count(a.elo)}</b></li>
            )}</ul>
          </details>
        )}
        {data.variants && "Main ranks cover JEPAfish, NNUE Benchmark and 17 external entries. Each extra model gets a separate fit against the external field plus its matched counterpart, if available. Unpaired models play only the external field. "}
        {!data.variants && !expanded && "Ranks and overall records include all " + data.rows.length + " tournament engines. "}
        {counts.historicalPairings > 0 &&
          count(counts.historicalPairings) +
            " matches carry over from the original tournament. "}
        Each match has 100 games with colors reversed for each opening. Draws
        earn half a point.
        {data.rows.some(r => r.name === STOCKFISH_2400) &&
          " Stockfish 19 plays both uncapped and at a requested strength of 2,400. Each entry earns its own rating."}
        {standard ? " The clock charges full elapsed time, with a 250 ms tolerance before a time forfeit."
          : " The 20 ms per move target allowed overruns."}
        {!complete && " The fit accounts for opponent strength. Schedules are still uneven, so ranks may change."} Time,
        depth and nodes are averages per move.
        {!standard && " ACPL is average centipawn loss on moves sampled by Stockfish 19."}
        {!standard && data.acplComplete === false &&
          " An asterisk marks partial ACPL coverage."}{" "}
        MB includes the engine and weights. For JEPAfish this is the unzipped engine file. Neural params count network weights
        and biases used during play. Classical engines use evaluation terms. Training games count distinct source games when documented. Unknown means that the checkpoint’s game count could not be verified. A
        dash means unavailable.
      </div>
    </section>
  );
}

export { FourLeaderboard };
export default FourLeaderboard;
