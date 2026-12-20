# JEPA forecasts at 2, 4, 6 and 8 plies

**Eight plies gave the biggest improvement over keeping the current position's estimates unchanged.** It reduced average concept error by 14.2%. Two plies gave the lowest absolute error. The longer forecast has more time for the position to change. These results measure how well JEPA anticipates played human continuations. Playing strength and search depth require separate tests.

One ply is a move by one player. Persistence keeps the current embedding and concept estimates. Gains are percentage reductions in error against persistence at the same horizon.

| Plies ahead | Concept MAE, persistence → forecast | Gain | Latent MSE, persistence → forecast | Gain |
|---:|---:|---:|---:|---:|
| 2 | 0.05765 → 0.05499 | 4.62% | 0.00816 → 0.00779 | 4.55% |
| 4 | 0.07619 → 0.07041 | 7.58% | 0.01278 → 0.01189 | 6.99% |
| 6 | 0.09156 → 0.08153 | 10.96% | 0.01669 → 0.01517 | 9.12% |
| 8 | 0.10529 → 0.09035 | 14.19% | 0.02013 → 0.01789 | 11.11% |

## What improved

At eight plies the largest relative gain was in **material**, with mean error down from 3.02 to 2.23 pawns per side. At two plies the biggest gain was in **activity**. The table shows mean absolute error, averaged across both sides. The overall concept metric above divides material by 40 and the other three by 100 before averaging.

| Concept | 2 plies | 4 plies | 6 plies | 8 plies |
|---|---:|---:|---:|---:|
| Material, pawns | 0.844 → 0.841 | 1.54 → 1.42 | 2.27 → 1.87 | 3.02 → 2.23 |
| Space, points | 5.18 → 4.92 | 6.52 → 6.05 | 7.54 → 6.84 | 8.38 → 7.47 |
| Activity, points | 6.85 → 6.36 | 8.79 → 7.88 | 10.22 → 8.92 | 11.41 → 9.72 |
| King safety, points | 8.92 → 8.61 | 11.31 → 10.69 | 13.19 → 12.18 | 14.78 → 13.37 |

## Matched experiment

Each independent 66,112-parameter predictor used the same fresh initialization, data order and three epochs, with the HQ JEPA encoder and readouts frozen. The encoder originally trained at four plies. We used the same 2,391,267 training and 98,199 validation starts for every horizon, requiring eight further plies in the same game. The validation games were also used for HQ checkpoint selection, so this is a validation comparison. Each head predicts directly from the current position.

Run `.venv/Scripts/python training/horizons.py` from the project root to reproduce the [full metrics](models/horizons.json) and three standalone predictor files.

Run the same command with `--six` for [the six-ply head](models/horizon6.json). Then run `.venv/Scripts/python training/flex.py --six` to package the fixed-six control and the three-head [JEPAfish engine](ADAPTIVE.md). These heads share the same HQ evaluator.
