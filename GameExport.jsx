import React, {useEffect, useRef, useState} from "react";
import {Check, Download, FileDown, Link2} from "lucide-react";
import {gameLink} from "./share-game.js";
import {exportGame} from "./game-export.js";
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

  if (!game.moves.length) return null;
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
        <span aria-live="polite">{busy==="full" ? "Preparing…" : "Full download"}</span>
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
