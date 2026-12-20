# Windows memory during short UCI searches

The portable **JEPAfish v1** engine peaked at **25.06 MiB** across startup and eight short searches. The two single-pass TinyPawn policies had smaller working sets. All 15 processes returned a legal move on all eight positions.

| Engine | Peak working set, MiB | Peak bytes |
| --- | ---: | ---: |
| TinyPawn David | 4.785 | 5,017,600 |
| TinyPawn Goliath | 10.000 | 10,485,760 |
| **JEPAfish v1** | 25.062 | 26,279,936 |
| Weiss 2 | 26.426 | 27,709,440 |
| Smallbrain 7 | 29.160 | 30,576,640 |
| Reckless 0.9.0 | 40.383 | 42,344,448 |
| Stormphrax 8 | 44.480 | 46,641,152 |
| Koivisto 9 | 52.227 | 54,763,520 |
| PlentyChess 8 | 58.777 | 61,632,512 |
| Arasan 26.1 | 64.930 | 68,083,712 |
| Stockfish 16 | 66.086 | 69,296,128 |
| Berserk 14 | 73.648 | 77,225,984 |
| Lc0 0.32.1 | 102.426 | 107,401,216 |
| RubiChess 20240817 | 193.527 | 202,928,128 |
| Stockfish 19 | 321.301 | 336,908,288 |

## What the numbers cover

Each row is one observation of the engine process from launch through its eighth result. The harness queries the Windows [PeakWorkingSet64 counter](https://learn.microsoft.com/en-us/dotnet/api/system.diagnostics.process.peakworkingset64) before sending `quit` and divides bytes by 1,048,576. The [machine-readable results](runs/memory.json) are rounded to three decimal places.

A brief allocation while loading a model or resizing the hash can determine the peak. Windows counts resident pageable memory, which can include shared code and exclude mapped pages that have yet to be touched. Large-page allocations are outside this counter. This explains why a process can show a peak below the size of its executable. See [Microsoft’s working-set definition](https://learn.microsoft.com/en-us/windows/win32/memory/working-set). These observations do not establish sustained memory consumption, a minimum hardware requirement or the total memory of the tournament workers. The [deployment inventory](RIVAL_ARCHITECTURES.md) measures file sizes separately.

## Reproduce

Run `.venv\Scripts\python.exe -B bench/memory.py` from the repository root on Windows with the [portable release](release/JEPAfish-v1.zip) extracted into `release/JEPAfish-v1` and the opponent files listed in the [inventory](bench/rival_architectures.json) under `.rivals`.

- The [probe](bench/memory.py) runs one UCI engine at a time. It uses the first eight starts in [confirmation50.txt](bench/confirmation50.txt), in file order. Each start gets its full opening history, a fresh UCI game token and a 20 ms move request. The process persists for all eight searches. No tournament games are played.
- Thread count is one and hash size is 16 MiB wherever the engine exposes those options. Both TinyPawn policies expose neither and run a fixed forward pass. Lc0 uses one thread, CPU DNNL, `791556.pb.gz`, a minibatch of one and 10,000 NN cache entries. The three common OpenMP, MKL and OpenBLAS thread limits are set to one.
- Rival-specific settings come from [championship.py](bench/championship.py). The probe disables opening books and position learning where supported. Stockfish runs unrestricted. The candidate loads both JEPAfish weight files automatically and reports foresight mode on every probe. The separate ChessJEPA runtime is excluded by design.
- The [existing process reader](bench/speed.py) samples only the engine PID. The Python harness, desktop and unrelated processes are outside the measurement. Other system activity and startup allocations can affect repeated runs.

The portable executable’s SHA-256 is `82e5950ea2128fb80d64f106981b73277d598d3fc08e0844431e291c7bdfc8e1`. The opening file’s SHA-256 is `e45db31d874e77ee6a8842b925387bb1591bacda868ea3b7fc74e845047b76a7`.
