import {useAnalysisControls} from "./AnalysisControls";
import { FoldPanel, EvaluationHistory, EngineBadge, RecordedSearch, short } from "./ArenaPanels";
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
import useVariations from "./useVariations";
import {formatSearch} from "./search-score";
import PlayPage, { PlayBoard, PositionStudy, ArenaHeader } from "./Play";
import { paperStudies } from "./insight";
import MatchEvaluation from "./MatchEvaluation";
import Leaderboard from "./ArenaLeaderboard";
import {profileKey} from "./engine-profiles";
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
import {familyWins as mainGames, winUrl} from "./family-wins";
import Home from "./Home";
import "./replay.css";
import { ReplayBar, MoveList, WatchLiveGame } from "./ReplayBar";
import { ArenaDownloads } from "./GameExport";
import EvaluationBar from "./EvaluationBar";
import { firstDecision } from "./match-view";
import "./review-layout.css";
import {
  demos,
  engineName,
  arenaPlayerLabel,
  arenaEvent,
  entrantKey,
  forfeitLabel,
  matchEvent,
  eventLink,
  showSpeedLeaderboard,
  remainingClock,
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
const number = (i) => String(i + 1).padStart(2, "0");
const duration = (ms) => (ms >= 1000 ? ms / 1000 + " s" : ms + " ms");
function Board({ branch, g, i, flip, setFlip, seek, playing, setPlay, f, tc, visible, playbackRate, setPlaybackRate }) {
  const {current,board,report,end}=branch;
  const move = current?.move ?? g.moves[i - 1],
    turn = +(board ? board.turn()==="b" : g.positions[i].split(" ")[1] === "b");
  function player(j) {
    const report = f.engines?.[j];
    const limit = playerLimit(g, f, j, tc);
    // The report at position i already includes the search for move i+1.
    // The clock visible on this board comes from the previous snapshot.
    const flagged = f.flag && j === turn;
    const clock = limit === "60+0.6" && g.testId
      ? remainingClock(flagged ? 0 : g.frames[i - 1]?.engines?.[j]?.clockNs ?? 60e9)
      : report?.clock;
    const policy = g.names[j] === "LeWM-Chess" && limit !== "60+0.6";
    const timed = /^MT=\d+$/.test(limit);
    const budget = /^D=\d+$/.test(limit)
      ? "Depth " + limit.slice(2)
      : /^N=\d+$/.test(limit)
        ? short(Number(limit.slice(2))) + " nodes"
        : timed
          ? duration(Number(limit.slice(3)))
          : null;
    const active = j === turn && (current ? !end : g.result === "*" || i < g.moves.length);
    return (
      <div className={"player box" + (active ? " to-move" : "")}>
        <EngineBadge name={g.names[j]} />
        <div>
          <strong>{g.testId ? arenaPlayerLabel(g.names[j], undefined, matchEvent(g.testId)) : engineName(g.names[j])}</strong>
          <small>
            {j ? "Black" : "White"}
            {g.sample ? (
              "   ·   " + (g.names[j].includes("JEPA") ? "JEPA" : "NNUE")
            ) : (
              <>{flagged ? "   ·   Time forfeit" : active && "   ·   To move"}</>
            )}
          </small>
        </div>
        <b className={clock ? "" : "budget"} title={limit === "60+0.6" ? "Time remaining · 60 seconds + 600 ms after each move" : undefined}>
          {current ? "Analysis" : policy ? (
            <>
              <small>Last policy call</small>
              {report?.timeMs != null ? duration(report.timeMs) : "—"}
            </>
          ) : timed && !clock ? (
            <>
              <small>{["greedy","oracle","multioracle"].includes(report?.mode) ? "Move time / target" : "Last search / target"}</small>
              {report?.timeMs != null ? duration(report.timeMs) : "—"} /{" "}
              {budget}
            </>
          ) : (
            clock ||
            budget ||
            (report?.nodes != null ? short(report.nodes) + " nodes" : "—")
          )}
        </b>
      </div>
    );
  }
  return (
    <section className="review-board">
      {player(+!flip)}
      <EvaluationBar names={current?["JEPAfish"]:visible} reports={current?[report]:f.engines} flip={flip}>
        {board ? <PlayBoard key={board.fen()+flip} board={board} last={move} active={!end} flipped={flip} onMove={branch.play}/> :
          <Diagram fen={g.positions[i]} move={move} flip={flip} coordinates />}
      </EvaluationBar>
      {player(+flip)}
      <div className="controls box">
        {[
          [SkipBack, "Start", () => seek(0)],
          [ChevronLeft, "Previous move", current ? branch.back : () => seek(i - 1)],
          [
            playing ? Pause : Play,
            playing ? "Pause" : "Play",
            () => {
              branch.reset();
              if (i === g.moves.length) seek(0);
              setPlay(!playing);
            },
          ],
          [ChevronRight, "Next move", current ? branch.forward : () => seek(i + 1)],
          [SkipForward, "End", () => seek(g.moves.length)],
          [ArrowDownUp, "Flip board", () => setFlip(!flip)],
        ].map(([Icon, label, fn]) => (
          <button key={label} title={label} aria-label={label} onClick={fn}
            disabled={current ? (label==="Next move" && !branch.next) : ((label==="Start" || label==="Previous move") && i===0) ||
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
        <label className="playback-speed" title="Playback speed">
          <span>Speed</span>
          <select
            aria-label="Playback speed"
            value={playbackRate}
            onChange={e => setPlaybackRate(Number(e.target.value))}
          >
            {[0.5, 1, 1.5, 2, 4].map(rate => (
              <option key={rate} value={rate}>{rate}×</option>
            ))}
          </select>
        </label>
      </div>
      {current ? <div className="line-review">
        <div><strong>Variation · {move.san}</strong><button onClick={branch.reset}>Return to game</button></div>
        <div role="status">{end || (branch.error ? "Analysis unavailable" : report ?
          "JEPAfish "+formatSearch(report)+" · Depth "+report.depth+" · White’s view" : "JEPAfish is analyzing…")}</div>
        {report?.pv && <small>{report.pv}</small>}
      </div> : board && !end && <small className="line-tip">Play a move to explore a variation in Moves.</small>}
    </section>
  );
}
function History({ g, i, seek, visible,variation }) {
  const points = g.positions.map((_, k) => frame(g, k).engines || []);
  return <EvaluationHistory points={points} variation={variation} names={visible} i={i} seek={seek} />;
}
const elo = (value) =>
  Number.isFinite(value)
    ? (value > 0 ? "+" : "") + Math.round(value)
    : value < 0
      ? "−∞"
      : "+∞";
function EventPicker({event, tab, best}) {
  const page = tab.toLowerCase();
  const href = next => eventLink(page, tab === "Games" ? (best ? "best" : "") : 1, next);
  const standard = event === "long";
  return <div className="arena-events">
    {tab === "Leaderboard" && !showSpeedLeaderboard ? <strong>Main Arena</strong> :
    <nav aria-label="Tournament time control">
      <a href={href("long")} aria-current={standard ? "page" : undefined}>Main Arena</a>
      <a href={href("speed")} aria-current={!standard ? "page" : undefined}>Speed Chess</a>
    </nav>}
    <span>{standard
      ? "60 s per side + 600 ms per move · CCI-aligned Elo"
      : "20 ms per move, not a standard CCI clock. All ratings provisional, anchored to Stockfish 19 (2400) fixed at 2,400 Elo."}</span>
  </div>;
}
function archiveDownload(event) {
  return event === "long" ? "./JEPAfish-60s-PGN.zip" : "./JEPAfish-OpenBench-PGN.zip";
}

function GamesNav({ tab, event, navigate }) {
  return <nav className="games-nav" aria-label="Games">
    <button aria-current={tab === "Games" ? "page" : undefined}
      onClick={() => navigate("Games")}>Game Explorer</button>
    <button aria-current={tab === "OpenBench" ? "page" : undefined}
      onClick={() => navigate("OpenBench")}>{official ? "OpenBench archive" : "OpenBench"}</button>
    {official && tab === "Games" &&
      <a href={archiveDownload(event)} download><Download size={15}/>Original archive · PGN ZIP</a>}
  </nav>;
}

function OfficialBench({ tests, event = arenaEvent(new URLSearchParams(location.search)) }) {
  const [engine, setEngine] = state("");
  const [opponent, setOpponent] = state("");
  const standard = event === "long";
  const pgn = archiveDownload(event);
  const csv = "./study-data/" + (standard ? "family" : "family-speed") + "-";
  const label = name => arenaPlayerLabel(name, undefined, event);
  const matches = tests ?? [];
  const players = [...archivePlayers(matches).values()];
  const total = matches.reduce((sum, t) => sum + t.games, 0);
  const forfeits = standard && forfeitLabel();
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
          <a href={pgn} download><Download size={15} /> Original archive · PGN ZIP</a>
          <a href={csv+"benchmark.zip"} download><Download size={15} /> JEPAfish vs NNUE · PGN ZIP</a>
          {standard && <><a href="./minnow/games.pgn.gz" download>All Minnow games · PGN.gz</a><a href="./guppy/games.pgn.gz" download>All Guppy games · PGN.gz</a></>}
          {(standard || showSpeedLeaderboard) && <a href={csv+"field.csv"} download><Download size={15} /> Standings CSV</a>}
          <a href={csv+"opponents.csv"} download><Download size={15} /> JEPAfish vs. field CSV</a>
        </div>
      </div>
      {!matches.length ? (
        <p role="status">{tests === null ? "Loading official matches…" : "Official match results are temporarily unavailable. Retrying…"}</p>
      ) : <>
        <p>Game archive · {players.length} engines · {matches.length} matches · {total.toLocaleString("en-US")} games
          {forfeits && " · " + forfeits + " with a 250 ms tolerance"}
        </p>
        <div className="ob-filters">
          <label>Engine
            <select value={engine} onChange={e => { setEngine(e.target.value); setOpponent(""); }}>
              <option value="">All engines</option>
              {players.map(p => <option key={p} value={p}>{label(p)}</option>)}
            </select>
          </label>
          <label>Opponent
            <select value={opponent} disabled={!engine} onChange={e => setOpponent(e.target.value)}>
              <option value="">All opponents</option>
              {players.filter(p => p !== engine).map(p => <option key={p} value={p}>{label(p)}</option>)}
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
                  <td key={name}><div className="ob-engine"><EngineBadge name={name} compact />{label(name)}</div></td>
                ))}
                <td>{t.wins}–{t.draws}–{t.losses}</td>
                <td>{(100 * (t.wins + t.draws / 2) / t.games).toFixed(1)}%</td>
                <td>{t.pending ? "Pending" : <div className="ob-replays">
                  <a href={"./?test=" + t.id + "&game=1"} aria-label={"Replay game 1 of " + pair}>
                    <Play size={13} /> Game 1
                  </a>
                  <a href={eventLink("games", t.id, event)} aria-label={"All " + t.games + " games of " + pair}>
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
function Bench({ tests, rank, load, filterGames, event }) {
  if (official) return <OfficialBench tests={tests} event={event} />;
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
function BestGames({ event }) {
  return (
    <div className="best-library">
      {(event === "long" ? mainGames : bestGames).map(g => {
        const {test,game,fen,color,title,note,opponent,engine,elo,record}=g;
        const href=winUrl(g);
        return (
          <a href={href} className="best-win" key={test+"-"+game}>
            <div className="best-opponent">
              <EngineBadge name={opponent} compact />
              <strong>{opponent === "Lc0 0.32.1" ? "Leela Chess Zero" : opponent === "Stockfish 19 (2400)" ? "Stockfish 19 (2,400 setting)" : opponent} · {elo.toLocaleString("en-US")} Elo{event==="speed"?"*":""}</strong>
              <small>{color === "White" ? "1–0" : "0–1"}</small>
            </div>
            <div className="best-position">
              <div aria-hidden="true"><Diagram fen={fen} flip={color==="Black"} /></div>
              <div>
                <small>{engine || "JEPAfish"} as {color} · Game {game} · {event === "long" ? "60 + 0.6" : "20 ms"}</small>
                <h3>{title}</h3>
                <p>{note}</p>
                <p>Match · {record[0]} W · {record[1]} D · {record[2]} L</p>
              </div>
            </div>
          </a>
        );
      })}
    </div>
  );
}
function GameExplorer({ games, live, open, replay, tests, filter, setFilter, field, event }) {
  const pageSize = 30;
  const returnKey = "jepafish.explorer." + (official ? event : "lab");
  const label = name => arenaPlayerLabel(name, undefined, event);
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
  const familyFilters = event === "long" ? ["JEPAfish 384 (1M)", "JEPAminnow", "JEPAguppy"] : [];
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
    if (official) history.replaceState(null, "", eventLink("games", key, event));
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
      listGames(filter, offset, outcome, event)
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
  }, [filter, offset, outcome, retry, best, event]);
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
    const names = v.names.map(name => official && !localLabel ? label(name) : engineName(name));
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
    const href = official && !localLabel ? "?test=" + v.testId + "&game=" + v.gameNumber +
      "&from=" + encodeURIComponent(filter) : null;
    const Tag = href ? "a" : "button";
    function visit(event) {
      if (
        href &&
        (event.ctrlKey || event.shiftKey || event.metaKey || event.altKey || event.button !== 0)
      )
        return;
      try {
        sessionStorage.setItem(
          returnKey,
          JSON.stringify({ filter, offset, outcome, anchor, selected: id }),
        );
      } catch {
        /* Replay is available without session storage. */
      }
      if (href) return;
      event.preventDefault();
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
            {best ? (event==="long" ? "JEPAfish family wins · 60 + 0.6" : "JEPAfish wins · 20 ms") : trial ? (trial.scope==="calibration" ? "Rating calibration #" : "Experimental match #") + trial.id : reference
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
                aria-pressed={!best && !extra && !reference && !trial && !familyFilters.includes(engine)}
                onClick={() => changeFilter("")}
              >
                {event === "long" ? "All games" : "Round robin"}
              </button>
              {familyFilters.map(name => (
                <button type="button" key={name} aria-pressed={!best && engine === name}
                  onClick={() => changeFilter(playerKey(name), playerKey(name))}>
                  {name === "JEPAfish 384 (1M)" ? "JEPAfish" : name}
                </button>
              ))}
              <button type="button" aria-pressed={best} onClick={() => changeFilter("best")}>
                <EngineBadge name="JEPAfish 384 (1M)" compact />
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
        {best ? <BestGames event={event}/> : <>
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
                          {label(name)}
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
                          {label(o.name)} · #{o.id}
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
  const event = official ? arenaEvent(query, profileKey) : "speed";
  const opener = openingReplay(event);
  const requested = entrantKey(query.get("games"), profileKey) || query.get("test");
  const initialTest = /^[1-9]\d{0,8}$/.test(requested) ? requested : "";
  const origin = query.get("from");
  const returnFilter = origin === "best" || origin === "" || participantKeys.includes(origin) || origin === initialTest
    ? origin : null;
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
            : query.has("openbench") ? "OpenBench" : "Arena",
    ),
    [setup, setSetup] = state(false),
    [selected, setSelected] = state(null),
    [i, P] = state(21),
    [flip, F] = state(false),
    [playing, A] = state(false),
    [playbackRate, setPlaybackRate] = state(1),
    [catalogue, B] = state(null),
    [filter, setFilter] = state(
      official && requested === "best" ? "best" : returnFilter ?? (initialTest || (isSupplement(requested) ? "lewm" : fieldFilter)),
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
  const tests = catalogue?.event === event ? catalogue.tests : null;
  const file = useRef();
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
  const [replayError,setReplayError]=state(null);
  function cancelReplay() {
    // A previous batch may finish loading after leaving the board or match list.
    ++replayRequest.current;
    setLoadingGame(false);
    setReplayError(null);
  }
  useEffect(()=>{
    if(!reviewing || tab!=="Arena")return;
    const url=new URL(location.href);
    url.searchParams.set("test",g.testId);
    url.searchParams.set("game",g.gameNumber);
    url.searchParams.set("ply",pos);
    history.replaceState(null,"",url);
  },[tab,reviewing,g,pos]);
  const branch=useVariations(g,pos,tab==="Arena" && !playing && !loadingGame && !follow,seek);
  function seek(k) {
    branch.reset();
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
    cancelReplay();
    setFilter(String(id));
    if (official) history.replaceState(null, "", eventLink("games", id, event));
    T("Games");
    A(false);
  }
  function showStandings(key) {
    setField(key);
    if (official)
      history.replaceState(
        null,
        "",
        eventLink("leaderboard", key === "fish" ? "1" : key, event),
      );
  }
  async function replay(id, ply) {
    const request=++replayRequest.current;
    setReplayError(null);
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
            (Number(query.get("test"))===game.testId && Number(query.get("game"))===game.gameNumber &&
              /^[1-9]\d{0,2}$/.test(query.get("feature")) ? "&feature="+query.get("feature") : "") +
            (query.get("view") === "projection" ? "&view=projection" : "") +
            (query.get("overview") === "1" ? "&overview=1" : "") +
            (returnFilter !== null ? "&from=" + encodeURIComponent(returnFilter) : ""),
        );
      open(game);
      window.scrollTo(0,0);
      if (Number.isSafeInteger(ply))
        P(Math.max(0, Math.min(ply, game.moves.length)));
    } catch (err) {
      if(request!==replayRequest.current)return;
      setReplayError({id, ply, message:err.message});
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
      replay(opener.id, opener.ply);
  }, []);
  useEffect(() => {
    let stopped = false;
    const poll = () =>
      allTests(event)
        .then(tests => { if (!stopped) B({event, tests}); })
        .catch(() => { if (!stopped) B({event, tests:[]}); });
    poll();
    const a = setInterval(poll, official ? 30000 : 5000);
    return () => { stopped = true; clearInterval(a); };
  }, [event]);
  useEffect(() => {
    if (!playing) return;
    if (pos >= n) {
      A(false);
      return;
    }
    const id = setTimeout(() => P(pos + 1), 1400 / playbackRate);
    return () => clearTimeout(id);
  }, [pos, n, playing, playbackRate]);
  useEffect(() => {
    function key(e) {
      if (tab !== "Arena" || e.defaultPrevented ||
          e.isComposing || e.altKey || e.metaKey || e.ctrlKey ||
          e.target.closest?.('[role="separator"], dialog, textarea, [contenteditable="true"], input:not([type="range"])')) return;
      // Take horizontal arrows before a focused chart, selector or analysis
      // board can step its own cursor. Always start at the actual replay ply.
      if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
        e.preventDefault();
        e.stopPropagation();
        if(branch.current) return e.key==="ArrowLeft" ? branch.back() : branch.forward();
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
    cancelReplay();
    window.scrollTo(0, 0);
    if (official && name === "Arena" && !selected) {
      replay(opener.id, opener.ply);
      return;
    }
    T(name);
    A(false);
    if (name === "Leaderboard") showStandings(field);
    if (official && name === "OpenBench")
      history.replaceState(null, "", eventLink("openbench", 1, event));
    if (official && name === "Arena" && selected?.testId)
      history.replaceState(null, "", `?test=${selected.testId}&game=${selected.gameNumber}&ply=${pos}`);
    if (name === "Games") filterGames(["Arena", "OpenBench", "Games"].includes(tab) ? filter : "");
  }
  return (
    <main>
      <ArenaHeader page={tab === "OpenBench" ? "Games" : tab} navigate={navigate}>
        {!official && <span>{status}</span>}
      </ArenaHeader>
      {tab === "Arena" && !setup && launcher.problem && (
        <article role="alert">{launcher.problem}</article>
      )}
      {replayError && (
        <article className="replay-error" role="alert">
          <span>Could not open replay. {replayError.message}</span>
          <button type="button" onClick={()=>replay(replayError.id,replayError.ply)}>Try again</button>
          {tab==="Arena" && !selected && <button type="button" onClick={()=>filterGames(initialTest)}>View games</button>}
        </article>
      )}
      {(tab === "Games" || tab === "OpenBench") && <GamesNav {...{tab, event, navigate}}/>}
      {official && tab !== "Arena" &&
        <EventPicker tab={tab} event={event} best={filter === "best"}/>}
      {tab==="Arena" && reviewing ?
        <ReplayBar g={g} max={maxGames} back={()=>filterGames(filter)} replay={replay} busy={loadingGame}
          pos={pos} /> :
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
          {tab === "Arena" && <WatchLiveGame/>}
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
        !replayError && <article role="status">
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
        <MatchEvaluation key={[g.testId,g.gameNumber].join("-")} {...{g,i:pos,flip,controls}}
          variation={branch.current ? branch : null}
          reports={branch.current ? [] : f.engines} steps={branch.current ? {
            moves:[...g.moves.slice(0,pos),...branch.path,...(branch.next?[branch.next.move]:[])],
            pos:pos+branch.path.length, seek:k=>k<=pos ? seek(k) : k<=pos+branch.path.length ? branch.back() : branch.forward(),
          } : {
            moves:g.moves, pos, seek, playing,
            onToggle:reviewing && !loadingGame ? ()=>{
              if(!playing && pos===g.moves.length) seek(0);
              A(!playing);
            } : null,
          }} review={{
            board: <Board
              {...{
                g,
                i: pos,
                branch,
                flip,
                setFlip: F,
                seek,
                playing,
                setPlay: A,
                playbackRate,
                setPlaybackRate,
                f,
                tc: g.limit || test?.tc,
                visible,
              }}
            />,
            history: visible.some(Boolean) && <History variation={!!branch.current} {...{g,i:pos,seek,visible}}/>,
            moves: <FoldPanel title={branch.current ? "Moves · Variation" : "Moves"} className="replay-moves" extra={!reviewing &&
              <ArenaDownloads key={g.pgn} game={g} pos={pos}
                filename={"game-"+(g.testId ? g.testId+"-"+g.gameNumber : number(games.indexOf(g)))}/>
            }>
            <MoveList game={g} pos={pos} seek={seek} branch={branch}/>
          </FoldPanel>,
            recorded: !branch.current && <RecordedSearch names={g.names} reports={f.engines} sample={g.sample} visible={visible}/>,
            projection: !branch.current && query.get("view")==="projection" && <details className="historic-projection">
              <summary>Historical projection from the original engine</summary>
              <Lookahead game={g} reports={f.engines} flip={flip} />
            </details>,
          }}/>
      ) : tab === "Games" ? (
        <GameExplorer
          key={event}
          {...{ games, live, open, replay, tests, filter, field, event }}
          setFilter={key=>{cancelReplay();setFilter(key);}}
        />
      ) : tab === "Leaderboard" ? (
        <Leaderboard
          event={event}
          key={event}
          filterGames={filterGames}
          field={field}
          setField={showStandings}
          official={official}
        />
      ) : (
        <>
          <Bench
            load={load}
            event={event}
            tests={tests}
            rank={tab === "Leaderboard"}
            filterGames={filterGames}
          />
        </>
      )}
    </main>
  );
}
// Existing paper links use the original highlight keys.
const legacy = new URLSearchParams(location.search);
if (legacy.has("highlight")) {
  const win = mainGames.find(g => g.test === legacy.get("highlight") && g.game === Number(legacy.get("game")));
  if (win) history.replaceState(null, "", winUrl(win));
}
const routes = new URLSearchParams(location.search);
if (routes.get("minnow") === "1") {
  routes.delete("minnow");
  history.replaceState(null, "", location.pathname + (routes.size ? "?" + routes : "") + "#minnow");
}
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
