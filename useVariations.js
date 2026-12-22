import {useEffect,useMemo,useState} from "react";
import {Chess} from "chess.js";
import {moveFromUci,outcome,previewMoves} from "./play-game";
import {fishWorker} from "./active384";
import {whiteSearch} from "./search-score";

// Nodes are local to the replay. No changes to PGN, clocks or recorded telemetry.
export default function useVariations(game,pos,enabled,seek) {
  const [tree,setTree]=useState({});
  const [selection,select]=useState(null);
  const [result,setResult]=useState(null);
  const nodes=tree.game===game ? tree.nodes : [];
  useEffect(()=>{if(!enabled)select(null)},[enabled]);
  const current=enabled && selection?.root===pos && nodes.includes(selection) ? selection : null;
  const path=useMemo(()=>{
    const result=[];
    for(let node=current;node;node=node.parent) result.unshift(node.move);
    return result;
  },[current]);
  const board=useMemo(()=>{
    if(!enabled)return null;
    const b=new Chess(game.positions[pos]);
    if(!current)return b;
    // Include the game prefix so a repetition across the fork is recognized.
    const replay=new Chess(game.positions[0]);
    for(const m of game.moves.slice(0,pos))replay.move(m);
    for(const m of path)replay.move(m);
    return replay;
  },[game,pos,current,path,enabled]);
  const end=useMemo(()=>board && outcome(board),[board]);
  const fen=board?.fen();
  useEffect(()=>{
    if(!current || end)return;
    let worker;
    const fail=()=>setResult({current,error:true});
    const timer=setTimeout(()=>{
      try {
        worker=new Worker(import.meta.env.BASE_URL+fishWorker);
        worker.onerror=fail;
        worker.onmessage=({data})=>{
          if(data.type==="error")return fail();
          if(data.type!=="bestmove")return;
          setResult({current,report:{...whiteSearch(data.info,board.turn()),depth:data.info.depth,
            pv:previewMoves(fen,data.info.pv),ply:pos+path.length}});
        };
        worker.postMessage({type:"go",id:1,ms:450,fen,moves:[]});
      }catch{fail()}
    },100);
    return ()=>{clearTimeout(timer);worker?.terminate()};
  },[current,board,fen,end,pos,path]);
  function jump(node){
    seek(node?.root??pos);
    select(node);
  }
  function play(uci){
    const move=moveFromUci(new Chess(fen),uci);
    if(!current && move.san===game.moves[pos]?.san)return seek(pos+1);
    const existing=nodes.find(n=>n.root===pos && n.parent===current && n.move.lan===uci);
    if(existing)return select(existing);
    const node={root:pos,parent:current,move};
    setTree({game,nodes:[...nodes,node]});
    select(node);
  }
  const next=current && nodes.find(n=>n.parent===current);
  return {board,play,current,nodes,jump,end,path,next,reset:()=>select(null),
    back:()=>jump(current.parent),forward:()=>next && jump(next),
    ...(current && result?.current===current ? result : {})};
}
