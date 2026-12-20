import React, { useEffect, useState } from "react";
import { ArrowRight, ArrowUpRight, Pin, PinOff } from "lucide-react";
import FeatureGrid from "./FeatureGrid";
import { featureLabels } from "./dozen";
import { Diagram } from "./Lookahead";
import game from "./home-example.json";
import copy from "./home-copy.json";
import "./engine-diagram.css";

// The two views and the projected features come from the deployed weights.
// Regenerate the example from its archived game with node bench/home_example.mjs.
const signed = n => (n < 0 ? "−" : n > 0 ? "+" : "") + Math.abs(n / 100).toFixed(2);
const modes = ["Current", "Forecast +4 plies", "Change"];

function FeatureMap() {
  const [mode, setMode] = useState(0);
  const [index, inspect] = useState(191);
  const [pinned, setPinned] = useState(false);
  function pin(i) {
    setPinned(!pinned || i!==index);
    inspect(i);
  }
  const value = i => mode === 2 ? game.predicted[i] - game.current[i]
    : mode === 1 ? game.predicted[i] : game.current[i];
  const label = i => (i < 192 ? "White" : "Black") + " · " +
    (featureLabels.get(i % 192)?.label || "Latent feature " + (i % 192 + 1));
  const number = i => (mode === 2 && value(i)>0 ? "+" : "") + value(i).toFixed(3);
  const describe = i => label(i)+" · "+number(i);
  const Icon=pinned ? PinOff : Pin;
  return <div className="ed-encoder">
    <h3>384 features</h3>
    <div className="ed-modes" role="group" aria-label="Feature map">
      {modes.map((name,k)=><button key={name} aria-pressed={mode===k}
        onClick={()=>setMode(k)}>{name}</button>)}
    </div>
    <FeatureGrid values={game.current.map((_,i)=>value(i))} named change={mode===2}
      {...{index,inspect,pinned,pin,describe}} description={describe(index)}/>
    <div className="ed-readout">
      <button type="button" aria-pressed={pinned} onClick={()=>pin(index)}
        title={pinned?"Unpin neuron":"Pin neuron"} aria-label={pinned?"Unpin neuron":"Pin neuron"}>
        <Icon size={14}/><strong>{label(index)}</strong>
      </button>
      <output>{number(index)}</output>
    </div>
    <p>{copy.map}{" "}
      {mode===2 ? copy.color :
      copy.brightness}</p>
  </div>;
}

export default function EngineDiagram(){
  // The whitepaper links here before React has mounted the anchor target.
  useEffect(()=>{
    if (location.hash==="#ed-title") document.getElementById("ed-title")?.scrollIntoView();
  },[]);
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
