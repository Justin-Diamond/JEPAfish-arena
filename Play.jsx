import { arenaPages } from "./arena-pages";
import {useAnalysisControls} from "./AnalysisControls";
import { createPortal } from "react-dom";
import "./site-nav.js";
import CommunityLink from "./CommunitySignup";
import "./community-visit.js";
import { FoldPanel, EvaluationHistory, RecordedSearch } from "./ArenaPanels";
import { MoveList } from "./ReplayBar";
import EvaluationBar from "./EvaluationBar";
import GameExport, { PgnDownload } from "./GameExport";
import { readGameLink } from "./share-game";
import { liveSearchHistory } from "./search-score";
import OpponentPicker from "./OpponentPicker";
import { browserMatch, opponentLabel, resolveOpponent, setMatchParams } from "./browser-engines";
import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  ArrowDownUp,
  ChevronsRight,
  Clock3,
  ExternalLink,
  Flag,
  Pause,
  Play,
  RotateCcw,
  Shuffle,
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
  openingSeed,
  challengeColor,
  reviewPosition,
  legalDestinations,
  moveFromUci,
  playWorkers,
  playerNames,
  previewMoves,
} from "./play-game";
import { Chess } from "chess.js";
import "./play.css";

const logo = <img src="./jepafish-320.webp" width="38" height="38" alt="" />;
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

function Game({ ms, setMs, restart, watch, opponent, challenger, change, swap, colorChoice, setColorChoice, replay }) {
  const [started, setStarted] = useState(!!replay);
  const [drawnSide, setDrawnSide] = useState(replay?.side ?? "w");
  const side = watch ? "w" : started ? drawnSide : colorChoice === "b" ? "b" : "w";
  const canOpen = !started && !watch && side === "w";
  const [showVariants, setShowVariants] = useState(false);
  const hasGuppy = opponent.id === "guppy" || challenger?.id === "guppy";
  function startGame(choice) {
    if (!watch) {
      const color = challengeColor(choice);
      setDrawnSide(color);
      flip(color === "b");
    }
    setStarted(true);
  }
  const untimed = !opponent.timed && !challenger?.timed;
  const [paused, setPaused] = useState(!!replay);
  const [cursor, setCursor] = useState(replay?.ply ?? null);
  const resumeAt = useRef(0);
  const [pending, setPending] = useState(null);
  const engine = watch ? challenger.name : opponent.name;
  const rivalName = watch ? opponent.name : null;
  const names = playerNames(side, rivalName, engine);
  const engineSide = watch ? side : side === "w" ? "b" : "w";
  const engines = { [engineSide]: watch ? challenger : opponent, [engineSide==="w"?"b":"w"]: watch ? opponent : null };
  const [moves, setMoves] = useState(replay?.moves ?? []);
  function playMove(move) {
    // A legal opening move claims White. Only Start game can draw a random side.
    if (canOpen) startGame("w");
    setMoves([...moves, move]);
  }
  const [resigned, setResigned] = useState(!!replay?.resigned);
  const [confirmingResign, setConfirmingResign] = useState(false);
  const resignPrompt = useRef(null);
  const [orientation, flip] = useState(replay?.side === "b");
  const flipped = started ? orientation : !watch && side === "b";
  const [reports, setReports] = useState(replay?.reports ?? []);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const workers = useRef({});
  const seq = useRef(0);
  const varied = reports.some(report => report.info?.openingVariation);
  const { board, history, result, end } = useMemo(
    () => buildGame(moves, side, rivalName, engine, resigned, varied),
    [moves, side, rivalName, engine, resigned, varied],
  );
  const view = reviewPosition(board, history, reports, pending, cursor);
  const controls=useAnalysisControls(["w","b"].map(c=>c===engineSide ? engine : rivalName),true,engineSide);
  const {visible}=controls;
  const points = useMemo(() => liveSearchHistory(reports, moves.length), [reports, moves.length]);
  const barReports = points[view.ply];
  const notation = useMemo(() => ({
    moves: history, result: result === "*" ? "" : result,
    variations: new Set(reports.filter(r=>r.info?.openingVariation).map(r=>r.ply)),
  }), [history, result, reports]);
  const canResign = started && !replay && !watch && !end;
  function resign() {
    if (!canResign) return;
    setResigned(true);
    setPending(null);
    setCursor(null);
    setError("");
    resignPrompt.current.close();
  }
  function seek(ply) {
    const target = Math.max(0, Math.min(moves.length, ply));
    if (target === view.ply) return;
    if (!end && !replay) setPaused(watch || target < moves.length);
    setCursor(target === moves.length ? null : target);
  }
  function togglePause() {
    if (paused) {
      // Let the viewer see the latest board before releasing a queued reply.
      if (view.reviewing) resumeAt.current = performance.now() + 520;
      setCursor(null);
    }
    setPaused(!paused);
  }
  useEffect(() => {
    if (!started) return;
    function step(e) {
      if (e.defaultPrevented || e.altKey || e.metaKey || e.ctrlKey ||
          e.target.closest?.("dialog,select,textarea,input,[contenteditable=true],[role=slider]")) return;
      if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
      e.preventDefault();
      seek(view.ply + (e.key === "ArrowLeft" ? -1 : 1));
    }
    window.addEventListener("keydown",step);
    return () => window.removeEventListener("keydown",step);
  }, [watch,started,view.ply,moves.length,end]);
  const engineTurn = !replay && !end && (watch || board.turn() !== side);
  const searching = ready && engineTurn && !error;
  const thinking = searching && !paused;
  const allowChange = !replay && !end && (!started || (!watch && !moves.length && !engineTurn));
  useEffect(() => {
    // Even a snapshot ending on an engine turn is a read-only replay.
    if (!started || replay || resigned) return;
    const sources = playWorkers(engineSide, watch, opponent, challenger);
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
  }, [retry, started, watch, engineSide, side, opponent, challenger, replay, resigned]);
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
          budgetMs: engines[board.turn()]?.timed ? ms : null,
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
    w.postMessage({ type: "go", id, fen: board.fen(), ms, moves,
      openingSeed: openingSeed(watch, engines[board.turn()].id, moves.length + 1) });
    return () => {
      clearTimeout(timer);
      w.removeEventListener("message", receive);
    };
  }, [searching, board, moves, watch, ms, opponent, challenger]);
  useEffect(() => {
    // Hold a completed reply while the player decides. Cancel releases it.
    if (!pending || paused || error || confirmingResign || end) return;
    const timer = setTimeout(
      () => {
        if (resignPrompt.current?.open) return;
        setReports((previous) => [...previous, pending]);
        setMoves((previous) => [...previous, pending.move]);
        setPending(null);
      },
      Math.max(0, Math.max(pending.showAt, resumeAt.current) - performance.now()),
    );
    return () => clearTimeout(timer);
  }, [pending, paused, error, confirmingResign, end]);
  function undo() {
    const line = moves.slice(0, history.at(-1).color === side ? -1 : -2);
    setMoves(line);
    setReports(reports.filter((entry) => entry.ply <= line.length));
  }
  const status = view.reviewing ? "Reviewing" : replay ? end || "Last shared position" : error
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
                : "Thinking…"
              : board.inCheck()
                ? "Your move · Check"
                : "Your move");
  const flipButton = (
    <button type="button" aria-label="Flip board" title="Flip board" onClick={() => flip(!flipped)}>
      <ArrowDownUp size={16} aria-hidden="true" /> <span>Flip</span>
    </button>
  );
  const player = (color) => {
    const bot=engines[color];
    const logo=<PlayerLogo key={names[color]} name={names[color]}/>;
    const credits = bot && {
      smallbrain:"smallbrain/index.html",stockfish:"stockfish/index.html",
      david:"tinypawn/README.txt",goliath:"tinypawn/README.txt"
    }[bot.id];
    const active = started && ((!end || view.reviewing) ? view.turn === color : color === side);
    const displayName=bot && bot.id!=="stockfish" ? opponentLabel(bot) : replay && !bot ? "Player" : names[color];
    const turnStatus = active && <b className={thinking ? "thinking" : ""} role="status">{status}</b>;
    if (!bot && started && !replay) {
      const backLabel = end ? "Final position" : "Return to game";
      return <div className={"play-player box challenge-player" + (active ? " to-move" : "")} data-side={color}>
        <i className={color === "w" ? "white-side" : "black-side"} />
        <div className="challenge-info">
          <strong>{displayName}</strong> <small>{colorName(color)}</small>
          {turnStatus}
        </div>
        <div className="challenge-actions" role="group" aria-label="Game controls">
          {flipButton}
          {!resigned && (view.reviewing ? (
            <button type="button" className="return-live" title={backLabel} aria-label={backLabel}
              onClick={() => seek(moves.length)}>
              <ChevronsRight size={16} aria-hidden="true" /> {end ? "Final" : "Live"}
            </button>
          ) : (
            <button type="button" aria-label="Undo turn" title="Undo turn"
              disabled={!!thinking || !history.some(m => m.color === side)} onClick={undo}>
              <Undo2 size={16} aria-hidden="true" /> <span>Undo</span>
            </button>
          ))}
          {canResign && <button type="button" className="resign-game" aria-haspopup="dialog"
            onClick={() => {
              setConfirmingResign(true);
              resignPrompt.current.showModal();
            }}>
            <Flag size={15} aria-hidden="true" /> Resign
          </button>}
        </div>
      </div>;
    }
    return <div className={"play-player box"+(active?" to-move":"")} data-side={color}>
      {(watch || started) && <i className={color === "w" ? "white-side" : "black-side"} />}
      {bot && allowChange ?
        <OpponentPicker showVariants={showVariants || hasGuppy} player={bot} other={engines[color==="w"?"b":"w"]} color={watch ? colorName(color) : "Opponent"}
          change={(id,level)=>change(color,id,level)}>{logo}</OpponentPicker> :
        <>{logo}<strong title={displayName}>{displayName}</strong></>}
      {credits && !started && <a className="engine-credit" href={"./opponents/"+credits}
        aria-label={bot.name+" source and license"} title="Source and license" target="_blank" rel="noopener">
        <ExternalLink size={13}/></a>}
      {!bot && <small>{canOpen ? "Make a move to play White" : colorName(color)}</small>}
      {turnStatus}
    </div>;
  };
  return (
    <>
      <div className={"play-options engine-options" + (watch ? " watch-options" : "")}>
        {replay ? <strong>Shared replay</strong> : watch ? !started && <button type="button" className="swap-colors" onClick={swap} title="Swap the two engines">
          <ArrowDownUp size={14}/> Swap sides
        </button> : started ? <span className="draw-color">Playing as {colorName(side)}</span> :
          <label className="draw-color" title="Choose your color">
            {colorChoice==="random" ? <Shuffle size={15}/> : <i className={side==="w"?"white-side":"black-side"}/>}
            <select aria-label="Play as" value={colorChoice} onChange={e=>setColorChoice(e.target.value)}>
              <option value="random">Random color</option>
              <option value="w">White</option>
              <option value="b">Black</option>
            </select>
          </label>}
        {allowChange && <label title={hasGuppy ? "Choose another opponent to hide variants" : undefined}>
          <input type="checkbox" checked={showVariants || hasGuppy} disabled={hasGuppy}
            onChange={e=>setShowVariants(e.target.checked)}/>Show variants
        </label>}
        <label className="move-budget" title={untimed ? "This player needs no clock" : "Time per engine move"}>
          <Clock3 size={15} aria-hidden="true"/>
          <select
            aria-label={watch ? "Think time" : "Time per move"}
            disabled={!!replay || (watch && started) || !!thinking || untimed || resigned}
            value={untimed ? "single" : ms}
            onChange={e=>setMs(Number(e.target.value))}
          >
            {untimed ? <option value="single">{!watch && opponent.id==="searchless" ? "One ply" : "One pass"}</option> : <>
              <option value={20}>20 ms</option>
              <option value={100}>100 ms</option>
              <option value={500}>500 ms</option>
              <option value={2000}>2 s</option>
            </>}
          </select>
        </label>
        <div className="play-buttons">
          {started && (
            <button
              onClick={restart}
              className={watch && !end && !replay ? "secondary" : ""}
            >
              <RotateCcw size={16} />
              New game
            </button>
          )}
          {!started && (
            <button onClick={() => startGame(colorChoice)}>
              <Play size={16} />
              Start game
            </button>
          )}
          {watch && end && view.reviewing && <button onClick={()=>seek(moves.length)}>Final position</button>}
          {watch && started && !end && !replay && (
            <button
              disabled={!ready || !!error}
              onClick={togglePause}
            >
              {paused ? <Play size={16} /> : <Pause size={16} />}{" "}
              {paused ? "Resume" : "Pause"}
            </button>
          )}
        </div>
      </div>
      {!watch && !replay && <dialog ref={resignPrompt} className="resign-prompt"
        aria-labelledby="resign-title" aria-describedby="resign-description"
        onClose={() => setConfirmingResign(false)}>
        <h2 id="resign-title">Resign this game?</h2>
        <p id="resign-description">{engine} will win. You can still review the moves and download the game.</p>
        <div>
          <button type="button" onClick={() => resignPrompt.current.close()}>Keep playing</button>
          <button type="button" className="confirm-resign" onClick={resign}>
            <Flag size={15} aria-hidden="true" /> Resign
          </button>
        </div>
      </dialog>}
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
      <LiveEvaluation reports={barReports} engines={engines} controls={controls} fen={view.fen}
        gameOver={!view.reviewing && !!end} flip={flipped} current={view.reviewing ? view.next : null}
        played={view.played} steps={{
          moves:history, pos:view.ply, seek, playing:!paused, live:true,
          onToggle:watch && started && ready && !end && !error ? togglePause : null,
        }} review={{
          board: <section className="review-board live-board">
            {player(flipped ? "w" : "b")}
            <EvaluationBar names={visible} reports={barReports} flip={flipped}>
              {replay || watch || view.reviewing ? (
                <div className="play-board">
                  <Diagram
                    fen={view.fen}
                    move={view.move}
                    flip={flipped}
                    coordinates
                  />
                </div>
              ) : (
                <PlayBoard
                  key={side + moves.length}
                  board={board}
                  flipped={flipped}
                  active={canOpen || (ready && !engineTurn && !end && !error)}
                  last={history.at(-1)}
                  onMove={playMove}
                />
              )}
            </EvaluationBar>
            {player(flipped ? "b" : "w")}
            {started && (watch || replay || resigned) && <div className="play-actions box">
              {(watch || replay) && flipButton}
              <div className="watch-steps" role="group" aria-label="Review position">
                <button aria-label="Previous move" title="Previous move (←)" onClick={()=>seek(view.ply-1)} disabled={!view.ply}><ArrowLeft size={16}/></button>
                <small>Ply {view.ply} / {moves.length}</small>
                <button aria-label="Next move" title="Next move (→)" onClick={()=>seek(view.ply+1)} disabled={!view.reviewing}><ArrowRight size={16}/></button>
                <button aria-label="Latest position" title="Latest position" disabled={!view.reviewing} onClick={()=>seek(moves.length)}><ChevronsRight size={16}/></button>
              </div>
            </div>}
            {(moves.length>0 || resigned) && (!watch || paused || end || error) && <GameExport key={result} game={{
              watch,side,ms,engines,names,moves,reports,board,history,result,resigned,ply:view.ply,end,shared:!!replay,
            }}/>}
          </section>,
          history: visible.some(Boolean) && <EvaluationHistory points={points} names={visible} i={view.ply}
            seek={reports.length ? seek : undefined} live />,
          moves: <FoldPanel className="replay-moves" title="Moves" extra={moves.length > 0 && (
              <PgnDownload board={board} watch={watch} compact/>
            )}>
            {moves.length ? <MoveList game={notation} pos={view.ply} seek={seek}/> :
              <p className="moves-empty">{resigned ? end + " · " + result : "Waiting for the first move"}</p>}
          </FoldPanel>,
          recorded: <RecordedSearch names={[names.w,names.b]} reports={barReports} visible={visible}/>,
        }}/>
    </>
  );
}

const playTitle = "Challenge JEPAfish";
export function ArenaHeader({ page, navigate, children }) {
  return createPortal(
    <header className="arena-header">
      <strong><a className="arena-brand" href="./">{logo}<span className="arena-wordmark">JEPA<i>fish</i> Arena</span></a></strong>
      <nav className="arena-play-links" aria-label="Play">
        <a className="dashboard-play" href="./?play=1"
           aria-current={page === "Play" ? "page" : undefined}
           onClick={page === "Play" && !new URLSearchParams(location.search).has("opponent") ? e => e.preventDefault() : undefined}>
          <Swords size={18} aria-hidden="true" />
          {playTitle}
        </a>
      </nav>
      <nav className="arena-tabs" aria-label="Main">
        {arenaPages.map(([name, href]) => {
          const current = page === name ? "page" : undefined;
          return navigate && name !== "JEPAfish" && name !== "JEPAminnow" ? (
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
      <CommunityLink/>
      <a className="dashboard-report" href="./JEPAfish-Study.html">Read the Whitepaper</a>
    </header>,
    document.querySelector(".site-nav-band")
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

function SharedReplay({watch,fragment,restart}) {
  const [replay,setReplay]=useState(null);
  const [error,setError]=useState("");
  useEffect(()=>{
    let cancelled=false;
    readGameLink(fragment,watch).then(
      game=>{if(!cancelled)setReplay(game)},
      err=>{if(!cancelled)setError(err.message)},
    );
    return ()=>{cancelled=true};
  },[fragment,watch]);
  if(error)return <article role="alert">
    {error}
    <a href={watch?"./?watch=1":"./?play=1"}>Start a new game</a>
  </article>;
  if(!replay)return <article role="status">Opening shared game…</article>;
  const {engines,ms}=replay;
  const match={opponent:engines.b ?? engines.w,challenger:watch ? engines.w : null};
  return <Game {...match} replay={replay} watch={watch} ms={ms} restart={()=>restart(match,ms)}/>;
}

export default function PlayPage({ watch = false }) {
  const [ms, setMs] = useState(500);
  const [fragment,setFragment]=useState(()=>location.hash);
  const shared=fragment.startsWith("#replay=");
  useEffect(()=>{
    const changed=()=>setFragment(location.hash);
    window.addEventListener("hashchange",changed);
    return ()=>window.removeEventListener("hashchange",changed);
  },[]);
  const [colorChoice, setColorChoice] = useState("random");
  const [session, reset] = useState(0);
  const [{opponent,challenger}, setMatch] = useState(()=>browserMatch(new URLSearchParams(location.search),watch));
  function updateMatch(match) {
    const url=new URL(location.href);
    setMatchParams(url.searchParams,match);
    if(shared){
      url.hash="";
      setFragment("");
    }
    history.replaceState(history.state,"",url);
    setMatch(match);
    reset(n=>n+1);
  }
  function change(color,id,level) {
    const choice=resolveOpponent(id,false,level);
    updateMatch(watch && color==="w" ? {challenger:choice,opponent} : {challenger,opponent:choice});
  }
  const page = watch ? "Arena" : "Play";
  useEffect(() => {
    document.title = (shared ? "Shared replay" : watch ? "Watch Live Game" : playTitle) + " · JEPAfish Arena";
  }, [watch,shared]);
  return (
    <main className="play-page">
      <ArenaHeader page={shared ? undefined : page} />
      {shared ? <SharedReplay key={fragment} fragment={fragment} watch={watch}
        restart={(match,time)=>{setMs(time);updateMatch(match)}}/> : <Game
        key={session}
        colorChoice={colorChoice}
        setColorChoice={setColorChoice}
        change={change}
        swap={()=>updateMatch({challenger:opponent, opponent:challenger})}
        challenger={challenger}
        opponent={opponent}
        watch={watch}
        ms={ms}
        setMs={setMs}
        restart={() => reset((n) => n + 1)}
      />}
    </main>
  );
}
