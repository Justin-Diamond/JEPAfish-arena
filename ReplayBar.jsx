import React, { useEffect, useRef, useState } from "react";
import { ArenaDownloads } from "./GameExport";
import { ArrowLeft, ChevronLeft, ChevronRight, Link2, Check, Pause, Play, Radio } from "lucide-react";

export function WatchLiveGame() {
  return <a href="./?watch=1" className="replay-live"><Radio size={17} aria-hidden="true"/>Watch Live Game</a>;
}

export function ReplayBar({g,max,back,replay,busy,pos}){
  const [status,change]=useState("");
  useEffect(()=>{
    if(!status)return;
    const timer=setTimeout(()=>change(""),2000);
    return ()=>clearTimeout(timer);
  },[status]);
  async function share(){
    try {
      await navigator.clipboard.writeText(location.href);
      change("Link copied");
    } catch {
      window.prompt("Copy this position link",location.href);
    }
  }
  const num=+g.gameNumber;
  const next=step=>replay(g.testId+"-"+(num+step));
  return <div className="replay-bar" role="group" aria-label="Review game">
    <button className="replay-back" onClick={back}><ArrowLeft size={16}/>Games</button>
    <div className="replay-page">
      <button aria-label="Previous game" title="Previous game" disabled={busy||num<=1||!max} onClick={()=>next(-1)}><ChevronLeft size={17}/></button>
      <span aria-live="polite">{busy ? "Loading…" : <>Game {num}{max ? <small> / {max}</small> : null}</>}</span>
      <button aria-label="Next game" title="Next game" disabled={busy||!max||num>=max} onClick={()=>next(1)}><ChevronRight size={17}/></button>
    </div>
    <div className="replay-details">
      <small>Match #{g.testId}{g.limit === "60+0.6" ? " · 60 + 0.6" : g.limit === "MT=20" ? " · 20 ms" : ""}</small>
      <span title={g.opening}>{g.opening || "Unknown opening"}</span>
      {g.result!=="*" && <b title={g.termination}>{g.result}</b>}
    </div>
    <button className="replay-share" aria-label="Copy position link" title={status||"Copy position link"} onClick={share}>
      {status ? <Check size={16}/> : <Link2 size={16}/>} <span aria-live="polite">{status||"Copy position link"}</span>
    </button>
    <ArenaDownloads key={g.testId+"-"+num} game={g} pos={pos} disabled={busy} filename={"game-"+g.testId+"-"+num}/>
    <WatchLiveGame/>
  </div>
}

// Keep the selected position under the player's thumb when reading a panel
// away from the board. Use the same seek path as the board and move list.
export function MobileMoves({board,moves,pos,seek,playing,onToggle,live}) {
  const [away,setAway]=useState(false);
  useEffect(()=>{
    const jumps=board.closest(".review-grid").querySelector(".review-jumps");
    let observer;
    function observeBoard(){
      const covered=jumps.offsetHeight + (parseFloat(getComputedStyle(jumps).top) || 0);
      observer?.disconnect();
      observer=new IntersectionObserver(([entry])=>setAway(!entry.isIntersecting),
        {rootMargin:"-"+covered+"px 0px 0px"});
      observer.observe(board);
    }
    const resize=new ResizeObserver(observeBoard);
    resize.observe(jumps);
    resize.observe(document.querySelector(".site-nav-band"));
    window.addEventListener("resize",observeBoard);
    return ()=>{
      resize.disconnect();
      observer?.disconnect();
      window.removeEventListener("resize",observeBoard);
    };
  },[board]);
  if(!away)return null;
  const move=moves[pos-1];
  const action=live ? (playing?"Pause live game":"Resume live game")
    : (playing?"Pause game replay":"Play game replay");
  return <div className="mobile-moves" role="group" aria-label="Step through positions">
    <button aria-label="Step back one move" disabled={!pos} onClick={()=>seek(pos-1)}>
      <ChevronLeft size={22}/>
    </button>
    <div>
      <strong>{move ? move.before.split(" ")[5]+(move.color==="w" ? ". " : "… ")+move.san : "Start"}</strong>
      <small>Ply {pos} / {moves.length}</small>
    </div>
    {onToggle && <button className="mobile-playback" title={action} aria-label={action} onClick={onToggle}>
      {playing ? <Pause size={18}/> : <Play size={18}/>}
    </button>}
    <button aria-label="Step forward one move" disabled={pos>=moves.length} onClick={()=>seek(pos+1)}>
      <ChevronRight size={22}/>
    </button>
  </div>
}

function Variations({branch,root}){
  const children=new Map();
  for(const node of branch?.nodes??[]){
    if(node.root!==root)continue;
    if(!children.has(node.parent))children.set(node.parent,[]);
    children.get(node.parent).push(node);
  }
  function line(first){
    const items=[];
    let node=first;
    while(node){
      const {move}=node;
      const label=move.before.split(" ")[5]+(move.color==="b"?"… ":". ")+move.san;
      const target=node;
      items.push(<button key={items.length} aria-current={branch.current===node?"step":undefined}
        onClick={()=>branch.jump(target)}>{label}</button>);
      const next=children.get(node);
      if(next?.length>1){
        items.push(<div key="fork">{next.map(line)}</div>);
        break;
      }
      node=next?.[0];
    }
    return <div className="notation-line" key={first.move.lan}>{items}</div>;
  }
  return children.get(null)?.map(line)??null;
}

export function MoveList({game,pos,seek,branch}) {
  const view=useRef(null);
  useEffect(()=>{
    const el=view.current;
    const active=el.querySelector('[aria-current="step"]');
    if(!active){el.scrollTop=0;return;}
    function reveal(){
      const top=active.offsetTop;
      if(top<el.scrollTop || top+active.offsetHeight>el.scrollTop+el.clientHeight)
        el.scrollTop=Math.max(0,top-(el.clientHeight-active.offsetHeight)/2);
    }
    reveal();
    const observer=new ResizeObserver(reveal);
    observer.observe(el);
    return ()=>observer.disconnect();
  },[game,pos,branch?.current]);
  return <div ref={view} className="replay-notation" aria-label="Move list">
    {game.moves.map((move,k)=>{
      const num=move.before.split(" ")[5];
      const prefix=num+(move.color==="b"?"... ":". ");
      const last=game.moves[k+1];
      if(k && move.color==="b")return null;
      const link=(m,i,pfx)=><button className={!branch?.current && pos===i?"on":""} aria-current={!branch?.current && pos===i?"step":undefined}
        title={game.variations?.has(i) ? "Opening variation" : undefined}
        aria-label={"Go to "+pfx+m.san} onClick={()=>seek(i)}>{m.san}</button>;
      return <React.Fragment key={k}><div className="notation-pair">
        <small>{num}.</small>
        {move.color==="w" ? link(move,k+1,prefix) : <span>…</span>}
        {move.color==="b" ? link(move,k+1,prefix) : last && link(last,k+2,num+"... ")}
      </div>
        <Variations branch={branch} root={k}/>
        {move.color==="w" && last && <Variations branch={branch} root={k+1}/>}
      </React.Fragment>;
    })}
    <Variations branch={branch} root={game.moves.length}/>
    {game.result && <strong>{game.result}</strong>}
  </div>
}
