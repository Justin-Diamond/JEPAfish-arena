"""Fit the supervised six-horizon control on the frozen 1M Benchmark NNUE.

Use --smoke for a temporary two-block export test, or --cache <root> for the
full two passes. The training loop, horizon sampling, targets and export layout
are shared with oracle384.py. This control starts with fresh predictor weights
and learns only from the future annotated value and four core concept pairs.
"""
from oracle384 import ROOT, main


if __name__=="__main__":
    main(source=ROOT/"models/benchmark384-million/benchmark.nnue",
         folder=ROOT/"models/oracle-benchmark384",benchmark=True,description=__doc__)
