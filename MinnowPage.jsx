import React, { useState } from "react";
import { ArrowUpRight, ChevronRight, Download, FileText } from "lucide-react";
import MinnowReplay from "./MinnowReplay";

const puzzle = {
  fen: "6rk/1p2Q3/6R1/7P/p1P5/P3P3/5N1K/8 w - - 3 48",
  move: "g6h6",
  opponent: "NNUE Minnow",
};
const linux = "./minnow/JEPAminnow-Linux.zip";
const source = "https://github.com/Justin-Diamond/JEPAfish-arena/tree/main/engine/minnow";
const paper = "./JEPAfish-Study.pdf";

export default function MinnowDetails({Tactic}) {
  const [replayPly, setReplayPly] = useState(null);
  return <details className="minnow-details">
    <summary>Explore JEPAminnow’s results, games and training</summary>
    <div className="home-learning">
      <div className="home-copy">
        <div className="home-eyebrow">JEPAminnow · Main Arena</div>
        <h2>Same evaluator, different training</h2>
        <p>JEPAminnow and its benchmark played 100 games against each other and 100 each against 17 external opponents. Minnow’s estimated rating was 2,403 Elo (95% interval 2,347 to 2,455).</p>
        <a className="home-row" href="./?leaderboard=1&profile=jepaminnow">View Arena results <ChevronRight size={17}/></a>
        <a className="home-row" href="./minnow/games.pgn.gz" download>Download all 3,500 games <Download size={17}/></a>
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
    </div>
    <div className="home-learning">
      <div className="home-copy">
        <div className="home-eyebrow">Training · 80,000 positions</div>
        <h2>What did Minnow learn?</h2>
        <p>Both engines learned to score four positions per game without heuristic labels. Minnow also learned to predict the features of the position four plies ahead. Only training uses this extra task.</p>
        <p>At 20,000 games, Minnow reduced error in nine of ten paired runs. The mean reduction was 3.33 centipawns (95% interval 1.24 to 5.42). The interval for playing strength ranged from −16 to +55 Elo.</p>
        <a className="home-row" href={paper}>Family whitepaper (PDF) <FileText size={17}/></a>
        <a className="home-row" href={source}>Source and test protocol <ArrowUpRight size={17}/></a>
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
      <section className="home-install" id="minnow-download">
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
  </details>;
}
