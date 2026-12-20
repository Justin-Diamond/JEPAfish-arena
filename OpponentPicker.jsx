import React from "react";
import { ChevronDown } from "lucide-react";
import { browserEngines, opponentLabel, stockfishLevels } from "./browser-engines";

// The visible name and icon are the full click target of a native select.
// The browser handles keyboard navigation and the mobile picker.
export default function OpponentPicker({ player, other, color, change, children }) {
  const available=browserEngines.filter(p=>p.id!==other?.id);
  const stock=player.id==="stockfish";
  return <>
    <label className="opponent-picker" title={"Change "+color+" engine"}>
      {children}
      <strong>{stock ? "Stockfish 19 Lite" : player.name}</strong>
      <ChevronDown size={16} aria-hidden="true"/>
      <select aria-label={color+" engine"} value={player.id} onChange={e=>change(e.target.value)}>
        {["JEPAfish","Benchmarks","Other engines"].map(group=>{
          const engines=available.filter(p=>p.group===group);
          return engines.length ? <optgroup label={group} key={group}>
            {engines.map(p=><option key={p.id} value={p.id}>{opponentLabel(p)}</option>)}
          </optgroup> : null;
        })}
      </select>
    </label>
    {stock ? <label className="engine-target" title="Stockfish target Elo">
      {player.target ? player.target.toLocaleString("en-US") : "Full"}<ChevronDown size={13}/>
      <select aria-label={color+" target Elo"} value={player.target}
        onChange={e=>change("stockfish",Number(e.target.value))}>
        {stockfishLevels.map(n=><option key={n} value={n}>{n ? n.toLocaleString("en-US")+" target" : "Full strength"}</option>)}
      </select>
    </label> : player.elo && <small className="seat-rating" title="Arena Elo">{player.elo.toLocaleString("en-US")}</small>}
  </>;
}

export function RatingNote({engines}) {
  const ids=Object.values(engines).filter(Boolean).map(p=>p.id);
  return <div className="opponent-note">
    {ids.includes("stockfish") && <>Stockfish 19 Lite uses a target Elo. <a href="./opponents/stockfish/index.html">Source and license</a>. </>}
    {ids.includes("smallbrain") && <>Smallbrain 7 runs single-threaded. <a href="./opponents/smallbrain/index.html">Source and license</a>. </>}
    {ids.some(id=>id==="david" || id==="goliath") && <>TinyPawn v1 chooses a move in one pass. Its browser build can differ from the Arena build. <a href="./opponents/tinypawn/README.txt">Source and license</a>. </>}
    {ids.includes("searchless") && <>Searchless JEPAfish scores each legal move once. </>}
    <a href="./?leaderboard=all">Arena Elo</a> uses a 20 ms move budget. Browser strength varies with your device and move time.
  </div>;
}
