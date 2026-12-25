import React, { useState } from "react";
import { SlidersHorizontal } from "lucide-react";
import { usePreference } from "./ArenaPanels";

export function useAnalysisControls(names, trusted, gameKey) {
  const [net,setNet] = usePreference("jepafish.netValues",false);
  const [forecast,setForecast] = usePreference("jepafish.forecast",true);
  const [values,setValues] = useState({});
  const hasFish = trusted && names.includes("JEPAfish");
  const hasBenchmark = trusted && names.includes("NNUE Benchmark");
  // Reset optional model overlays for a different pairing. An imported PGN
  // never authorizes a checkpoint just because a player's name is familiar.
  const key = JSON.stringify([gameKey,...names]);
  const enabled = values.key===key ? values : {};
  const fish = enabled.fish ?? hasFish;
  const benchmark = enabled.benchmark ?? hasBenchmark;
  const set = (field,value) => setValues({...enabled,key,[field]:value});
  const others=[];
  const visible = names.map((name,side)=>{
    if(!name)return null;
    if(hasFish && name==="JEPAfish")return fish ? name : null;
    if(hasBenchmark && name==="NNUE Benchmark")return benchmark ? name : null;
    const field="player"+side, active=enabled[field] ?? true;
    const label=names[0]===names[1] ? (side===0?"White":"Black")+" · "+name : name;
    others.push(["Show "+label,active,v=>set(field,v),
      (hasFish ? "Opponent · " : "")+(side===0?"White":"Black")]);
    return active ? name : null;
  });
  const canForecast = fish || (trusted && visible.some(n=>n==="JEPAminnow" || n==="JEPAguppy"));
  return {canForecast,visible,others,net,setNet,fish,benchmark,hasFish,hasBenchmark,set,forecast,setForecast};
}

export default function AnalysisControls({controls,children}) {
  const {net,setNet,fish,benchmark,hasFish,hasBenchmark,set,forecast,setForecast,others} = controls;
  return <div className="pe-options dashboard-options" role="group" aria-label="Analysis display">
    <span className="dashboard-caption"><SlidersHorizontal size={16}/>Analysis</span>
    {[
      ["Show JEPAfish",fish,v=>set("fish",v),hasFish?"Game participant":"Optional static evaluation"],
      ...others,
      ["Show NNUE Benchmark",benchmark,v=>set("benchmark",v),hasBenchmark?"Game participant":"Optional static evaluation"],
      ["Show Net Values",net,setNet,"White minus Black"],
      ...(controls.canForecast ? [["Forecast +4",forecast,setForecast,"Analysis only. The training predictor forecasts features four half-moves ahead and never selects moves here."]] : []),
    ].map(([label,value,change,help])=><button key={label} type="button" role="switch" title={help}
        aria-checked={value} onClick={()=>change(!value)}><i aria-hidden="true"/><span>{label}</span></button>)}
    {children ?? <span className="analysis-help">{net ? "Net values · White − Black" : "Values by side · White / Black"}</span>}
  </div>;
}
