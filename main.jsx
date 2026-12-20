import React, { useState as state, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  official,
  allTests,
  listGames,
  getGame,
  openingReplay,
  isHistorical,
  participantKeys,
  isSupplement,
  supplementalTests,
  calibration,
  calibrationReplay,
  isCalibration,
} from "./official";
import { Diagram, Lookahead } from "./Lookahead";
import PlayPage, { PositionStudy } from "./Play";
import { paperStudies } from "./insight";
import PositionEval from "./PositionEval";
import Leaderboard from "./Leaderboard";
import { logoFor, initialsFor } from "./badges";
import {
  Settings,
  Upload,
  SkipBack,
  SkipForward,
  Play,
  Pause,
  ChevronLeft,
  ChevronRight,
  ArrowDownUp,
  ExternalLink,
  Download,
  X,
} from "lucide-react";
import "@fontsource-variable/inter";
import "./style.css";
import {
  demos,
  engineName,
  playerKey,
  archivePlayers,
  parse,
  frame,
  telemetry,
  estimate,
  latestSearch,
  playerLimit,
} from "./games";
const fmt = (n) => (n == null ? "—" : (n > 0 ? "+" : "") + n.toFixed(2));
const short = (n) =>
  n == null
    ? "—"
    : Intl.NumberFormat("en", {
        notation: "compact",
        maximumFractionDigits: 2,
      }).format(n);
const number = (i) => String(i + 1).padStart(2, "0");
const signedCp = (value) => (value > 0 ? "+" : "") + value + " cp";
const duration = (ms) => (ms >= 1000 ? ms / 1000 + " s" : ms + " ms");
function EngineBadge({ name, compact = false }) {
  const src = logoFor(name);
  const [failed, fail] = state("");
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
function Board({ g, i, flip, setFlip, seek, playing, setPlay, f, tc }) {
  const move = g.moves[i - 1],
    turn = +(g.positions[i].split(" ")[1] === "b"),
    latest = latestSearch(f, turn),
    mate = latest?.mate,
    score = mate == null ? latest?.eval : Math.sign(mate) * 8;
  function player(j) {
    const report = f.engines?.[j];
    const limit = playerLimit(g, f, j, tc);
    const policy = g.names[j] === "LeWM-Chess";
    const timed = /^MT=\d+$/.test(limit);
    const budget = /^D=\d+$/.test(limit)
      ? "Depth " + limit.slice(2)
      : /^N=\d+$/.test(limit)
        ? short(Number(limit.slice(2))) + " nodes"
        : timed
          ? duration(Number(limit.slice(3)))
          : null;
    const active = j === turn && (g.result === "*" || i < g.moves.length);
    return (
      <div className={"player box" + (active ? " to-move" : "")}>
        <EngineBadge name={g.names[j]} />
        <div>
          <strong>{engineName(g.names[j])}</strong>
          <small>
            {j ? "Black" : "White"}
            {g.sample ? (
              "   ·   " + (g.names[j].includes("JEPA") ? "JEPA" : "NNUE")
            ) : (
              <>{active && "   ·   To move"}</>
            )}
          </small>
        </div>
        <b className={report?.clock ? "" : "budget"}>
          {policy ? (
            <>
              <small>Last policy call</small>
              {report?.timeMs != null ? duration(report.timeMs) : "—"}
            </>
          ) : timed && !report?.clock ? (
            <>
              <small>Last search / limit</small>
              {report?.timeMs != null ? duration(report.timeMs) : "—"} /{" "}
              {budget}
            </>
          ) : (
            report?.clock ||
            budget ||
            (report?.nodes != null ? short(report.nodes) + " nodes" : "—")
          )}
        </b>
      </div>
    );
  }
  return (
    <section>
      {player(+!flip)}
      <div className="stage">
        <div
          className="meter"
          title={
            score == null
              ? "No score reported for this search"
              : "Latest search, White’s perspective"
          }
        >
          {mate == null ? fmt(score) : "M" + mate}
          <div>
            {score != null && (
              <i
                style={{
                  height: 50 + 42 * Math.tanh(score / 2) + "%",
                  alignSelf: flip ? "flex-start" : "flex-end",
                }}
              />
            )}
          </div>
        </div>
        <Diagram fen={g.positions[i]} move={move} flip={flip} coordinates />
      </div>
      {player(+flip)}
      <div className="controls box">
        {[
          [SkipBack, "Start", () => seek(0)],
          [ChevronLeft, "Previous move", () => seek(i - 1)],
          [
            playing ? Pause : Play,
            playing ? "Pause" : "Play",
            () => {
              if (i === g.moves.length) seek(0);
              setPlay(!playing);
            },
          ],
          [ChevronRight, "Next move", () => seek(i + 1)],
          [SkipForward, "End", () => seek(g.moves.length)],
          [ArrowDownUp, "Flip board", () => setFlip(!flip)],
        ].map(([Icon, label, fn]) => (
          <button key={label} title={label} aria-label={label} onClick={fn}>
            <Icon size={18} />
          </button>
        ))}
        <select
          aria-label="Move"
          value={i}
          onChange={(e) => seek(+e.target.value)}
        >
          <option value="0">Start</option>
          {g.moves.map((m, k) => (
            <option key={k} value={k + 1}>
              {m.before.split(" ")[5]}
              {m.color === "b" ? "... " : ". "}
              {m.san}
            </option>
          ))}
        </select>
      </div>
    </section>
  );
}
function Analysis({ g, f, i, seek, flip }) {
  const points = g.positions.map((_, k) => frame(g, k).engines || []);
  const max = Math.min(
    15,
    Math.max(1, ...points.flatMap((a) => a.map((e) => Math.abs(e?.eval || 0)))),
  );
  const y = (v) => 80 - (75 * Math.max(-max, Math.min(max, v))) / max,
    x = (k) => (600 * k) / (points.length - 1 || 1);
  return (
    <aside>
      <PositionEval
        fen={g.positions[i]}
        gameOver={i === g.moves.length && g.result !== "*"}
        flip={flip}
      />
      <article className="recorded-search">
        <h2>
          Recorded search
          <small>{g.sample ? "Simulated" : "Last search by each side"}</small>
        </h2>
        <div className="duo">
          {g.names.map(engineName).map((name, j) => {
            const e = f.engines?.[j] || {};
            const policy = name === "LeWM-Chess";
            return (
              <div className="engine" key={j}>
                <strong>
                  <EngineBadge name={g.names[j]} compact />
                  <span title={name}>{name}</span>
                  {e.ply != null && <small>Ply {e.ply}</small>}
                </strong>
                <div className="stats">
                  {(policy
                    ? [
                        ["Policy calls", short(e.nodes)],
                        ["Time", e.timeMs != null ? e.timeMs + " ms" : null],
                      ]
                    : [
                        ["Search", e.mate != null ? "M" + e.mate : fmt(e.eval)],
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
                        ...(e.predictions != null
                          ? [["Forecasts", short(e.predictions)]]
                          : []),
                        ...(e.forecast && e.horizon
                          ? [["Horizon", e.horizon + " plies"]]
                          : []),
                        ...(e.hashfull != null
                          ? [["Hash", +(e.hashfull / 10).toFixed(1) + "%"]]
                          : []),
                        ...(e.tbhits != null
                          ? [["TB hits", short(e.tbhits)]]
                          : []),
                      ]
                  ).map(([label, v]) => (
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
                {e.blendCp && (
                  <div
                    className="blend"
                    title="Current position in pawns from White’s perspective. The static score averages the neural and rule-based scores."
                  >
                    {[
                      e.forecast ? "JEPA NNUE" : "NNUE",
                      "Chess rules",
                      "Static 50/50",
                    ].map((label, k) => (
                      <div key={label}>
                        {label}
                        <b>{fmt(e.blendCp[k] / 100)}</b>
                      </div>
                    ))}
                  </div>
                )}
                <div className="pv" title={e.pv}>
                  {policy ? "Move" : "PV"}　{e.pv || "—"}
                </div>
              </div>
            );
          })}
        </div>
      </article>
      <Lookahead game={g} reports={f.engines} flip={flip} />
      <article className="history">
        <h2>
          Evaluation History
          <div>
            {g.names.map((name, j) => (
              <small key={j}>
                <i className={"c" + j} />
                {engineName(name)}
              </small>
            ))}
          </div>
        </h2>
        {points.some((a) => a.some((e) => e?.eval != null)) ? (
          <div className="graph">
            <div className="axis">
              <span>+{max.toFixed(1)}</span>0<span>−{max.toFixed(1)}</span>
            </div>
            <svg
              viewBox="0 0 600 160"
              preserveAspectRatio="none"
              onClick={(e) => {
                const r = e.currentTarget.getBoundingClientRect();
                seek(
                  Math.round(((e.clientX - r.left) / r.width) * g.moves.length),
                );
              }}
            >
              {[1, 0].map((j) => (
                <path
                  key={j}
                  stroke={j ? "#b7adca" : "#e8c08a"}
                  strokeWidth="2.6"
                  fill="none"
                  d={points
                    .map((a, k) =>
                      a[j]?.eval == null
                        ? ""
                        : (points[k - 1]?.[j]?.eval == null ? "M" : "L") +
                          x(k) +
                          " " +
                          y(a[j].eval),
                    )
                    .join(" ")}
                />
              ))}
              <path
                stroke="white"
                strokeDasharray="4 4"
                d={"M" + x(i) + " 0v160"}
              />
              {points[i].map(
                (a, j) =>
                  a?.eval != null && (
                    <circle
                      key={j}
                      cx={x(i)}
                      cy={y(a.eval)}
                      r="5"
                      fill={j ? "#b7adca" : "#e8c08a"}
                    />
                  ),
              )}
            </svg>
            <div className="ticks">
              {Array.from({ length: 6 }, (_, k) => (
                <span key={k}>{Math.round((g.moves.length * k) / 5)}</span>
              ))}
            </div>
          </div>
        ) : (
          <p>No recorded evaluations. Board replay is available.</p>
        )}
      </article>
    </aside>
  );
}
const elo = (value) =>
  Number.isFinite(value)
    ? (value > 0 ? "+" : "") + Math.round(value)
    : value < 0
      ? "−∞"
      : "+∞";
function Bench({ tests, rank, load, filterGames }) {
  const rows = (tests || []).filter(
    (t) =>
      !rank || (!t.error && ["GAMES", "SPRT"].includes(t.test_mode) && t.games),
  );
  return (
    <article className="bench">
      <h2>
        {rank ? "Leaderboard · Relative Elo" : "OpenBench"}
        <span className="result-links">
          <a href="./Championship.html" target="_blank" rel="noreferrer">
            Championship <ExternalLink size={15} />
          </a>
          {!official && (
            <a href="http://127.0.0.1:8007" target="_blank" rel="noreferrer">
              OpenBench <ExternalLink size={15} />
            </a>
          )}
        </span>
      </h2>
      <p>
        {tests === null
          ? "OpenBench database unavailable"
          : rank
            ? "Each change in Elo is relative to the named opponent under the listed limits. Compare rows with the same opponent, budget and settings."
            : official
              ? tests.reduce((n, t) => n + t.games, 0).toLocaleString("en-US") +
                " official games · " +
                tests.length +
                " paired matches · Select Replays to inspect every game."
              : "Local OpenBench tests refresh every 5 seconds. Counts update after each pair."}
      </p>
      {!rows.length ? (
        <p>
          No {rank ? "rated matches" : "tests"} yet. Sample games are excluded.
        </p>
      ) : (
        rows.map((t) => {
          const rating = estimate(t);
          return (
            <div className="match" key={t.id}>
              <div className="match-name">
                <a
                  href={
                    official
                      ? "?games=" + t.id
                      : "http://127.0.0.1:8007/test/" + t.id + "/"
                  }
                  target="_blank"
                  rel="noreferrer"
                >
                  #{t.id}
                  <ExternalLink size={14} />
                </a>
                <strong>
                  <EngineBadge name={t.dev} compact />{" "}
                  {engineName(t.dev_netname || t.dev)}
                </strong>{" "}
                vs{" "}
                <strong>
                  <EngineBadge name={t.base} compact />{" "}
                  {engineName(t.base_netname || t.base)}
                </strong>
                <small>{t.tc === t.btc ? t.tc : t.tc + " / " + t.btc}</small>
              </div>
              <div>
                <b>
                  {t.games}
                  {t.max_games > 0 ? " / " + t.max_games : ""} games
                </b>{" "}
                · {t.wins} W / {t.draws} D / {t.losses} L
                {rating && (
                  <small>
                    {(100 * rating.score).toFixed(1)}% score
                    {rating.paired && " · " + rating.n + " pairs"}
                  </small>
                )}
              </div>
              <div>
                {rank ? (
                  <>
                    <strong>
                      {rating?.delta != null
                        ? elo(rating.delta) + " Elo"
                        : "No finite estimate"}
                    </strong>
                    <small>
                      {rating?.interval
                        ? "95% CI " + rating.interval.map(elo).join(" to ")
                        : "More results needed"}
                    </small>
                  </>
                ) : (
                  <>
                    <strong>
                      {t.error
                        ? "Incomplete · Error"
                        : t.finished
                          ? "Finished"
                          : t.approved
                            ? "In progress"
                            : "Pending"}
                    </strong>
                    <small>{t.test_mode}</small>
                  </>
                )}
              </div>
              <button className="view-games" onClick={() => filterGames(t.id)}>
                Replays <ChevronRight size={16} />
              </button>
              <details>
                <summary>Configuration</summary>
                <p>
                  {engineName(t.dev)} · {t.dev_options}
                </p>
                <p>
                  {engineName(t.base)} · {t.base_options}
                </p>
                <p>
                  Book · {t.book_name}　{t.info}
                </p>
                {official ? (
                  <a href="./Championship-Games.zip">All PGNs and judge logs</a>
                ) : (
                  <button onClick={() => load(t.id)}>
                    Load OpenBench PGNs
                  </button>
                )}
              </details>
            </div>
          );
        })
      )}
      {rank && rows.length > 0 && (
        <p className="note">
          Approximate 95% intervals use OpenBench’s Student t method on opening
          pairs when available, otherwise individual games. Early results and
          sequentially stopped tests are exploratory. Intervals require at least
          five samples and nonzero variation.
        </p>
      )}
    </article>
  );
}
function useFeed() {
  const [live, setLive] = state(null);
  const [status, setStatus] = state("");
  useEffect(() => {
    if (official) return;
    let last,
      stopped = false,
      timeout;
    async function read() {
      try {
        const r = await fetch("/api/feed", {
          headers: last ? { "If-None-Match": last } : {},
        });
        if (r.status === 304) {
          if (Date.now() - Number(r.headers.get("X-Feed-Updated")) > 30000)
            setStatus("Feed idle");
          return;
        }
        if (!r.ok) throw Error();
        const v = await r.json();
        if (!v) {
          last = null;
          setStatus("Feed idle");
          return;
        }
        const game = telemetry(v);
        setLive(game);
        setStatus(
          Date.now() - Number(r.headers.get("X-Feed-Updated")) > 30000
            ? "Feed idle"
            : "Live",
        );
        last = r.headers.get("ETag");
      } catch {
        setStatus("Feed unavailable");
      } finally {
        if (!stopped) timeout = setTimeout(read, 400);
      }
    }
    read();
    return () => {
      stopped = true;
      clearTimeout(timeout);
    };
  }, []);
  return { live, status };
}
function GameExplorer({
  games,
  live,
  open,
  replay,
  tests,
  filter,
  setFilter,
  field,
}) {
  const [offset, setOffset] = state(0);
  const [archive, setArchive] = state(null);
  const [outcome, setOutcome] = state("");
  const [problem, setProblem] = state(false);
  const [anchor, setAnchor] = state(field);
  const top = useRef(null);
  const extra = isSupplement(filter);
  const reference = isCalibration(filter);
  const active = reference ? calibration : (extra ? supplementalTests : tests)?.find(
    (t) => t.id === +filter,
  );
  const players = archivePlayers(official && tests ? tests : []);
  const engine =
    active && official
      ? playerKey(active.base) === anchor
        ? active.base
        : active.dev
      : players.get(filter);
  const opponents = (official && tests && engine ? tests : [])
    .filter((t) => [t.dev, t.base].includes(engine))
    .map((t) => ({ id: t.id, name: t.dev === engine ? t.base : t.dev }))
    .sort((a, b) => engineName(a.name).localeCompare(engineName(b.name)));
  function changeFilter(key) {
    setOffset(0);
    setOutcome("");
    setFilter(key);
    if (official) history.replaceState(null, "", "?games=" + key);
  }
  function pageTo(newOffset) {
    setOffset(newOffset);
    top.current?.scrollIntoView({ block: "start" });
  }
  function pages() {
    if (!archive || archive.total <= 30) return null;
    const count = Math.ceil(archive.total / 30);
    return (
      <div className="pages">
        <button disabled={!offset} onClick={() => pageTo(offset - 30)}>
          Previous
        </button>
        <form
          onSubmit={(event) => {
            event.preventDefault();
            pageTo(30 * (event.currentTarget.elements.page.valueAsNumber - 1));
          }}
        >
          <input
            key={offset}
            required
            aria-label="Go to page"
            type="number"
            name="page"
            min="1"
            max={count}
            defaultValue={offset / 30 + 1}
          />{" "}
          / {count}
        </form>
        <button
          disabled={offset + 30 >= archive.total}
          onClick={() => pageTo(offset + 30)}
        >
          Next
        </button>
      </div>
    );
  }
  useEffect(() => {
    let stopped = false;
    setArchive(null);
    setProblem(false);
    const read = () =>
      listGames(filter, offset, outcome)
        .then((v) => {
          if (!stopped) {
            setProblem(false);
            setArchive(v);
          }
        })
        .catch(() => {
          if (!stopped) setProblem(true);
        });
    read();
    const timer = official ? null : setInterval(read, 4000);
    return () => {
      stopped = true;
      clearInterval(timer);
    };
  }, [filter, offset, outcome]);
  function row(v, label, click) {
    return (
      <button key={label} className="row" onClick={click}>
        {label}
        <b className="pair-names">
          {v.names.map((n, i) => (
            <React.Fragment key={i}>
              {i > 0 && <small>vs</small>}
              <span>
                <EngineBadge name={n} compact />
                {engineName(n)}
              </span>
            </React.Fragment>
          ))}
        </b>
        <span>{v.opening}</span>
        {v.result}
        <ChevronRight size={18} />
      </button>
    );
  }
  return (
    <>
      <article>
        {official && (supplementalTests.length > 0 || calibration) && (
          <div
            className="game-archives"
            role="group"
            aria-label="Game collection"
          >
            <button aria-pressed={!extra && !reference} onClick={() => changeFilter("")}>
              Round robin
            </button>
            {calibration && (
              <button
                aria-pressed={reference}
                onClick={() => changeFilter(String(calibration.id))}
              >
                <EngineBadge name={calibration.base} compact />
                {calibration.base}
              </button>
            )}
            {supplementalTests.length > 0 && (
            <button aria-pressed={extra} onClick={() => changeFilter("lewm")}>
              <EngineBadge name="LeWM-Chess" compact />
              LeWM-Chess
            </button>
            )}
          </div>
        )}
        <h2 className="game-filters" ref={top}>
          <span>
            {reference ? "Rating calibration" : extra
              ? "Supplemental games"
              : official
                ? "Official games"
                : "OpenBench replays"}
            {archive && (
              <small aria-live="polite">
                {archive.total.toLocaleString("en-US")}
              </small>
            )}
          </span>
          {official ? (
            <>
              {reference ? null : extra ? (
                <select
                  aria-label="Filter by supplemental match"
                  value={active?.id ?? "lewm"}
                  onChange={(e) => changeFilter(e.target.value)}
                >
                  <option value="lewm">All LeWM-Chess games</option>
                  {supplementalTests.map((t) => (
                    <option key={t.id} value={t.id}>
                      {engineName(t.dev)} vs {t.base} · #{t.id}
                    </option>
                  ))}
                </select>
              ) : (
                <>
                  <select
                    aria-label="Filter by engine"
                    value={engine ? playerKey(engine) : ""}
                    onChange={(e) => {
                      setAnchor(e.target.value);
                      changeFilter(e.target.value);
                    }}
                  >
                    <option value="">All engines</option>
                    {[...players].map(([key, name]) => (
                      <option key={key} value={key}>
                        {engineName(name)}
                      </option>
                    ))}
                  </select>
                  <select
                    aria-label="Filter by opponent"
                    disabled={!engine}
                    value={active?.id ?? ""}
                    onChange={(e) => {
                      const key = playerKey(engine);
                      setAnchor(key);
                      changeFilter(e.target.value || key);
                    }}
                  >
                    <option value="">All opponents</option>
                    {opponents.map((o) => (
                      <option key={o.id} value={o.id}>
                        vs {engineName(o.name)} · #{o.id}
                      </option>
                    ))}
                  </select>
                </>
              )}
              <select
                value={outcome}
                onChange={(e) => {
                  setOffset(0);
                  setOutcome(e.target.value);
                }}
                aria-label="Filter by result"
              >
                <option value="">All results</option>
                {engine ? (
                  <>
                    <option value={playerKey(engine) + "-w"}>
                      {engineName(engine)} wins
                    </option>
                    <option value={playerKey(engine) + "-l"}>
                      {engineName(engine)} losses
                    </option>
                  </>
                ) : (
                  <>
                    <option value="white">White wins</option>
                    <option value="black">Black wins</option>
                  </>
                )}
                <option value="d">Draws</option>
              </select>
            </>
          ) : (
            <select
              aria-label="Filter by test"
              value={filter}
              onChange={(e) => changeFilter(e.target.value)}
            >
              <option value="">All tests</option>
              {tests?.map((t) => (
                <option value={t.id} key={t.id}>
                  #{t.id} · {engineName(t.dev)} vs {engineName(t.base)}
                </option>
              ))}
            </select>
          )}
        </h2>
        {reference && (
          <p className="supplement-info">
            <strong>
              JEPAfish vs {calibration.base} · W/D/L {calibration.wins}/
              {calibration.draws}/{calibration.losses}.
            </strong>{" "}
            Stockfish’s strength was limited to 2800. These games help estimate ratings
            and are excluded from round-robin records.
            <a href={calibrationReplay}>Watch the featured win</a>
          </p>
        )}
        {extra && (
          <p className="supplement-info">
            These two matches are separate from the round robin and its ratings.
            {active && (
              <strong>
                {" "}
                {engineName(active.dev)} vs {active.base} · W/D/L {active.wins}/
                {active.draws}/{active.losses}.
              </strong>
            )}
          </p>
        )}
        {pages()}
        {problem && <p role="alert">Could not load the game archive.</p>}
        {!problem && !archive && <p role="status">Loading games…</p>}
        {live &&
          (!filter || live.testId === +filter) &&
          row(live, live.result === "*" ? "Game feed" : "Last game", () =>
            open(null),
          )}
        {archive?.rows.map((v) =>
          row(v, "Test #" + v.testId + " · Game " + v.gameNumber, () =>
            replay(v.id),
          ),
        )}
        {archive?.rows.length === 0 && (
          <p>No recorded games for this selection yet.</p>
        )}
        {pages()}
      </article>
      {!filter && games.length > 0 && (
        <article>
          <h2>Local games</h2>
          {games.map((v, k) =>
            row(v, (v.sample ? "Sample " : "Imported ") + number(k), () =>
              open(v),
            ),
          )}
        </article>
      )}
    </>
  );
}
function useMatchLauncher(visible, open) {
  const [watch, setWatch] = state(null);
  const [launching, setLaunching] = state(false);
  const [requested, setRequested] = state(false);
  const [problem, setProblem] = state("");
  useEffect(() => {
    if ((!visible && !requested) || launching) return;
    let stopped = false;
    async function refresh() {
      try {
        const r = await fetch("/api/watch");
        const snapshot = await r.json();
        if (stopped) return;
        setWatch(snapshot);
        if (requested && snapshot.phase === "error")
          setProblem(snapshot.problem);
        if (!snapshot.busy) setRequested(false);
      } catch {
        if (!stopped) setWatch(null);
      }
    }
    refresh();
    const id = setInterval(refresh, 1500);
    return () => {
      stopped = true;
      clearInterval(id);
    };
  }, [visible, requested, launching]);
  async function launch(mode, moveTime) {
    setLaunching(true);
    setProblem("");
    try {
      const r = await fetch("/api/watch/" + mode + "/" + moveTime, {
        method: "POST",
        headers: { "X-Jepa-Watch": "1" },
      });
      const snapshot = await r.json();
      if (!r.ok) {
        setProblem(snapshot.problem);
        return;
      }
      setWatch(snapshot);
      setRequested(true);
      open(null);
    } catch {
      setProblem("Cannot reach the local match service.");
    } finally {
      setLaunching(false);
    }
  }
  return { watch, requested, launching, launch, problem };
}
function MatchLauncher({ watch, launching, launch, problem, view }) {
  const [mode, setMode] = state("benchmark");
  const [time, setTime] = state(null);
  const choices = (watch?.modes || []).filter(
    ([key]) => key === "benchmark" || key.startsWith("field-"),
  );
  const active = watch?.busy && ["starting", "playing"].includes(watch.phase);
  const moveTime = active ? watch.moveTime : (time ?? watch?.defaultMoveTime);
  const [selected, , opponent] =
    choices.find(([key]) => key === (active ? watch.mode : mode)) || [];
  const disabled = !watch || launching || watch.busy || !!watch.missing;
  const message = !watch
    ? "Checking local worker…"
    : watch.missing
      ? "Missing " + watch.missing
      : watch.busy
        ? watch.phase === "playing"
          ? "Test #" +
            watch.testId +
            " · " +
            watch.completed +
            " / 2 games complete"
          : watch.phase === "starting"
            ? "Starting match…"
            : "A worker is using the game feed."
        : !selected
          ? watch.missingModel
            ? "Missing " + watch.missingModel
            : "Choose an installed opponent."
          : problem ||
            watch.problem ||
            (/^(TinyPawn|ChessJEPA|ChessDux)/.test(opponent)
              ? "The time budget applies to JEPAfish. Its opponent uses a fixed policy."
              : "Iterative deepening adds one ply per pass. More time can help the engine finish a deeper pass.");
  return (
    <article className="launcher">
      <div>
        <h2>
          {selected
            ? "JEPAfish vs " + engineName(opponent)
            : "Local OpenBench match"}
        </h2>
        <span>2 OpenBench games · colors reversed</span>
        <p role="status">{message}</p>
      </div>
      <label>
        Opponent
        <select
          aria-label="Opponent"
          disabled={disabled || !choices.length}
          value={selected || ""}
          onChange={(e) => setMode(e.target.value)}
        >
          {!selected && (
            <option disabled value="">
              Choose an opponent
            </option>
          )}
          {choices.map(([key, , rival]) => (
            <option key={key} value={key}>
              {engineName(rival)}
            </option>
          ))}
        </select>
      </label>
      <label>
        Time per move
        <select
          aria-label="Time per move"
          disabled={disabled}
          value={moveTime ?? ""}
          onChange={(e) => setTime(Number(e.target.value))}
        >
          {watch?.moveTimes?.map((ms) => (
            <option key={ms} value={ms}>
              {duration(ms)}
            </option>
          ))}
        </select>
      </label>
      {watch?.busy ? (
        <button className="on" onClick={view}>
          View Arena <ChevronRight size={16} />
        </button>
      ) : (
        <button
          className="on"
          disabled={disabled || !selected || !moveTime}
          onClick={() => launch(selected, moveTime)}
        >
          <Play size={16} />
          {launching ? "Starting…" : "Watch match"}
        </button>
      )}
    </article>
  );
}
function App() {
  const query = new URLSearchParams(location.search);
  const requested = query.get("games") || query.get("test");
  const initialTest = /^[1-9]\d{0,8}$/.test(requested) ? requested : "";
  const fieldFilter =
    official && participantKeys.includes(requested) ? requested : "";
  const view = query.get("leaderboard");
  const [tab, T] = state(
      query.has("leaderboard")
        ? "Leaderboard"
        : official && initialTest && /^[1-9]\d{0,6}$/.test(query.get("game"))
          ? "Arena"
          : initialTest || query.has("games")
            ? "Games"
            : "Arena",
    ),
    [setup, setSetup] = state(false),
    [selected, setSelected] = state(null),
    [i, P] = state(21),
    [flip, F] = state(false),
    [playing, A] = state(false),
    [speed, S] = state(1400),
    [tests, B] = state(null),
    [filter, setFilter] = state(
      initialTest || (isSupplement(requested) ? "lewm" : fieldFilter),
    ),
    [field, setField] = state(
      view === "all" || participantKeys.includes(view)
        ? view
        : fieldFilter || "fish",
    ),
    [imports, U] = state(() =>
      JSON.parse(localStorage.games || "[]").map((v) =>
        parse(v.pgn, false, v.frames),
      ),
    );
  const { live, status } = useFeed();
  const file = useRef(),
    settings = useRef();
  const games = imports;
  const follow = !selected && !!live;
  const g = selected || live || demos[0];
  const n = g.moves.length;
  const pos = follow ? n : Math.min(i, n);
  const f = frame(g, pos);
  const extra = isSupplement(g.testId);
  const reference = isCalibration(g.testId);
  const test = reference ? calibration : (extra ? supplementalTests : tests)?.find(
    (t) => t.id === g.testId,
  );
  const detached = !!selected && !games.includes(selected);
  const gameLabel = g.gameNumber ? "Game " + g.gameNumber : "Game feed";
  const maxGames = extra || reference ? test?.games : test?.max_games;
  function seek(k) {
    A(false);
    if (!selected) setSelected(g);
    P(Math.max(0, Math.min(k, n)));
  }
  function open(game) {
    setSetup(false);
    setSelected(game);
    P(game?.moves.length || 0);
    T("Arena");
    A(false);
  }
  const showLauncher =
    !official && (tab === "OpenBench" || (tab === "Arena" && setup));
  const launcher = useMatchLauncher(showLauncher, open);
  const waiting =
    launcher.requested &&
    !selected &&
    (!launcher.watch?.testId || launcher.watch.testId !== live?.testId);
  function filterGames(id) {
    setFilter(String(id));
    if (official) history.replaceState(null, "", "?games=" + id);
    T("Games");
    A(false);
  }
  function showStandings(key) {
    setField(key);
    if (official)
      history.replaceState(
        null,
        "",
        "?leaderboard=" + (key === "fish" ? "1" : key),
      );
  }
  async function replay(id, ply) {
    try {
      const game = telemetry(await getGame(id));
      if (official)
        history.replaceState(
          null,
          "",
          "?test=" +
            game.testId +
            "&game=" +
            game.gameNumber +
            (Number.isSafeInteger(ply) ? "&ply=" + ply : "") +
            (query.get("view") === "projection" ? "&view=projection" : "") +
            (query.get("overview") === "1" ? "&overview=1" : ""),
        );
      open(game);
      if (Number.isSafeInteger(ply))
        P(Math.max(0, Math.min(ply, game.moves.length)));
    } catch (err) {
      alert("Could not open replay. " + err.message);
      if (official && !selected) filterGames("");
    }
  }
  useEffect(() => {
    const game = query.get("game");
    if (initialTest && /^[1-9]\d{0,6}$/.test(game)) {
      replay(
        initialTest + "-" + game,
        query.has("ply") ? Number(query.get("ply")) : undefined,
      );
    } else if (
      official &&
      !initialTest &&
      !query.has("games") &&
      !query.has("leaderboard")
    )
      replay(openingReplay.id, openingReplay.ply);
  }, []);
  useEffect(() => {
    const poll = () =>
      allTests()
        .then(B)
        .catch(() => B(null));
    poll();
    if (official) return;
    const a = setInterval(poll, 5000);
    return () => clearInterval(a);
  }, []);
  useEffect(() => {
    if (!playing) return;
    if (pos >= n) {
      A(false);
      return;
    }
    const id = setTimeout(() => P(pos + 1), speed);
    return () => clearTimeout(id);
  }, [pos, playing, speed]);
  useEffect(() => {
    function key(e) {
      if (
        tab === "Arena" &&
        !settings.current.open &&
        e.target.tagName !== "SELECT" &&
        ["ArrowLeft", "ArrowRight"].includes(e.key)
      )
        seek(pos + (e.key === "ArrowLeft" ? -1 : 1));
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  });
  async function load(id) {
    try {
      const archive = await fetch("/api/archive/" + id).then((r) => r.json());
      if (!archive.length)
        return alert("No archived PGNs available for this test yet.");
      const added = archive
        .filter((p) => !imports.some((g) => g.pgn === p))
        .map((p) => parse(p));
      U([...imports, ...added]);
      filterGames("");
    } catch (err) {
      alert(err.message);
    }
  }
  async function upload(e) {
    try {
      const input = e.target.files[0];
      if (!input) return;
      const text = await input.text();
      const added = input.name.endsWith(".json")
        ? [JSON.parse(text)].map((v) => parse(v.pgn, false, v.frames))
        : text
            .trim()
            .split(/\r?\n(?=\[Event ")/)
            .map((p) => parse(p));
      const all = [...imports, ...added];
      localStorage.games = JSON.stringify(
        all.map(({ pgn, frames }) => ({ pgn, frames })),
      );
      U(all);
      open(added[0]);
    } catch (err) {
      alert("Could not import game. " + err.message);
    } finally {
      e.target.value = "";
    }
  }
  return (
    <main>
      <header>
        <strong>
          <img src="./jepafish.png" alt="" width="38" height="38" />
          JEPAfish Arena
        </strong>
        <nav>
          {["Arena", "Games", "Leaderboard", "OpenBench"].map((name) => (
            <button
              className={tab === name ? "active" : ""}
              key={name}
              onClick={() => {
                if (official && name === "Arena" && !selected) {
                  replay(openingReplay.id, openingReplay.ply);
                  return;
                }
                T(name);
                A(false);
                if (name === "Leaderboard") showStandings(field);
                if (official && name === "Arena" && selected?.testId)
                  history.replaceState(
                    null,
                    "",
                    "?test=" +
                      selected.testId +
                      "&game=" +
                      selected.gameNumber +
                      "&ply=" +
                      pos,
                  );
                if (name === "Games") filterGames("");
              }}
            >
              {name}
            </button>
          ))}
        </nav>
        <span
          className={
            follow && g.result === "*" && status === "Live" ? "broadcast" : ""
          }
        >
          {tab === "Arena"
            ? waiting
              ? "Starting"
              : g.sample
                ? "Sample data"
                : follow
                  ? g.result === "*"
                    ? status
                    : "Finished"
                  : detached
                    ? reference ? "Calibration" : extra
                      ? "Supplement"
                      : "Replay"
                    : "Imported"
            : tests
              ? official
                ? tab === "Games" && isCalibration(filter) ? "Calibration" :
                  tab === "Games" && isSupplement(filter)
                  ? "Supplement"
                  : "Official games"
                : "Local database"
              : "Offline"}
        </span>
        <a className="dashboard-report" href="./Championship.html">
          Report
        </a>
        <a className="watch-link" href="./?watch=1">
          Watch
        </a>
        <a className="dashboard-play" href="./?play=1">
          <Play size={15} /> Play
        </a>
        <button
          aria-label="Settings"
          onClick={() => settings.current.showModal()}
        >
          <Settings />
        </button>
      </header>
      {tab === "Arena" && !setup && launcher.problem && (
        <article role="alert">{launcher.problem}</article>
      )}
      {(tab === "Games" || (tab === "Arena" && !waiting)) && (
        <div className="toolbar">
          {tab === "Arena" ? (
            <>
              <select
                aria-label="Game"
                value={follow ? "live" : detached ? "replay" : games.indexOf(g)}
                onChange={(e) => {
                  const key = e.target.value;
                  if (key === "archive")
                    filterGames(isHistorical(g) ? "" : g.testId || "");
                  else if (key === "live") open(null);
                  else if (key !== "replay") open(games[+key]);
                }}
              >
                {live && <option value="live">Game feed</option>}
                {detached && (
                  <option value="replay">
                    {isHistorical(g) ? "Archive" : "Replay"}
                  </option>
                )}
                <option value="archive">Browse games…</option>
                {games.map((v, k) => (
                  <option key={k} value={k}>
                    {v.sample ? "Sample " : "Import "}
                    {number(k)}
                  </option>
                ))}
              </select>
              <span title={g.opening}>
                {g.testId
                  ? "Test #" +
                    g.testId +
                    " · " +
                    gameLabel +
                    (maxGames ? " / " + maxGames : "") +
                    " · "
                  : ""}
                {g.opening}
              </span>
              {g.result !== "*" && !g.sample && (
                <strong title={g.termination}>{g.result}</strong>
              )}
              {live && !follow && (
                <button onClick={() => open(null)}>Follow feed</button>
              )}
              {!official && (
                <button aria-expanded={setup} onClick={() => setSetup(!setup)}>
                  <Play size={15} /> New match
                </button>
              )}
            </>
          ) : (
            <h2>Game Explorer</h2>
          )}
          <button onClick={() => file.current.click()}>
            <Upload size={17} />
            Import PGN
          </button>
          <input
            hidden
            ref={file}
            type="file"
            accept=".pgn,.json,.txt"
            onChange={upload}
          />
        </div>
      )}
      {showLauncher && <MatchLauncher {...launcher} view={() => open(null)} />}
      {tab === "Arena" && isHistorical(g) && (
        <article className="archive-note">
          <strong>Earlier JEPAfish win · outside the current standings</strong>
          Recorded search and Lookahead use the original engine. Positional
          Concepts evaluates this board with today’s JEPAfish and Benchmark
          NNUE.
        </article>
      )}
      {tab === "Arena" && reference && (
        <article className="archive-note">
          <strong>{calibration.base} · Rating calibration</strong>
          Stockfish’s strength was limited to 2800. This game is outside the
          round-robin standings.
          <a href={"?games=" + g.testId}>All games in this match</a>
        </article>
      )}
      {tab === "Arena" && extra && (
        <article className="archive-note">
          <strong>LeWM-Chess supplement · outside the standings</strong>
          LeWM-Chess completes one network pass per move, even if it takes
          longer than 20 ms. It reports no search depth or evaluation.
          <a href={"?games=" + g.testId}>All games in this match</a>
        </article>
      )}
      {tab === "Arena" && official && !selected ? (
        <article role="status">
          <h2>Loading official replay…</h2>
        </article>
      ) : tab === "Arena" && waiting ? (
        <article role="status">
          <h2>Opening a live match</h2>
          <p>
            {launcher.watch?.testId
              ? "Waiting for the first move in test #" +
                launcher.watch.testId +
                "…"
              : "Starting the local OpenBench worker…"}
          </p>
        </article>
      ) : tab === "Arena" ? (
        <>
          <div className={query.get("overview") === "1" ? "arena overview" : "arena"}>
            <Board
              {...{
                g,
                i: pos,
                flip,
                setFlip: F,
                seek,
                playing,
                setPlay: A,
                f,
                tc: g.limit || test?.tc,
              }}
            />
            <Analysis {...{ g, f, i: pos, seek, flip }} />
          </div>
          <article>
            <h2>
              Moves
              <a
                download={
                  "game-" +
                  (g.testId
                    ? g.testId + "-" + g.gameNumber
                    : number(games.indexOf(g))) +
                  ".pgn"
                }
                href={
                  "data:text/plain;charset=utf-8," + encodeURIComponent(g.pgn)
                }
              >
                <Download size={16} />
                PGN
              </a>
            </h2>
            {g.moves.map((m, k) => (
              <button
                className={pos === k + 1 ? "on" : ""}
                onClick={() => seek(k + 1)}
                key={k}
              >
                {m.color === "w" ? m.before.split(" ")[5] + ". " : ""}
                {m.san}
              </button>
            ))}{" "}
            {g.result}
          </article>
        </>
      ) : tab === "Games" ? (
        <GameExplorer
          {...{ games, live, open, replay, tests, filter, setFilter, field }}
        />
      ) : tab === "Leaderboard" ? (
        <Leaderboard
          filterGames={filterGames}
          field={field}
          setField={showStandings}
          official={official}
        />
      ) : (
        <>
          <Bench
            load={load}
            tests={tests}
            rank={tab === "Leaderboard"}
            filterGames={filterGames}
          />
        </>
      )}
      <dialog ref={settings}>
        <h2>
          Settings
          <button onClick={() => settings.current.close()}>
            <X />
          </button>
        </h2>
        Replay speed　
        <select value={speed} onChange={(e) => S(+e.target.value)}>
          {[0.5, 1, 2, 4].map((v) => (
            <option key={v} value={1400 / v}>
              {v}×
            </option>
          ))}
        </select>
        <p>
          Scores use White’s perspective. History shows half-moves. A dash means
          the engine supplied no reading. In imported PGNs, ≈NPS is calculated
          from the recorded node count and search time.
        </p>
        <p>
          Positional Concepts computes JEPAfish and Benchmark NNUE estimates
          from the same displayed position. Each recorded search belongs to its
          player's last turn. The forecast is measured from the shown board and
          can differ from the one after a candidate move.
        </p>
        <p>
          {official
            ? "All official games include the original search telemetry. The opening replay and featured Stockfish game also include projected board illustrations."
            : "Sample games use simulated search data."}{" "}
          Imported games stay in this browser.
        </p>
        <a href="https://github.com/Justin-Diamond/JEPAfish/blob/main/public/logos/README.md">
          Engine artwork credits
        </a>
        <a href="https://github.com/Justin-Diamond/JEPAfish">
          Open source on GitHub
        </a>
        {official && <a href="./NOTICES.txt">Software credits</a>}
      </dialog>
    </main>
  );
}
const routes = new URLSearchParams(location.search);
const study = routes.get("study");
createRoot(document.querySelector("#root")).render(
  paperStudies.has(study) ? (
    <PositionStudy code={study} />
  ) : routes.get("play") === "1" || routes.get("watch") === "1" ? (
    <PlayPage watch={routes.get("watch") === "1"} />
  ) : (
    <App />
  ),
);
