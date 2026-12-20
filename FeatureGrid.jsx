import React from "react";
import { featureLabels } from "./dozen";
import "./engine-diagram.css";

// Same orientation in the paper example and in replay. Both perspectives
// occupy eight rows, even on Black's turn or when the chessboard is flipped.
export default function FeatureGrid({values,named,change,index,inspect,description}) {
  function move(e) {
    const next={ArrowLeft:index-1,ArrowRight:index+1,ArrowUp:index-24,ArrowDown:index+24,
      PageUp:index-192,PageDown:index+192,Home:0,End:383}[e.key];
    if(next!==undefined){
      e.preventDefault();
      inspect(Math.max(0,Math.min(383,next)));
    }
  }
  return <div className="ed-map" role="slider" aria-label="Inspect a feature" tabIndex={0}
    aria-valuenow={index+1} aria-valuemin={1} aria-valuemax={384}
    aria-valuetext={description} onKeyDown={move}>
    {values.map((v,i)=>{
      const tint = v<0 ? "169,146,255" : "246,193,116";
      const opacity = .06 + .94 * Math.min(1,Math.sqrt(Math.abs(v) * (change ? 5 : 1)));
      return <i key={i} className={(named && featureLabels.has(i%192)?"named ":"")+(i===index?"selected":"")}
        style={{backgroundColor:"rgba("+tint+","+opacity+")"}} aria-hidden="true"
        onPointerMove={e=>{if(e.pointerType!=="touch" && index!==i)inspect(i)}} onClick={()=>inspect(i)}/>;
    })}
  </div>;
}
