import React, { useEffect, useState } from "react";
import { Chess } from "chess.js";
import { ArrowRight, ArrowUpRight, ChevronRight, Download, FileText, Lightbulb, RotateCcw, Swords } from "lucide-react";
import { ArenaHeader, PlayBoard } from "./Play";
import { logoFor, initialsFor } from "./badges";
import { showSpeedLeaderboard } from "./games";
import archive from "./arena-summary.json";
import games from "./best-games.json";
import mainGames from "./best-games-long.json";
import copy from "./home-copy.json";
import "./home.css";
import EngineDiagram from "./EngineDiagram";
import Welcome from "./Welcome";

const field = archive.rated ?? archive;


const url = g => `./?test=${g.test}&game=${g.game}&ply=${g.ply}`;
const report = "./JEPAfish-Study.html";
const source = "https://github.com/Justin-Diamond/JEPAfish";

// Start at 14…b5 in the same game and position as the Best Games replay.
const puzzle = games.find(g => g.test === 634 && g.game === 37);
function Tactic(){
  const [solved, setSolved] = useState(false);
  const [info, setInfo] = useState("");
  const [attempt, setAttempt] = useState(0);
  const board = new Chess(puzzle.fen);
  const last = solved ? board.move(puzzle.move) : null;
  function choose(move) {
    if(move !== puzzle.move) {
      setAttempt(n=>n+1);
      setInfo("Try again. Can you save both bishops in one move?");
      return;
    }
    setInfo("");
    setSolved(true);
  }
  return <section className="home-puzzle" aria-label="Featured puzzle">
    <div className="puzzle-heading">
      <strong>JEPAfish vs {puzzle.opponent}</strong>
      <a href={url(solved ? {...puzzle, ply:puzzle.ply+1} : puzzle)}>Replay game <ArrowUpRight size={15}/></a>
    </div>
    <PlayBoard key={solved+"-"+attempt} board={board} last={last} flipped={false}
      active={!solved} onMove={choose}/>
    <div className="puzzle-row">
      <p role="status">{solved
        ? <><strong>15.Qg6!!</strong> The queen pins g7 and the bishop pins f7. If Black takes on c4, Qxg7 is mate.</>
        : info || "White to move. Can you find JEPAfish’s move?"}</p>
      {solved ? <button onClick={()=>setSolved(false)}><RotateCcw size={15}/>Reset</button>
        : <button onClick={()=>setInfo("The bishop on c4 pins f7. How can you pin g7 too?")}>
          <Lightbulb size={15}/>Hint</button>}
    </div>
  </section>
}

function Highlights(){
  const teasers = {
    "877-78": "Taking the knight looks free. Two moves later, White has to give up the queen for a rook.",
    882: "The rooks take turns chasing the king across the back rank.",
    963: "A bishop draws the queen away from the file Black needs for the attack.",
    964: "A queen sacrifice traps the king behind its own pieces. The knight finishes on f2.",
    880: "A passed pawn on c2 turns the tables against Weiss, the highest-rated engine JEPAfish beat.",
    877: "White lets Black take the knight with check. The recapture puts the queen right where it needs to be.",
    875: "Leela takes the knight. Three moves later, White mates on the open d-file.",
    876: "The rook and bishop take turns giving check. Black has only one legal reply each time.",
  };
  return <section className="home-library" aria-labelledby="library">
    <div className="home-heading"><h2 id="library">Best games</h2>
      <a href="./?games=best">All {mainGames.length} Main Arena highlights <ArrowRight size={17}/></a></div>
    <div className="home-picks">{mainGames.map(g=>{
      const mark = logoFor(g.opponent);
      return <a href={url(g)} key={g.test+"-"+g.game}>
        <div className="pick-title"><span>{mark?<img src={mark} alt=""/>:initialsFor(g.opponent)}</span>
          <b>vs {g.test === 875 ? "Leela Chess Zero" : g.test === 876 ? "Stockfish 19 · 2,400" : g.opponent}</b><ArrowUpRight size={19}/></div>
        <h3>{g.title}</h3>
        <p>{teasers[g.test+"-"+g.game] ?? teasers[g.test]}</p>
        <small>{g.color} to move <span>{g.color==='White'?'1–0':'0–1'}</span></small>
      </a>
    })}</div>
    <a className="home-text-link" href="./?games=best&event=speed">Explore {games.length} Speed Chess highlights <ArrowRight size={17}/></a>
  </section>;
}

export default function Home(){
  useEffect(()=>{document.title="JEPAfish · A tiny chess engine for play and research"},[]);
  return <main className="home">
    <ArenaHeader/>
    <div className="home-inner">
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
            {copy.purpose}{" "}
            <a href="#minnow">JEPAminnow</a>, an ultralight JEPAfish variant, reaches 2,403 Arena Elo with just 9,253 parameters and 20,000 training games.
          </p>
          <div className="home-cta">
            <a href="./?play=1"><Swords size={20}/>Challenge JEPAfish</a>
          </div>
          <div className="home-quick-links">
            <div className="home-download">
              <a href="https://github.com/Justin-Diamond/JEPAfish/releases/download/v0.1.0/JEPAfish-Windows-x64.zip" download><Download size={16}/>Download JEPAfish</a>
              <span>Windows x64 · 1.02 MB ZIP</span>
            </div>
            <a className="home-mobile-explore" href="#ed-title">Explore the 384 neurons <ArrowRight size={16}/></a>
          </div>
          <dl className="home-facts">
            <div><dt><a href="#arena-results">Est. Arena Elo</a></dt><dd>{field.elo.toLocaleString("en-US")}</dd></div>
            <div><dt>Parameters</dt><dd>197,633</dd></div>
            <div><dt>Engine file size</dt><dd>{(field.engineBytes / 1e6).toFixed(2)} MB</dd></div>
          </dl>
        </div>
        <Tactic/>
      </div>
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
      <section id="minnow" className="home-minnow" aria-labelledby="minnow-title">
        <div>
          <div className="home-eyebrow">Featured variant · 179 kB Linux engine</div>
          <h2 id="minnow-title"><img src={logoFor("JEPAminnow")} width="48" height="48" alt="" />JEPA<i>minnow</i></h2>
          <p>JEPAminnow uses 95.3% fewer evaluator parameters than JEPAfish. Its 12 latent neurons per side learned from 20,000 games using position scores and JEPA prediction, without heuristic labels.</p>
          <p>JEPAminnow had 3.33 cp lower evaluation error than the matched NNUE before search (168.77 vs 172.10 cp, averaged over ten training seeds).</p>
          <div className="home-cta">
            <a href="./?play=1&opponent=minnow"><Swords size={18}/>Play JEPAminnow</a>
            <a href="./?leaderboard=1&profile=jepaminnow">View Arena results</a>
          </div>
        </div>
        <div className="minnow-scale">
          <div className="minnow-scale-title">Evaluator parameters <span>Arena Elo</span></div>
          <a href="./?leaderboard=1&profile=jepaminnow">JEPAminnow · 9,253 <b>2,403</b></a>
          <div className="minnow-track"><i style={{width:"4.68%"}}/></div>
          <a href="./?leaderboard=super-jepafish">JEPAfish · 197,633 <b>2,709</b></a>
          <div className="minnow-track"><i/></div>
          <p>Over 1,800 games per engine, JEPAminnow finished slightly ahead of NNUE Minnow Benchmark (2,403 vs 2,383 CCI-aligned Elo). The 95% interval for the difference spans −16 to +55 Elo.</p>
          <a href="./minnow/JEPAminnow-Linux.zip" download>Linux x86-64 · 179 kB with weights <Download size={14}/></a>
        </div>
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
          <a className="home-row" href="./?games=877">JEPAfish vs NNUE Benchmark <ChevronRight size={17}/></a>
          {field.stockfish2400 && <a className="home-row" href="./?games=876">JEPAfish vs Stockfish 19 · 2,400 setting <ChevronRight size={17}/></a>}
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
