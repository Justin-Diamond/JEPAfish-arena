import React, { useEffect, useState } from "react";
import { ArrowUpRight, Download, FileText, Swords } from "lucide-react";
import { ArenaHeader } from "./Play";
import { logoFor } from "./badges";

const paper = "./minnow/JEPAminnow-Draft.pdf";

export default function MinnowPage() {
  const [draftAvailable, setDraftAvailable] = useState(false);
  useEffect(() => {
    const request = new AbortController();
    fetch(paper, { method: "HEAD", signal: request.signal })
      .then(response => setDraftAvailable(response.ok && response.headers.get("content-type")?.includes("application/pdf")))
      .catch(() => {});
    return () => request.abort();
  }, []);
  useEffect(() => { document.title = "JEPAminnow · JEPAfish Arena"; }, []);
  return <main className="home minnow-page">
    <ArenaHeader page="JEPAminnow"/>
    <div className="home-inner">
      <div className="home-hero">
        <div className="home-intro">
          <div className="home-eyebrow">JEPAfish variant · 179 kB Linux executable</div>
          <h1><img alt="" src={logoFor("JEPAminnow")}/><span>JEPA<i>minnow</i></span></h1>
          <p>Just 20,000 games supplied the training data for this 9,253-parameter evaluator. Paired with alpha-beta search, it reached 2,403 Arena Elo.</p>
          <div className="home-cta">
            <a href="./?play=1&opponent=minnow"><Swords size={18}/>Challenge JEPAminnow</a>
            {draftAvailable && <a href={paper}><FileText size={17}/>Read the draft paper</a>}
          </div>
        </div>
        <section className="minnow-results" aria-label="Matched results">
          <div className="home-eyebrow">Matched comparison</div>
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
          <p>The predictor runs only during training. The 179 kB Linux executable includes the evaluator, its weights and search. It runs on x86-64 with AVX2, BMI2 and FMA.</p>
          <a className="home-row" href="./minnow/JEPAminnow-Linux.zip" download>Download Linux engine <Download size={17}/></a>
          <a className="home-row" href="https://github.com/Justin-Diamond/JEPAfish-arena/tree/main/engine/minnow">Source and test protocol <ArrowUpRight size={17}/></a>
        </section>
        <section>
          <div className="home-eyebrow">Research findings</div>
          <h2>Where did JEPA help?</h2>
          <p>The score-only NNUE reached 2,383 Elo with the same compact evaluator architecture and search. That shared design accounts for much of the playing strength. The 20 Elo lead is uncertain (95% interval −16 to +55).</p>
          <p>The clearest benefit was more accurate evaluation. JEPA reduced error in nine of ten paired runs, by 3.33 centipawns on average (95% interval 1.24 to 5.42).</p>
          <a className="home-row" href="./?leaderboard=1&profile=jepaminnow">View Arena results <ArrowUpRight size={17}/></a>
          <a className="home-row" href="./minnow/games.pgn.gz" download>Download all 3,500 games <Download size={17}/></a>
        </section>
      </div>
    </div>
  </main>;
}
