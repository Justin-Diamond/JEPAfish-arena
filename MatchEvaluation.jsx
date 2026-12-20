import React, { useEffect, useMemo, useState } from "react";
import { FoldPanel } from "./ArenaPanels";
import ConceptComparison, { ConceptGrid } from "./ConceptComparison";
import SearchForecast, { distance } from "./SearchForecast";
import GameFeatures from "./GameFeatures";
import RuleHeatmap from "./RuleHeatmap";
import { ruleScore } from "./rule-score";
import { matchPlayer, recordedRoot, reportConcepts, staticReading } from "./match-view";
import { loadMatchWeights, readMatchWeights, loadForecastWeights, readForecast } from "./match-weights";
import { principalFrames } from "./preview";
import "./match-evaluation.css";

const format = cp => !Number.isFinite(cp) ? "—" : (cp>0?"+":"")+(cp/100).toFixed(2);

function useAssets(players) {
  const [assets,setAssets] = useState({});
  const keys = [...new Set(players.map(p=>p.model).filter(Boolean))].sort().join(",");
  useEffect(()=>{
    let active=true;
    for(const key of keys.split(",").filter(Boolean)) {
      loadMatchWeights(key).catch(()=>null).then(result=>{
        if(active) setAssets(a=>({...a,[key]:result}));
      });
    }
    return ()=>{active=false};
  },[keys]);
  return assets;
}

function conceptPair(a,b) {
  return a?.map((row,k)=>({...row,benchmark:b?.[k]?.fish}));
}

function useForecast(enabled,fen,weights) {
  const [predictor,setPredictor]=useState();
  useEffect(()=>{
    if (!enabled) return;
    let active=true;
    loadForecastWeights().then(p=>{if(active)setPredictor(p)})
      .catch(()=>{if(active)setPredictor(null)});
    return ()=>{active=false};
  },[enabled]);
  const result=useMemo(()=>enabled ? readForecast(fen,weights,predictor) : null,[enabled,fen,weights,predictor]);
  return {result,unavailable:weights===null || predictor===null};
}

function Concepts({ entries, net, step, projecting, forecast }) {
  const [a,b]=[...entries].sort((x,y)=> (projecting && x.regular!==y.regular)
    ? Number(y.regular)-Number(x.regular) : y.channels.length-x.channels.length);
  if(!a)return null;
  const current=conceptPair(a.channels,b?.channels);
  const line=projecting ? (a.regular && forecast?.concepts) : conceptPair(a.future?.concepts,b?.future?.concepts);
  const props={compare:!!b, net, showLine:!!line, ahead:distance(projecting ? 4 : step),
    futureLabel:projecting ? "JEPAfish forecast" : undefined, forecastOnly:projecting,
    playerLabel:a.name,comparisonLabel:b?.name};
  return <div className="match-concepts">
    <ConceptGrid {...props} current={current.slice(0,4)} line={line ? line.slice(0,4) : null}/>
    {current.length===12 && <ConceptComparison {...props} compare={b?.channels.length===12} current={current} line={line}/>}
  </div>;
}

function EngineScore({entry}) {
  const {name,blend,overlay,recorded,blind,model,side,missing}=entry;
  const source=overlay ? "Optional analysis" : recorded ? "Recorded" :
    model && blend ? "Recalculated with match weights" : model ? (missing ? "Weights unavailable" : "Loading weights…") : entry.rulesOnly ? "Classical evaluation" : "No score recorded at this ply";
  return <div className="match-static">
    <div className="match-score-head">
      <strong>{overlay ? "Analysis" : side===0?"White":"Black"} · {name}</strong>
      <small>{source}{blind && " · No concept labels"}</small>
    </div>
    <b className="engine-value">{format(blend?.[2])}</b>
  </div>
}

function CandidateScores({players, visible, roots, net}) {
  const reports=roots.filter(({side,report})=>visible[side] && report?.chosen &&
    ["greedy","oracle","multioracle"].includes(report.mode));
  const [selected,select]=useState({});
  if(!reports.length)return null;
  return <FoldPanel title="How the move was scored" className="choice-scores"
    extra={<small>One ply · No replies searched</small>}>
    {reports.map(({side,report:r,previous})=>{
      const chosen=r.chosen;
      const predictions=chosen.forecastCps ?? (Number.isFinite(chosen.forecastCp)?[chosen.forecastCp]:[]);
      const horizons=r.horizons ?? [r.horizon];
      const k=selected[side] ?? 0;
      const forecast=reportConcepts(chosen.forecasts?.[k] ?? chosen.forecast);
      const now=reportConcepts(chosen.current);
      return <div className="choice-summary" key={side}>
        <div className="choice-name">
          <strong>{players[side].name} · {r.pv}</strong>
          <small>{previous?"Previous decision":"This decision"} · {r.candidates} legal moves</small>
        </div>
        <div className="choice-score">Move evaluation <b>{format(chosen.blendedCp)}</b></div>
        {predictions.length>0 && <div className="choice-projection">
          <p>Forecasts from the board after {r.pv}</p>
          <div className="choice-horizons">
          {predictions.map((cp,j)=><button type="button" onClick={()=>select({...selected,[side]:j})}
            aria-pressed={j===k} key={horizons[j]}>+{horizons[j]} ply<b>{format(cp)}</b></button>)}
          </div>
          {forecast && now && <details>
            <summary>Concepts after the move and at +{horizons[k]} plies</summary>
            <ConceptGrid {...{current:now,line:forecast,net}} playerLabel="After move"
              futureLabel="Prediction" showLine ahead={distance(horizons[k])}/>
          </details>}
        </div>}
      </div>
    })}
  </FoldPanel>
}

// Replay only the lines the players actually supplied. A move by one side
// can leave a usable continuation of the other player's previous search.
export function MatchPanels({fen, players, roots, flip, controls, gameOver=false}) {
  const [cursors, setCursors] = useState({});
  const [preferred, prefer] = useState(null);
  const {visible,fish,benchmark,hasFish,hasBenchmark,net}=controls;
  const participants=players.map((p,side)=>({...p,side})).filter(p=>visible[p.side]);
  const models=participants.filter(p=>p.rules || p.neuralOnly);
  const overlays=[];
  if(fish && !hasFish)overlays.push({...matchPlayer("JEPAfish",true),overlay:true});
  if(benchmark && !hasBenchmark)overlays.push({...matchPlayer("Classic Benchmark NNUE",true),overlay:true});
  const enabled=[...models,...overlays];
  const assets=useAssets(enabled);
  const projecting=!!(controls.forecast && !gameOver && enabled.some(p=>p.regular));
  const {result:forecast,unavailable}=useForecast(projecting,fen,assets.fish);
  const score=useMemo(()=>enabled.length?ruleScore(fen):null,[fen,enabled.length]);
  const lines=roots.filter(r=>visible[r.side] && r.frames?.length>1 && !gameOver).map(root=>{
    const {side,report,frames}=root;
    const id=fen+" / "+side+" / "+report?.pv;
    const step=frames[cursors[id]] ? cursors[id] : frames.length-1;
    return {frames,step,position:frames[step].fen,side,depth:report?.depth,nodes:report?.nodes,
      choose:next=>{prefer({fen,side});setCursors(prev=>({...prev,[id]:next}))},ply:report?.ply};
  });
  const focus=lines.find(l=>l.side===(preferred?.fen===fen ? preferred.side : Number(fen.split(" ")[1]==="b"))) ?? lines[0];
  const entries=enabled.map(p=>{
    const stored=roots.find(r=>r.side===p.side && !r.previous)?.report;
    if(p.rulesOnly){
      const cp=stored?.rulesCp ?? score.total;
      return {...p, recorded:Number.isFinite(stored?.rulesCp),blend:[null,cp,cp]};
    }
    const reading=readMatchWeights(fen,assets[p.model]);
    const recorded=!!staticReading(p,stored);
    const current=staticReading(p,stored,reading);
    const channels=p.blind?null:reading?.concepts || reportConcepts(stored?.current);
    return {...p,recorded,blend:current,channels,missing:assets[p.model]===null,forecast:p.classic && reportConcepts(stored?.forecast),
      horizon:stored?.horizon,future:focus?readMatchWeights(focus.position,assets[p.model]):null};
  });
  const named=entries.filter(r=>r.channels);
  return <>
    {entries.length>0 && <FoldPanel title="Position evaluation" className="position-eval match-evaluation"
      extra={<small>Pawns · Positive favors White</small>}>
      <div className="static-list">{entries.map(entry=><EngineScore key={entry.side ?? entry.raw} entry={entry}/>)}</div>
      {projecting && <div className="match-static forecast-score">
        <div className="match-score-head">
          <strong>JEPAfish forecast · +4 plies</strong>
          <small>{unavailable ? "Forecast unavailable" : !forecast ? "Loading forecast…" :
            "JEPAfish’s evaluator estimates the score from this board without searching any moves."}</small>
        </div>
        <b className="engine-value">{format(forecast?.neuralCp)}</b>
      </div>}
      {named.filter(p=>p.classic).map(p=><div className="match-concepts" key={p.name}>
        <strong>{p.name} · recorded concepts</strong>
        <ConceptGrid current={p.channels} line={p.forecast} compare={false} playerLabel="Position"
          futureLabel="Forecast" net={net} showLine={!!p.forecast} ahead={distance(p.horizon)}/>
      </div>)}
      {named.some(p=>!p.classic) && <div className="pe-key match-concept-head">
        <strong>Learned concepts</strong>
        {projecting ? <small>4 plies · Two moves per side</small> : focus && (lines.length>1 ? <label>Line
          <select aria-label="Recorded line for concept comparison" value={focus.side}
            onChange={e=>prefer({fen,side:+e.target.value})}>
            {lines.map(l=><option key={l.side} value={l.side}>{players[l.side].name} · {distance(l.step)}</option>)}
          </select>
        </label> : <small>{players[focus.side].name}’s search line · {distance(focus.step)}</small>)}
        <span><b>White</b> {net ? "−" : "/"} <b>Black</b></span>
      </div>}
      {named.filter(p=>!p.classic).reduce((groups,item,i)=>{
        if(i%2===0)groups.push([]);
        groups.at(-1).push(item);
        return groups;
      },[]).map(group=><Concepts key={group[0].raw} entries={group} net={net} projecting={projecting} forecast={forecast}
        step={focus?.step}/>)}
    </FoldPanel>}
    <GameFeatures {...{fen,entries,roots,assets,lines}}/>
    <CandidateScores {...{players,visible,roots,net}}/>
    {lines.length>0 && <div className="recorded-lines">
      {lines.map(line=>{
        const scores=entries.flatMap(p=>{
          if(p.rulesOnly)return [{name:p.name,cp:ruleScore(line.position).total}];
          const score=staticReading(p,null,readMatchWeights(line.position,assets[p.model]));
          return score?[{name:p.name,cp:score[2],overlay:p.overlay}]:[];
        });
        return <SearchForecast key={line.side} recordedOnly playerName={players[line.side].name}
          rootLabel={["White","Black"][line.side]+" · ply "+line.ply} line={line} scores={scores} flip={flip}/>;
      })}
    </div>}
    {!!entries.length && <RuleHeatmap {...{fen,flip,score,entries,assets,net}}/>}
  </>;
}

export default function MatchEvaluation({g,i,flip,controls}) {
  const trusted=!!g.testId && !g.sample;
  const players=g.names.map(n=>matchPlayer(n,trusted));
  const roots=useMemo(()=>{
    const rows=[recordedRoot(g,i)];
    if(i){
      const prior=recordedRoot(g,i-1);
      if(prior.frames[1]?.fen===g.positions[i] ||
          (prior.report?.chosen?.move && prior.report.chosen.move===g.moves[i-1]?.lan))
        rows.push({...prior,previous:true,frames:prior.frames.slice(1)});
    }
    return rows.sort((a,b)=>a.side-b.side);
  },[g,i]);
  return <MatchPanels {...{players,roots,flip,controls}} fen={g.positions[i]}
    gameOver={i===g.moves.length && g.result!=="*"} />;
}

export function LiveEvaluation({fen, flip, controls, pending,played,gameOver,engines}) {
  const players=["w","b"].map(color=>{
    const engine=engines[color];
    return {...matchPlayer(engine?.raw ?? "You",true), name:engine?.name ?? "You"};
  });
  const roots=useMemo(()=>[pending,played].filter(Boolean).map(search=>({
    side:Number(search.side==="b"),previous:search===played,
    frames:principalFrames(fen,search,search===played),
    report:{...search.info,ply:search.ply-1},
  })).sort((a,b)=>a.side-b.side),[fen,pending,played]);
  return <MatchPanels {...{players,roots,flip,controls,fen,gameOver}}/>;
}
