# Which numbers actually choose a move?

**Published JEPAfish uses a learned position score, fixed chess rules and a small forecast adjustment. Its four displayed concepts help train the shared encoder. Their displayed values have no direct role in scoring a move.** The 48,000-game JEPA-first experiment makes the four concepts account for the whole static evaluation. It scored 1 win and 39 losses against the original hybrid trained on the same games. Keep the hybrid for play.

## Inside the published engine

NNUE describes how the engine efficiently represents the pieces on the board. JEPA describes one way we train that representation and predict how it will change. They share weights. The engine never calls a separate Benchmark NNUE.

1. **Train the representation.** An encoder turns piece locations into 512 numbers. Training rewards it for supporting an annotated position score, estimates of four concepts for each side, and prediction of another encoder's representation of the recorded board four plies later. For example, it might be useful to distinguish a secure extra pawn from one likely to disappear in a trade. This example illustrates the training signal. We have no evidence that a specific hidden number means “secure pawn.”
2. **Evaluate a board.** One learned output converts the 512 numbers directly to a chess score. Eight other outputs estimate the four concepts for White and Black. A separate formula gives pieces fixed values of 100, 320, 330, 500 and 900 centipawns, plus square bonuses for pawn advancement, centralized minor pieces and rooks on the seventh rank. Kings favor the center below 14 pieces and the edge otherwise. The static score averages the learned score and this formula, truncating toward zero.
3. **Compare candidate moves.** For each legal move at the root, the engine makes that move and predicts a future representation from the resulting board. It reads the same learned score from both representations, from the mover's perspective. Divide the predicted change by 12, truncate toward zero, and cap at ±16 centipawns. This adjusts the candidate's search window and returned score. Immediate terminal moves and mate scores have safeguards. Ordinary descendants use the static evaluation. Alpha-beta searches legal lines and decides which move to play.

The engine selects the forecast horizon once at the root. It uses four plies in check, with a promotion available or at least four captures, eight with no captures and six otherwise. A ply is one move by one side. The forecast does not add plies to the searched depth. The displayed forecast starts from the board on screen. The adjustment for each move starts one ply later.

**Worked example.** In the [Arena after 12...g5](https://justin-diamond.github.io/JEPAfish/?test=264&game=1&ply=24&view=projection&overview=1), the neural value is +34 cp for White. The rules give −30 cp, so the static evaluation is +2 cp. With 8,000 nodes from that FEN, the hybrid chooses 13.Bg3. After Bg3 its neural value is +36 cp, and its six-ply forecast is +30 cp. The −6 cp change is too small to give that move a penalty after integer division. Other candidates get their own adjustments.

## Direct tests of what matters at play time

Each intervention used a fresh search, one thread, a 16 MB hash table and 8,000 nodes on the same 300 opening positions. These comparisons hold trained weights fixed except for the named intervention.

| Intervention | Changed choices | Interpretation |
|---|---:|---|
| Zero the eight published concept outputs after training | 0 / 300 | Same scores, principal variations, depths and forecast adjustments |
| Zero the published neural score output | 194 / 300 | Removes both the neural half of the static score and its forecast adjustment |
| Disable only the published forecast adjustment | 25 / 300 | The forecast affects some decisions even with the same current evaluator |
| Disable only the pilot forecast adjustment | 21 / 300 | A predicted change in concept scores can alter the move |

These are sensitivity tests. A different move can be better or worse. Erasing an output after training cannot measure the value of training the encoder with that task. The interventions used temporary copies. Published weights and leaderboard entries are unchanged.

## The JEPA-first pilot

**First learn to predict, then learn to name the concepts.** The encoder started from scratch on 48,000 games from the April 2016 Lichess sample. The 2,583,267 training starts were disjoint by game from 2,000 validation games. The encoder used four-ply prediction with a slowly updated target, 12% masking and a variance penalty for six epochs. It never received evaluation, result or concept labels. We tied 32 of 256 channels across squares for each colored piece type so the network could represent counts without learning square-specific copies.

We froze that encoder, verified its checksum and fitted eight linear readouts to deterministic concept labels. Three 512 → 64 → 512 predictors then learned to predict the future representation and concept labels with the same frozen decoder at 4, 6 and 8 plies. This makes the encoder self-supervised and the full pilot partly supervised. The model sees piece placement and side to move. Legal move generation also knows castling rights and en passant.

| Concept | Training target for each side | Contribution per unit of White minus Black |
|---|---|---:|
| Material | Pawns, knights, bishops, rooks and queens worth 1, 3, 3, 5 and 9 | 100 cp |
| Space | Distinct attacked squares in the opposing half, scaled from 32 to 100 | 1 cp |
| Activity | Non-pawn, non-king attacks excluding friendly destinations, capped at 48 and scaled to 100 | 2 cp |
| King safety | 65 plus 11 per adjacent friendly pawn minus 16 per attacked king or neighboring square, clipped to 0–100 | 1 cp |

Every contribution uses a model estimate. We chose the weights to match the earlier convolutional pilot. The engine stores their algebraic sum as one row for speed and validates it when loading the file. There is no separately learned scalar, residual or piece-square blend. The same sum scores the current board and the forecast. The root uses the same capped adjustment as the hybrid.

The pilot stores 399,817 FP32 numbers in 1,599,268 bytes. There are 375,112 independent parameters after accounting for tied copies and the derived score row. The Windows executable adds 740,352 bytes, bringing the playable files to 2.34 MB in decimal units. The runtime hash table is separate.
