import React, { useState, useRef, useEffect, useMemo } from "react";
import { Chess } from "chess.js";
import { Diagram } from "./Lookahead";
const base = import.meta.env.BASE_URL;
const header = (raw, key) =>
  raw
    .match(new RegExp("\\[" + key + ' "([^"]+)"'))?.[1]
    ?.replace("NNUEminnow", "NNUE Minnow Benchmark").replace("NNUEguppy","NNUE Guppy Benchmark");

export default function MinnowReplay({ id, close, initialGame = 1, initialPly = 0 }) {
  const ref = useRef(null);
  const [games, set] = useState(null),
    [index, select] = useState(initialGame - 1),
    [ply, seek] = useState(initialPly);
  useEffect(() => {
    ref.current.showModal();
    const controller = new AbortController();
    (async () => {
      const r = await fetch(base + id.split("-")[0]+"/games.pgn.gz", {
        signal: controller.signal,
      });
      if (!r.ok) throw Error();
      const data = await new Response(
        r.body.pipeThrough(new DecompressionStream("gzip")),
      ).text();
      const event = "OpenBench " + ((id.startsWith("guppy-") ? 96000 : 90000) + Number(id.split("-")[1]));
      const list = data
        .trim()
        .split(/\n+(?=\[Event )/)
        .filter((p) => header(p, "Event") === event);
      if (list.length !== 100) throw Error();
      set(list);
    })().catch(() => {
      if (!controller.signal.aborted) set(false);
    });
    return () => controller.abort();
  }, [id]);
  const raw = games?.[index];
  const moves = useMemo(() => {
    if (!raw) return [];
    const game = new Chess();
    game.loadPgn(raw);
    return game.history({ verbose: true });
  }, [raw]);
  const move = moves[ply - 1];
  return (
    <dialog
      ref={ref}
      onClose={close}
      className="minnow-replay"
      aria-label="Minnow game replay"
    >
      <button type="button" onClick={close}>
        Close
      </button>{" "}
      <a href={base + id.split("-")[0]+"/games.pgn.gz"} download>
        Download PGNs
      </a>
      {!raw ? (
        <p>
          {games === false
            ? "Replay unavailable. Download the PGNs to view locally."
            : "Loading games…"}
        </p>
      ) : (
        <>
          <h3>
            {header(raw, "White")} vs {header(raw, "Black")}
          </h3>
          <select
            aria-label="Game"
            value={index}
            onChange={(e) => {
              select(Number(e.target.value));
              seek(0);
            }}
          >
            {games.map((p, i) => (
              <option key={i} value={i}>
                {i + 1} · {header(p, "Opening")} · {header(p, "Result")}
              </option>
            ))}
          </select>
          <Diagram
            fen={move?.after || new Chess().fen()}
            move={move}
            coordinates
          />
          <input
            type="range"
            aria-label="Move"
            min="0"
            max={moves.length}
            value={ply}
            onChange={(e) => seek(Number(e.target.value))}
          />
          <div>
            <button type="button" disabled={!ply} onClick={() => seek(ply - 1)}>
              Previous
            </button>
            <span>
              {ply}/{moves.length} {move?.san}
            </span>
            <button
              type="button"
              disabled={ply === moves.length}
              onClick={() => seek(ply + 1)}
            >
              Next
            </button>
          </div>
        </>
      )}
    </dialog>
  );
}
