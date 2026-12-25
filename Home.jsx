import React, { useEffect, useState } from "react";
import { Chess } from "chess.js";
import { ArrowRight, ArrowUpRight, ChevronRight, Download, FileText, Lightbulb, RotateCcw, Swords } from "lucide-react";
import { ArenaHeader, PlayBoard } from "./Play";
import { logoFor, initialsFor } from "./badges";
import { showSpeedLeaderboard } from "./games";
import archive from "./family-summary.json";
import games from "./best-games.json";
import {familyWins as mainGames, winUrl} from "./family-wins";
import copy from "./home-copy.json";
import "./home.css";
import EngineDiagram from "./EngineDiagram";
import MinnowDetails from "./MinnowPage";
import Welcome from "./Welcome";

const field = archive.rated ?? archive;


const url = g => `./?test=${g.test}&game=${g.game}&ply=${g.ply}`;
const report = "./JEPAfish-Study.html";
const source = "https://github.com/Justin-Diamond/JEPAfish";

const featured = games.find(g => g.test === 539 && g.game === 47);
export function Tactic({
  puzzle = featured,
  engine = "JEPAfish",
  prompt = "White to move. Can you find JEPAfish’s move?",
  retry = "Try again. Start with a queen check.",
  hint = "The queen can take on f7 with check.",
  solution = <><strong>28.Qxf7+!</strong> After Kh7, the knight joins with Ng5+. A pawn capture clears g7 for the bishop to give mate.</>,
  onReplay,
}){
  const [solved, setSolved] = useState(false);
  const [info, setInfo] = useState("");
  const [attempt, setAttempt] = useState(0);
  const board = new Chess(puzzle.fen);
  const last = solved ? board.move(puzzle.move) : null;
  function choose(move) {
    if(move !== puzzle.move) {
      setAttempt(n=>n+1);
      setInfo(retry);
      return;
    }
    setInfo("");
    setSolved(true);
  }
  return <section className="home-puzzle" aria-label="Featured puzzle">
    <div className="puzzle-heading">
      <strong>{engine} vs {puzzle.opponent}</strong>
      {onReplay ? <button type="button" onClick={()=>onReplay(solved)}>Replay game <ArrowUpRight size={15}/></button> :
      <a href={url(solved ? {...puzzle, ply:puzzle.ply+1} : puzzle)}>Replay game <ArrowUpRight size={15}/></a>}
    </div>
    <PlayBoard key={solved+"-"+attempt} board={board} last={last} flipped={false}
      active={!solved} onMove={choose}/>
    <div className="puzzle-row">
      <p role="status">{solved ? solution : info || prompt}</p>
      {solved ? <button onClick={()=>setSolved(false)}><RotateCcw size={15}/>Reset</button>
        : <button onClick={()=>setInfo(hint)}>
          <Lightbulb size={15}/>Hint</button>}
    </div>
  </section>
}

function Highlights(){
  return <section className="home-library" aria-labelledby="library">
    <div className="home-heading"><h2 id="library">Best games</h2>
      <a href="./?games=best">All {mainGames.length} Main Arena highlights <ArrowRight size={17}/></a></div>
    <div className="home-picks">{mainGames.map(g=>{
      const mark = logoFor(g.opponent);
      return <a href={winUrl(g)} key={g.test+"-"+g.game}>
        <div className="pick-title"><span>{mark?<img src={mark} alt=""/>:initialsFor(g.opponent)}</span>
          <b>{g.engine || "JEPAfish"} vs {g.opponent === "Lc0 0.32.1" ? "Leela Chess Zero" : g.opponent} · {g.elo.toLocaleString("en-US")}</b><ArrowUpRight size={19}/></div>
        <h3>{g.title}</h3>
        <p>{g.note}</p>
        <small>60 + 0.6 · {g.color} to move <span>{g.color==='White'?'1–0':'0–1'}</span></small>
      </a>
    })}</div>
    <a className="home-text-link" href="./?games=best&event=speed">Explore {games.length} Speed Chess highlights <ArrowRight size={17}/></a>
  </section>;
}

export default function Home(){
  useEffect(()=>{document.title="JEPAfish · Interpretable chess engines and ultralight JEPAminnow";
    if (location.hash === "#minnow") document.getElementById("minnow")?.scrollIntoView();
  },[]);
  return <main className="home">
    <ArenaHeader page="JEPAfish"/>
    <div className="home-inner">
      <div className="home-hero">
        <div className="home-intro">
          <div className="home-eyebrow">The JEPAfish family · Flagship</div>
          <h1><img alt="" width="96" height="96" src="./jepafish-320.webp"/><span>JEPA<i>fish</i></span></h1>
          <p>
            <strong>{copy.tagline}</strong>{" "}
            {copy.intro}{" "}
            <a href="https://en.wikipedia.org/wiki/Self-supervised_learning#Joint-Embedding_and_Predictive_Architectures">
              {copy.jepa}
            </a>{" "}
            {copy.purpose}{" "}
            Our ultralight <a href="#minnow">JEPAminnow</a> reaches 2,403 Arena Elo with just 9,253 parameters.
          </p>
          <div className="home-cta">
            <a href="./?play=1"><Swords size={20}/>Challenge JEPAfish</a>
            <a href="#minnow">Explore JEPAminnow <ArrowRight size={16}/></a>
          </div>
          <div className="home-quick-links">
            <div className="home-download">
              <a href="./JEPAfish-Windows-x64.zip" download><Download size={16}/>Download JEPAfish</a>
              <span>Windows x64 · 1.26 MB executable</span>
            </div>
            <a className="home-mobile-explore" href="#ed-title">Explore the 384 neurons <ArrowRight size={16}/></a>
          </div>
          <dl className="home-facts">
            <div><dt><a href="#arena-results">Est. Arena Elo</a></dt><dd>{field.elo.toLocaleString("en-US")}</dd></div>
            <div><dt>Parameters</dt><dd>148,033</dd></div>
            <div><dt>Engine file size</dt><dd>{(field.engineBytes / 1e6).toFixed(2)} MB</dd></div>
          </dl>
        </div>
        <Tactic/>
      </div>
      <section id="minnow" className="home-minnow" aria-labelledby="minnow-title">
        <div>
          <div className="home-eyebrow">Ultralight · 179 kB Linux engine</div>
          <h2 id="minnow-title"><img src={logoFor("JEPAminnow")} width="48" height="48" alt="" />JEPA<i>minnow</i></h2>
          <p><strong>2,403 Arena Elo with just 20,000 training games.</strong> JEPAminnow finishes 284 Elo behind JEPAfish with roughly one-sixteenth the parameters and 98% fewer training games. All 12 neurons per side learn without heuristic labels.</p>
          <p>Across ten training seeds, JEPAminnow averaged 3.33 centipawns less evaluation error than its matched NNUE. Its 20 Elo lead in the Arena was inconclusive.</p>
          <div className="home-cta">
            <a href="./?play=1&opponent=minnow"><Swords size={18}/>Challenge JEPAminnow</a>
          </div>
        </div>
        <div className="minnow-scale">
          <div className="minnow-scale-title">Evaluator parameters · 93.7% fewer in Minnow</div>
          <div className="minnow-count">JEPAminnow <b>9,253</b></div>
          <div className="minnow-track"><i style={{width:"6.25%"}}/></div>
          <div className="minnow-count">JEPAfish <b>148,033</b></div>
          <div className="minnow-track"><i/></div>
          <a href="./minnow/JEPAminnow-Linux.zip" download>Download JEPAminnow · Linux x86-64 <Download size={15}/></a>
        </div>
      </section>
      <section className="home-guppy" aria-labelledby="guppy-title">
        <img src={logoFor("JEPAguppy")} alt="" width="44" height="44"/>
        <div>
          <h2 id="guppy-title">JEPA<i>guppy</i></h2>
          <p>Minnow’s interpretable cousin reached 1,987 Arena Elo. It labels all 12 neurons per side and has the same 9,253 parameters. It trained on just 10,000 games, half as many as Minnow.</p>
        </div>
        <a className="home-text-link" href="./?play=1&opponent=guppy">Challenge JEPAguppy <ArrowRight size={16}/></a>
      </section>
      <MinnowDetails Tactic={Tactic}/>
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
        <a className="home-preview" href="./?test=632&game=1&ply=24&overview=1&feature=192" aria-label="Replay JEPAfish versus the original four-label benchmark after 12…Bxd7">
          <img loading="lazy" src="./arena-study.png" width="2840" height="2290" alt="Three-column Arena after 12…Bxd7. Evaluation history and moves are on the left, the board and search lines in the center, and the position scores and 384 neurons on the right."/>
        </a>
      </section>
      <Highlights/>
      <div className="home-research">
        <section id="arena-results">
          <div className="home-eyebrow">OpenBench · Main Arena</div>
          <h2>{field.games.toLocaleString("en-US")} games. {field.players} engines.</h2>
          <p>{copy.rank.replace("{rank}", field.rank).replace("{players}", field.players)} {copy.record}</p>
          <p>The Arena estimates Elo using five engine versions that the <a href="https://computer-chess-index.github.io/cci/CCIRatings2.html">Computer Chess Index</a> tested at the same time control.</p>
          <a className="home-row" href="./?leaderboard=all">Main Arena leaderboard <ChevronRight size={17}/></a>
          {showSpeedLeaderboard && <a className="home-row" href="./?leaderboard=all&event=speed">Speed Chess · 20 ms target <ChevronRight size={17}/></a>}
          <a className="home-row" href="./?games=1135">JEPAfish vs NNUE Benchmark <ChevronRight size={17}/></a>
          {field.stockfish2400 && <a className="home-row" href="./?games=981">JEPAfish vs Stockfish 19 · 2,400 setting <ChevronRight size={17}/></a>}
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
          <a className="home-row" href="./?window=H0887">Explore the archived search experiment <ChevronRight size={17}/></a>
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
          <a className="home-row" href="./JEPAfish-Windows-x64.zip" download>Windows x64 · 1.26 MB executable <Download size={17}/></a>
          <p>{copy.hardware}</p>
          <a className="home-text-link" href="./JEPAfish-Windows-x64.sha256" download>SHA-256 checksum <Download size={14}/></a><br/>
          <a className="home-text-link" href="./JEPAfish-Engine-Source.zip" download>Engine source and weights <Download size={14}/></a>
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
