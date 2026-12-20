import React, { useState } from "react";
import { ArrowRight, ArrowUpRight } from "lucide-react";
import { Diagram } from "./Lookahead";
import game from "./home-example.json";
import copy from "./home-copy.json";
import "./engine-diagram.css";

// The two views and the projected features come from the deployed weights.
// Regenerate the example from its archived game with node bench/home_example.mjs.
const names = ["Knight centrality", "Queen mobility", "Doubled pawns", "Isolated pawns",
  "Passed pawns", "Exposed pieces", "Bishop pair", "Rook file access",
  "Material", "Space", "Activity", "King safety"];
const signed = n => (n < 0 ? "−" : n > 0 ? "+" : "") + Math.abs(n / 100).toFixed(2);
const modes = ["Current", "Forecast +4 plies", "Change"];

function FeatureMap() {
  const [mode, setMode] = useState(0);
  const [index, inspect] = useState(191);
  const value = i => mode === 2 ? game.predicted[i] - game.current[i]
    : mode === 1 ? game.predicted[i] : game.current[i];
  const label = i => (i < 192 ? "White" : "Black") + " · " +
    (names[i % 192 - 180] || "Latent feature " + (i % 192 + 1));
  const number = i => (mode === 2 && value(i)>0 ? "+" : "") + value(i).toFixed(3);
  return <div className="ed-encoder">
    <h3>384 features</h3>
    <div className="ed-modes" role="group" aria-label="Feature map">
      {modes.map((name,k)=><button key={name} aria-pressed={mode===k}
        onClick={()=>setMode(k)}>{name}</button>)}
    </div>
    <div className="ed-map" role="slider" aria-label="Inspect a feature" tabIndex={0}
      aria-valuenow={index+1} aria-valuemin={1} aria-valuemax={384}
      aria-valuetext={label(index)+" "+number(index)}
      onKeyDown={e=>{
        const next={ArrowLeft:index-1,ArrowRight:index+1,ArrowUp:index-24,ArrowDown:index+24,Home:0,End:383}[e.key];
        if(next!==undefined){e.preventDefault();inspect(Math.max(0,Math.min(383,next)))}
      }}>
      {game.current.map((_,i)=>{
        const v=value(i);
        const tint = v<0 ? "169,146,255" : "246,193,116";
        const opacity = .06 + .94 * Math.min(1,Math.sqrt(Math.abs(v) * (mode===2 ? 5 : 1)));
        return <i key={i} className={(i%192>=180?"named ":"")+(i===index?"selected":"")}
          style={{backgroundColor:"rgba("+tint+","+opacity+")"}} aria-hidden="true"
          onPointerEnter={()=>inspect(i)} onClick={()=>inspect(i)}/>;
      })}
    </div>
    <div className="ed-readout"><strong>{label(index)}</strong><output>{number(index)}</output></div>
    <p>{copy.map}{" "}
      {mode===2 ? copy.color :
      copy.brightness}</p>
  </div>;
}

export default function EngineDiagram(){
  return <section className="engine-diagram" aria-labelledby="ed-title">
    <div className="home-eyebrow">JEPAfish vs NNUE Benchmark · Game 1</div>
    <div className="home-heading">
      <h2 id="ed-title">{copy.help}</h2>
      <a href={"./?test="+game.match+"&game="+game.game+"&ply="+game.ply}>Replay this position <ArrowUpRight size={16}/></a>
    </div>
    <p className="ed-summary">{copy.forecast.replace("{current}", game.current[191].toFixed(3)).replace("{predicted}", game.predicted[191].toFixed(3))}</p>
    <div className="ed-flow">
      <div className="ed-position">
        <h3>After 12…Bxd7</h3>
        <div className="ed-board" role="img" aria-label="JEPAfish to move as White after Black’s bishop took on d7">
          <Diagram fen={game.fen}/>
        </div>
        <p>{copy.encoder}</p>
      </div>
      <ArrowRight className="ed-arrow" size={22} aria-hidden="true"/>
      <FeatureMap/>
      <ArrowRight className="ed-arrow" size={22} aria-hidden="true"/>
      <div className="ed-branches">
        <div>
          <h3>Evaluate the board <strong>{signed(game.blendCp)}</strong></h3>
          <p>{copy.evaluation.replace("{neural}", signed(game.neuralCp)).replace("{classical}", signed(game.ruleCp))}</p>
        </div>
        <div>
          <h3>Guide the search <strong>±{(game.windowCp/100).toFixed(2)}</strong></h3>
          <p>{copy.search}</p>
        </div>
        <div className="ed-result">
          <h3>Play {game.move}<strong>{signed(game.searchCp)}</strong></h3>
          <p>{copy.play.replace("{depth}", game.depth)}</p>
        </div>
      </div>
    </div>
    <details>
      <summary>{copy.task}</summary>
      <p>{copy.train}</p>
      <p>{copy.predict.replace("{projected}", signed(game.projectedNeuralCp)).replace("{drift}", game.driftMse.toFixed(6))}</p>
    </details>
  </section>
}
