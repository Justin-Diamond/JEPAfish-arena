import React, { useEffect, useState } from "react";
import { ArrowUpRight, ChevronRight, Download, FileText, Swords } from "lucide-react";
import { ArenaHeader } from "./Play";
import { logoFor } from "./badges";

import { Tactic } from "./Home";
import MinnowReplay from "./MinnowReplay";

const puzzle = {
  fen: "6rk/1p2Q3/6R1/7P/p1P5/P3P3/5N1K/8 w - - 3 48",
  move: "g6h6",
  opponent: "NNUE Minnow",
};
const linux = "./minnow/JEPAminnow-Linux.zip";
const source = "https://github.com/Justin-Diamond/JEPAfish-arena/tree/main/engine/minnow";
const paper = "./JEPAfish-Study.pdf";

export default function MinnowPage() {
  const [replayPly, setReplayPly] = useState(null);
  useEffect(() => { document.title = "JEPAminnow · JEPAfish Arena"; }, []);
  return <main className="home minnow-page">
    <ArenaHeader page="JEPAminnow"/>
    <div className="home-inner">
      <div className="home-hero">
        <div className="home-intro">
          <div className="home-eyebrow">Ultralight JEPAfish variant</div>
          <h1><img alt="" width="96" height="96" src={logoFor("JEPAminnow")}/><span>JEPA<i>minnow</i></span></h1>
          <p>
            <strong>A 179 kB chess engine with an estimated 2,403 Arena Elo.</strong>{" "}
            Trained on just 20,000 games, JEPAminnow uses 9,253 parameters to evaluate chess positions.
            Like <a href="./">JEPAfish</a>, it uses JEPA during training and alpha-beta search during play.
          </p>
          <div className="home-cta">
            <a href="./?play=1&opponent=minnow"><Swords size={20}/>Challenge JEPAminnow</a>
            <a href={paper}><FileText size={17}/>Read the JEPAfish family paper</a>
          </div>
          <div className="home-quick-links">
            <div className="home-download">
              <a href={linux} download><Download size={16}/>Download JEPAminnow</a>
              <span>Linux x86-64 · 179 kB executable</span>
            </div>
          </div>
          <dl className="home-facts">
            <div><dt><a href="#arena-results">Est. Arena Elo</a></dt><dd>2,403</dd></div>
            <div><dt>Parameters</dt><dd>9,253</dd></div>
            <div><dt>Engine file size</dt><dd>179 kB</dd></div>
          </dl>
        </div>
        <Tactic puzzle={puzzle} engine="JEPAminnow"
          prompt="White to move. Can you find mate in one?"
          retry="Try again. Look for a check on the h-file."
          hint="The queen covers g7 and h7. Which piece can deliver check?"
          solution={<><strong>48.Rh6#</strong> The rook gives check and Black’s own rook blocks g8.</>}
          onReplay={solved => setReplayPly(solved ? 95 : 94)}/>
      </div>
      {replayPly !== null && <MinnowReplay id="minnow-0" initialGame={75}
        initialPly={replayPly} close={()=>setReplayPly(null)}/>}
      <section className="home-learning" id="arena-results">
        <div className="home-copy">
          <div className="home-eyebrow">Main Arena · 3,500 games</div>
          <h2>Same NNUE, different training</h2>
          <p>Both engines use the same evaluator architecture and search. Each played 100 games against the other and 100 against each of 17 external opponents.</p>
          <p>JEPAminnow’s estimated rating was 2,403 Elo (95% interval 2,347 to 2,455), aligned to the <a href="https://computer-chess-index.github.io/cci/CCIRatings2.html">Computer Chess Index</a>.</p>
        </div>
        <div className="minnow-results" aria-label="Matched results">
          <div className="home-eyebrow">Matched results · 1,800 games each</div>
          <table>
            <thead><tr><th>Engine</th><th>Arena Elo</th><th>Eval error</th></tr></thead>
            <tbody>
              <tr><th>JEPAminnow</th><td>2,403</td><td>168.77 cp</td></tr>
              <tr><th>NNUE Minnow Benchmark</th><td>2,383</td><td>172.10 cp</td></tr>
            </tbody>
          </table>
          <p>Evaluation error is measured before search and averaged over ten training seeds. Lower is better.</p>
        </div>
      </section>
      <div className="home-research">
        <section>
          <div className="home-eyebrow">Inside the engine</div>
          <h2>12 features per side</h2>
          <p>We sampled four scored positions from each game, giving both engines 80,000 training examples. Both learned their own features without the heuristic labels used by JEPAfish. JEPAminnow also learned to predict the board’s representation four plies ahead.</p>
          <p>Of the 17 external Arena entries, the smallest neural engine above 2,400 Elo was Smallbrain 7. Its evaluator has 394,753 parameters, about 43 times as many as JEPAminnow’s. Smallbrain was also much stronger at 3,192 Elo.</p>
          <a className="home-row" href="./?leaderboard=1&profile=jepaminnow">View Arena results <ChevronRight size={17}/></a>
          <a className="home-row" href="./minnow/games.pgn.gz" download>Download all 3,500 games <Download size={17}/></a>
        </section>
        <section>
          <div className="home-eyebrow">Research findings</div>
          <h2>Where did JEPA help?</h2>
          <p>Predictive representation learning modestly improved NNUE evaluation accuracy at specific training scales, with no additional inference cost.</p>
          <p>For this 9,253-parameter evaluator without heuristic labels, the improvement was statistically significant at every tested size from 15,000 to 60,000 training games. At 5,000 and 10,000 games, we found no clear gain.</p>
          <p>At 20,000 games, JEPA reduced error in nine of ten paired runs. The average reduction was 3.33 centipawns (95% interval 1.24 to 5.42).</p>
          <p>The score-only NNUE reached 2,383 Elo with the same evaluator architecture and search. JEPAminnow’s 20 Elo lead is consistent with the accuracy gain, but the 95% interval (−16 to +55 Elo) leaves the effect on playing strength inconclusive.</p>
          <a className="home-row" href={paper}>Read the JEPAfish family whitepaper <FileText size={17}/></a>
          <a className="home-row" href={source}>Source and test protocol <ArrowUpRight size={17}/></a>
        </section>
      </div>
      <section className="home-install" id="download">
        <div>
          <div className="home-eyebrow">Run JEPAminnow locally</div>
          <h2>One 179 kB executable</h2>
          <p>The predictor runs only during training. The Linux executable includes the evaluator, its weights and search. Unzip the download and add JEPAminnow to a UCI chess interface.</p>
        </div>
        <div>
          <a className="home-row" href={linux} download>Download Linux engine <Download size={17}/></a>
          <p>Requires Linux x86-64 with AVX2, BMI2 and FMA.</p>
        </div>
      </section>
      <div className="home-footer">
        <strong className="arena-wordmark">JEPA<i>fish</i> Arena</strong>
        <a href="./">JEPAfish</a>
        <a href={source}>JEPAminnow source code <ArrowUpRight size={15}/></a>
        <a href="./?openbench=1">OpenBench</a>
      </div>
    </div>
  </main>;
}
