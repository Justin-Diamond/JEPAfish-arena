import React, { useEffect, useMemo, useState } from "react";
import { Pin, PinOff } from "lucide-react";
import { FoldPanel } from "./ArenaPanels";
import FeatureGrid, { compactNeuronId } from "./FeatureGrid";
import { featureLabels } from "./dozen";
import { readFeatures, featurePredictor, loadFeaturePredictor, forecastFeatures } from "./match-weights";
import "./game-features.css";

function initialFeature(named,width) {
  const feature = Number(new URLSearchParams(location.search).get("feature"));
  return Number.isInteger(feature) && feature >= 1 && feature <= width*2 ? feature-1 : named ? width-1 : 0;
}
const sideName = (i,width) => i<width ? "White" : "Black";
const playerName = p => (p.overlay ? "Analysis" : p.side===0 ? "White" : "Black")+" · "+p.name;
// Concept targets occupy the last 12 channels of each perspective.
const labelAt = (i,width) => featureLabels.get(192-width+i%width);
const featureName = (i,named,width) => (named && labelAt(i,width)?.label) || "Latent "+(1+i%width);
const featureTitle = (i,named,width) => width===12
  ? compactNeuronId(i)+" · "+(named ? featureName(i,named,width) : "Latent")
  : sideName(i,width)+" · "+featureName(i,named,width)+" · #"+(i+1);

// Place the 12 named choices first in each group. Keep the options stable
// as the pointer crosses the grid.
const NeuronOptions=React.memo(function NeuronOptions({named,width}){
  const slots=Array.from({length:width},(_,i)=>i);
  if(named) slots.sort((a,b)=>Number(!!labelAt(b,width))-Number(!!labelAt(a,width)));
  return [0,width].map(start=><optgroup key={start} label={sideName(start,width)}>
    {slots.map(i=><option key={i} value={i+start}>{featureTitle(i+start,named,width)}</option>)}
  </optgroup>);
});

function usePrediction(key,fen,weights) {
  const [asset,setAsset] = useState({});
  useEffect(()=>{
    if (!key) return;
    let active=true;
    loadFeaturePredictor(key).catch(()=>null).then(data=>{ if(active)setAsset({key,data}) });
    return ()=>{active=false};
  },[key]);
  const data=asset.key===key ? asset.data : undefined;
  return useMemo(()=>!key || !data ? data : forecastFeatures(fen,weights,key,data),
    [fen,weights,key,data]);
}

function signed(value, digits, difference) {
  const rounded=Number(value.toFixed(digits));
  return (difference && rounded>0 ? "+" : "")+rounded.toFixed(digits);
}
const raw=(view,i)=>signed(view.values[i],4,view.delta);
function value(view,i,unit) {
  if(!unit) return raw(view,i);
  // Decode each endpoint first. Pawn and piece counts have offsets and
  // lower bounds, so decoding a difference as a neuron would be incorrect.
  const n=view.delta ? unit.decode(view.end[i])-unit.decode(view.start[i]) : unit.decode(view.values[i]);
  return signed(n,unit.unit==="points"?1:2,view.delta);
}

function readings(current,future,searched,step) {
  const views=[{id:"now",label:"Now",values:current}];
  function add(id,label,end) {
    views.push({id,label,values:end}, {
      id:id+"Delta", label:"Δ "+label, delta:true, start:current, end,
      values:end.map((v,i)=>v-current[i]),
    });
  }
  if(future) add("forecast","JEPA +4",future);
  if(searched) add("search","Search +"+step,searched);
  return views;
}

const ActivationRow=React.memo(function ActivationRow({i,named,width,active,views,pin}){
  return <tr className={active?"active":""}>
    <th><button type="button" onClick={()=>pin(i)}>
      <span>{width===12 ? compactNeuronId(i) : "#"+(i+1)+" "+sideName(i,width)}</span> {width===12 && !named ? "Latent" : featureName(i,named,width)}
    </button></th>
    {views.map((v,j)=>!v.delta && <td key={v.id}>
      {raw(v,i)}
      {views[j+1]?.delta && <small>Δ {raw(views[j+1],i)}</small>}
    </td>)}
  </tr>;
});

function Inspector({player,weights,fen,line,oracleChild,forecastEnabled}) {
  const {width}=weights;
  const [locked,lock]=useState(null);
  const named=!!weights.named;
  const [preview,inspect]=useState(()=>initialFeature(named,width));
  const pinned=locked!==null;
  const index=locked ?? preview;
  function toggle(i){
    inspect(i);
    lock(locked===i ? null : i);
  }
  const [selected,select]=useState("now");
  const [details,showDetails]=useState(false);
  const optional=player.regular || player.model==="minnow" || player.model==="guppy";
  const head=optional && !forecastEnabled ? null : featurePredictor(player);
  const opponentsTurn=!player.overlay && player.side!==Number(fen.split(" ")[1]==="b");
  // Oracle sees each child board, while the other live predictors see the root.
  const predictor=head==="oracle" && !oracleChild ? null : head;
  const current=useMemo(()=>readFeatures(fen,weights),[fen,weights]);
  const future=usePrediction(predictor,fen,weights);
  // Compare at the same horizon when possible. Never extend a short PV
  // with played moves or substitute the opponent's search.
  const step=future && optional && line?.frames[4] ? 4 : line?.step;
  const end=step ? line.frames[step].fen : null;
  const searched=useMemo(()=>end && readFeatures(end,weights),[end,weights]);
  const views=useMemo(()=>readings(current,future,searched,step),[current,future,searched,step]);
  const view=views.find(v=>v.id===selected) ?? views[0];
  const unit=named && labelAt(index,width);
  const describe=i=>featureTitle(i,named,width)+" · "+value(view,i,named && labelAt(i,width));
  const Icon=pinned ? PinOff : Pin;
  return <>
    <div className="fm-selection">
      <select aria-label="Inspect neuron" value={index} onChange={e=>lock(Number(e.target.value))}>
        <NeuronOptions named={named} width={width}/>
      </select>
      <button type="button" className="fm-pin" aria-pressed={pinned} aria-label="Pin neuron"
        title={pinned?"Unpin neuron":"Pin neuron"} onClick={()=>toggle(index)}>
        <Icon size={13} aria-hidden="true"/>{pinned?"Unpin":"Pin"}
      </button>
    </div>
    <div className={"fm-metrics"+(unit?" decoded":"")} role="group" aria-label="Feature map view"
      style={{gridTemplateColumns:"repeat("+((views.length+1)/2)+", minmax(0,1fr))"}}>
      {views.map(v=><button type="button" key={v.id} data-view={v.id} aria-pressed={view===v}
        title={v.delta ? "Change from the current position, calculated before rounding" : undefined}
        className={v.delta?"fm-difference":""} onClick={()=>select(v.id)}>
        {v.label}<b>{value(v,index,unit)}</b>
        {unit && !v.delta && <small>{raw(v,index)}</small>}
      </button>)}
      {views.length>1 && <span className="fm-relative">Change<br/>from now</span>}
    </div>
    <FeatureGrid {...{named,index,inspect,pinned,describe}} change={view.delta} pin={toggle}
      values={view.values} description={describe(index)+" "+view.label}/>
    <div className="fm-legend">
      <span>{unit ? (unit.unit==="points" ? "0–100" : unit.unit==="pair" ? "0–1" : unit.unit) : "Activation"}
        {named ? " · 12 named per side" : width===12 ? " · 12 latent per side" : ""}</span>
      {view.delta ? <span><b>+ Increase</b> · <em>− Decrease</em></span> : <span>0 <i/> 1</span>}
    </div>
    <p className="fm-origin">
      {player.overlay ? "Optional analysis." : "Recomputed from match weights."}
      {future && (oracleChild ? " JEPA +4 starts after Oracle’s chosen move." : opponentsTurn ?
        " JEPA +4 is analysis on the opponent’s turn." : " JEPA +4 predicts four plies ahead.")}
      {searched && " Search +"+step+(opponentsTurn ? " follows the remaining line from the previous move." :
        " follows the recorded line.")}
      {future && optional && !searched && " No search line recorded for this engine here."}
      {predictor && future===null && " Forecast unavailable."}
      {predictor && future===undefined && " Loading forecast…"}
    </p>
    <details onToggle={e=>showDetails(e.currentTarget.open)}>
      <summary>All {current.length} activations</summary>
      {details && <div className="fm-table" tabIndex={0}>
        <table><thead><tr><th>Neuron</th>{views.map(v=>!v.delta && <th key={v.id}>{v.label}</th>)}</tr></thead>
          <tbody>{current.map((_,i)=><ActivationRow key={i} i={i} named={named} width={width}
            views={views} active={i===index} pin={lock}/>)}</tbody>
        </table>
      </div>}
    </details>
  </>;
}

export default function GameFeatures({entries,assets,fen,roots,lines,forecastEnabled}) {
  const [preferred,choose]=useState("");
  const models=entries.filter(p=>[12,192].includes(assets[p.model]?.width));
  const player=models.find(p=>playerName(p)===preferred) ??
    models.find(p=>!p.overlay && (p.regular || p.model==="minnow" || p.model==="guppy")) ?? models[0];
  if(!player)return null;
  // After a move, MatchPanels keeps the verified continuation of that
  // player's line. Its first frame is the board now visible in the replay.
  const line=lines.find(l=>l.side===player.side && l.frames[0]?.fen===fen);
  const oracleChild=roots.some(r=>r.previous && r.side===player.side &&
    r.report?.mode==="multioracle" && r.report.chosen?.move);
  return <FoldPanel title="Neurons" className="game-features">
    {models.length===1 ? <strong>{playerName(player)}</strong> :
      <select aria-label="Neuron model" value={playerName(player)} onChange={e=>choose(e.target.value)}>
        {models.map(p=><option key={playerName(p)}>{playerName(p)}</option>)}
      </select>}
    <Inspector key={assets[player.model].width} {...{player,fen,line,oracleChild,forecastEnabled}} weights={assets[player.model]}/>
  </FoldPanel>;
}
