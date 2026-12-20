# HQ Heuristic JEPA

Extract the archive to one folder. In a UCI chess GUI, select HQ-JEPA.exe as a new engine. The Windows x64 build needs AVX2 and FMA. No GPU, Python, network access or model setup is needed.

Keep arena.nnue beside the executable. This 805,924-byte network is the evaluator. The optional 264,448-byte arena.nnue.pred adds four-ply forecasts to the engine's JSON reports. You can leave it out for a smaller installation with the same move selection in tuned mode.

## Playing settings

The default mode is tuned with one search thread and a 16 MiB transposition table. Use the GUI clock or move time for iterative deepening. At a fixed depth of six the engine usually spends much less time than at seven, with higher costs in difficult positions. A ply means one player's move. The GUI may express the evaluation relative to the player to move.

To use JEPA forecasting explicitly in move selection, keep arena.nnue.pred and select **foresight** in the Mode option. For every candidate the engine predicts how the value will change over four more plies. It applies one twelfth of that change, capped at 16 centipawns in either direction, to the root score. **Guided** uses forecast values to order moves instead. The default **tuned** uses the JEPA-trained value in search and the forecast in its final report. At longer move times all three modes give the next iteration more time when the leading move or evaluation is changing.

## Reading concepts

The engine emits an info string jepa message after each search. Pairs list White and Black, in material, space, activity, king safety order. The neural estimates approximate fixed labels. Material uses 1/3/3/5/9 pawn units. Space measures control in the opponent's half. Activity counts pseudo-legal non-pawn, non-king destinations excluding friendly squares. King safety measures adjacent pawns and attacked squares around the king. Forecast decodes the same four estimates from a predicted future representation learned from played games.

These concept readouts help explain the position. Move selection uses a half-and-half blend of a separate neural value and rule-based evaluation followed by search.

The board and move generator use Disservin's chess-library. See chess-library-LICENSE.txt.
