import React, { useState } from "react";
import { SlidersHorizontal } from "lucide-react";
import { usePreference } from "./ArenaPanels";

export function useAnalysisControls(names, trusted, gameKey) {
  const [net,setNet] = usePreference("jepafish.netValues",false);
  const [forecast,setForecast] = usePreference("jepafish.forecast",false);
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
  const visible = names.map(name=>
    hasFish && name==="JEPAfish" && !fish || hasBenchmark && name==="NNUE Benchmark" && !benchmark ? null : name
  );
  return {visible,net,setNet,fish,benchmark,hasFish,hasBenchmark,set,forecast,setForecast};
}

export default function AnalysisControls({controls}) {
  const {net,setNet,fish,benchmark,hasFish,hasBenchmark,set,forecast,setForecast} = controls;
  return <div className="pe-options dashboard-options" role="group" aria-label="Analysis display">
    <span className="dashboard-caption"><SlidersHorizontal size={16}/>Analysis</span>
    {[
      ["Show Net Values",net,setNet,"White minus Black"],
      ["Show JEPAfish",fish,v=>set("fish",v),hasFish?"Game participant":"Optional static evaluation"],
      ["Show NNUE Benchmark",benchmark,v=>set("benchmark",v),hasBenchmark?"Game participant":"Optional static evaluation"],
      ...(fish ? [["Show JEPAfish forecast",forecast,setForecast,"Predict the score and concepts four half-moves ahead"]] : []),
    ].map(([label,value,change,help])=><button key={label} type="button" role="switch" title={help}
        aria-checked={value} onClick={()=>change(!value)}><i aria-hidden="true"/><span>{label}</span></button>)}
    <span className="analysis-help">{net ? "Net values · White − Black" : "Values by side · White / Black"}</span>
  </div>;
}
