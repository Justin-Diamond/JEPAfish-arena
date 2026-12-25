import React, { useState } from "react";
import { featureLabels } from "./dozen";
import "./engine-diagram.css";

// Display order only. Activations and callbacks always use checkpoint indices.
const namedSlots = [191,188,190,189,182,183,184,185,186,187,180,181];
const orders = new Map();
export function neuronOrder(width,named) {
  const key = named ? width : -width;
  if (!orders.has(key)) {
    const slots = Array.from({length:width},(_,i)=>i);
    const side = named ? [...namedSlots.map(i=>i+width-192), ...slots.slice(0,width-12)] : slots;
    orders.set(key,side.concat(side.map(i=>i+width)));
  }
  return orders.get(key);
}

export function neuronId(i,width,named) {
  return (1+neuronOrder(width,named).indexOf(i)%width)+(i<width ? "W" : "B");
}

// The named row precedes nine rows of 20 latent neurons per side.
function vertical(index, direction, grouped) {
  if (!grouped) return index+24*direction;
  const start=index<192 ? 0 : 192, slot=index-start;
  if(slot<12) {
    const col=Math.floor((slot+0.5)*20/12);
    return direction<0 ? start-20+col : start+12+col;
  }
  const namedCol=Math.floor(((slot-12)%20+0.5)*12/20);
  if(slot<32 && direction<0) return start+namedCol;
  if(slot>=172 && direction>0) return start+192+namedCol;
  return index+direction*20;
}

export default function FeatureGrid({values,named,change,index,inspect,description,pin,pinned,describe}) {
  const width=values.length/2, compact=width===12;
  const order=neuronOrder(width,named), position=order.indexOf(index);
  const [hover,setHover]=useState(null);
  function move(e) {
    if(pin && (e.key===" " || e.key==="Enter" || (e.key==="Escape" && pinned))){
      e.preventDefault();
      pin(index);
      setHover(null);
      return;
    }
    const next={ArrowLeft:position-1,ArrowRight:position+1,ArrowUp:compact ? position-6 : vertical(position,-1,named),ArrowDown:compact ? position+6 : vertical(position,1,named),
      PageUp:position-width,PageDown:position+width,Home:0,End:values.length-1}[e.key];
    if(next!==undefined){
      e.preventDefault();
      setHover(null);
      const target=order[Math.max(0,Math.min(values.length-1,next))];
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
      aria-valuenow={position+1} aria-valuemin={1} aria-valuemax={values.length}
      aria-valuetext={description+(pinned?", pinned":"")} onKeyDown={move}>
      {order.map(i=>{
        const v=values[i];
        const tint = v<0 ? "169,146,255" : "246,193,116";
        const opacity = .06 + .94 * Math.min(1,Math.sqrt(Math.abs(v) * (change ? 5 : 1)));
        return <i key={i} data-neuron={i+1} className={(named && (compact || featureLabels.has(i%width))?"named ":"")+(i===index?"selected":"")}
          style={{backgroundColor:"rgba("+tint+","+opacity+")"}} aria-hidden="true"
          onPointerMove={e=>preview(e,i)} onClick={()=>{setHover(null);(pin ?? inspect)(i)}}>{compact && <span>{neuronId(i,width,named)}</span>}</i>;
      })}
      {pinned && hover && hover.i!==index && <span className="fm-tip" role="tooltip"
        style={{left:"clamp(100px, "+hover.x+"px, 100% - 100px)",top:hover.y}}>
        {describe(hover.i)}
      </span>}
    </div>
  </div>;
}
