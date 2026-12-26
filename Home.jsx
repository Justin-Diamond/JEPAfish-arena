import React, { useEffect, useState } from "react";
import { Chess } from "chess.js";
import { ArrowRight, ArrowUpRight, ChevronRight, Download, FileText, Lightbulb, RotateCcw, Swords } from "lucide-react";
import { ArenaHeader, PlayBoard } from "./Play";
import { logoFor, initialsFor } from "./badges";
import { showSpeedLeaderboard } from "./games";
import archive from "./family-summary.json";
import games from "./best-games.json";
import featured from "./featured-game.json";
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

export function Tactic({
  puzzle = featured,
  engine = "JEPAfish",
  prompt = ["Black is in check. Find the only winning move.", "Leela offers a queen trade. How can Black do better?", "White’s king is cornered. Find the winning capture.", "Finish the attack."],
  retry = "Try again. Look for a more forcing move.",
  hint = ["Block the diagonal and attack the queen at the same time.", "Bring the rook to the open file with check.", "Now the white queen has lost its king’s protection.", "Which square does the rook protect next to the king?"],
  solution = <><strong>42…Qg2#</strong> The key was 39…e5! After 40.Qf2, JEPAfish checked on g8 before taking the queen.</>,
  onReplay,
}){
  const [ply, setPly] = useState(0);
  const [info, setInfo] = useState("");
  const [attempt, setAttempt] = useState(0);
  const moves = puzzle.moves ?? [puzzle.move];
  const solved = ply === moves.length;
  const replying = !solved && ply % 2 === 1;
  const message = text => Array.isArray(text) ? text[Math.floor(ply/2)] : text;
  const board = new Chess(puzzle.fen);
  let last = null;
  for (const move of moves.slice(0,ply)) last = board.move(move);
  useEffect(()=>{
    if (!replying) return;
    const timer = setTimeout(()=>setPly(n=>n+1), 500);
    return ()=>clearTimeout(timer);
  },[replying,ply]);
  function choose(move) {
    if (replying || solved) return;
    if (move !== moves[ply]) {
      setAttempt(n=>n+1);
      setInfo(retry);
      return;
    }
    setInfo("");
    setPly(ply+1);
  }
  return <section className="home-puzzle" aria-label="Featured puzzle">
    <div className="puzzle-heading">
      <strong>{engine} vs {puzzle.opponent === "Lc0 0.32.1" ? "Leela Chess Zero" : puzzle.opponent}</strong>
      {onReplay ? <button type="button" onClick={()=>onReplay(solved)}>Replay game <ArrowUpRight size={15}/></button> :
      <a href={url({...puzzle, ply:puzzle.ply+ply})}>Replay game <ArrowUpRight size={15}/></a>}
    </div>
    <PlayBoard key={ply+"-"+attempt} board={board} last={last} flipped={puzzle.color==="Black"}
      active={!solved && !replying} onMove={choose}/>
    <div className="puzzle-row">
      <p role="status">{solved ? solution : replying ? "Leela’s reply…" : info || message(prompt)}</p>
      {solved ? <button onClick={()=>setPly(0)}><RotateCcw size={15}/>Reset</button>
        : <button disabled={replying} onClick={()=>setInfo(message(hint))}>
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
  useEffect(()=>{document.title="JEPAfish · Predictive learning for chess evaluation";
    if (location.hash === "#minnow") document.getElementById("minnow")?.scrollIntoView();
  },[]);
  return <main className="home">
    <ArenaHeader page="JEPAfish"/>
    <div className="home-inner">
      <div className="home-hero">
        <div className="home-intro">
          <h1><img alt="" width="96" height="96" src="./jepafish-320.webp"/><span>JEPA<i>fish</i></span></h1>
          <p><strong>{copy.tagline}</strong>{copy.intro}</p>
          <div className="home-method">
            <div className="home-eyebrow">How JEPA works</div>
            <p>A <a href="https://en.wikipedia.org/wiki/Self-supervised_learning#Joint-Embedding_and_Predictive_Architectures">{copy.jepa}</a> {copy.purpose}</p>
            <p>We check the prediction against the position actually reached in the game. Prediction errors update the same weights that score the current position. During play, the engine keeps the trained evaluator and drops the predictor.</p>
          </div>
          <div className="home-cta">
            <a href="#family">Meet the engines <ArrowRight size={17}/></a>
            <a href={report}><FileText size={17}/>Read the paper</a>
          </div>
        </div>
        <Tactic/>
      </div>
      <div className="home-family" id="family">
        <div className="home-heading">
          <h2>The JEPAfish family</h2>
          <a href="./?leaderboard=1">Arena results <ArrowRight size={16}/></a>
        </div>
        <div className="family-pair">
          <section className="family-model" aria-labelledby="flagship-title">
            <div className="home-eyebrow">Interpretable flagship</div>
            <h3 id="flagship-title"><img src={logoFor("JEPAfish")} width="48" height="48" alt=""/>JEPA<i>fish</i></h3>
            <dl className="home-facts">
              <div><dt>Arena Elo</dt><dd>{field.elo.toLocaleString("en-US")}</dd></div>
              <div><dt>Parameters</dt><dd>148,033</dd></div>
              <div><dt>Training games</dt><dd>1 million</dd></div>
            </dl>
            <p>Our strongest engine combines a JEPA-trained chess evaluator with alpha-beta search. You can inspect 12 named neurons per side, including material, space, activity and king safety.</p>
            <p>Another 180 neurons per side learn patterns without labels. <a href="#ed-title">Explore the 384 neurons <ArrowRight size={14}/></a></p>
            <div className="home-cta">
              <a href="./?play=1"><Swords size={18}/>Challenge JEPAfish</a>
            </div>
            <div className="home-download">
              <a href="./JEPAfish-Windows-x64.zip" download><Download size={16}/>Download JEPAfish</a>
              <span>Windows x64 · 1.26 MB executable</span>
            </div>
          </section>
          <section id="minnow" className="family-model home-minnow" aria-labelledby="minnow-title">
            <div className="home-eyebrow">Most efficient · Ultralight</div>
            <h3 id="minnow-title"><img src={logoFor("JEPAminnow")} width="48" height="48" alt=""/>JEPA<i>minnow</i></h3>
            <dl className="home-facts">
              <div><dt>Arena Elo</dt><dd>2,403</dd></div>
              <div><dt>Parameters</dt><dd>9,253</dd></div>
              <div><dt>Training games</dt><dd>20,000</dd></div>
            </dl>
            <p>Minnow reached 2,403 Elo with 93.7% fewer parameters and 98% fewer training games than JEPAfish. Its 12 neurons per side learn without heuristic labels.</p>
            <p>Across ten training runs, Minnow averaged 3.33 centipawns less evaluation error than its matched NNUE. Minnow finished 20 Elo points ahead of the benchmark in the Arena (2,403 vs. 2,383).</p>
            <div className="home-cta">
              <a href="./?play=1&opponent=minnow"><Swords size={18}/>Challenge JEPAminnow</a>
            </div>
            <div className="home-download">
              <a href="./minnow/JEPAminnow-Linux.zip" download><Download size={16}/>Download JEPAminnow</a>
              <span>Linux x86-64 · 179 kB executable</span>
            </div>
          </section>
        </div>
      </div>
      <section id="guppy" className="home-guppy" aria-labelledby="guppy-title">
        <img src={logoFor("JEPAguppy")} alt="" width="44" height="44"/>
        <div>
          <h2 id="guppy-title">JEPA<i>guppy</i></h2>
          <p>At 9,253 parameters, Guppy ties Minnow for the smallest engine in the family. It trained on the fewest games, just 10,000. Its evaluation layer is fully interpretable by design. All 12 neurons per side track named chess concepts.</p>
          <p>Guppy reached 1,987 Arena Elo and averaged 3.54 centipawns less evaluation error than its labeled NNUE benchmark.</p>
          <div className="home-cta">
            <a href="./?play=1&opponent=guppy"><Swords size={18}/>Challenge JEPAguppy</a>
          </div>
          <div className="home-download">
            <a href="./guppy/JEPAguppy-Linux.zip" download><Download size={16}/>Download JEPAguppy</a>
            <span>Linux x86-64 · 179 kB executable</span>
          </div>
        </div>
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
          <div className="home-eyebrow">Engine downloads</div>
          <h2>{copy.run}</h2>
          <p>{copy.install}</p>
          <p>{copy.hardware}</p>
        </div>
        <div>
          {[
            ["JEPAfish", "./JEPAfish-Windows-x64.zip", "Windows x64 · 1.26 MB"],
            ["JEPAminnow", "./minnow/JEPAminnow-Linux.zip", "Linux x86-64 · 179 kB"],
            ["JEPAguppy", "./guppy/JEPAguppy-Linux.zip", "Linux x86-64 · 179 kB"],
          ].map(([name,href,details])=>
            <a className="home-row" key={name} href={href} download>
              <span>{name}<small>{details} executable</small></span><Download size={17}/>
            </a>)}
          <a className="home-text-link" href="./SHA256SUMS" download>SHA-256 checksums <Download size={14}/></a><br/>
          <a className="home-text-link" href={source+"/tree/main/downloads"}>All three engines on GitHub <ArrowUpRight size={14}/></a><br/>
          <a className="home-text-link" href="./JEPAfish-Engine-Source.zip" download>JEPAfish source and weights <Download size={14}/></a>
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
