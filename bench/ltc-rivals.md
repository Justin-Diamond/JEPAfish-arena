# Additional opponents for the 60 + 0.6 Arena

The expanded tournament uses the same six external players as the 20 ms
matches listed below. Four run their original Windows executables under
Wine. The other two run on the CPU with the same pretrained weights and
move selection policies. All six expose their earlier UCI identities and
options. The two CPU exports have new hashes because the inference runtime
changed.

| Player | Earlier OpenBench match | Runtime for the longer clock |
|---|---:|---|
| Arasan 26.1 | 634 | AVX2 binary, separate Arasan v8 network, own book and position learning disabled |
| Stormphrax 8 | 646 | Zen 2 binary with 2 ms move overhead |
| RubiChess 20240817 | 648 | AVX2 binary, original NNUE file, 2 ms move overhead |
| ChessDux | 659 | Original ChessDux UCI executable and weights |
| ChessJEPA Difference | 665 | Antix5 update 1,750, FP32 CPU evaluation of legal replies |
| LeWM-Chess | 684 | LeWM v2, FP32 CPU policy on the current position |

The controller requests one thread and a 16 MiB hash table where the engine
supports those options. Both Python policies use a single CPU thread. They
select one move per invocation without iterative deepening, so they cannot
trade extra time for a deeper search. Reported times include inference.

## Verifying the exported models

**LeWM-Chess.** The [pinned upstream Space](https://huggingface.co/spaces/fanXvirat/LeWM-chess/tree/9c73b242795650ba2e90ea97228abcd340657362)
selects the highest-scoring legal move from its encoder, projection and
policy head. The exporter loads the verified full checkpoint and exports
that computation. The upstream renderer supplies the normalized pixels for
each of the 13 possible occupants on each square color. The exporter
checked every input pixel and every move against the original policy on
103 positions, including both promotion colors and 50 opening continuations.
All matched. The export also reproduced all 1,628 move choices by LeWM
across the 100 games of match 684. The inactive action, prediction and
value heads have no part in this move selection.

**ChessJEPA Difference.** The [Antix5 demo](https://github.com/Antix5/ChessJEPA/blob/43c9a621def7448978e0f7bfc9c0e991ec8ffb0f/demo/index.html)
provides the original ONNX graph. The CPU adapter preserves the immediate
mate check, draw handling, sorted legal moves, score clamping and difference
rule. For CPU inference it groups independent 4 × 4 matrices together.
Fixed binary matrices produce the same row and column sums by addition
in the original order. The exporter checks these mappings on all 16 basis
matrices. All 24 normalization blocks still run 20 rounds each, with
unchanged learned tensors. Both CPU graphs returned identical scores
for all 1,759 legal children across the 50 tournament openings, including
both outputs per board. The CPU adapter also reproduced the first Antix5
move in all 100 archived games of match 665. A nine-position pilot on a DigitalOcean worker
returned 552 identical FP32 scores across 276 candidate boards. Mean time
per position fell from 1,586 to 807 ms in that pilot. These are timing
probes outside the standings. Floating-point implementations on different
hardware can still disagree on close scores.

## Rebuilding locally

Use the verified external engine files from the original Arena. Their
checksums, the CPU graph checksums and the exact Linux wheel hashes are in
[ltc_rivals_extra.py](ltc_rivals_extra.py). The [LeWM setup](lewm/README.md)
documents the source checkout. The local exporter uses PyTorch 2.11.0,
ONNX 1.24.0, NumPy 2.5.5, ONNX Runtime 1.32.0 and chess 2.0.0.
With the original local Arena environment active, run

```powershell
python -B bench/ltc_lewm_export.py
python -B bench/ltc_antix_export.py --verify
python -B bench/ltc_rivals_extra.py --prepare
python -B bench/ltc_rival_audit.py
```

The second command compares both graphs on every legal child of the
[50 openings](final50.txt). The third command stages the two UCI hosts and
the pinned Linux x86-64 Python 3.13 runtime libraries. The last command uses
the original replays to compare all LeWM decisions in match 684 and the
first Antix5 decision in each game of match 665. The normal full-field
packer validates those inputs and bundles both versions of the Antix5 graph.
The Arena importer separately checks the executable or UCI host and its
adjacent weights against the recorded per-match hashes.
