// Only use game counts reported for this checkpoint. Positions, iterations,
// replays and total dataset size do not identify the number of games seen.
const other = {
  "Classical Benchmark": {label:"N/A",note:"All evaluation terms are fixed. No network or training games are used."},
  "LeWM-Chess": {
    label: "10,000 cap",
    note: "The epoch-10 checkpoint sets a 10,000-game limit. It does not record how many distinct games were used.",
    url: "https://huggingface.co/spaces/fanXvirat/LeWM-chess/blob/9c73b242795650ba2e90ea97228abcd340657362/lewm_chess_latest.pt",
  },
  "Lc0 0.32.1": {note:"The bundled network 791556 records 3,116,000 training steps. Its game count is unknown.",url:"https://github.com/LeelaChessZero/lc0/releases/tag/v0.32.1"},
  "ChessDux": {note:"The model card does not give a verified game count for these weights.",url:"https://huggingface.co/LLM-course/ChessDux"},
  "TinyPawn David": {note:"One pass over 418 million positions from Lichess evaluations, with additional targets from Goliath. Unique games are unspecified.",url:"https://github.com/Xtardy/tinypawn/blob/v1/docs/ARCHITECTURE.md"},
  "TinyPawn Goliath": {note:"One pass over 418 million positions from Lichess evaluations. Unique games are unspecified.",url:"https://github.com/Xtardy/tinypawn/blob/v1/docs/ARCHITECTURE.md"},
  "ChessJEPA Difference": {label:"20,000 pool",note:"The training set contains 20,000 games. This snapshot stopped at update 1,750. The number of unique games sampled by then is unknown.",url:"https://github.com/Antix5/ChessJEPA/blob/43c9a621def7448978e0f7bfc9c0e991ec8ffb0f/chapters/01-a-first-model.md"},
  "Weiss 2": {label:"N/A", note:"There is no neural model to train. The size of any data used to tune evaluation coefficients is a separate question."},
  "Stockfish 19": {note:"The release reports hundreds of billions of training positions. The number of distinct games is unspecified.", url:"https://github.com/official-stockfish/Stockfish/releases/tag/sf_19"},
  "Koivisto 9": {note:"The developers describe shared training data with Berserk. They give no game total for this network.",url:"https://github.com/Luecx/Koivisto/releases/tag/v9.0"},
  "Arasan 26.1": {note:"The 26.1 release describes a retrained network, with no game count attached.",url:"https://github.com/jdart1/arasan-chess/releases/tag/v26.1"},
};
export function trainingGames(name,phase) {
  if(name==="JEPAguppy" || name==="NNUE Guppy Benchmark")return {total:10000,label:"10,000",note:"40,000 sampled positions from 10,000 annotated Lichess games."};
  if(name==="JEPAminnow" || name==="NNUE Minnow Benchmark")
    return {total:20000,label:"20,000",note:"80,000 sampled positions from 20,000 annotated Lichess games."};
  if(name==="Stockfish 19 (2400)")name="Stockfish 19";
  if(name==="Classical Eval Benchmark")name="Classical Benchmark";
  if(name==="Antix5 ChessJEPA Difference")name="ChessJEPA Difference";
  if(name==="Leela Chess Zero 0.32.1")name="Lc0 0.32.1";
  const local=/JEPAfish|Benchmark NNUE|NNUE Benchmark|Grid CNN 384|Incremental 384|^Fixed window$|^Four-ply Oracle$/.test(name);
  if(!local) return {label:"Unknown",note:"No verified training game count for this network.",...other[name]};
  const total=/48k/.test(name)?48000:1000000;
  const pending=phase==="Queued"||phase==="Training";
  return {total,label:(pending?"Target ":"")+total.toLocaleString("en-US"),note:pending?
    "Planned training set. The final weights have yet to be verified.":"Training corpus size. Multiple epochs reuse the same games."};
}
