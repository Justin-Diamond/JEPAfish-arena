import React, { useEffect } from "react";
import { ArrowUpRight, Download, FileText, Swords } from "lucide-react";
import { ArenaHeader } from "./Play";
import { logoFor } from "./badges";

const paper = "./minnow/JEPAminnow-Draft.pdf";

export default function MinnowPage() {
  useEffect(() => { document.title = "JEPAminnow · JEPAfish Arena"; }, []);
  return <main className="home minnow-page">
    <ArenaHeader page="JEPAminnow"/>
    <div className="home-inner">
      <div className="home-hero">
        <div className="home-intro">
          <div className="home-eyebrow">JEPAfish variant · 179 kB Linux executable</div>
          <h1><img alt="" src={logoFor("JEPAminnow")}/><span>JEPA<i>minnow</i></span></h1>
          <p>We trained a 9,253-parameter NNUE on just 20,000 games. With alpha-beta search, JEPAminnow reached 2,403 Arena Elo.</p>
          <div className="home-cta">
            <a href="./?play=1&opponent=minnow"><Swords size={18}/>Challenge JEPAminnow</a>
            <a href={paper}><FileText size={17}/>Read the draft paper</a>
          </div>
        </div>
        <section className="minnow-results" aria-label="Matched results">
          <div className="home-eyebrow">Same NNUE and search · two training methods</div>
          <table>
            <thead><tr><th>Engine</th><th>Arena Elo</th><th>Eval error</th></tr></thead>
            <tbody>
              <tr><th>JEPAminnow</th><td>2,403</td><td>168.77 cp</td></tr>
              <tr><th>NNUE Minnow Benchmark</th><td>2,383</td><td>172.10 cp</td></tr>
            </tbody>
          </table>
          <p>Each engine played 1,800 games. JEPAminnow’s 95% interval spans 2,347–2,455 CCI-aligned Elo. Error measures position scores before search, averaged over ten training seeds. Lower error is better.</p>
        </section>
      </div>
      <div className="home-research">
        <section>
          <div className="home-eyebrow">Inside the engine</div>
          <h2>12 features per side</h2>
          <p>We sampled four scored positions from each game, giving both engines 80,000 training examples. Both learned their own features without the heuristic labels used by JEPAfish. JEPAminnow also learned to predict the board’s representation four plies ahead.</p>
          <p>Of the 17 external Arena entries, the smallest neural engine above 2,400 Elo was Smallbrain 7. Its evaluator has 394,753 parameters, about 43 times as many as JEPAminnow’s. Smallbrain was also much stronger at 3,196 Elo.</p>
          <p>The predictor runs only during training. The 179 kB Linux executable includes the evaluator, its weights and search. It runs on x86-64 with AVX2, BMI2 and FMA.</p>
          <a className="home-row" href="./minnow/JEPAminnow-Linux.zip" download>Download Linux engine <Download size={17}/></a>
          <a className="home-row" href="https://github.com/Justin-Diamond/JEPAfish-arena/tree/main/engine/minnow">Source and test protocol <ArrowUpRight size={17}/></a>
        </section>
        <section>
          <div className="home-eyebrow">Research findings</div>
          <h2>Where did JEPA help?</h2>
          <p>Predictive representation learning modestly improved NNUE evaluation accuracy at specific training scales, with no additional inference cost.</p>
          <p>For this 9,253-parameter evaluator without heuristic labels, the improvement was statistically significant at every tested size from 15,000 to 60,000 training games. At 5,000 and 10,000 games, we found no clear gain.</p>
          <p>At 20,000 games, JEPA reduced error in nine of ten paired runs. The average reduction was 3.33 centipawns (95% interval 1.24 to 5.42).</p>
          <p>The score-only NNUE reached 2,383 Elo with the same evaluator architecture and search. JEPAminnow’s 20 Elo lead is consistent with the accuracy gain, but the 95% interval (−16 to +55 Elo) leaves the effect on playing strength inconclusive.</p>
          <a className="home-row" href="./?leaderboard=1&profile=jepaminnow">View Arena results <ArrowUpRight size={17}/></a>
          <a className="home-row" href="./minnow/games.pgn.gz" download>Download all 3,500 games <Download size={17}/></a>
        </section>
      </div>
    </div>
  </main>;
}
