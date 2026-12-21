import React, {useEffect, useRef, useState} from "react";
import {Check, Download, FileDown, Link2} from "lucide-react";
import {gameLink} from "./share-game.js";
import {exportArenaGame, exportGame} from "./game-export.js";
import "./game-export.css";

function downloadFile(content, filename, type) {
  const blob = new Blob([content], {type});
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.append(link);
  try {
    link.click();
  } finally {
    link.remove();
    // Mobile browsers can start reading the blob after the click returns.
    setTimeout(()=>URL.revokeObjectURL(url),60_000);
  }
}

export function PgnDownload({board,watch,compact=false}) {
  const filename = watch ? "jepafish-exhibition.pgn" : "jepafish.pgn";
  return <button type="button" className="pgn-download"
    aria-label={compact ? "Save PGN from move list" : "Download moves as PGN"}
    title="Download moves as PGN"
    onClick={()=>downloadFile(board.pgn(),filename,"application/x-chess-pgn;charset=utf-8")}>
    <Download size={15} aria-hidden="true"/>PGN
  </button>;
}

export function ArenaDownloads({game, pos, disabled, filename}) {
  const [pending, setPending] = useState(false);
  const [notice, setNotice] = useState("");
  async function full() {
    setPending(true);
    setNotice("");
    try {
      const data = await exportArenaGame(game, pos);
      downloadFile(JSON.stringify(data), filename+".json", "application/json");
      if (data.warnings.length) setNotice("Saved all recorded data. Some model readings were unavailable. See warnings in the JSON.");
    } catch {
      setNotice("Couldn’t prepare the full JSON. Try again or download the PGN.");
    } finally {
      setPending(false);
    }
  }
  return <span className="arena-downloads" role="group" aria-label="Download complete game">
    <button type="button" disabled={disabled} title="Download the entire game with its original annotations"
      aria-label="Download PGN" onClick={()=>downloadFile(game.pgn, filename+".pgn", "application/x-chess-pgn;charset=utf-8")}>
      <Download size={15} aria-hidden="true"/>PGN
    </button>
    <button type="button" disabled={disabled || pending} onClick={full}
      title="All moves, positions, recorded telemetry and available model readings"
      aria-label="Download full JSON with telemetry" aria-busy={pending}>
      <FileDown size={15} aria-hidden="true"/><span aria-live="polite">{pending ? "Preparing…" : "Full JSON"}</span>
    </button>
    {notice && <span className="arena-export-notice" role="status">{notice}
      <button type="button" onClick={()=>setNotice("")}>Dismiss</button>
    </span>}
  </span>;
}

export default function GameExport({game}) {
  const [busy,setBusy] = useState("");
  const [copied,setCopied] = useState(false);
  const [fallback,setFallback] = useState("");
  const [error,setError] = useState("");
  const [notice,setNotice] = useState("");
  const manual = useRef(null);
  const filename = game.watch ? "jepafish-exhibition" : "jepafish";

  useEffect(()=>{
    if (!copied) return;
    const timer = setTimeout(()=>setCopied(false),2500);
    return ()=>clearTimeout(timer);
  },[copied]);
  useEffect(()=>{
    if (!fallback) return;
    manual.current.focus();
    manual.current.select();
  },[fallback]);

  async function run(action) {
    if (busy) return;
    setBusy(action);
    setCopied(false);
    setFallback("");
    setError("");
    setNotice("");
    try {
      if (action === "share") {
        const url = await gameLink(game);
        if (!url) throw new Error("Missing link");
        try {
          await navigator.clipboard.writeText(url);
          setCopied(true);
        } catch {
          setFallback(url);
        }
      } else {
        const data = await exportGame(game);
        downloadFile(JSON.stringify(data,null,2),filename+".json","application/json");
        if (data.warnings?.length) {
          setNotice("Some readings were unavailable. The JSON file lists them under warnings.");
        }
      }
    } catch {
      setError(action === "share"
        ? "Couldn’t create a replay link. You can still share the PGN."
        : "Couldn’t build the full download. Check your connection and try again.");
    } finally {
      setBusy("");
    }
  }

  if (!game.moves.length && !game.resigned) return null;
  const LinkIcon = copied ? Check : Link2;
  return <div className="game-export" role="group" aria-label="Share and download game">
    <div className="export-actions">
      <button type="button" disabled={!!busy} onClick={()=>run("share")}
        title="Copy a replay link for the game so far">
        <LinkIcon size={16} aria-hidden="true"/>
        <span aria-live="polite">{copied ? "Link copied" : busy==="share" ? "Creating…" : "Copy game link"}</span>
      </button>
      <PgnDownload board={game.board} watch={game.watch}/>
      <button type="button" disabled={!!busy} onClick={()=>run("full")}
        title="Download JSON with moves, positions, scores, search and available neuron readings">
        <FileDown size={15} aria-hidden="true"/>
        <span aria-live="polite">{busy==="full" ? "Preparing…" : "Full JSON"}</span>
      </button>
    </div>
    {fallback && <div className="export-manual">
      <label>Copy this replay link
        <input ref={manual} type="text" readOnly value={fallback} spellCheck={false}
          onClick={event=>event.currentTarget.select()}/>
      </label>
      <button type="button" onClick={()=>setFallback("")}>Done</button>
    </div>}
    {error && <p role="alert">{error}</p>}
    {notice && <p role="status">{notice}</p>}
  </div>;
}
