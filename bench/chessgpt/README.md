# ChessDux UCI opponent

This adapter plays the [ChessDux checkpoint submitted by julesdamidaux](https://huggingface.co/LLM-course/ChessDux/tree/ca92909e33ce0e4b73cc27b78c3ad2e97c3d1785) to the LLM Course Chess Challenge. The model card declares an MIT license. The arena supplies the UCI adapter and deterministic decoding policy. ChessDux is a causal language model trained to predict moves. It provides neither a centipawn evaluation nor a search tree.

## Reproduce

Run these commands from the project root on an x86-64 machine with AVX2 and FMA. The native build uses Zig 0.14.1 and the project's vendored chess move generator. The verification script additionally needs PyTorch and python-chess.

```sh
python bench/chessgpt/build.py
python bench/chessgpt/verify.py
```

Use `--zig PATH` to select the compiler or `--offline` to use a previously downloaded cache. The builder retrieves only the pinned weights, configuration and vocabulary. It checks their SHA-256 hashes before use. No remote Python code runs. Point the arena at `.rivals/chessgpt/chessgpt.exe` on Windows or `.rivals/chessgpt/chessgpt` on Linux. Keep `chessgpt.bin` beside it. This is the original [safetensors file](https://huggingface.co/LLM-course/ChessDux/blob/ca92909e33ce0e4b73cc27b78c3ad2e97c3d1785/model.safetensors) with its filename changed for the arena's artifact tracking.

| Property | Value |
| --- | --- |
| Model revision | `ca92909e33ce0e4b73cc27b78c3ad2e97c3d1785` |
| SHA-256 of weights file | `d3974e6c31c2a539068757d26a4f62a30e2dbc1c2748e72bb3ffb87cd704b293` |
| Parameters | 424,512 float32 values |
| Weight data | 1,698,048 bytes |
| File including header | 1,702,376 bytes |
| Context | 384 tokens, learned absolute positions |
| Architecture | 4 causal transformer blocks, 4 heads of width 24, embedding width 96, feed-forward width 288 |
| Inference | Single CPU thread, tied token embeddings, no sampling or dropout |

The [configuration](https://huggingface.co/LLM-course/ChessDux/blob/ca92909e33ce0e4b73cc27b78c3ad2e97c3d1785/config.json) and [model source](https://huggingface.co/LLM-course/ChessDux/blob/ca92909e33ce0e4b73cc27b78c3ad2e97c3d1785/model.py) specify pre-layer normalization, scaled dot-product attention, GELU and a final layer norm. The native adapter caches keys and values for identical history prefixes only. The independent PyTorch verifier recomputes the entire causal sequence and scores each legal candidate without caching.

## How moves are selected

1. Send `position startpos moves ...` with the full UCI history. The [submitted tokenizer](https://huggingface.co/LLM-course/ChessDux/blob/ca92909e33ce0e4b73cc27b78c3ad2e97c3d1785/tokenizer.py) splits on whitespace. The adapter prepares tokens matching the actual [148-entry vocabulary](https://huggingface.co/LLM-course/ChessDux/blob/ca92909e33ce0e4b73cc27b78c3ad2e97c3d1785/vocab.json). For example, `e2e4 e7e5` becomes `[BOS] WP e2_f e4_t BP e7_f e5_t`. Promotions add a lowercase piece token. Castling uses the king's destination. A standalone FEN supplies the legal board but gives the policy no prior moves, so use the full history for matches.
2. Keep the beginning token and reserve three positions to predict a possible fourth promotion token. If needed, discard the oldest pairs of plies until the prompt fits. This preserves color alignment from the starting position and typically retains 125 or 126 plies. Learned positions restart at zero on each roll.
3. For each legal move, sum the conditional log probabilities of its tokens, each normalized across all 148 vocabulary entries. This ranks complete moves by their joint probability. A shared prefix can be skipped only if its probability is already below the best complete move. Exact ties use lexicographic UCI order. Every legal standard chess move can be encoded. There is no fallback engine, evaluation heuristic, opening book or lookahead.
4. A `go` request returns a single deterministic policy choice regardless of depth, node or time targets. The adapter reports elapsed inference time in whole milliseconds and a one-move PV. It omits score, depth and node counts. A position without legal moves returns `bestmove 0000`.

For diagnostics, `policy` prints the history IDs, all next-token logits and every legal move's joint log probability. The verifier cross-checks these values and ordinary `go` answers on openings, castling, en passant, promotion, cache rewinds and histories through 300 plies.
