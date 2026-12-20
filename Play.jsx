import AnalysisControls, {useAnalysisControls} from "./AnalysisControls";
import { FoldPanel, BoardToggle, EvaluationHistory } from "./ArenaPanels";
import EvaluationBar from "./EvaluationBar";
import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  ArrowDownUp,
  Download,
  Pause,
  Play,
  RotateCcw,
  Settings,
  Swords,
  Undo2,
} from "lucide-react";
import { defaultPieces } from "react-chessboard";
import { Diagram } from "./Lookahead";
import PositionEval from "./PositionEval";
import { LiveEvaluation } from "./MatchEvaluation";
import { paperStudies } from "./insight";
import { initialsFor, logoFor } from "./badges";
import {
  buildGame,
  legalDestinations,
  moveFromUci,
  outcome,
  playWorkers,
  playerNames,
  previewMoves,
  whiteScore,
} from "./play-game";
import { Chess } from "chess.js";
import "./play.css";

const logo = <img src="./jepafish.png" width="38" height="38" alt="" />;
const pieceName = {
  p: "pawn",
  n: "knight",
  b: "bishop",
  r: "rook",
  q: "queen",
  k: "king",
};
const colorName = (side) => (side === "w" ? "White" : "Black");
function PlayerLogo({ name }) {
  const [failed, setFailed] = useState(false);
  const path = logoFor(name);
  if (name === "You") return null;
  return path && !failed ? (
    <img alt="" src={path} onError={() => setFailed(true)} />
  ) : (
    <span className="monogram" aria-hidden="true">
      {initialsFor(name)}
    </span>
  );
}
const squares = Array.from(
  { length: 64 },
  (_, k) => "abcdefgh"[k % 8] + (8 - (k >> 3)),
);
const compact = new Intl.NumberFormat("en", {
  notation: "compact",
  maximumFractionDigits: 1,
});

export function PlayBoard({ board, last, flipped, active, onMove }) {
  const [selected, select] = useState(null);
  const [promotions, promote] = useState(null);
  const [ghost, drag] = useState(null);
  const start = useRef(null);
  const dialog = useRef(null);
  const options = useMemo(
    () => legalDestinations(board, selected),
    [board, selected],
  );
  const own = (sq) => board.get(sq)?.color === board.turn();
  useEffect(() => {
    if (promotions) dialog.current.showModal();
  }, [promotions]);
  function choose(list) {
    if (list.length > 1) promote(list);
    else onMove(list[0].lan);
  }
  function tap(sq) {
    if (!active) return;
    if (options.has(sq)) choose(options.get(sq));
    else select(selected !== sq && own(sq) ? sq : null);
  }
  function down(e, sq) {
    if (!active || !own(sq) || !e.isPrimary || e.button !== 0) return;
    const b = e.currentTarget;
    b.setPointerCapture(e.pointerId);
    start.current = {
      sq,
      x: e.clientX,
      y: e.clientY,
      w: b.clientWidth,
      id: e.pointerId,
    };
  }
  function move(e) {
    const origin = start.current;
    if (!origin || origin.id !== e.pointerId) return;
    if (
      !origin.dragged &&
      Math.hypot(origin.x - e.clientX, origin.y - e.clientY) < 6
    )
      return;
    origin.dragged = true;
    select(origin.sq);
    drag({ x: e.clientX, y: e.clientY, width: origin.w, sq: origin.sq });
  }
  function up(e, sq) {
    if (!active || e.button !== 0 || !e.isPrimary) return;
    const origin = start.current;
    start.current = null;
    drag(null);
    if (!origin?.dragged) return tap(sq);
    const target = document
      .elementFromPoint(e.clientX, e.clientY)
      ?.closest("[data-square]")?.dataset.square;
    const moves = legalDestinations(board, origin.sq).get(target);
    if (moves) choose(moves);
  }
  const piece = ghost && board.get(ghost.sq);
  const Ghost = piece && defaultPieces[piece.color + piece.type.toUpperCase()];
  return (
    <div className="play-board">
      <Diagram fen={board.fen()} move={last} flip={flipped} coordinates />
      <div
        className="square-grid"
        role="group"
        aria-label="Chessboard"
        onKeyDown={(e) => {
          if (e.key === "Escape") select(null);
        }}
      >
        {(flipped ? [...squares].reverse() : squares).map((sq) => {
          const piece = board.get(sq);
          const title = piece
            ? colorName(piece.color) + " " + pieceName[piece.type]
            : "empty";
          return (
            <button
              key={sq}
              type="button"
              data-square={sq}
              aria-label={sq + " " + title}
              aria-pressed={selected === sq}
              disabled={!active}
              tabIndex={own(sq) || options.has(sq) ? 0 : -1}
              className={
                options.has(sq)
                  ? piece
                    ? "capture"
                    : "legal"
                  : own(sq)
                    ? "movable"
                    : ""
              }
              onPointerDown={(e) => down(e, sq)}
              onPointerMove={move}
              onPointerUp={(e) => up(e, sq)}
              onPointerCancel={() => {
                start.current = null;
                drag(null);
              }}
              onClick={(e) => {
                if (e.detail === 0) tap(sq);
              }}
            />
          );
        })}
      </div>
      {Ghost && (
        <div
          className="drag-piece"
          style={{ left: ghost.x, top: ghost.y, width: ghost.width }}
        >
          <Ghost />
        </div>
      )}
      <dialog
        ref={dialog}
        aria-label="Promote pawn"
        onClose={() => promote(null)}
      >
        <h2>Promote pawn</h2>
        <div className="promotions">
          {["q", "r", "b", "n"].map((type) => {
            const Piece = defaultPieces[board.turn() + type.toUpperCase()];
            return (
              <button
                key={type}
                onClick={() => {
                  const next = promotions.find((m) => m.promotion === type);
                  dialog.current.close();
                  onMove(next.lan);
                }}
              >
                <Piece />
                {pieceName[type]}
              </button>
            );
          })}
        </div>
        <button onClick={() => dialog.current.close()}>Cancel</button>
      </dialog>
    </div>
  );
}

function Readings({ report }) {
  const info = report?.info;
  return (
    <>
      <div className="readings">
        <div>
          Evaluation<strong>{whiteScore(info, report?.side)}</strong>
        </div>
        <div>
          Depth<strong>{info?.depth ?? "—"}</strong>
        </div>
        <div>
          Nodes
          <strong>
            {info?.nodes == null ? "—" : compact.format(info.nodes)}
          </strong>
        </div>
        <div>
          Time
          <strong>{info?.timeMs == null ? "—" : info.timeMs + " ms"}</strong>
        </div>
      </div>
      {report?.pv && (
        <div className="play-line">
          <b>Line</b> {report.pv}
        </div>
      )}
    </>
  );
}

function Search({ report, opponent, rival, showFish }) {
  return (
    <FoldPanel className="play-analysis" title="Engine analysis" extra={
      <small>{opponent ? "Last search by each side" : "JEPAfish"}</small>}>
      {[
        [report, showFish && "JEPAfish"],
        [rival, opponent],
      ].map(
        ([entry, name]) =>
          name && (
            <div key={name} className="play-report">
              <div className="play-report-title">
                {name}{" "}
                <small>
                  {entry
                    ? "Before " + entry.san + " · ply " + (entry.ply - 1)
                    : "Awaiting move"}
                </small>
              </div>
              <Readings report={entry} />
            </div>
          ),
      )}
    </FoldPanel>
  );
}

function Game({ side, setSide, ms, setMs, restart, watch }) {
  const [boardOpen, setBoardOpen] = useState(true);
  const [started, setStarted] = useState(!watch);
  const [paused, setPaused] = useState(false);
  const [pending, setPending] = useState(null);
  const rivalName = watch ? "NNUE Benchmark" : null;
  const names = playerNames(side, rivalName);
  const fishSide = watch ? side : side === "w" ? "b" : "w";
  const [moves, setMoves] = useState([]);
  const [flipped, flip] = useState(!watch && side === "b");
  const [reports, setReports] = useState([]);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const workers = useRef({});
  const seq = useRef(0);
  const moveList = useRef(null);
  const { board, history, result } = useMemo(
    () => buildGame(moves, side, rivalName),
    [moves, side, rivalName],
  );
  const controls=useAnalysisControls(["w","b"].map(c=>c===fishSide ? "JEPAfish" : rivalName),true,fishSide);
  const {visible}=controls;
  const points = Array.from({ length: moves.length + 1 }, () => [null, null]);
  const barReports = [null, null];
  for (const entry of reports) {
    const j = entry.side === "w" ? 0 : 1;
    const { score, mate } = entry.info || {};
    const sign = j === 0 ? 1 : -1;
    const reading = barReports[j] = {
      ply: entry.ply - 1,
      mate: Number.isFinite(mate) ? sign * mate : null,
      eval: Number.isFinite(score) ? sign * score / 100 : null,
    };
    const value = reading.mate == null ? reading.eval : Math.sign(reading.mate) * 8;
    if (visible[j] && Number.isFinite(value) && points[entry.ply - 1]) {
      points[entry.ply - 1][j] = value;
    }
  }
  // Search reports score the board before the move. Hold each value until
  // that side reports again, including the initial gaps in human games.
  for (let i = 1; i < points.length; i++) {
    for (let j = 0; j < 2; j++) points[i][j] ??= points[i - 1][j];
  }
  const end = outcome(board);
  const engineTurn = !end && (watch || board.turn() !== side);
  const searching = ready && engineTurn && !error;
  const thinking = searching && !paused;
  const locked = watch && started;
  useEffect(() => {
    if (!started) return;
    const sources = playWorkers(fishSide, watch);
    const waiting = new Set(Object.keys(sources));
    const pool = {};
    workers.current = pool;
    const timeout = setTimeout(
      () => setError("Engine loading timed out."),
      60000,
    );
    for (const [color, path] of Object.entries(sources)) {
      const fail = () => {
        clearTimeout(timeout);
        setError(
          "Couldn’t load " +
            names[color] +
            ". Check your connection and retry.",
        );
      };
      try {
        const w = (pool[color] = new Worker(import.meta.env.BASE_URL + path));
        w.onerror = fail;
        w.onmessage = ({ data }) => {
          if (data.type === "ready") {
            waiting.delete(color);
            if (!waiting.size) {
              clearTimeout(timeout);
              setReady(true);
            }
          }
          if (data.type === "error") {
            clearTimeout(timeout);
            setError(names[color] + " · " + (data.message || "Search failed"));
          }
        };
      } catch {
        fail();
        break;
      }
    }
    return () => {
      clearTimeout(timeout);
      for (const w of Object.values(pool)) w.terminate();
      workers.current = {};
    };
  }, [retry, started, watch, fishSide, side]);
  // Keep a single outstanding search. Pausing holds the finished reply until
  // resume and never launches a second search for the same position.
  useEffect(() => {
    if (!searching) return;
    const id = ++seq.current;
    const w = workers.current[board.turn()];
    const startedAt = performance.now();
    const timer = setTimeout(
      () => setError("The search timed out."),
      ms + 30000,
    );
    function receive({ data }) {
      if (data.type !== "bestmove" || data.id !== id) return;
      clearTimeout(timer);
      try {
        const reply = moveFromUci(new Chess(board.fen()), data.move);
        setPending({
          before:board.fen(), after:reply.after,
          move: data.move,
          ply: moves.length + 1,
          side: board.turn(),
          info: data.info,
          san: reply.san,
          pv: previewMoves(board.fen(), data.info?.pv),
          showAt: startedAt + (watch ? 520 : 0),
        });
      } catch {
        setError("The engine returned an illegal move.");
      }
    }
    w.addEventListener("message", receive);
    w.postMessage({ type: "go", id, fen: board.fen(), ms, moves });
    return () => {
      clearTimeout(timer);
      w.removeEventListener("message", receive);
    };
  }, [searching, board, moves, watch, ms]);
  useEffect(() => {
    if (!pending || paused || error) return;
    const timer = setTimeout(
      () => {
        setReports((previous) => [...previous, pending]);
        setMoves((previous) => [...previous, pending.move]);
        setPending(null);
      },
      Math.max(0, pending.showAt - performance.now()),
    );
    return () => clearTimeout(timer);
  }, [pending, paused, error]);
  useEffect(() => {
    const list = moveList.current;
    if (list) list.scrollTop = list.scrollHeight;
  }, [moves]);
  function undo() {
    const line = moves.slice(0, history.at(-1).color === side ? -1 : -2);
    setMoves(line);
    setReports(reports.filter((entry) => entry.ply <= line.length));
  }
  const status = error
    ? "Engine unavailable"
    : end ||
      (!started
        ? "Ready"
        : paused
          ? "Paused"
          : !ready
            ? watch
              ? "Loading engines…"
              : "Loading engine…"
            : thinking
              ? watch
                ? "Thinking…"
                : "JEPAfish is thinking…"
              : board.inCheck()
                ? "Your move · Check"
                : "Your move");
  const player = (color) => (
    <div className="play-player">
      <i className={color === "w" ? "white-side" : "black-side"} />
      <PlayerLogo key={color} name={names[color]} />
      <strong>{names[color]}</strong>
      <small>{colorName(color)}</small>
      {((!end && board.turn() === color) || (end && color === side)) && (
        <b className={thinking ? "thinking" : ""} role="status">
          {status}
        </b>
      )}
    </div>
  );
  return (
    <>
      <div className={"play-options" + (watch ? " watch-options" : "")}>
        <label>
          {watch ? "JEPAfish plays" : "Play as"}
          <select
            disabled={locked}
            value={side}
            onChange={(e) => setSide(e.target.value)}
          >
            <option value="w">White</option>
            <option value="b">Black</option>
          </select>
        </label>
        <label>
          {watch ? "Think time" : "Time per move"}
          <select
            disabled={locked || !!thinking}
            value={ms}
            onChange={(e) => setMs(Number(e.target.value))}
          >
            <option value={100}>100 ms</option>
            <option value={500}>500 ms</option>
            <option value={2000}>2 s</option>
          </select>
        </label>
        <div className="play-buttons">
          {started && (
            <button
              onClick={restart}
              className={watch && !end ? "secondary" : ""}
            >
              <RotateCcw size={16} />
              New game
            </button>
          )}
          {watch && !started && (
            <button onClick={() => setStarted(true)}>
              <Play size={16} />
              Start game
            </button>
          )}
          {watch && started && !end && (
            <button
              disabled={!ready || !!error}
              onClick={() => setPaused(!paused)}
            >
              {paused ? <Play size={16} /> : <Pause size={16} />}{" "}
              {paused ? "Resume" : "Pause"}
            </button>
          )}
        </div>
      </div>
      {error && (
        <article role="alert">
          {error}{" "}
          <button
            onClick={() => {
              setReady(false);
              setPending(null);
              setError("");
              setRetry((n) => n + 1);
            }}
          >
            Retry
          </button>
        </article>
      )}
      <AnalysisControls controls={controls}/>
      <div className="play-layout">
        <section>
          {boardOpen && <>
          {player(flipped ? "w" : "b")}
          <EvaluationBar names={visible} reports={barReports} flip={flipped}>
          {watch ? (
            <div className="play-board">
              <Diagram
                fen={board.fen()}
                move={history.at(-1)}
                flip={flipped}
                coordinates
              />
            </div>
          ) : (
            <PlayBoard
              key={moves.length}
              board={board}
              flipped={flipped}
              active={ready && !engineTurn && !end && !error}
              last={history.at(-1)}
              onMove={(move) => setMoves([...moves, move])}
            />
          )}
          </EvaluationBar>
          {player(flipped ? "b" : "w")}
          </>}
          <div className="play-actions">
            <BoardToggle open={boardOpen} change={setBoardOpen} />
            <button onClick={() => flip(!flipped)}>
              <ArrowDownUp size={15} /> Flip board
            </button>
            {watch ? (
              <small>Browser only · Game not saved</small>
            ) : (
              <button
                disabled={!!thinking || !history.some((m) => m.color === side)}
                onClick={undo}
              >
                <Undo2 size={16} /> Undo turn
              </button>
            )}
          </div>
          <EvaluationHistory points={points} names={visible} i={moves.length} />
          <FoldPanel className="play-moves" title="Moves" extra={moves.length > 0 && (
                <a
                  href={
                    "data:text/plain;charset=utf-8," +
                    encodeURIComponent(board.pgn())
                  }
                  download={watch ? "jepafish-exhibition.pgn" : "jepafish.pgn"}
                >
                  <Download size={15} /> PGN
                </a>
              )}>
            {!moves.length ? (
              <p>
                {watch
                  ? started
                    ? "Waiting for the first move…"
                    : "Both engines run in this tab. Download the PGN to keep a copy."
                  : "Drag a piece or select it and tap a highlighted square."}
              </p>
            ) : (
              <div ref={moveList} className="notation">
                {history.map((m, i) => (
                  <React.Fragment key={i}>
                    {i % 2 === 0 && <small>{i / 2 + 1}.</small>}
                    <span>{m.san}</span>
                  </React.Fragment>
                ))}
                {end && <strong>{result}</strong>}
              </div>
            )}
          </FoldPanel>
        </section>
        <aside>
          {(controls.fish || (watch && controls.benchmark)) && <Search showFish={controls.fish}
            report={reports.findLast((r) => r.side === fishSide)}
            opponent={controls.benchmark ? rivalName : null}
            rival={watch ? reports.findLast((r) => r.side !== fishSide) : null}
          />}
          <LiveEvaluation watch={watch} fishSide={fishSide} controls={controls} fen={board.fen()} gameOver={board.isGameOver()} flip={flipped}
            pending={pending}
            played={reports.at(-1)?.ply===moves.length?reports.at(-1):null} />
        </aside>
      </div>
    </>
  );
}

const playTitle = "Challenge JEPAfish";
const arenaPages = [
  ["Arena", "./?arena=1"],
  ["Games", "./?games="],
  ["Leaderboard", "./?leaderboard=1"],
  ["OpenBench", "./?openbench=1"],
];

export function ArenaHeader({ page, navigate, onSettings, children }) {
  return (
    <header className="arena-header">
      <strong><a className="arena-brand" href="./">{logo} JEPAfish Arena</a></strong>
      <nav className="arena-play-links" aria-label="Play and watch">
        <a className="dashboard-play" href="./?play=1"
           aria-current={page === "Play" ? "page" : undefined}
           onClick={page === "Play" ? e => e.preventDefault() : undefined}>
          <Swords size={18} aria-hidden="true" />
          {playTitle}
        </a>
        <a className="watch-link" href="./?watch=1"
           aria-current={page === "Watch" ? "page" : undefined}
           onClick={page === "Watch" ? e => e.preventDefault() : undefined}>
          Watch
        </a>
      </nav>
      <nav className="arena-tabs" aria-label="Main">
        {arenaPages.map(([name, href]) => {
          const current = page === name ? "page" : undefined;
          return navigate ? (
            <button key={name} className={current ? "active" : ""}
                    aria-current={current} onClick={() => navigate(name)}>
              {name}
            </button>
          ) : (
            <a key={name} href={href} className={current ? "active" : ""} aria-current={current}>
              {name}
            </a>
          );
        })}
      </nav>
      {children}
      <a className="dashboard-report" href="./JEPAfish-Study.html">Report</a>
      {onSettings && <button aria-label="Settings" onClick={onSettings}><Settings /></button>}
    </header>
  );
}

export function PositionStudy({ code }) {
  const [flip, setFlip] = useState(false);
  const fen = paperStudies.get(code);
  const other = [...paperStudies.keys()].find((id) => id !== code);
  const [, side, , , , move] = fen.split(" ");
  useEffect(() => {
    document.title = "Held-out position " + code + " · JEPAfish Arena";
  }, [code]);
  return (
    <main className="play-page" id="explain">
      <ArenaHeader />
      <div className="study-layout">
        <section aria-labelledby="study-title">
          <div className="study-title">
            <div>
              <h1 id="study-title">Held-out position {code}</h1>
              <span>
                Move {move} · {colorName(side)} to move
              </span>
            </div>
            <button
              type="button"
              title="Flip board"
              aria-label="Flip board"
              aria-pressed={flip}
              onClick={() => setFlip(!flip)}
            >
              <ArrowDownUp size={17} aria-hidden="true" />
            </button>
          </div>
          <div role="img" aria-label={"Board position " + fen}>
            <Diagram fen={fen} flip={flip} coordinates />
          </div>
          <div className="study-links">
            <a href="./JEPAfish-Study.html#dashboard">
              <ArrowLeft size={15} aria-hidden="true" /> Back to paper
            </a>
            <a href={"./?study=" + other + "&explain=1#explain"}>
              Example {other} <ArrowRight size={15} aria-hidden="true" />
            </a>
          </div>
          <details>
            <summary>Position as FEN</summary>
            <code>{fen}</code>
          </details>
        </section>
        <aside aria-label="JEPAfish analysis">
          <PositionEval fen={fen} flip={flip} study />
        </aside>
      </div>
    </main>
  );
}

export default function PlayPage({ watch = false }) {
  const [side, setSide] = useState("w");
  const [ms, setMs] = useState(500);
  const [session, reset] = useState(0);
  const page = watch ? "Watch" : "Play";
  useEffect(() => {
    document.title = (watch ? "Watch" : playTitle) + " · JEPAfish Arena";
  }, [watch]);
  return (
    <main className="play-page">
      <ArenaHeader page={page} />
      <Game
        key={side + session}
        watch={watch}
        side={side}
        setSide={setSide}
        ms={ms}
        setMs={setMs}
        restart={() => reset((n) => n + 1)}
      />
    </main>
  );
}
