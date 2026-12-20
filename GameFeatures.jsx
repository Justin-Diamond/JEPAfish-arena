import React, { useEffect, useMemo, useState } from "react";
import { FoldPanel } from "./ArenaPanels";
import FeatureGrid from "./FeatureGrid";
import { featureLabels } from "./dozen";
import { readFeatures, featurePredictor, loadFeaturePredictor, forecastFeatures } from "./match-weights";
import "./game-features.css";

function initialFeature(named) {
  const feature = Number(new URLSearchParams(location.search).get("feature"));
  return Number.isInteger(feature) && feature >= 1 && feature <= 384 ? feature-1 : named ? 191 : 0;
}
const sideName = i => i<192 ? "White" : "Black";
const playerName = p => (p.overlay ? "Analysis" : p.side===0 ? "White" : "Black")+" · "+p.name;
const featureTitle = (i,named) => sideName(i)+" · "+
  ((named && featureLabels.get(i%192)?.label) || "Latent "+(1+i%192));

// Place the 12 named choices first in each group. Keep the options stable
// as the pointer crosses the grid.
const NeuronOptions=React.memo(function NeuronOptions({named}){
  const slots=Array.from({length:192},(_,i)=>i);
  if(named) slots.sort((a,b)=>Number(featureLabels.has(b))-Number(featureLabels.has(a)));
  return [0,192].map(start=><optgroup key={start} label={sideName(start)}>
    {slots.map(i=><option key={i} value={i+start}>{featureTitle(i+start,named)} · #{i+start+1}</option>)}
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

function Inspector({player,weights,fen,line,oracleChild}) {
  const named=!!weights.named;
  const [index,inspect]=useState(()=>initialFeature(named));
  const [selected,select]=useState("now");
  const [details,showDetails]=useState(false);
  const head=featurePredictor(player);
  // Oracle sees each child board, while the other live predictors see the root.
  const predictor=head==="oracle" && !oracleChild ? null : head;
  const current=useMemo(()=>readFeatures(fen,weights),[fen,weights]);
  const future=usePrediction(predictor,fen,weights);
  const end=line?.step ? line.position : null;
  const searched=useMemo(()=>end && readFeatures(end,weights),[end,weights]);
  const delta=useMemo(()=>future && future.map((v,i)=>v-current[i]),[future,current]);
  const views=[{id:"now",label:"Now",values:current}];
  if(future) views.push({id:"forecast",label:"JEPA +4",values:future},
    {id:"delta",label:"Change",values:delta});
  if(searched) views.push({id:"line",label:"Search +"+line.step,values:searched});
  const view=views.find(v=>v.id===selected) ?? views[0];
  const unit=named && featureLabels.get(index%192);
  const title=i=>featureTitle(i,named);
  const raw=(v,i)=> (v.id==="delta" && v.values[i]>0 ? "+" : "")+v.values[i].toFixed(4);
  function value(v) {
    if(!unit) return raw(v,index);
    const n=v.id==="delta" ? unit.decode(future[index])-unit.decode(current[index]) : unit.decode(v.values[index]);
    return (v.id==="delta" && n>0 ? "+" : "")+n.toFixed(unit.unit==="points"?1:2);
  }
  return <>
    <div className="fm-selection">
      <select aria-label="Inspect neuron" value={index} onChange={e=>inspect(Number(e.target.value))}>
        <NeuronOptions named={named}/>
      </select>
      <small>{unit ? (unit.unit==="points" ? "0–100" : unit.unit==="pair" ? "0–1" : unit.unit) : "Activation"}</small>
    </div>
    <div className={"fm-metrics"+(unit?" decoded":"")} role="group" aria-label="Feature map view">
      {views.map(v=><button type="button" key={v.id} aria-pressed={view===v} onClick={()=>select(v.id)}>
        {v.label}<b>{value(v)}</b>{unit && <small>{raw(v,index)}</small>}
      </button>)}
    </div>
    <div className="fm-body">
      <div className="fm-sides"><span>White</span><span>Black</span></div>
      <FeatureGrid {...{named,index,inspect}} change={view.id==="delta"}
        values={view.values} description={title(index)+" "+view.label+" "+raw(view,index)}/>
    </div>
    <div className="fm-legend">
      {named && <span>□ 12 named per side</span>}
      {view.id==="delta" ? <span><b>+ Increase</b> · <em>− Decrease</em></span> : <span>0 <i/> 1</span>}
    </div>
    <p className="fm-origin">
      {player.overlay ? "Optional analysis." : "Recomputed from match weights."}
      {future && (oracleChild ? " JEPA +4 starts after Oracle’s chosen move." :
        !player.overlay && player.side!==Number(fen.split(" ")[1]==="b") ?
        " JEPA +4 is analysis on the opponent’s turn." : " JEPA +4 predicts four plies ahead.")}
      {searched && " Search +"+line.step+" follows the recorded line."}
      {predictor && future===null && " Forecast unavailable."}
      {predictor && future===undefined && " Loading forecast…"}
    </p>
    <details onToggle={e=>showDetails(e.currentTarget.open)}>
      <summary>All 384 activations</summary>
      {details && <div className="fm-table" tabIndex={0}>
        <table><thead><tr><th>Neuron</th>{views.map(v=><th key={v.id}>{v.label}</th>)}</tr></thead>
          <tbody>{current.map((_,i)=><tr key={i} className={i===index?"active":""}>
            <th><button type="button" onClick={()=>inspect(i)}>#{i+1} {title(i)}</button></th>
            {views.map(v=><td key={v.id}>{raw(v,i)}</td>)}
          </tr>)}</tbody>
        </table>
      </div>}
    </details>
  </>;
}

export default function GameFeatures({entries,assets,fen,roots,lines}) {
  const [preferred,choose]=useState("");
  const models=entries.filter(p=>assets[p.model]?.width===192);
  const player=models.find(p=>playerName(p)===preferred) ?? models[0];
  if(!player)return null;
  const line=lines.find(l=>l.side===player.side && roots.some(r=>r.side===l.side && !r.previous));
  const oracleChild=roots.some(r=>r.previous && r.side===player.side &&
    r.report?.mode==="multioracle" && r.report.chosen?.move);
  return <FoldPanel title="384 neurons" className="game-features">
    {models.length===1 ? <strong>{playerName(player)}</strong> :
      <select aria-label="Neuron model" value={playerName(player)} onChange={e=>choose(e.target.value)}>
        {models.map(p=><option key={playerName(p)}>{playerName(p)}</option>)}
      </select>}
    <Inspector {...{player,fen,line,oracleChild}} weights={assets[player.model]}/>
  </FoldPanel>;
}
