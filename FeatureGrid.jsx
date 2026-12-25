import React, { useState } from "react";
import { featureLabels } from "./dozen";
import "./engine-diagram.css";

export const compactNeuronId = i => (i % 12 + 1) + (i < 12 ? "W" : "B");

// A labeled dashboard map has nine rows of 20 and one larger row of 12
// per perspective. The other maps have eight equal rows of 24.
function vertical(index, direction, grouped) {
  if (!grouped) return index+24*direction;
  const start=index<192 ? 0 : 192, slot=index-start;
  if(slot>=180) {
    const col=Math.floor((slot-180+0.5)*20/12);
    return direction<0 ? start+160+col : start+192+col;
  }
  const namedCol=Math.floor((slot%20+0.5)*12/20);
  if(slot<20 && direction<0) return start-12+namedCol;
  if(slot>=160 && direction>0) return start+180+namedCol;
  return index+direction*20;
}

export default function FeatureGrid({values,named,change,index,inspect,description,pin,pinned,describe}) {
  const width=values.length/2, compact=width===12;
  const [hover,setHover]=useState(null);
  function move(e) {
    if(pin && (e.key===" " || e.key==="Enter" || (e.key==="Escape" && pinned))){
      e.preventDefault();
      pin(index);
      setHover(null);
      return;
    }
    const next={ArrowLeft:index-1,ArrowRight:index+1,ArrowUp:compact ? index-6 : vertical(index,-1,named),ArrowDown:compact ? index+6 : vertical(index,1,named),
      PageUp:index-width,PageDown:index+width,Home:0,End:values.length-1}[e.key];
    if(next!==undefined){
      e.preventDefault();
      setHover(null);
      const target=Math.max(0,Math.min(values.length-1,next));
      if(target!==index) (pinned ? pin : inspect)(target);
    }
  }
  function preview(e,i) {
    if(e.pointerType==="touch")return;
    if(!pinned){
      if(index!==i) inspect(i);
    } else if(hover?.i!==i){
      const cell=e.currentTarget;
      setHover({i,x:cell.offsetLeft+cell.offsetWidth/2,y:cell.offsetTop});
    }
  }
  return <div className="fm-body">
    <div className="fm-sides"><span>White</span><span>Black</span></div>
    <div className={"ed-map"+(compact?" compact-map":named?" grouped":"")} role="slider" aria-label="Inspect a feature" tabIndex={0}
      onPointerLeave={()=>setHover(null)}
      aria-valuenow={index+1} aria-valuemin={1} aria-valuemax={values.length}
      aria-valuetext={description+(pinned?", pinned":"")} onKeyDown={move}>
      {values.map((v,i)=>{
        const tint = v<0 ? "169,146,255" : "246,193,116";
        const opacity = .06 + .94 * Math.min(1,Math.sqrt(Math.abs(v) * (change ? 5 : 1)));
        return <i key={i} data-neuron={i+1} className={(named && (compact || featureLabels.has(i%width))?"named ":"")+(i===index?"selected":"")}
          style={{backgroundColor:"rgba("+tint+","+opacity+")"}} aria-hidden="true"
          onPointerMove={e=>preview(e,i)} onClick={()=>{setHover(null);(pin ?? inspect)(i)}}>{compact && <span>{compactNeuronId(i)}</span>}</i>;
      })}
      {pinned && hover && hover.i!==index && <span className="fm-tip" role="tooltip"
        style={{left:"clamp(100px, "+hover.x+"px, 100% - 100px)",top:hover.y}}>
        {describe(hover.i)}
      </span>}
    </div>
  </div>;
}
