import React, { useEffect, useMemo, useState } from "react";
import { FoldPanel } from "./ArenaPanels";
import ConceptComparison, { ConceptGrid } from "./ConceptComparison";
import SearchForecast, { distance } from "./SearchForecast";
import { formatSearch } from "./search-score";
import ReviewLayout from "./ReviewLayout";
import GameFeatures from "./GameFeatures";
import RuleHeatmap from "./RuleHeatmap";
import { ruleScore } from "./rule-score";
import { liveRoots, matchPlayer, replayRoot, reportConcepts, staticReading } from "./match-view";
import { loadMatchWeights, readMatchWeights, loadForecastWeights, readForecast } from "./match-weights";
import { principalFrames } from "./preview";
import { DEFAULT_POSITION } from "chess.js";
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
  const line=conceptPair(a.future?.concepts,b?.future?.concepts);
  const props={compare:!!b, net, showLine:!!line, ahead:distance(step),
    prediction:projecting && a.regular ? forecast?.concepts : null,
    futureLabel:!b ? "Search" : undefined,
    playerLabel:a.name,comparisonLabel:b?.name};
  return <div className="match-concepts">
    <ConceptGrid {...props} current={current.slice(0,4)} line={line ? line.slice(0,4) : null}/>
    {current.length===12 && <ConceptComparison {...props} compare={b?.channels.length===12} current={current} line={line}/>}
  </div>;
}

function EngineScores({participants,entries,reports,ply,projecting,forecast,unavailable}) {
  const [help,showHelp]=useState(false);
  const explanation="JEPAfish’s evaluator estimates the future score without searching any moves.";
  // The timeline holds the last decision by each player. Only the board
  // column can use a newly computed score for a player who didn't move here.
  const rows=[...participants, ...entries.filter(e=>e.overlay)];
  const readings=rows.map(p=>{
    const entry=p.overlay ? p : entries.find(e=>e.side===p.side);
    const report=p.overlay ? null : reports?.[p.side];
    return {p,entry,report};
  });
  const hasBoard=readings.some(({entry})=>entry);
  const policy=readings.some(({report})=>["greedy","oracle","multioracle"].includes(report?.mode));
  return <div className="match-ratings">
    <div className="mr-row mr-head">
      <span>Engine</span>
      <span title="Latest score used in evaluation history">{policy ? "Last decision":"Last search"}</span>
      {hasBoard && <span title="Evaluation of the displayed board before searching replies">Board only</span>}
      {projecting && <button className="forecast-tip" type="button" title={explanation}
        aria-expanded={help} onClick={()=>showHelp(!help)}>JEPA +4 ⓘ</button>}
    </div>
    {readings.map(({p,entry,report})=>{
      const label=p.overlay ? "Analysis" : p.side===0 ? "White":"Black";
      const board=entry?.blend?.[2];
      const source=entry?.overlay ? "Optional analysis" : entry?.recorded ? "Recorded board score" :
        entry?.rulesOnly ? "Classical evaluation" : "Recomputed with match weights";
      return <div className="mr-row" key={p.side??p.raw}>
        <strong><small>{label}</small>{p.name}</strong>
        <span className="mr-search">{formatSearch(report)}
          {report?.ply!=null && <small>Ply {report.ply}</small>}
        </span>
        {hasBoard && <span className="mr-board" title={Number.isFinite(board)?source:"No board-only score available"}>
          {format(board)}
          {Number.isFinite(board) && <small>Ply {ply}</small>}
        </span>}
        {projecting && <span className="mr-future" title={p.regular?explanation:undefined}>
          {p.regular ? unavailable ? "N/A" : forecast ? format(forecast.neuralCp) : "…" : "—"}
        </span>}
      </div>;
    })}
    {projecting && help && <p className="mr-explain">{explanation}</p>}
  </div>
}

function CandidateScores({players, visible, roots, net, latest}) {
  const reports=roots.filter(({side,report})=>visible[side] && report?.chosen &&
    ["greedy","oracle","multioracle"].includes(report.mode));
  const [selected,select]=useState({});
  const policySide=players.findIndex((p,side)=>visible[side] && p.browserEngine?.id==="searchless");
  if(!reports.length && policySide<0)return null;
  // Keep the last completed choice visible between a browser policy's turns.
  // It is not a search continuation from the position now on the board.
  if(!reports.length && latest?.[policySide]?.chosen)
    reports.push({side:policySide,report:latest[policySide],previous:true});
  return <FoldPanel title="How the move was scored" className="choice-scores"
    extra={<small>One ply · No replies searched</small>}>
    {!reports.length && <p className="moves-empty">Waiting for {players[policySide].name} to choose a move</p>}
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

// Recorded lines take priority over fresh analysis. A move by one side
// can leave a usable continuation of the other player's previous search.
export function MatchPanels({variation,fen, players, roots, flip, controls, reports, review, steps, gameOver=false}) {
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
    const {side,frames,analysis}=root;
    const report=analysis ?? root.report;
    const id=fen+" / "+side+" / "+report?.pv;
    const step=frames[cursors[id]] ? cursors[id] : frames.length-1;
    return {frames,step,recomputed:analysis?.matched ? "matched" : analysis?.saved ? "saved" : analysis ? "browser" : null,position:frames[step].fen,side,depth:report?.depth,nodes:report?.nodes,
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
  const [,turn,,,,move]=fen.split(" ");
  const ply=(Number(move)-1)*2+Number(turn==="b");
  const position=(participants.length>0 || entries.length>0) &&
    <FoldPanel title={variation ? "Variation evaluation" : "Position evaluation"} className="position-eval match-evaluation"
      extra={<small>Pawns · White’s view</small>}>
      {variation && <div className="variation-score" role="status">JEPAfish · {variation.end || (variation.error ? "Analysis unavailable" :
        variation.report ? "Depth "+variation.report.depth : "Analyzing…")} <b>{formatSearch(variation.report)}</b></div>}
      <EngineScores {...{participants,entries,reports,ply,projecting,forecast,unavailable}}/>
    </FoldPanel>;
  const concepts=named.length>0 && <FoldPanel title="Concepts" className="concept-panel match-evaluation"
    extra={<small>{net ? "White − Black" : "White / Black"}</small>}>
      {named.filter(p=>p.classic).map(p=><div className="match-concepts" key={p.name}>
        <strong>{p.name} · recorded concepts</strong>
        <ConceptGrid current={p.channels} line={p.forecast} compare={false} playerLabel="Position"
          futureLabel="Forecast" net={net} showLine={!!p.forecast} ahead={distance(p.horizon)}/>
      </div>)}
      {named.some(p=>!p.classic) && <div className="pe-key match-concept-head">
        {focus && (lines.length>1 ? <label>Line
          <select aria-label="Search line for concept comparison" value={focus.side}
            onChange={e=>prefer({fen,side:+e.target.value})}>
            {lines.map(l=><option key={l.side} value={l.side}>{players[l.side].name} · {distance(l.step)}</option>)}
          </select>
        </label> : <small>{players[focus.side].name}’s search line · {distance(focus.step)}</small>)}
      </div>}
      {named.filter(p=>!p.classic).reduce((groups,item,i)=>{
        if(i%2===0)groups.push([]);
        groups.at(-1).push(item);
        return groups;
      },[]).map(group=><Concepts key={group[0].raw} entries={group} net={net} projecting={projecting} forecast={forecast}
        step={focus?.step}/>)}
    </FoldPanel>;
  const neurons=<GameFeatures {...{fen,entries,roots,assets,lines}}
    forecastEnabled={controls.forecast && !gameOver}/>;
  const choices=<CandidateScores {...{players,visible,roots,net}} latest={reports}/>;
  const heatmap=!!entries.length && <RuleHeatmap {...{fen,flip,score,entries,assets,net}}/>;
  // Live games reserve a slot for each engine that searches replies, even
  // before its first move. Never substitute a past line on an unrelated board.
  const previews={};
  for(const {side,name,browserEngine} of participants) {
    const line=lines.find(l=>l.side===side);
    const color=side===0 ? "White" : "Black";
    if(!line) {
      if(browserEngine?.timed && !gameOver)
        previews["line"+side]=<SearchForecast recordedOnly playerName={name} rootLabel={color}
          empty={ply ? "No line for this position" : "Waiting for the first search"}/>;
      continue;
    }
    const scores=entries.flatMap(p=>{
      if(p.rulesOnly)return [{name:p.name,cp:ruleScore(line.position).total}];
      const score=staticReading(p,null,readMatchWeights(line.position,assets[p.model]));
      return score?[{name:p.name,cp:score[2],overlay:p.overlay}]:[];
    });
    previews["line"+side]=<SearchForecast recordedOnly playerName={name}
      rootLabel={color+" · ply "+line.ply} line={line} scores={scores} flip={flip}/>;
  }
  return <ReviewLayout controls={controls} steps={steps} panels={{
    ...review, position, concepts, heatmap, neurons, choices, ...previews,
  }}/>;
}

// These archives retained scores but no PV. Search from the viewed board
// with only its past moves, never the continuation or the challenge variation.
const replayCache=new Map();
function useReplaySearch(g,i,model,enabled) {
  const fen=g.positions[i];
  const moves=useMemo(()=>g.positions[0]===DEFAULT_POSITION
    ? g.moves.slice(0,i).map(m=>m.lan).join(" ") : "",[g,i]);
  const key=enabled && (model==="guppy" || model==="minnow") ? [model,fen,moves].join("|") : null;
  const [result,setResult]=useState(null);
  const cached=key && replayCache.get(key);
  useEffect(()=>{
    if(!key || cached) return;
    let worker;
    const timer=setTimeout(()=>{
      worker=new Worker(import.meta.env.BASE_URL+"engine/worker.js?model="+model);
      worker.onerror=()=>worker.terminate();
      worker.onmessage=({data})=>{
        if(data.type==="ready") {
          worker.postMessage({type:"go",id:1,fen,moves:moves ? moves.split(" ") : [],nodes:60000});
          return;
        }
        worker.terminate();
        if(data.type!=="bestmove") return;
        const frames=principalFrames(fen,{...data,before:fen});
        if(frames.length<2) return;
        const ply=2*(Number(fen.split(" ")[5])-1)+Number(fen.split(" ")[1]==="b");
        const entry={key,frames,analysis:{...data.info,ply}};
        if(replayCache.size>=256) replayCache.delete(replayCache.keys().next().value);
        replayCache.set(key,entry);
        setResult(entry);
      };
    },100);
    return ()=>{clearTimeout(timer);worker?.terminate()};
  },[key,cached,model,fen,moves]);
  return cached || (result?.key===key ? result : null);
}

export default function MatchEvaluation({variation,g,i,flip,controls,reports,review,steps}) {
  const trusted=!!g.testId && !g.sample;
  const players=g.names.map(n=>matchPlayer(n,trusted));
  const roots=useMemo(()=>{
    const rows=[replayRoot(g,i)];
    if(i){
      const prior=replayRoot(g,i-1);
      if(prior.frames[1]?.fen===g.positions[i] ||
          (prior.report?.chosen?.move && prior.report.chosen.move===g.moves[i-1]?.lan))
        rows.push({...prior,previous:true,frames:prior.frames.slice(1)});
    }
    return rows.sort((a,b)=>a.side-b.side);
  },[g,i]);
  const gameOver=!variation && i===g.moves.length && g.result!=="*";
  const needsLine=side=>trusted && !variation && !gameOver && controls.visible[side] &&
    !roots.some(r=>r.side===side && r.frames.length>1);
  const white=useReplaySearch(g,i,players[0]?.model,needsLine(0));
  const black=useReplaySearch(g,i,players[1]?.model,needsLine(1));
  const combined=roots.slice();
  [white,black].forEach((entry,side)=>{
    if(!entry || !needsLine(side)) return;
    const at=combined.findIndex(r=>r.side===side);
    if(at===-1) combined.push({...entry,side,previous:true});
    else combined[at]={...combined[at],...entry};
  });
  return <MatchPanels {...{players,flip,controls,reports,review,steps,gameOver}} variation={variation}
    roots={variation?[]:combined} fen={variation?.board.fen() || g.positions[i]} />;
}

export function LiveEvaluation({fen, flip, controls, reports, current,played,gameOver,engines,review,steps}) {
  const players=["w","b"].map(color=>{
    const engine=engines[color];
    return {...matchPlayer(engine?.raw ?? "You",true), name:engine?.name ?? "You", browserEngine:engine};
  });
  const roots=useMemo(()=>liveRoots(fen,current,played),[fen,current,played]);
  return <MatchPanels {...{players,roots,flip,controls,reports,fen,gameOver,review,steps}}/>;
}
