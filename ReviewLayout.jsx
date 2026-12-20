import React, {useEffect, useLayoutEffect, useRef, useState} from "react";
import {createPortal} from "react-dom";
import {ChessKnight, ChevronDown, GripVertical, RotateCcw, SlidersHorizontal} from "lucide-react";
import AnalysisControls from "./AnalysisControls";
import {MobileMoves} from "./ReplayBar";
import {columnNames, panelNames, fitWidths, jumpTargets, movePanel, resizeColumns, restoreLayout, togglePanel} from "./review-layout";

const narrowScreen="(max-width: 1019px)";
const storageKey=compact=>"jepafish.review."+(compact?"stack":"desktop")+".v1";
const load=compact=>{
  let saved;
  try { saved=JSON.parse(localStorage.getItem(storageKey(compact))); } catch {}
  return restoreLayout(saved,compact);
};
const visibleSlots=col=>[...col.children].filter(n=>n.offsetHeight);

function useAvailablePanels(slots,watch) {
  const [available,setAvailable]=useState([]);
  useLayoutEffect(()=>{
    if(!watch)return;
    // A component may render nothing until a model or a search line arrives.
    // Count content alongside each handle, including panels the user hid.
    const update=()=>setAvailable(Object.keys(slots).filter(key=>slots[key].childElementCount>1));
    const observer=new MutationObserver(update);
    for(const slot of Object.values(slots)) observer.observe(slot,{childList:true});
    update();
    return ()=>observer.disconnect();
  },[watch,slots]);
  return available;
}

function PanelPicker({slots,hidden,onChange}) {
  const [open,setOpen]=useState(false);
  const available=useAvailablePanels(slots,open);
  const picker=useRef(null), trigger=useRef(null);
  const id=React.useId();
  useLayoutEffect(()=>{
    if(!open)return;
    const outside=e=>{if(!picker.current.contains(e.target))setOpen(false)};
    const escape=e=>{
      if(e.key==="Escape"){
        setOpen(false);
        trigger.current.focus();
      }
    };
    document.addEventListener("pointerdown",outside);
    document.addEventListener("focusin",outside);
    document.addEventListener("keydown",escape);
    return ()=>{
      document.removeEventListener("pointerdown",outside);
      document.removeEventListener("focusin",outside);
      document.removeEventListener("keydown",escape);
    };
  },[open]);
  return <div className="panel-picker" ref={picker}>
    <button type="button" ref={trigger} aria-expanded={open} aria-controls={open?id:undefined}
      title="Show or hide panels" onClick={()=>setOpen(!open)}>
      Panels <ChevronDown size={14} aria-hidden="true"/>
    </button>
    {open && <div className="panel-switches" role="group" id={id} aria-label="Panel visibility">
      {available.filter(key=>key!=="board").map(key=><button type="button" key={key} role="switch" aria-checked={!hidden.includes(key)}
        onClick={()=>onChange(togglePanel(hidden,key))}>
        <i aria-hidden="true"/>{panelNames[key]}
      </button>)}
      <button type="button" className="show-panels" disabled={!hidden.length} onClick={()=>onChange([])}>
        Show all panels
      </button>
    </div>}
  </div>;
}

function ReviewJumps({slots,hidden,order,settings}) {
  const available=useAvailablePanels(slots,true);
  const {primary,more}=jumpTargets(order,available,hidden);
  const bar=useRef(null), destination=useRef(null);
  const [active,setActive]=useState(null);
  useLayoutEffect(()=>{
    let frame, anchor;
    function measure(){
      frame=0;
      // A short panel at the end may never reach the top. Keep its shortcut
      // selected until the visitor scrolls away from the jump destination.
      const atEnd=window.scrollY>0 && window.scrollY+window.innerHeight>=document.documentElement.scrollHeight-1;
      const chosen=destination.current;
      if(atEnd && chosen && chosen.y===window.scrollY && slots[chosen.id].offsetHeight)return;
      destination.current=null;
      const marker=bar.current.getBoundingClientRect().bottom+24;
      let current=null;
      for(const id of order){
        const rect=slots[id].getBoundingClientRect();
        if(!rect.height)continue;
        current=id;
        if(!atEnd && rect.bottom>marker)break;
      }
      const stickyTop=parseFloat(getComputedStyle(bar.current).top) || 0;
      anchor=current && !atEnd && bar.current.getBoundingClientRect().top<=stickyTop+1
        ? {node:slots[current],y:window.scrollY,top:slots[current].offsetTop}
        : null;
      setActive(current);
    }
    function schedule(){
      if(!frame)frame=requestAnimationFrame(measure);
    }
    // Live search lines can expand by a full board when a result arrives.
    // Keep the panel being read still, without interfering with user scrolls.
    const resize=new ResizeObserver(()=>{
      if(anchor && anchor.y===window.scrollY && anchor.node.offsetHeight){
        const change=anchor.node.offsetTop-anchor.top;
        if(change && !bar.current.parentElement.hasAttribute("data-moving")){
          window.scrollBy(0,change);
          anchor=null;
        }
      }
      schedule();
    });
    for(const slot of Object.values(slots))resize.observe(slot);
    resize.observe(settings.current);
    window.addEventListener("scroll",schedule,{passive:true});
    window.addEventListener("resize",schedule);
    schedule();
    return ()=>{
      cancelAnimationFrame(frame);
      resize.disconnect();
      window.removeEventListener("scroll",schedule);
      window.removeEventListener("resize",schedule);
    };
  },[order,slots,settings]);
  // Announce the destination and let Tab continue inside the selected panel.
  useLayoutEffect(()=>{
    for(const [id,slot] of Object.entries(slots)){
      slot.tabIndex=-1;
      slot.setAttribute("role","group");
      slot.setAttribute("aria-label",panelNames[id]);
    }
    return ()=>{
      for(const slot of Object.values(slots)){
        slot.removeAttribute("tabindex");
        slot.removeAttribute("role");
        slot.removeAttribute("aria-label");
      }
    };
  },[slots]);
  function jump(id){
    if(id==="settings")settings.current.open=true;
    const target=id==="settings" ? settings.current.querySelector("summary") : slots[id];
    if(!target?.offsetHeight)return;
    target.focus({preventScroll:true});
    target.scrollIntoView({block:"start"});
    if(slots[id]){
      destination.current={id,y:window.scrollY};
      setActive(id);
    }
  }
  return <nav className="review-jumps" aria-label="Jump to a panel" ref={bar}>
    {primary.map(id=>
      <button key={id} type="button" onClick={()=>jump(id)} title={panelNames[id]}
        aria-current={active===id?"location":undefined}>
        {id==="board" && <ChessKnight size={17} aria-hidden="true"/>}
        {id==="position" ? "Eval" : panelNames[id]}
      </button>)}
    <label>
      More <ChevronDown size={14} aria-hidden="true"/>
      <select aria-label="More panels" value="" onChange={e=>jump(e.target.value)}
        aria-current={more.includes(active)?"location":undefined}>
        <option value="" disabled>Jump to…</option>
        <option value="settings">Analysis &amp; layout</option>
        {more.map(id=>
          <option key={id} value={id}>{panelNames[id]}</option>)}
      </select>
    </label>
  </nav>;
}

export default function ReviewLayout({controls,panels,steps}) {
  const root=useRef(null), columns=useRef([]), action=useRef(null);
  const settings=useRef(null);
  const [compact,setCompact]=useState(()=>matchMedia(narrowScreen).matches);
  const [layouts,setLayouts]=useState(()=>({true:load(true),false:load(false)}));
  const layout=layouts[compact];
  const {columns:order,widths,hidden}=layout;
  const [menu,setMenu]=useState(null);
  const [upward,setUpward]=useState(false);
  const [space,setSpace]=useState(window.innerWidth-64);
  const [drag,setDrag]=useState(null);
  const actual=fitWidths(widths,space);
  // Each portal keeps its own component state, including pinned neurons,
  // when its host moves to a different parent column.
  const [slots]=useState(()=>Object.fromEntries(Object.keys(panelNames).map(id=>{
    const el=document.createElement("div");
    el.className="review-slot";
    el.dataset.panel=id;
    return [id,el];
  })));
  useLayoutEffect(()=>{
    // Keep the panel mounted, including pinned neurons and line selections.
    for(const [id,slot] of Object.entries(slots))slot.hidden=hidden.includes(id);
  },[slots,hidden]);
  useLayoutEffect(()=>{
    order.forEach((list,c)=>{
      const col=columns.current[c];
      list.forEach((id,i)=>{
        if(col.children[i]!==slots[id]) col.insertBefore(slots[id],col.children[i]??null);
      });
    });
  },[order,slots]);
  useLayoutEffect(()=>{
    const grid=root.current, media=matchMedia(narrowScreen);
    function measure(){
      setCompact(media.matches);
      setSpace(Math.max(1,grid.clientWidth-28));
      grid.style.setProperty("--review-top",grid.offsetTop+"px");
    }
    const resize=new ResizeObserver(measure);
    for(const el of grid.parentElement.children)resize.observe(el);
    resize.observe(document.querySelector(".site-nav-band"));
    window.addEventListener("resize",measure);
    measure();
    return ()=>{resize.disconnect();window.removeEventListener("resize",measure)};
  },[]);
  useEffect(()=>{
    const outside=e=>{if(!e.target.closest(".panel-options"))setMenu(null)};
    function cancel(e) {
      if(e.key==="Escape"){
        setMenu(null);
        setDrag(null);
        action.current=null;
      }
    }
    document.addEventListener("pointerdown",outside);
    document.addEventListener("keydown",cancel);
    return ()=>{
      document.removeEventListener("pointerdown",outside);
      document.removeEventListener("keydown",cancel);
    };
  },[]);
  function save(changes) {
    const next={...layout,...changes};
    setLayouts(prev=>({...prev,[compact]:next}));
    try {localStorage.setItem(storageKey(compact),JSON.stringify(next))} catch {}
    setMenu(null);
  }
  function place(id,col,before) {
    save({columns:movePanel(order,id,col,before)});
    requestAnimationFrame(()=>{
      const panel=slots[id], column=panel.parentElement;
      if(!panel.isConnected)return;
      if(compact)panel.scrollIntoView({block:"start"});
      else {
        const box=column.getBoundingClientRect(), rect=panel.getBoundingClientRect();
        if(rect.top<box.top || rect.bottom>box.bottom)
          column.scrollTop+=rect.top-box.top;
      }
      slots[id].querySelector(".panel-handle")?.focus({preventScroll:true});
    });
  }
  function start(e,fields) {
    if(e.button!==0 || !e.isPrimary)return;
    e.preventDefault();
    e.currentTarget.setPointerCapture(e.pointerId);
    action.current={...fields,x:e.clientX,y:e.clientY,initial:actual,pointer:e.pointerId};
  }
  function toggleMenu(id){
    const button=slots[id].querySelector(".panel-handle").getBoundingClientRect();
    const parent=slots[id].parentElement.getBoundingClientRect();
    setUpward(Math.min(innerHeight,parent.bottom)-button.bottom<190 && button.top-Math.max(0,parent.top)>190);
    setMenu(menu===id?null:id);
  }
  function locate(x,y,id) {
    const col=columns.current.findIndex(el=>{
      if(!el)return false;
      const r=el.getBoundingClientRect();
      return x>=r.left-7 && x<=r.right+7 && y>=r.top-15 && y<=r.bottom+15;
    });
    if(col<0)return {x,y,id,col};
    const el=columns.current[col];
    const items=visibleSlots(el).filter(s=>s!==slots[id]);
    const target=items.find(s=>{
      const r=s.getBoundingClientRect();
      return y<r.y+r.height/2 && (r.width>el.clientWidth*.6 || x<r.right || y<r.y);
    });
    const rect=el.getBoundingClientRect();
    const top=target?.getBoundingClientRect().top ?? (items.at(-1)?.getBoundingClientRect().bottom??rect.top)+8;
    return {id,x,y,col,before:target?.dataset.panel,top:Math.min(rect.bottom-2,Math.max(rect.top,top-5)),left:rect.left,width:el.clientWidth};
  }
  function move(e) {
    const a=action.current;
    if(!a || a.pointer!==e.pointerId)return;
    if(a.divider!=null){
      const next=resizeColumns(a.initial,a.divider,e.clientX-a.x,space);
      save({widths:next});
      return;
    }
    if(!a.moved && Math.hypot(e.clientX-a.x,e.clientY-a.y)<5)return;
    a.moved=true;
    setMenu(null);
    setDrag(locate(e.clientX,e.clientY,a.id));
  }
  useEffect(()=>{
    if(!drag || drag.col<0)return;
    const col=columns.current[drag.col], r=col.getBoundingClientRect();
    const navBottom=document.querySelector(".site-nav-band").getBoundingClientRect().bottom;
    const dy=drag.y<Math.max(navBottom,r.top,0)+48 ? -13 : drag.y>Math.min(window.innerHeight,r.bottom)-48 ? 13 : 0;
    if(!dy)return;
    const timer=setInterval(()=>{
      (compact?window:col).scrollBy(0,dy);
      setDrag(d=>d ? locate(d.x,d.y,d.id) : null);
    },24);
    return ()=>clearInterval(timer);
  },[drag,compact]);
  function finish(e) {
    const a=action.current;
    if(!a || a.pointer!==e.pointerId)return;
    action.current=null;
    setDrag(null);
    if(e.type==="pointercancel" || a.divider!=null)return;
    if(!a.moved) {toggleMenu(a.id);return;}
    const dest=locate(e.clientX,e.clientY,a.id);
    if(dest.col>=0)place(a.id,dest.col,dest.before);
  }
  const pointer={onPointerMove:move,onPointerUp:finish,onPointerCancel:finish};
  function handle(id){
    const name=panelNames[id];
    const col=order.findIndex(arr=>arr.includes(id));
    const visible=menu===id ? visibleSlots(columns.current[col]).map(n=>n.dataset.panel) : [];
    const at=visible.indexOf(id);
    return <div className="panel-options">
      <button className="panel-handle" type="button" aria-expanded={menu===id}
        aria-label={"Move "+name} title={"Drag "+name+" or click to move"}
        onPointerDown={e=>start(e,{id})} {...pointer}
        onClick={e=>{if(e.detail===0)toggleMenu(id)}}>
        <GripVertical size={16}/>
      </button>
      {menu===id && <div className="panel-menu" data-up={upward} role="group" aria-label={"Move "+name}>
        <button disabled={at<=0} onClick={()=>place(id,col,visible[0])}>Move to top</button>
        <button disabled={at<=0} onClick={()=>place(id,col,visible[at-1])}>Move up</button>
        <button disabled={at>=visible.length-1} onClick={()=>place(id,col,visible[at+2])}>Move down</button>
        {order.length>1 && columnNames.map((label,c)=>c!==col &&
          <button key={label} onClick={()=>place(id,c,order[c][0])}>{label} column</button>)}
      </div>}
    </div>;
  }
  const options=(
    <AnalysisControls controls={controls}>
      <PanelPicker slots={slots} hidden={hidden} onChange={hidden=>save({hidden})}/>
      <button className="review-reset" title="Restore the default panel order, visibility and column widths"
        onClick={()=>{save(restoreLayout(null,compact));columns.current.forEach(c=>c?.scrollTo(0,0))}}>
        <RotateCcw size={14}/> Reset layout
      </button>
    </AnalysisControls>
  );
  return <>
    {compact ? <details className="review-settings" ref={settings}>
      <summary><SlidersHorizontal size={15} aria-hidden="true"/> Analysis &amp; layout
        <ChevronDown size={16} aria-hidden="true"/>
      </summary>
      {options}
    </details> : options}
    <div className="arena review-grid" ref={root} data-moving={drag?.id}
      style={{gridTemplateColumns:compact ? "minmax(0,1fr)" : actual.map(v=>v+"fr").join(" 14px ")}}>
      {compact && <ReviewJumps slots={slots} hidden={hidden} order={order[0]} settings={settings}/>}
      {order.map((_,c)=><React.Fragment key={c}>
        {c>0 && <div role="separator" aria-label={"Resize "+columnNames[c-1]+" and "+columnNames[c]+" columns"}
          className="review-divider" tabIndex={0} aria-orientation="vertical"
          aria-valuenow={Math.round(actual.slice(0,c).reduce((a,b)=>a+b,0))}
          onPointerDown={e=>start(e,{divider:c-1})} {...pointer}
          onKeyDown={e=>{
            if(!["ArrowLeft","ArrowRight"].includes(e.key))return;
            e.preventDefault();
            save({widths:resizeColumns(actual,c-1,e.key==="ArrowLeft"?-24:24,space)});
          }}/>}
        <div className="review-column" ref={el=>{columns.current[c]=el}} data-column={columnNames[c]}/>
      </React.Fragment>)}
      {Object.entries(slots).map(([id,slot])=>createPortal(
        <>{handle(id)}{panels[id]}</>,slot,id))}
      {compact && steps?.moves.length>0 && <MobileMoves {...steps} board={slots.board}/>}
      {drag && <div className="review-ghost" style={{left:drag.x+12,top:drag.y+8}}>{panelNames[drag.id]}</div>}
      {drag?.col>=0 && <div className="review-insert" style={{left:drag.left,top:drag.top,width:drag.width}}/>}
    </div>
  </>;
}
