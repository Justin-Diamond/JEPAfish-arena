import { trainingGames } from "./training-games.js";
import {profileKey} from "./engine-profiles.js";
import React from "react";
import {
  ArrowDown,
  ArrowUpRight,
  ChevronRight,
  CirclePlay,
  FileText,
} from "lucide-react";
import data from "./championship.json";
import { initialsFor, logoFor } from "./badges.js";
import {
  engineName,
  leaderboardCsv,
  leaderboardRows,
  tournamentMatches,
} from "./games.js";
import "./leaderboard.css";

const archiveLabel = name => name==="JEPAfish"?"Classic JEPAfish":name==="Benchmark NNUE"?"NNUE Benchmark":engineName(name);
const integer = new Intl.NumberFormat("en-US");
const number = (value, places = 0) =>
  Number.isFinite(value) ? value.toFixed(places) : "—";
const matches = tournamentMatches(data);
const gameCount = matches.reduce((total, match) => total + match.games, 0);
const hasPaper = data.final && data.trainingGames === 1_000_000;
const elapsed = (ms) =>
  ms > 0 && ms < 0.01 ? "<0.01" : number(ms, ms < 1 ? 2 : 1);

function MoveStats({ row, subject, name, metric }) {
  const paired = subject && !row.summary;
  const time = metric === "ms";
  const format = time ? elapsed : (value) => number(value, 1);
  const first = format(row[metric]);
  const second = format(time ? row.oppMs : row.oppDepth);
  const unit = time ? " ms per move" : " plies";
  const label = (player, value) =>
    player + (value === "—" ? " unavailable" : " " + value + unit);
  const description = paired
    ? label(subject, first) + ", " + label(name, second)
    : label(name, first);
  return (
    <td className="lb-mean" aria-label={description} title={description}>
      {paired ? (
        <span className="lb-pair">
          <span>{first}</span>
          <span aria-hidden="true">/</span>
          <span>{second}</span>
        </span>
      ) : (
        first
      )}
    </td>
  );
}

function EngineRow({ row, subject, filterGames, official, setField }) {
  const featured = row.name === "JEPAfish";
  const name = archiveLabel(row.name);
  const logo = logoFor(row.name);
  const unrated = row.rank === null;
  const eloNote = unrated
    ? "No finite Elo estimate"
    : Number.isFinite(row.eloLo) && Number.isFinite(row.eloHi)
      ? "Local Elo, 95% interval " + row.eloLo + "–" + row.eloHi
      : "Local Elo estimate";
  const replayLabel =
    "Replay " +
    integer.format(row.games) +
    " games · " +
    (subject && !row.summary
      ? subject + " vs " + name
      : name + " vs the field");
  const identity = (
    <>
      <span className="engine-badge compact" aria-hidden="true">
        {logo ? <img src={logo} alt="" /> : initialsFor(row.name)}
      </span>
      <span>
        {name}
        {row.summary && <small className="lb-total">Overall</small>}
        <small className="lb-mini-record">
          {row.w}W · {row.d}D · {row.l}L
        </small>
      </span>
    </>
  );
  const clickable = !subject || official || !row.summary;

  return (
    <tr
      className={[featured && "lb-featured", row.summary && "lb-summary"]
        .filter(Boolean)
        .join(" ")}
    >
      <td className="lb-rank" title={unrated ? eloNote : undefined}>
        <span>{row.rank ?? "—"}</span>
      </td>
      <th scope="row">
        {clickable ? (
          <button
            className="lb-engine"
            type="button"
            title={"View "+name+" profile"}
            onClick={() =>
              location.assign("?leaderboard=all&profile="+profileKey(name))
            }
          >
            {identity}
            {!subject && <ChevronRight size={13} aria-hidden="true" />}
          </button>
        ) : (
          <span className="lb-engine">{identity}</span>
        )}
      </th>
      <td className="lb-elo" title={eloNote}>
        {number(row.elo)}
      </td>
      <td className="lb-record">{number(row.w)}</td>
      <td className="lb-record">{number(row.d)}</td>
      <td className="lb-record">{number(row.l)}</td>
      <td className="lb-score">
        {Number.isFinite(row.scorePct) ? (
          <span>
            <i aria-hidden="true">
              <i style={{ width: row.scorePct + "%" }} />
            </i>
            {number(row.scorePct, 1)}%
          </span>
        ) : (
          "—"
        )}
      </td>
      <MoveStats row={row} subject={subject} name={name} metric="ms" />
      <MoveStats row={row} subject={subject} name={name} metric="depth" />
      <td
        className="lb-quality"
        title={row.commonN ? "Shared positions · " + row.commonN : undefined}
      >
        {number(row.commonACPL, 2)}
      </td>
      <td className="lb-size">{number(row.mb, 2)}</td>
      <td className="lb-params">
        {row.name==="Weiss 2"?"Classical":Number.isFinite(row.parameters) ? integer.format(row.parameters) : "—"}
      </td>
      <td title={trainingGames(name).note}>{trainingGames(name).label}</td>
      <td className="lb-replay">
        {row.replay && (Number.isInteger(row.replay) || official) && (
          <button
            type="button"
            aria-label={replayLabel}
            title={replayLabel}
            onClick={() => filterGames(row.replay)}
          >
            <CirclePlay size={15} aria-hidden="true" />
            <span>{integer.format(row.games)}</span>
          </button>
        )}
      </td>
    </tr>
  );
}

export default function Leaderboard({
  filterGames,
  field,
  setField,
  official,
}) {
  const standings = leaderboardRows(data, field);
  const summary = standings.find((row) => row.summary);
  const subject = summary ? archiveLabel(summary.name) : null;
  return (
    <section className="lb-panel" aria-labelledby="leaderboard-heading">
      <div className="lb-top">
        <h2 id="leaderboard-heading">Leaderboard</h2>
        <button
          type="button"
          className="lb-all"
          onClick={() => filterGames("")}
        >
          {integer.format(gameCount)} games · {matches.length} matches{" "}
          <ArrowUpRight size={13} aria-hidden="true" />
        </button>
        {data.rivalMatches?.length > 0 && (
          <div className="lb-switch" role="group" aria-label="Leaderboard view">
            <button
              type="button"
              aria-pressed={field === "fish"}
              onClick={() => setField("fish")}
            >
              <img src={logoFor("JEPAfish")} width="18" height="18" alt="" />
              Classic JEPAfish vs field
            </button>
            <button
              type="button"
              aria-pressed={field === "all"}
              onClick={() => setField("all")}
            >
              Full leaderboard
            </button>
            {subject && field !== "fish" && (
              <button
                type="button"
                aria-pressed="true"
                onClick={() => setField("all")}
                title="Return to the full leaderboard"
              >
                {subject} vs field ×
              </button>
            )}
          </div>
        )}
        <div className="lb-links">
          <a
            download={"JEPAfish-" + field + ".csv"}
            aria-label="Download table as CSV"
            title="Download table as CSV"
            href={
              "data:text/csv;charset=utf-8," +
              encodeURIComponent(leaderboardCsv(standings))
            }
          >
            CSV
          </a>
          <a href="./JEPAfish-Study.html" target="_blank" rel="noreferrer">
            Full report <ArrowUpRight size={15} aria-hidden="true" />
          </a>
          {hasPaper && (
            <a href="./JEPAfish-Study.pdf" target="_blank" rel="noreferrer">
              <FileText size={14} aria-hidden="true" /> Paper (PDF)
            </a>
          )}
        </div>
      </div>
      <div id="lb-method">
        {subject ? (
          <>
            <strong>{subject} vs the field</strong>
            <span>
              Records and scores are for {subject}. Time and depth show{" "}
              <b>{subject} / opponent</b>. Select an opponent for replays.
            </span>
          </>
        ) : (
          <>
            <strong>Round robin · {standings.length} engines</strong>
            <span>
              Select an engine for its head-to-head results. The replay button
              opens all its games.
            </span>
          </>
        )}
      </div>
      <div
        className="lb-frame"
        tabIndex={0}
        role="region"
        aria-label="Leaderboard statistics"
      >
        <table
          aria-labelledby="leaderboard-heading"
          aria-describedby="lb-method lb-note"
        >
          <thead>
            <tr>
              <th scope="col" className="lb-rank" aria-label="Rank">
                #
              </th>
              <th scope="col">{subject ? "Opponent" : "Engine"}</th>
              <th
                scope="col"
                className="lb-elo"
                aria-sort="descending"
                title="Estimated Elo on the local Stockfish 19 calibration scale"
              >
                Est. Elo <ArrowDown size={12} aria-hidden="true" />
              </th>
              <th scope="col" className="lb-record" title="Wins">
                W
              </th>
              <th scope="col" className="lb-record" title="Draws">
                D
              </th>
              <th scope="col" className="lb-record" title="Losses">
                L
              </th>
              <th
                scope="col"
                className="lb-score"
                title="Wins plus half the draws, divided by games played"
              >
                Score
              </th>
              <th
                scope="col"
                className="lb-mean"
                title="Average elapsed milliseconds per move, including UCI overhead"
              >
                Avg ms/move
              </th>
              <th
                scope="col"
                className="lb-mean"
                title="Average completed search depth in plies"
              >
                Avg depth
              </th>
              <th
                scope="col"
                className="lb-quality"
                title="Average centipawn loss on shared positions. Lower is better."
              >
                Shared ACPL
              </th>
              <th
                scope="col"
                className="lb-size"
                title="Deployed size in decimal megabytes"
              >
                Size (MB)
              </th>
              <th scope="col" className="lb-params">
                Neural params
              </th>
              <th scope="col">Training games</th>
              <th scope="col" className="lb-replay">
                Replays
              </th>
            </tr>
          </thead>
          <tbody>
            {standings.map((row) => (
              <EngineRow
                key={row.name}
                row={row}
                setField={setField}
                subject={subject}
                filterGames={filterGames}
                official={official}
              />
            ))}
          </tbody>
        </table>
      </div>
      <p className="lb-note" id="lb-note">
        Time includes communication with the engine. Depth is the mean completed
        search in plies. A dash means unavailable. Each draw earns half a point.{" "}
        {subject && "Rank, Elo, accuracy and size describe the named engine."}
      </p>
    </section>
  );
}

export { Leaderboard };
