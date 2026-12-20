import React, { useState } from "react";
import { Chess } from "chess.js";
import { ArrowDownUp, ArrowLeft, SkipBack, ChevronLeft, ChevronRight } from "lucide-react";
import { Diagram } from "./Lookahead";
import { moveFromUci } from "./play-game";
import examples from "./window-examples.json";
import "./window-study.css";

export const windowStudy = code => examples.find(r=>r.id===code);
const variants = [["adaptive","JEPAfish"],["fixed","Fixed window"]];
const result = row=>row.adaptive.loss<row.fixed.loss?"Improved":row.adaptive.loss>row.fixed.loss?"Worsened":"Tied";
const signed = cp=>(cp>0?"+":"")+(cp/100).toFixed(2);

function frames(row,key){
  const board=new Chess(row.fen);
  return [{fen:board.fen()},...row[key].pv.map(uci=>{
    const move=moveFromUci(board,uci);
    return {move,fen:board.fen()};
  })];
}

export default function WindowStudy({row,header}){
  const [flip,setFlip]=useState(false);
  const [choice,choose]=useState("adaptive");
  const [step,seek]=useState(1);
  const line=frames(row,choice);
  const index=examples.indexOf(row);
  const label=choice==="adaptive"?"JEPAfish":"Fixed window";
  const color=row.fen.split(" ")[1]==="w"?"White":"Black";
  const delta=row.adaptive.loss-row.fixed.loss;
  const select=(key,ply)=>{choose(key);seek(ply)};
  return <main className="play-page window-study">
    {header}
    <div className="study-layout">
      <section>
        <div className="study-title">
          <div>
            <h1>{step ? label+" · +"+step+(step===1?" ply":" plies") : "Starting position"}</h1>
            <span>{row.id} · {step?line[step].move.san:color+" to move"}</span>
          </div>
          <button aria-label="Flip board" aria-pressed={flip} onClick={()=>setFlip(!flip)}><ArrowDownUp size={17}/></button>
        </div>
        <div role="img" aria-label={"Board position "+line[step].fen}>
          <Diagram fen={line[step].fen} move={line[step].move} flip={flip} coordinates/>
        </div>
        <div className="ws-scrub">
          <button title="Starting position" aria-label="Starting position" disabled={!step} onClick={()=>seek(0)}><SkipBack size={16}/></button>
          <button aria-label="Previous ply" disabled={!step} onClick={()=>seek(step-1)}><ChevronLeft size={17}/></button>
          <input aria-label="Line position" type="range" min="0" max={line.length-1} value={step} onChange={e=>seek(Number(e.target.value))}/>
          <button aria-label="Next ply" disabled={step===line.length-1} onClick={()=>seek(step+1)}><ChevronRight size={17}/></button>
        </div>
        <details><summary>Starting FEN</summary><code>{row.fen}</code></details>
      </section>
      <aside>
        <a className="ws-back" href="./JEPAfish-Study.html#windows"><ArrowLeft size={15}/>Back to the study</a>
        {row.adaptive.pv[0] !== row.fixed.pv[0] && <div className="ws-change">
          <span aria-hidden="true">⚑</span> JEPA changed the move · {row.fixed.move} → {row.adaptive.move}
        </div>}
        <p>Both runs used the same evaluator and 16,000 nodes. Turning on the forecast changed seven of 500 decisions. Three improved, three worsened and one tied.</p>
        <div className="ws-tabs" aria-label="Positions">
          {examples.map((ex,i)=><a key={ex.id} href={"?window="+ex.id} aria-current={ex===row?"page":undefined}
            title={ex.id+" · "+result(ex)} aria-label={"Example "+(i+1)+" · "+result(ex)}>{i+1}</a>)}
        </div>
        <div className="ws-summary">
          <b>{index+1} of 7 · {result(row)}{delta?" by "+Math.abs(delta)+" cp":""}</b>
          <span>Stockfish 19 chose {row.best}</span>
        </div>
        {variants.map(([key,name])=>{
          const data=row[key];
          return <article className={"ws-option"+(key===choice?" selected":"")} key={key}>
            <button className="ws-choice" aria-pressed={key===choice} onClick={()=>select(key,1)}>
              <span>{name}<strong>{data.move}</strong></span>
              <span>{data.loss} cp lost</span>
            </button>
            <div className="ws-stats">
              <span>Window <b>±{data.width} cp</b></span>
              <span>Depth <b>{data.depth}</b></span>
              <span>Retries <b>{data.retries} / {data.attempts}</b></span>
            </div>
            <div className="ws-line" aria-label={name+" continuation"}>
              {frames(row,key).slice(1).map(({move},i)=><button key={i} aria-pressed={choice===key&&step===i+1}
                onClick={()=>select(key,i+1)}>{move.san}</button>)}
            </div>
          </article>;
        })}
        <p>Both runs began at {signed(row.blend[2])} pawns for White. Only the initial search window changed.</p>
        <p>Each line shows the moves alpha-beta searched. The predictor chose only the window. A separate 60,000-node Stockfish 19 search measured move loss. These are held-out positions and contribute no games to the standings.</p>
      </aside>
    </div>
  </main>;
}
