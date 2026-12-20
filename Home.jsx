import React, { useEffect, useState } from "react";
import { Chess } from "chess.js";
import { ArrowRight, ArrowUpRight, ChevronRight, Download, Eye, FileText, Lightbulb, RotateCcw, Swords } from "lucide-react";
import { ArenaHeader, PlayBoard } from "./Play";
import { logoFor, initialsFor } from "./badges";
import field from "./arena-summary.json";
import games from "./best-games.json";
import puzzle from "./home-puzzle.json";
import "./home.css";
import EngineDiagram from "./EngineDiagram";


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
          step ? "The king took the queen. Finish it." : "White to move. Can you find the win?")}</p>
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
        <p>{[
          "White gives up a rook, then promotes twice on e8.",
          "Black lures the defender away from the back rank.",
          "A discovered check sets up a forced mate in four."
        ][i]}</p>
        <small>{g.color} to move <span>{g.color==='White'?'1–0':'0–1'}</span></small>
      </a>
    })}</div>
  </section>;
}

export default function Home(){
  useEffect(()=>{document.title="JEPAfish · A tiny, open-source chess engine"},[]);
  return <main className="home">
    <ArenaHeader/>
    <div className="home-inner">
      <div className="home-hero">
        <div className="home-intro">
          <div className="home-eyebrow">Open-source chess engine</div>
          <h1><img alt="" width="96" height="96" src="./jepafish.png"/><span>JEPA<i>fish</i></span></h1>
          <p>
            <strong>One of the smallest models over 2,400 Elo in the Arena.</strong>{" "}
            With only ~198k parameters, JEPAfish uses a{" "}
            <a href="https://en.wikipedia.org/wiki/Self-supervised_learning#Joint-Embedding_and_Predictive_Architectures">
              Joint-Embedding Predictive Architecture
            </a>{" "}
            (JEPA) to train an efficiently updatable neural network (NNUE) for evaluation and to guide alpha-beta search during play.
          </p>
          <div className="home-cta">
            <a href="./?play=1"><Swords size={20}/>Challenge JEPAfish</a>
            <a href="./?watch=1"><Eye size={19}/>Watch a game</a>
          </div>
          <div className="home-download">
            <a href="./JEPAfish-Windows-x64.zip" download><Download size={16}/>Download JEPAfish</a>
            <span>Windows x64 · 1.02 MB ZIP</span>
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
          <h2>What does JEPAfish see?</h2>
          <p>The evaluator learns twelve chess concepts, including material, space, activity and king safety. Its forecast estimates how those features will change without playing out any moves.</p>
          <p>Open the Arena to compare those estimates with the moves the engine actually searched. Try the forecast toggle, inspect a piece on the heatmap or step through the game with the arrow keys.</p>
          <a className="home-text-link" href="./?arena=1">Explore a game <ArrowRight size={17}/></a>
        </div>
        <a className="home-preview" href="./?test=632&game=1&ply=24" aria-label="Explore JEPAfish versus NNUE Benchmark">
          <img loading="lazy" src="./arena-study.png" alt="Game board with current evaluations and JEPAfish’s four-ply forecast"/>
        </a>
      </section>
      <div className="home-research">
        <section>
          <div className="home-eyebrow">OpenBench results</div>
          <h2>{field.games.toLocaleString("en-US")} games. {field.players} engines.</h2>
          <p>JEPAfish ranked {field.rank} of {field.players} in the round robin and led the engines under 2 MB. Its 100 games against NNUE Benchmark yielded 38 wins, 37 draws and 25 losses.</p>
          <a className="home-row" href="./?leaderboard=all">Full leaderboard <ChevronRight size={17}/></a>
          <a className="home-row" href="./?games=632">JEPAfish vs NNUE Benchmark <ChevronRight size={17}/></a>
          {field.stockfish2400 && <a className="home-row" href="./?games=840">JEPAfish vs Stockfish 19 · 2,400 setting <ChevronRight size={17}/></a>}
          <a className="home-row" href="./?leaderboard=super-jepafish">JEPAfish vs the field <ChevronRight size={17}/></a>
          <a className="home-row" href="./?games=">Game database <ChevronRight size={17}/></a>
          <a className="home-row" href="./?openbench=1">OpenBench archive and downloads <ChevronRight size={17}/></a>
        </section>
        <section>
          <div className="home-eyebrow">Research</div>
          <h2>Can prediction save work?</h2>
          <p>Chess rules already specify what each move does. My hypothesis is that JEPA can help a small engine spend less time searching while playing just as well. It cut retries by 19.4% in timed games. At fixed depth, retries rose. In a separate test it changed 7 of 500 moves. It added 49,600 parameters. I found no clear gain in speed or strength from JEPA alone.</p>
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
          <h2>Bring the engine to your board</h2>
          <p>Extract the ZIP and add JEPAfish.exe to a chess app that supports the Universal Chess Interface (UCI). The 1.46 MB executable includes the evaluator and predictor. You can also play directly in your browser on any supported device.</p>
        </div>
        <div>
          <a className="home-row" href="./JEPAfish-Windows-x64.zip" download>Windows x64 · 1.02 MB ZIP <Download size={17}/></a>
          <p>Requires AVX2, BMI2 and FMA. The unsigned build includes both trained networks. The source is available separately.</p>
          <a className="home-text-link" href="./JEPAfish-Windows-x64.sha256" download>SHA-256 checksum <Download size={14}/></a><br/>
          <a className="home-text-link" href="./JEPAfish-Engine-Source.zip" download>Engine source and weights <Download size={14}/></a>
        </div>
      </section>
      <div className="home-footer"><strong>JEPAfish Arena</strong>
        <a href={source}>Source on GitHub <ArrowUpRight size={15}/></a>
        <a href={source+"/blob/main/LICENSE"}>ISC license · Keep the copyright and permission notices when sharing</a>
        <a href="./?openbench=1">OpenBench</a>
      </div>
    </div>
  </main>
}
