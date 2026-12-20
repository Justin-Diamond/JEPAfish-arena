import React, { useEffect, useRef, useState } from "react";
import { Chess } from "chess.js";
import { ArrowRight, ArrowUpRight, ChevronRight, Download, Eye, FileText, Lightbulb, RotateCcw, Swords } from "lucide-react";
import { ArenaHeader, PlayBoard } from "./Play";
import { logoFor, initialsFor } from "./badges";
import field from "./arena-summary.json";
import games from "./best-games.json";
import puzzle from "./home-puzzle.json";
import copy from "./home-copy.json";
import "./home.css";
import EngineDiagram from "./EngineDiagram";
import Welcome from "./Welcome";
import CommunitySignup, { CommunityLink } from "./CommunitySignup";


const url = g => `./?test=${g.test}&game=${g.game}&ply=${g.ply}`;
const report = "./JEPAfish-Study.html";
const source = "https://github.com/Justin-Diamond/JEPAfish";

// This position and continuation are from the public game, not a generated problem.
const solution = new Chess(puzzle.fen);
solution.loadPgn(`[SetUp "1"]\n[FEN "${puzzle.fen}"]\n\n${puzzle.line}`);
const line = solution.history({verbose:true});
function Tactic(){
  const [step, setStep] = useState(0);
  const [info, setInfo] = useState("");
  const last = line[step-1];
  const board = new Chess(last?.after ?? puzzle.fen);
  const done = board.isCheckmate();
  const reply = board.turn()==="b";
  useEffect(()=>{
    if(!reply)return;
    const timer = setTimeout(()=>setStep(i=>i+1),550);
    return ()=>clearTimeout(timer);
  },[reply]);
  function choose(move) {
    if(move !== line[step]?.lan) {
      setInfo("Try another move. "+(step ? "White can mate now." : "Look for a forcing check."));
      return;
    }
    setInfo("");
    setStep(step+1);
  }
  return <section className="home-puzzle" aria-label="Featured puzzle">
    <div className="puzzle-heading">
      <strong>{done ? "Checkmate" : step>=2 ? "Mate in one" : "Mate in two"}</strong>
      <a href={url(puzzle)}>Replay game <ArrowUpRight size={15}/></a>
    </div>
    <PlayBoard key={step+"-"+info} board={board} last={last} flipped={false}
      active={!done && !reply} onMove={choose}/>
    <div className="puzzle-row">
      <p role="status">{info || (done ? puzzle.line : reply ? "Qxh7+! Black has one reply." :
          step ? "The king took the queen. Finish it." : copy.puzzle)}</p>
      {done ? <button onClick={()=>{setInfo("");setStep(0)}}><RotateCcw size={15}/>Reset</button>
        : <button disabled={reply} onClick={()=>setInfo(step ? "Slide the rook from e5 to the h-file." : "Draw the king onto h7 with the queen.")}>
          <Lightbulb size={15}/>Hint</button>}
    </div>
  </section>
}

function Highlights(){
  return <section className="home-library" aria-labelledby="library">
    <div className="home-heading"><h2 id="library">Best games</h2>
      <a href="./?games=best">See all {games.length} <ArrowRight size={17}/></a></div>
    <div className="home-picks">{games.slice(0,3).map((g,i)=>{
      const mark = logoFor(g.opponent);
      return <a href={url(g)} key={g.test}>
        <div className="pick-title"><span>{mark?<img src={mark} alt=""/>:initialsFor(g.opponent)}</span>
          <b>vs {g.opponent}</b><ArrowUpRight size={19}/></div>
        <h3>{g.title}</h3>
        <p>{copy.highlights[i]}</p>
        <small>{g.color} to move <span>{g.color==='White'?'1–0':'0–1'}</span></small>
      </a>
    })}</div>
  </section>;
}

export default function Home(){
  const signup = useRef(null);
  useEffect(()=>{document.title="JEPAfish · A tiny chess engine for play and research"},[]);
  return <main className="home">
    <ArenaHeader><CommunityLink dialog={signup}/></ArenaHeader>
    <div className="home-inner">
      <CommunitySignup dialog={signup}/>
      <div className="home-hero">
        <div className="home-intro">
          <div className="home-eyebrow">Source-available chess engine</div>
          <h1><img alt="" width="96" height="96" src="./jepafish-320.webp"/><span>JEPA<i>fish</i></span></h1>
          <p>
            <strong>{copy.tagline}</strong>{" "}
            {copy.intro}{" "}
            <a href="https://en.wikipedia.org/wiki/Self-supervised_learning#Joint-Embedding_and_Predictive_Architectures">
              {copy.jepa}
            </a>{" "}
            {copy.purpose}
          </p>
          <div className="home-cta">
            <a href="./?play=1"><Swords size={20}/>Challenge JEPAfish</a>
            <a href="./?watch=1"><Eye size={19}/>Watch a game</a>
          </div>
          <div className="home-quick-links">
            <div className="home-download">
              <a href="https://github.com/Justin-Diamond/JEPAfish/releases/download/v0.1.0/JEPAfish-Windows-x64.zip" download><Download size={16}/>Download JEPAfish</a>
              <span>Windows x64 · 1.02 MB ZIP</span>
            </div>
            <a className="home-mobile-explore" href="#ed-title">Explore the 384 neurons <ArrowRight size={16}/></a>
          </div>
          <dl className="home-facts">
            <div><dt>Local Elo</dt><dd>{field.elo.toLocaleString("en-US")}</dd></div>
            <div><dt>Parameters</dt><dd>197,633</dd></div>
            <div><dt>Native engine</dt><dd>1.57 MB</dd></div>
          </dl>
        </div>
        <Tactic/>
      </div>
      <Highlights/>
      <EngineDiagram/>
      <section className="home-learning">
        <div className="home-copy">
          <div className="home-eyebrow">Inside the engine</div>
          <h2>{copy.inside}</h2>
          <p>{copy.features}</p>
          <p>{copy.explore}</p>
          <a className="home-neuron" href="./?test=632&game=1&ply=24&overview=1&feature=192" aria-label="Inspect White’s king safety in game 1 after 12…Bxd7">
            <img loading="lazy" src="./arena-neuron.png" width="878" height="344" alt="White’s king safety, neuron 192. Now 81.3, four-ply forecast 76.5, six-ply search line 85.6."/>
          </a>
          <div className="home-preview-links">
            <a className="home-text-link" href="./?test=632&game=1&ply=24&overview=1&feature=192">Explore this position <ArrowRight size={17}/></a>
            <a className="home-text-link" href="./arena-study.png" target="_blank" rel="noopener">Full-size image <ArrowUpRight size={15}/></a>
          </div>
        </div>
        <a className="home-preview" href="./?test=632&game=1&ply=24&overview=1&feature=192" aria-label="Replay JEPAfish versus NNUE Benchmark after 12…Bxd7">
          <img loading="lazy" src="./arena-study.png" width="2840" height="2290" alt="Three-column Arena after 12…Bxd7. Evaluation history and moves are on the left, the board and search lines in the center, and the position scores and 384 neurons on the right."/>
        </a>
      </section>
      <div className="home-research">
        <section>
          <div className="home-eyebrow">OpenBench results</div>
          <h2>{field.games.toLocaleString("en-US")} games. {field.players} engines.</h2>
          <p>{copy.rank.replace("{rank}", field.rank).replace("{players}", field.players)} {copy.record}</p>
          <a className="home-row" href="./?leaderboard=all">Full leaderboard <ChevronRight size={17}/></a>
          <a className="home-row" href="./?games=632">JEPAfish vs NNUE Benchmark <ChevronRight size={17}/></a>
          {field.stockfish2400 && <a className="home-row" href="./?games=840">JEPAfish vs Stockfish 19 · 2,400 setting <ChevronRight size={17}/></a>}
          <a className="home-row" href="./?leaderboard=super-jepafish">JEPAfish vs the field <ChevronRight size={17}/></a>
          <a className="home-row" href="./?games=">Game database <ChevronRight size={17}/></a>
          <a className="home-row" href="./?openbench=1">OpenBench archive and downloads <ChevronRight size={17}/></a>
        </section>
        <section>
          <div className="home-eyebrow">Research</div>
          <h2>{copy.efficiency}</h2>
          <p>{copy.hypothesis} <strong>{copy.approach}</strong>{copy.finding}</p>
          <p>{copy.nextTests}</p>
          <a className="home-row" href={report}>Read the Whitepaper <FileText size={17}/></a>
          <a className="home-row" href="./?window=H0887">Inspect the seven changed moves <ChevronRight size={17}/></a>
          <a className="home-row" href={report+"#training"}>Training data and loss curve <ChevronRight size={17}/></a>
          <a className="home-row" href={report+"#references"}>Methods and references <ChevronRight size={17}/></a>
          <a className="home-row" href="./JEPAfish-Study.pdf" download>Download PDF <Download size={17}/></a>
        </section>
      </div>
      <section className="home-install" id="download">
        <div>
          <div className="home-eyebrow">Run JEPAfish locally</div>
          <h2>{copy.run}</h2>
          <p>{copy.install}</p>
        </div>
        <div>
          <a className="home-row" href="https://github.com/Justin-Diamond/JEPAfish/releases/download/v0.1.0/JEPAfish-Windows-x64.zip" download>Windows x64 · 1.02 MB ZIP <Download size={17}/></a>
          <p>{copy.hardware}</p>
          <a className="home-text-link" href="https://github.com/Justin-Diamond/JEPAfish/releases/download/v0.1.0/JEPAfish-Windows-x64.sha256" download>SHA-256 checksum <Download size={14}/></a><br/>
          <a className="home-text-link" href="https://github.com/Justin-Diamond/JEPAfish/releases/download/v0.1.0/JEPAfish-Engine-Source.zip" download>Engine source and weights <Download size={14}/></a>
        </div>
      </section>
      <div className="home-footer"><strong className="arena-wordmark">JEPA<i>fish</i> Arena</strong>
        <Welcome elo={field.elo}/>
        <a href={source}>JEPAfish source code <ArrowUpRight size={15}/></a>
        <a href={source+"-arena"}>JEPAfish Arena code <ArrowUpRight size={15}/></a>
        <a href="./?openbench=1">OpenBench</a>
      </div>
    </div>
  </main>
}
