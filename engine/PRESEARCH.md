# Forecast-based root ordering

Build with `./engine/build.ps1 -Presearch` and run `./engine/jepa-presearch.exe`.
Set UCI option `Model` to `models/presearch/shared520.nnue` or
`models/presearch/three520.nnue`. Both use the frozen 520-activation
`structure-nq` evaluator. The companion `.nnue.pred` file holds one
distance-conditioned predictor (67,144 parameters) or three independent
predictors (201,432 parameters). Run `./.venv/Scripts/python.exe engine/test_presearch.py`
with the `-Width520` control build available for parity checks.

| UCI Mode | Live forecast use | Distance |
|---|---|---|
| `tuned` | None | — |
| `ordering` | Prioritize quiet root moves | Adaptive |
| `order6` | Prioritize quiet root moves | 6 plies |
| `foresight` | Existing bounded root score correction on legal moves | Adaptive |

The adaptive rule chooses 4 plies if the root is in check, a promotion is legal,
or at least four captures are legal. Otherwise it chooses 8 plies for zero or one
capture and 6 plies for two or three captures. The same distance applies to
every candidate, starting **after** the candidate move. The separate UCI
`forecast` diagnostic starts at the current board. It runs after search even
in `tuned` when a predictor is available. The `predictions` counter includes
only live candidate forecasts.

For each legal quiet candidate, the evaluator encodes the resulting position.
The predictor estimates its future representation at the selected distance.
The value head reads that representation from the opponent's perspective
because the distance is even. Negating the result gives the mover's forecast
in centipawns. A quiet move trailing the best quiet forecast by `d` centipawns
receives `max(0, 3000 - 12*d)` extra history points, capped at 13,499 total
ordering points. Hash moves, captures, promotions and killer moves keep their
original priority. Both ordering modes leave evaluation and search rules
unchanged. A different visit order can still change which moves receive
ordinary late-move reductions or cause alpha–beta cutoffs.
