import AnalysisControls, {useAnalysisControls} from "./AnalysisControls";
import { usePreference, FoldPanel, BoardToggle, EvaluationHistory } from "./ArenaPanels";
import React, { useState as state, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  official,
  allTests,
  archivedName,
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
import WindowStudy, { windowStudy } from "./WindowStudy";
import PlayPage, { PositionStudy, ArenaHeader } from "./Play";
import { paperStudies } from "./insight";
import MatchEvaluation from "./MatchEvaluation";
import Leaderboard from "./ArenaLeaderboard";
import { logoFor, initialsFor } from "./badges";
import {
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
import "./game-explorer.css";
import bestGames from "./best-games.json";
import Home from "./Home";
import "./replay.css";
import { ReplayBar, MoveList } from "./ReplayBar";
import EvaluationBar from "./EvaluationBar";
import { firstDecision } from "./match-view";
import {
  demos,
  engineName,
  ratedLabel,
  playerKey,
  archivePlayers,
  parse,
  frame,
  telemetry,
  estimate,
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
function Board({ g, i, flip, setFlip, seek, playing, setPlay, f, tc, visible }) {
  const [boardOpen, setBoardOpen] = usePreference("jepafish.replayBoard", true);
  const move = g.moves[i - 1],
    turn = +(g.positions[i].split(" ")[1] === "b");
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
          <strong>{g.testId ? ratedLabel(g.names[j]) : engineName(g.names[j])}</strong>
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
              <small>{["greedy","oracle","multioracle"].includes(report?.mode) ? "Move time / limit" : "Last search / limit"}</small>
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
    <section className="review-board">
      {boardOpen && <>
      {player(+!flip)}
      <EvaluationBar names={visible} reports={f.engines} flip={flip}>
        <Diagram fen={g.positions[i]} move={move} flip={flip} coordinates />
      </EvaluationBar>
      {player(+flip)}
      </>}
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
          <button key={label} title={label} aria-label={label} onClick={fn}
            disabled={((label==="Start" || label==="Previous move") && i===0) ||
              ((label==="End" || label==="Next move") && i===g.moves.length)}>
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
        <BoardToggle open={boardOpen} change={setBoardOpen} />
      </div>
    </section>
  );
}
function History({ g, i, seek, visible }) {
  const points = g.positions.map((_, k) =>
    (frame(g, k).engines || []).map((e, j) => visible[j] ? e?.eval : null),
  );
  return <EvaluationHistory points={points} names={visible} i={i} seek={seek} />;
}
function Analysis({ g, f, i, flip, controls, visible }) {
  return (
    <aside>
      <MatchEvaluation key={[g.testId,g.gameNumber].join("-")} {...{g,i,flip,controls}}/>
      {!visible.some(Boolean) ? <article className="analysis-empty">Turn on JEPAfish or NNUE Benchmark above to see its evaluation and recorded moves.</article> :
      <FoldPanel className="recorded-search" title="Recorded search"
        extra={<small>{g.sample ? "Simulated" : visible.every(Boolean) ? "Last search by each side" : "Selected player"}</small>}>
        <div className="duo">
          {visible.map((name, j) => {
            if (!name) return null;
            const e = f.engines?.[j] || {};
            const policy = name === "LeWM-Chess";
              const onePly = ["oracle", "multioracle", "greedy"].includes(e.mode);
            return (
              <div className="engine" key={j}>
                <strong>
                  <EngineBadge name={g.names[j]} compact />
                  <span title={name}>{name}</span>
                  {e.ply != null && <small>Ply {e.ply}</small>}
                </strong>
                <div className="stats">
                    {(onePly
                      ? [
                          ["Candidates", e.candidates],
                          ["Replies", 0],
                          ["Forecasts", e.predictions],
                          ["Move score", fmt(e.eval)],
                        ]
                      : policy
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
                        ...(e.predictions > 0
                          ? [["Forecasts", short(e.predictions)]]
                          : []),
                        ...(e.horizon && e.predictions && e.horizon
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
              </div>
            );
          })}
        </div>
      </FoldPanel>}
      {new URLSearchParams(location.search).get("view")==="projection" && <details className="historic-projection">
        <summary>Historical projection from the original engine</summary>
        <Lookahead game={g} reports={f.engines} flip={flip} />
      </details>}
    </aside>
  );
}
const elo = (value) =>
  Number.isFinite(value)
    ? (value > 0 ? "+" : "") + Math.round(value)
    : value < 0
      ? "−∞"
      : "+∞";
function OfficialBench({ tests }) {
  const [engine, setEngine] = state("");
  const [opponent, setOpponent] = state("");
  const matches = tests ?? [];
  const players = [...archivePlayers(matches).values()];
  const total = matches.reduce((sum, t) => sum + t.games, 0);
  // The archive puts JEPAfish first. Keep the chosen engine on the left,
  // including when OpenBench recorded it as the second side of the match.
  const focus = engine || players[0];
  const rows = matches
    .filter(t => !engine || t.dev === engine || t.base === engine)
    .filter(t => !opponent || t.dev === opponent || t.base === opponent)
    .map(t => t.base !== focus ? t : {
      ...t, dev: t.base, base: t.dev, wins: t.losses, losses: t.wins,
    })
    .sort((a, b) => Number(b.dev === focus) - Number(a.dev === focus)
      || engineName(a.dev).localeCompare(engineName(b.dev))
      || engineName(a.base).localeCompare(engineName(b.base)));
  return (
    <article className="bench public-bench">
      <div className="ob-heading">
        <h2>OpenBench <small>Read-only archive</small></h2>
        <div className="result-links">
          <a href="./JEPAfish-OpenBench-PGN.zip" download><Download size={15} /> {total ? "All " + total.toLocaleString("en-US") + " games" : "All games"} · PGN ZIP</a>
          <a href="./study-data/field.csv" download><Download size={15} /> Standings CSV</a>
          <a href="./study-data/opponents.csv" download><Download size={15} /> JEPAfish vs. field CSV</a>
        </div>
      </div>
      {!matches.length ? (
        <p role="status">{tests === null ? "Loading official matches…" : "Official match results are temporarily unavailable. Retrying…"}</p>
      ) : <>
        <p>Official round robin · {players.length} engines · {matches.length} matches · {total.toLocaleString("en-US")} games
          {matches.every(t => t.tc === "MT=20" && (!t.btc || t.btc === t.tc)) && " · 20 ms per move"}
        </p>
        <div className="ob-filters">
          <label>Engine
            <select value={engine} onChange={e => { setEngine(e.target.value); setOpponent(""); }}>
              <option value="">All engines</option>
              {players.map(p => <option key={p} value={p}>{engineName(p)}</option>)}
            </select>
          </label>
          <label>Opponent
            <select value={opponent} disabled={!engine} onChange={e => setOpponent(e.target.value)}>
              <option value="">All opponents</option>
              {players.filter(p => p !== engine).map(p => <option key={p} value={p}>{engineName(p)}</option>)}
            </select>
          </label>
          <span role="status">{rows.length} {rows.length === 1 ? "match" : "matches"} · Results for the first engine</span>
        </div>
        <table aria-label="Official OpenBench matches">
          <thead><tr>
            <th>Test</th><th>Engine</th><th>Opponent</th>
            <th>W–D–L</th><th>Score</th><th>Replays</th>
          </tr></thead>
          <tbody>{rows.map(t => {
            const pair = engineName(t.dev) + " vs. " + engineName(t.base);
            return (
              <tr key={t.id}>
                <th scope="row">#{t.id}</th>
                {[t.dev, t.base].map(name => (
                  <td key={name}><div className="ob-engine"><EngineBadge name={name} compact />{ratedLabel(name)}</div></td>
                ))}
                <td>{t.wins}–{t.draws}–{t.losses}</td>
                <td>{(100 * (t.wins + t.draws / 2) / t.games).toFixed(1)}%</td>
                <td>{t.pending ? "Pending" : <div className="ob-replays">
                  <a href={"./?test=" + t.id + "&game=1"} aria-label={"Replay game 1 of " + pair}>
                    <Play size={13} /> Game 1
                  </a>
                  <a href={"./?games=" + t.id} aria-label={"All " + t.games + " games of " + pair}>
                    All {t.games} <ChevronRight size={14} />
                  </a>
                </div>}</td>
              </tr>
            );
          })}</tbody>
        </table>
      </>}
    </article>
  );
}
function Bench({ tests, rank, load, filterGames }) {
  if (official) return <OfficialBench tests={tests} />;
  const rows = (tests || []).filter(
    (t) =>
      !rank || (!t.error && ["GAMES", "SPRT"].includes(t.test_mode) && t.games),
  );
  return (
    <article className="bench">
      <h2>
        {rank ? "Leaderboard · Relative Elo" : "OpenBench"}
        <span className="result-links">
          <a href="./JEPAfish-Study.html" target="_blank" rel="noreferrer">
            Study <ExternalLink size={15} />
          </a>
          <a href="http://127.0.0.1:8007" target="_blank" rel="noreferrer">
            OpenBench <ExternalLink size={15} />
          </a>
        </span>
      </h2>
      <p>
        {tests === null
          ? "OpenBench database unavailable"
          : rank
            ? "Each change in Elo is relative to the named opponent under the listed limits. Compare rows with the same opponent, budget and settings."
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
                  href={"http://127.0.0.1:8007/test/" + t.id + "/"}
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
                <button onClick={() => load(t.id)}>
                  Load OpenBench PGNs
                </button>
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
function BestGames({ replay }) {
  return (
    <div className="best-library">
      {bestGames.map(({ test, game, ply, fen, color, title, note, line, opponent }) => {
        const href = `?test=${test}&game=${game}&ply=${ply}`;
        return (
          <section className="best-win" key={test}>
            <div className="best-opponent">
              <EngineBadge name={opponent} compact />
              <strong>{opponent}</strong>
              <small>{color === "White" ? "1–0" : "0–1"}</small>
            </div>
            <a href={href} onClick={event=>{
              if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0) return;
              event.preventDefault();
              replay(test+"-"+game,ply);
              window.scrollTo(0,0);
            }}>
              <div aria-hidden="true"><Diagram fen={fen} flip={color==="Black"} /></div>
              <div>
                <small>JEPAfish as {color} · Game {game}</small>
                <h3>{title}</h3>
                <p>{note}</p>
                <b><Play size={14} fill="currentColor"/> Watch from move {Math.floor(ply/2)+1}</b>
              </div>
            </a>
            <details><summary>Show the winning line</summary><p>{line}</p></details>
          </section>
        );
      })}
    </div>
  );
}
function GameExplorer({ games, live, open, replay, tests, filter, setFilter, field }) {
  const pageSize = 30;
  const returnKey = "jepafish.explorer." + (official ? "official" : "lab");
  const [saved] = state(() => {
    try {
      const previous = JSON.parse(sessionStorage.getItem(returnKey));
      if (
        previous?.filter === filter &&
        Number.isSafeInteger(previous.offset) &&
        previous.offset >= 0 &&
        previous.offset % pageSize === 0
      )
        return previous;
    } catch {
      // Browsers can disable storage. The explorer still works without it.
    }
    return null;
  });
  const normalize = (key) =>
    key === "fish"
      ? "classic-jepafish"
      : key === "benchmark"
        ? "classic-benchmark-nnue"
        : key === "lewm"
          ? "lewm-chess"
          : key;
  const [offset, setOffset] = state(saved?.offset ?? 0);
  const [archive, setArchive] = state(null);
  const [outcome, setOutcome] = state(saved?.outcome ?? "");
  const [problem, setProblem] = state(false);
  const [retry, setRetry] = state(0);
  const [anchor, setAnchor] = state(saved?.anchor ?? normalize(field));
  const top = useRef(null);
  const selectedRow = useRef(null);
  const restore = useRef(Boolean(saved?.selected));
  const extra = isSupplement(filter);
  const best = official && filter === "best";
  const reference = isCalibration(filter);
  const trial=archive?.trial?.id===+filter ? archive.trial : null;
  const active = reference
    ? calibration
    : (extra ? supplementalTests : tests)?.find((t) => t.id === +filter);
  const players = archivePlayers(official && tests ? tests : []);
  const engine =
    active && official
      ? playerKey(active.base) === anchor
        ? active.base
        : active.dev
      : players.get(normalize(filter));
  const opponents = (official && tests && engine ? tests : [])
    .filter((t) => [t.dev, t.base].includes(engine))
    .map((t) => ({ id: t.id, name: t.dev === engine ? t.base : t.dev, pending: t.pending }))
    .sort((a, b) => engineName(a.name).localeCompare(engineName(b.name)));
  const collection = reference ? String(calibration.id) : extra ? "lewm" : "";
  function changeFilter(key, start = "") {
    setOffset(0);
    setOutcome("");
    setAnchor(start);
    setFilter(key);
    if (official) history.replaceState(null, "", "?games=" + key);
  }
  function pageTo(next) {
    if (!Number.isSafeInteger(next) || next < 0 || next >= archive.total) return;
    setOffset(next);
    top.current?.scrollIntoView({ block: "start" });
  }
  function pagination(bottom = false) {
    if (!archive?.total || (bottom && archive.total <= pageSize)) return null;
    const count = Math.ceil(archive.total / pageSize);
    const page = offset / pageSize + 1;
    return (
      <div className="gx-pagination">
        <span aria-live={bottom ? undefined : "polite"}>
          {(offset + 1).toLocaleString("en-US")}–
          {Math.min(offset + pageSize, archive.total).toLocaleString("en-US")} of{" "}
          <b>{archive.total.toLocaleString("en-US")}</b> {archive.total === 1 ? "game" : "games"}
        </span>
        {count > 1 && (
          <div role="group" aria-label="Game pages">
            <button
              type="button"
              disabled={page === 1}
              aria-label="First page"
              title="First page"
              onClick={() => pageTo(0)}
            >
              <SkipBack size={15} aria-hidden="true" />
            </button>
            <button
              type="button"
              disabled={page === 1}
              aria-label="Previous page"
              onClick={() => pageTo(offset - pageSize)}
            >
              <ChevronLeft size={16} aria-hidden="true" />
              <span>Previous</span>
            </button>
            <form
              onSubmit={(event) => {
                event.preventDefault();
                pageTo(pageSize * (event.currentTarget.elements.page.valueAsNumber - 1));
              }}
            >
              <label>
                Page
                <input
                  key={offset}
                  type="number"
                  name="page"
                  aria-label="Go to page"
                  inputMode="numeric"
                  min={1}
                  max={count}
                  required
                  defaultValue={page}
                  onFocus={(e) => e.target.select()}
                />
                of {count.toLocaleString("en-US")}
              </label>
            </form>
            <button
              type="button"
              disabled={page === count}
              aria-label="Next page"
              onClick={() => pageTo(offset + pageSize)}
            >
              <span>Next</span>
              <ChevronRight size={16} aria-hidden="true" />
            </button>
            <button
              type="button"
              disabled={page === count}
              aria-label="Last page"
              title="Last page"
              onClick={() => pageTo(pageSize * (count - 1))}
            >
              <SkipForward size={15} aria-hidden="true" />
            </button>
          </div>
        )}
      </div>
    );
  }
  useEffect(() => {
    let stopped = false;
    setArchive(null);
    setProblem(false);
    if (best) return;
    const read = () =>
      listGames(filter, offset, outcome)
        .then((v) => {
          if (stopped) return;
          if (offset && offset >= v.total && !v.pending) {
            setOffset(Math.max(0, Math.ceil(v.total / pageSize) - 1) * pageSize);
            return;
          }
          setProblem(false);
          setArchive(v);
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
  }, [filter, offset, outcome, retry, best]);
  useEffect(() => {
    if (!archive || !restore.current) return;
    restore.current = false;
    selectedRow.current?.focus({ preventScroll: true });
    selectedRow.current?.scrollIntoView({ block: "nearest" });
  }, [archive]);

  function headers() {
    return (
      <div className="gx-columns gx-heading" aria-hidden="true">
        <span>
          Game <span>· Test</span>
        </span>
        <span>
          <i className="gx-light" /> White
        </span>
        <span>
          <i className="gx-dark" /> Black
        </span>
        <span>Opening</span>
        <span>Result</span>
      </div>
    );
  }
  function row(v, localLabel, click) {
    const id = localLabel || v.id;
    const current =
      saved && saved.selected === id && saved.filter === filter && saved.outcome === outcome;
    const names = v.names.map(official && !localLabel ? ratedLabel : engineName);
    const winner = v.result === "1-0" ? 0 : v.result === "0-1" ? 1 : -1;
    const result =
      winner === 0
        ? "White wins"
        : winner === 1
          ? "Black wins"
          : v.result === "1/2-1/2"
            ? "Draw"
            : "In progress";
    const title = localLabel || "Game " + v.gameNumber + " · Test #" + v.testId;
    const href = official && !localLabel ? "?test=" + v.testId + "&game=" + v.gameNumber : null;
    const Tag = href ? "a" : "button";
    function visit(event) {
      if (
        href &&
        (event.ctrlKey || event.shiftKey || event.metaKey || event.altKey || event.button !== 0)
      )
        return;
      event.preventDefault();
      try {
        sessionStorage.setItem(
          returnKey,
          JSON.stringify({ filter, offset, outcome, anchor, selected: id }),
        );
      } catch {
        /* Replay is available without session storage. */
      }
      click();
    }
    const opening = v.opening || "Unknown opening";
    const code = opening.match(/^[HM]\d{4}(?:-\d+)?(?=\s)/)?.[0];
    return (
      <Tag
        key={id}
        ref={current ? selectedRow : undefined}
        className="gx-columns gx-row"
        aria-current={current ? "true" : undefined}
        aria-label={
          title +
          ". White, " +
          names[0] +
          ". Black, " +
          names[1] +
          ". " +
          opening +
          ". " +
          result +
          "."
        }
        {...(href ? { href } : { type: "button" })}
        onClick={visit}
      >
        <span className="gx-game">
          {localLabel || (
            <>
              <b>
                <span>Game </span>
                {v.gameNumber}
              </b>
              <span>#{v.testId}</span>
            </>
          )}
        </span>
        {v.names.map((name, i) => (
          <span key={i} className={"gx-name" + (winner === i ? " gx-winner" : "")}>
            <i className={i ? "gx-dark" : "gx-light"} />
            <EngineBadge name={name} compact />
            <span>{names[i]}</span>
          </span>
        ))}
        <span className="gx-opening" title={opening}>
          <span>{code ? opening.slice(code.length).trim() : opening}</span>
          {code && <small>{code}</small>}
        </span>
        <span
          title={result}
          className={
            "gx-result " + (winner === 0 ? "gx-white-win" : winner === 1 ? "gx-black-win" : "")
          }
        >
          {v.result === "1/2-1/2"
            ? "½–½"
            : v.result === "*"
              ? "Live"
              : (v.result || "—").replace("-", "–")}
        </span>
        <ChevronRight size={16} aria-hidden="true" />
      </Tag>
    );
  }
  const showLive = live && (!filter || live.testId === +filter);
  return (
    <>
      <article className="game-explorer" ref={top}>
        <div className="gx-top">
          <h2>
            {best ? "JEPAfish wins" : trial ? (trial.scope==="calibration" ? "Rating calibration #" : "Experimental match #") + trial.id : reference
              ? "Rating calibration"
              : extra
                ? "Supplemental games"
                : official
                  ? "Arena games"
                  : "OpenBench replays"}
          </h2>
          {official && (
            <div className="gx-collections" role="group" aria-label="Game collection">
              <button
                type="button"
                aria-pressed={!best && !extra && !reference && !trial}
                onClick={() => changeFilter("")}
              >
                Round robin
              </button>
              <button type="button" aria-pressed={best} onClick={() => changeFilter("best")}>
                <EngineBadge name="Super JEPAfish" compact />
                Best Games
              </button>
              {supplementalTests.length > 0 && (
                <button type="button" aria-pressed={extra} onClick={() => changeFilter("lewm")}>
                  <EngineBadge name="LeWM-Chess" compact />
                  LeWM-Chess
                </button>
              )}
            </div>
          )}
        </div>
        {best ? <BestGames replay={replay}/> : <>
        <div className="gx-filters">
          {official ? (
            <>
              {trial ? <div className="trial-pair">
                <EngineBadge compact name={trial.dev}/>{engineName(trial.dev)}
                <small>vs</small><EngineBadge compact name={trial.base}/>{engineName(trial.base)}
              </div> : reference ? null : extra ? (
                <label>
                  Match
                  <select
                    aria-label="Filter by supplemental match"
                    value={active?.id ?? "lewm"}
                    onChange={(e) => changeFilter(e.target.value)}
                  >
                    <option value="lewm">All LeWM-Chess games</option>
                    {supplementalTests.map((t) => (
                      <option key={t.id} value={t.id}>
                        {engineName(t.dev)} vs {engineName(t.base)} · #{t.id}
                      </option>
                    ))}
                  </select>
                </label>
              ) : (
                <>
                  <label>
                    Engine
                    <select
                      aria-label="Filter by engine"
                      value={engine ? playerKey(engine) : ""}
                      onChange={(e) => changeFilter(e.target.value, e.target.value)}
                    >
                      <option value="">All engines</option>
                      {[...players].map(([key, name]) => (
                        <option key={key} value={key}>
                          {ratedLabel(name)}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Opponent
                    <select
                      aria-label="Filter by opponent"
                      disabled={!engine}
                      value={active?.id ?? ""}
                      onChange={(e) => {
                        const key = playerKey(engine);
                        changeFilter(e.target.value || key, key);
                      }}
                    >
                      <option value="">All opponents</option>
                      {opponents.map((o) => (
                        <option key={o.id} value={o.id}>
                          {ratedLabel(o.name)} · #{o.id}
                          {o.pending ? " · Publishing" : ""}
                        </option>
                      ))}
                    </select>
                  </label>
                </>
              )}
              <label>
                Result
                <select
                  value={outcome}
                  aria-label="Filter by result"
                  onChange={(e) => {
                    setOffset(0);
                    setOutcome(e.target.value);
                  }}
                >
                  <option value="">All results</option>
                  {engine ? (
                    <>
                      <option value={playerKey(engine) + "-w"}>{engineName(engine)} wins</option>
                      <option value={playerKey(engine) + "-l"}>{engineName(engine)} losses</option>
                    </>
                  ) : (
                    <>
                      <option value="white">White wins</option>
                      <option value="black">Black wins</option>
                    </>
                  )}
                  <option value="d">Draws</option>
                </select>
              </label>
            </>
          ) : (
            <label>
              Test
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
            </label>
          )}
          <button
            type="button"
            disabled={!outcome && String(filter) === collection}
            onClick={() => changeFilter(collection)}
          >
            <X size={14} aria-hidden="true" /> Clear filters
          </button>
        </div>
        {reference && (
          <p className="gx-note">
            <strong>
              {engineName(archivedName(calibration.dev))} vs {ratedLabel(calibration.base)} · W/D/L {calibration.wins}/
              {calibration.draws}/{calibration.losses}.
            </strong>{" "}
            These games calibrated the earlier Classic engine. They’re excluded from the current round robin.
            <a href={calibrationReplay}>Watch the featured win</a>
          </p>
        )}
        {extra && (
          <p className="gx-note">
            These matches are separate from the round robin and its ratings.
            {active && (
              <strong>
                {" "}
                {engineName(active.dev)} vs {engineName(active.base)} · W/D/L {active.wins}/{active.draws}/
                {active.losses}.
              </strong>
            )}
          </p>
        )}
        {pagination()}
        {problem && (
          <p className="gx-status" role="alert">
            Could not load the game archive.
            <button type="button" onClick={() => setRetry((n) => n + 1)}>
              Try again
            </button>
          </p>
        )}
        {!problem && !archive && (
          <p className="gx-status" role="status">
            Loading games…
          </p>
        )}
        {(showLive || archive?.rows.length > 0) && (
          <div className="gx-list">
            {headers()}
            {showLive &&
              row(live, live.result === "*" ? "Game feed" : "Last game", () => open(null))}
            {archive?.rows.map((v) => row(v, null, () => replay(v.id)))}
          </div>
        )}
        {archive?.rows.length === 0 && (
          <p className="gx-status" role="status">
            {archive.pending || "No recorded games for this selection yet."}
            {archive.pending && (
              <button type="button" onClick={() => setRetry((n) => n + 1)}>
                Refresh
              </button>
            )}
          </p>
        )}
        {pagination(true)}
        </>}
      </article>
      {!filter && games.length > 0 && (
        <article className="game-explorer">
          <h2>Local games</h2>
          <div className="gx-list">
            {headers()}
            {games.map((v, k) =>
              row(v, (v.sample ? "Sample " : "Imported ") + number(k), () => open(v)),
            )}
          </div>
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
  const requested = query.get("games")==="lewm"?"lewm-chess":query.get("games") || query.get("test");
  const initialTest = /^[1-9]\d{0,8}$/.test(requested) ? requested : "";
  const fieldFilter =
    official && (participantKeys.includes(requested) || ["classic-jepafish","classic-benchmark-nnue","jepafish-384-1m","benchmark-nnue-384-1m","blind-jepafish","blind-benchmark-nnue","jepafish-large"].includes(requested)) ? requested : "";
  const view = query.get("leaderboard");
  const [tab, T] = state(
      query.has("leaderboard")
        ? "Leaderboard"
        : official && initialTest && /^[1-9]\d{0,6}$/.test(query.get("game"))
          ? "Arena"
          : initialTest || query.has("games")
            ? "Games"
            : query.has("openbench") ? "OpenBench" : "Arena",
    ),
    [setup, setSetup] = state(false),
    [selected, setSelected] = state(null),
    [i, P] = state(21),
    [flip, F] = state(false),
    [playing, A] = state(false),
    [speed, S] = state(1400),
    [tests, B] = state(null),
    [filter, setFilter] = state(
      official && requested === "best" ? "best" : initialTest || (isSupplement(requested) ? "lewm" : fieldFilter),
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
  const maxGames = g.matchGames ?? (extra || reference ? test?.games : test?.max_games);
  const reviewing=official && detached && !!g.testId && !!g.gameNumber;
  const replayRequest=useRef(0);
  const [loadingGame,setLoadingGame]=state(false);
  useEffect(()=>{
    if(!reviewing || tab!=="Arena")return;
    const url=new URL(location.href);
    url.searchParams.set("test",g.testId);
    url.searchParams.set("game",g.gameNumber);
    url.searchParams.set("ply",pos);
    history.replaceState(null,"",url);
  },[tab,reviewing,g,pos]);
  function seek(k) {
    A(false);
    if (!selected) setSelected(g);
    P(Math.max(0, Math.min(k, n)));
  }
  function open(game) {
    setSetup(false);
    setSelected(game);
    P(game?.testId ? firstDecision(game) : game?.moves.length || 0);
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
    const request=++replayRequest.current;
    setLoadingGame(true);
    A(false);
    try {
      const snapshot = await getGame(id);
      if(request!==replayRequest.current)return;
      const game = telemetry(snapshot);
      game.matchGames=snapshot.matchGames;
      if (snapshot.names) game.names = snapshot.names;
      else if (official) game.names=game.names.map(name=>{
        if (name==="JEPAfish (supplement)") return "Classic JEPAfish";
        if (name==="Benchmark NNUE (supplement)") return "Classic Benchmark NNUE";
        if (name==="JEPAfish" && game.testId>=497) return "JEPAfish 384 (1M)";
        return !isCalibration(game.testId) ? archivedName(name) : name;
      });
      if (official)
        history.replaceState(
          null,
          "",
          "?test=" +
            game.testId +
            "&game=" +
            game.gameNumber +
            "&ply=" + (Number.isSafeInteger(ply) ? Math.max(0,Math.min(ply,game.moves.length)) : firstDecision(game)) +
            (query.get("view") === "projection" ? "&view=projection" : "") +
            (query.get("overview") === "1" ? "&overview=1" : ""),
        );
      open(game);
      window.scrollTo(0,0);
      if (Number.isSafeInteger(ply))
        P(Math.max(0, Math.min(ply, game.moves.length)));
    } catch (err) {
      if(request!==replayRequest.current)return;
      alert("Could not open replay. " + err.message);
      if (official && !selected) filterGames("");
    } finally {
      if(request===replayRequest.current)setLoadingGame(false);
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
      !query.has("leaderboard") &&
      !query.has("openbench")
    )
      replay(openingReplay.id, openingReplay.ply);
  }, []);
  useEffect(() => {
    const poll = () =>
      allTests()
        .then(B)
        .catch(() => B(null));
    poll();
    const a = setInterval(poll, official ? 30000 : 5000);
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
      if (tab !== "Arena" || settings.current?.open || e.defaultPrevented ||
          e.isComposing || e.altKey || e.metaKey || e.ctrlKey ||
          e.target.closest?.('dialog, textarea, [contenteditable="true"], input:not([type="range"])')) return;
      // Take horizontal arrows before a focused chart, selector or analysis
      // board can step its own cursor. Always start at the actual replay ply.
      if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
        e.preventDefault();
        e.stopPropagation();
        seek(pos + (e.key === "ArrowLeft" ? -1 : 1));
      } else if ((e.key === "Home" || e.key === "End") &&
          !e.target.closest?.('select, input, [role="slider"], [role="grid"], .rule-heatmap, .lookahead')) {
        e.preventDefault();
        seek(e.key === "Home" ? 0 : n);
      }
    }
    window.addEventListener("keydown", key, true);
    return () => window.removeEventListener("keydown", key, true);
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
  const names = g?.names?.map(engineName) || [];
  const controls=useAnalysisControls(names,!!g.testId,[g.testId,g.gameNumber]);
  const {visible}=controls;
  function navigate(name) {
    if (official && name === "Arena" && !selected) {
      replay(openingReplay.id, openingReplay.ply);
      return;
    }
    T(name);
    A(false);
    if (name === "Leaderboard") showStandings(field);
    if (official && name === "OpenBench")
      history.replaceState(null, "", "?openbench=1");
    if (official && name === "Arena" && selected?.testId)
      history.replaceState(null, "", `?test=${selected.testId}&game=${selected.gameNumber}&ply=${pos}`);
    if (name === "Games") filterGames(tab === "Arena" ? filter : "");
  }
  return (
    <main>
      <ArenaHeader page={tab} navigate={navigate} onSettings={() => settings.current.showModal()}>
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
                  : "Arena games"
                : "Local database"
              : "Offline"}
        </span>
      </ArenaHeader>
      {tab === "Arena" && !setup && launcher.problem && (
        <article role="alert">{launcher.problem}</article>
      )}
      {tab==="Arena" && reviewing ?
        <ReplayBar g={g} max={maxGames} back={()=>filterGames(filter)} replay={replay} busy={loadingGame} /> :
        (tab === "Games" || (tab === "Arena" && !waiting && (!official || selected))) && (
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
          The recorded searches are from the original match. Optional analysis is labeled separately.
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
          <AnalysisControls controls={controls}/>
          <div className="arena">
            <div className="replay-left">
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
                visible,
              }}
            />
            <History {...{ g, i: pos, seek, visible }} />
          <FoldPanel title="Moves" className="replay-moves" extra={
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
            }>
            <MoveList game={g} pos={pos} seek={seek}/>
          </FoldPanel>
          </div>
            <Analysis {...{ g, f, i: pos, flip, controls, visible }} />
          </div>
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
          The left and right arrow keys step through the moves. Home and End jump to the first and last positions.
          Choose a point on the history chart to jump to that ply.
        </p>
        <p>
          Position evaluations describe the board you see. Recorded decisions show each player’s most recent turn.
          Select either player’s line to compare evaluations on the same future board. Optional analysis uses separate, labeled weights.
        </p>
        <p>
          {official
            ? "Official replays retain the original search data."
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
const windowExample=windowStudy(routes.get("window"));
createRoot(document.querySelector("#root")).render(
  official && !["arena","games","leaderboard","test","openbench","play","watch","window","study"].some(k=>routes.has(k)) ? <Home/> :
  windowExample ? <WindowStudy row={windowExample} header={<ArenaHeader/>}/> : paperStudies.has(study) ? (
    <PositionStudy code={study} />
  ) : routes.get("play") === "1" || routes.get("watch") === "1" ? (
    <PlayPage watch={routes.get("watch") === "1"} />
  ) : (
    <App />
  ),
);
