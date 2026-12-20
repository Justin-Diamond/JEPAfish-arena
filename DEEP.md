# Search depth benchmark

arena.nnue in tuned mode on 48 distinct positions. One search thread, 16 MiB of hash cleared before every search.

| Requested depth | Reached | Median selective depth | Median nodes | Median ms | Mean ms | Nodes/s | Same move at next depth |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 2 | 47/48 | 6.5 | 309.0 | 0.596 | 0.643 | 583,366 | 60.4% |
| 3 | 47/48 | 8 | 915.5 | 0.814 | 0.967 | 1,214,030 | 79.2% |
| 4 | 47/48 | 10 | 2,613.0 | 1.644 | 1.885 | 1,709,612 | 62.5% |
| 5 | 46/48 | 12 | 7,319.0 | 3.528 | 4.718 | 2,165,401 | 79.2% |
| 6 | 45/48 | 13 | 15,075.0 | 6.050 | 9.092 | 2,296,239 | 77.1% |
| 7 | 45/48 | 15 | 39,821.5 | 16.469 | 19.331 | 2,418,611 | 81.2% |
| 8 | 43/48 | 16 | 85,196.0 | 34.991 | 40.464 | 2,426,785 | 93.8% |
| 9 | 42/48 | 18.5 | 134,333.5 | 55.087 | 73.423 | 2,441,161 | 93.8% |
| 10 | 42/48 | 20 | 248,661.5 | 116.034 | 155.928 | 2,407,277 | 85.4% |
| 11 | 42/48 | 22 | 566,452.5 | 214.986 | 316.494 | 2,447,164 | 95.8% |
| 12 | 42/48 | 22 | 877,823.5 | 333.530 | 645.001 | 2,487,207 | — |

Peak working set was 22.66 MiB for the engine process.

Timing runs from go to bestmove, including UCI transfer. Warmup, setup and clearing are excluded. A forced mate can end search early. Agreement measures move stability. Use matches to assess playing strength.

## Positions

Seed 81. Openings are spread across first replies. Middlegames use plies 34–62 with at least 18 pieces. Late positions have at most 12 pieces from ply 60 onward. Each replay contributes at most one position, with at least two legal moves. FEN starts omit repetition history.

| Stage | Source | Ply | FEN |
|---|---|---:|---|
| opening | combined.txt / H0872 Knight Opening | 16 | r2q1rk1/ppp1p1bp/2np1np1/5b2/8/3P1NP1/PPPN1PBP/R1BQ1RK1 w - - 0 9 |
| opening | combined.txt / H1310 Larsen | 11 | rnbq1rk1/ppp1ppbp/3p1np1/8/3P4/1PP3P1/PB2PPBP/RN1QK1NR b KQ - 0 6 |
| opening | combined.txt / H0525 e4 b6 | 10 | rn1qk2r/pbpp1ppp/1p2pn2/8/1b1PP3/2NB1N2/PPP2PPP/R1BQK2R w KQkq - 3 6 |
| opening | combined.txt / H0011 Knight Opening | 12 | r1bqkb1r/ppp2pp1/2n2n1p/4p3/3p4/3P1NP1/PPPBPPBP/RN1Q1RK1 w kq - 2 7 |
| opening | combined.txt / H0021 Dutch | 12 | rnbq1rk1/ppppb1p1/4pn1p/5pB1/2PP3P/2N2N2/PP2PPP1/R2QKB1R w KQ - 0 7 |
| opening | combined.txt / H1043 Knight Opening | 16 | rn1q1rk1/pb2bppp/1pp1pn2/3p4/2P5/1P1P1NP1/PB2PPBP/RN1Q1RK1 w - - 1 9 |
| opening | combined.txt / H0823 Indian Game | 15 | rnbq1rk1/pp3ppp/3bpn2/3p4/2pP4/P1N1PNB1/1PP1BPPP/R2QK2R b KQ - 5 8 |
| opening | combined.txt / H1178 Scandinavian | 14 | rnbqk2r/p1p2ppp/1p1bpn2/8/2BP4/2N1BN2/PPP2PPP/R2QK2R w KQkq - 0 8 |
| opening | combined.txt / H1391 English | 14 | rnbq1rk1/ppp2pbp/5np1/3p4/3P4/5NP1/PP2PPBP/RNBQ1RK1 w - - 0 8 |
| opening | combined.txt / H1910 Larsen | 10 | r1bqkb1r/ppp1np1p/2np2p1/4p3/4P3/1P1P4/PBPN1PPP/R2QKBNR w KQkq - 0 6 |
| opening | combined.txt / H0730 Caro-Kann | 14 | r3kb1r/ppq1pppp/2n2n2/3p4/3P2b1/2P1BN2/PP2BPPP/RN1QK2R w KQkq - 3 8 |
| opening | combined.txt / H0102 English | 13 | r1bqk2r/1p1pbppp/p1n1pn2/2p5/2P1P3/2N3PP/PP1PNPB1/R1BQK2R b KQkq - 0 7 |
| opening | combined.txt / H0733 Larsen | 10 | rnbqk2r/pp3ppp/4pn2/2bp4/8/1P2P3/PBP2PPP/RN1QKBNR w KQkq - 0 6 |
| opening | combined.txt / H0802 e4 g6 | 12 | rnbq1rk1/ppp1npbp/4p1p1/3p4/2BPP3/2N1BN2/PPP2PPP/R2QK2R w KQ - 0 7 |
| opening | combined.txt / H0980 King's Fianchetto | 12 | rn1qk2r/pbpp1pp1/1p2pn1p/6B1/1b2P3/2NP2P1/PPP2PBP/R2QK1NR w KQkq - 0 7 |
| opening | combined.txt / H0138 Larsen | 14 | r2qkb1r/pp1n1ppp/2p1pnb1/3pN3/6P1/1P2P2P/PBPP1P2/RN1QKB1R w KQkq - 3 8 |
| middlegame | OpenBench 33 / game 519 | 56 | 4nk2/5pp1/p1B1p1p1/7r/1P3b1P/P2R4/2P3P1/3RK3 w - - 7 29 |
| middlegame | OpenBench 33 / game 465 | 35 | r4rk1/1p2b1pp/p1p1p3/3pP2q/PP2pP2/2P1P1P1/3B2QP/R4RK1 b - - 0 18 |
| middlegame | OpenBench 33 / game 347 | 36 | 2rk1b1r/Q1pn2pp/1p1p1p1n/7q/3pP2P/2P2PP1/PP1B2N1/RN3RK1 w - - 0 19 |
| middlegame | OpenBench 33 / game 572 | 39 | r1q4k/1pp2rpp/3p3n/p3P3/4P3/PQNP3P/1P4P1/R4RK1 b - - 0 20 |
| middlegame | OpenBench 33 / game 545 | 44 | 4r1k1/p4ppp/bpnBr3/3R1p2/5P2/1PN4P/P4PP1/3R2K1 w - - 3 23 |
| middlegame | OpenBench 33 / game 394 | 37 | r1b2rk1/pp5p/4ppp1/2qpQ3/3PP3/6PP/PP3PB1/R4RK1 b - - 0 19 |
| middlegame | OpenBench 33 / game 491 | 58 | 2b4k/1p4p1/4p2p/p2p1p2/Pr1n1P2/1P2KBNP/1R6/8 w - - 0 30 |
| middlegame | OpenBench 33 / game 18 | 39 | 4kbr1/pp2p1pp/r3R3/8/2P2B2/1P6/P4PPP/4R1K1 b - - 0 20 |
| middlegame | OpenBench 33 / game 164 | 34 | r5k1/1pp2r1p/6p1/p2q4/3b1B2/6P1/PP2QP1P/R2R2K1 w - - 2 18 |
| middlegame | OpenBench 33 / game 153 | 43 | r1b4Q/1p1k1pRp/p3p3/P1p1P3/5q1P/2NP4/1PP4P/R3K3 b Q - 2 22 |
| middlegame | OpenBench 33 / game 462 | 58 | 3r2k1/1Q4p1/4p2p/4p3/r7/P1nqBP2/6PP/4RR1K w - - 7 30 |
| middlegame | OpenBench 33 / game 2 | 59 | 2kr4/pp1r2pp/8/PP2pQ1P/2q5/4P2N/2P2PPR/4K3 b - - 0 30 |
| middlegame | OpenBench 33 / game 325 | 56 | 7k/p5pp/2p1p3/2Br1p2/P2Pp1nP/P3P3/r1P1KPP1/2R3R1 w - - 7 29 |
| middlegame | OpenBench 33 / game 296 | 45 | r5k1/pp2P1p1/2p3rp/n1Bp1p1n/8/2PB1Pq1/PPQN4/R2K1R2 b - - 3 23 |
| middlegame | OpenBench 33 / game 367 | 58 | 3rk1n1/7r/2pB3p/p3P2p/Ppp1N3/Rn4P1/1P3PKP/5R2 w - - 0 30 |
| middlegame | OpenBench 33 / game 227 | 39 | 1rb1N1nr/pp1p3p/4ppk1/2P1n3/2P1P1P1/6R1/PP2N1BP/2R3K1 b - - 2 20 |
| late | OpenBench 33 / game 313 | 110 | 6k1/6p1/1R6/2p3P1/r5K1/8/8/8 w - - 0 56 |
| late | OpenBench 33 / game 136 | 97 | 3r4/2k5/8/p5p1/1p5p/1Pn2B1P/6P1/6K1 b - - 7 49 |
| late | OpenBench 33 / game 78 | 166 | 8/8/8/4KPk1/8/3N4/8/8 w - - 1 84 |
| late | OpenBench 33 / game 217 | 177 | 3R3Q/8/8/4k3/8/8/5P2/6K1 b - - 0 89 |
| late | OpenBench 33 / game 527 | 98 | 6k1/2p2ppp/8/8/6PK/3q2r1/8/8 w - - 2 50 |
| late | OpenBench 33 / game 306 | 109 | 1kn5/4q3/1pR2R2/p2pP3/5B2/5P2/5K2/8 b - - 0 55 |
| late | OpenBench 33 / game 185 | 148 | 8/8/7k/5rp1/3K4/8/6r1/8 w - - 0 75 |
| late | OpenBench 33 / game 339 | 91 | 7r/1p2k2P/4p1p1/4P3/8/7R/2K2PP1/8 b - - 0 46 |
| late | OpenBench 33 / game 240 | 106 | 8/2n2k1p/3Q4/6K1/P3P1N1/3PPP1P/8/8 w - - 3 54 |
| late | OpenBench 33 / game 460 | 139 | 8/8/3k3P/8/3K4/5r2/3b1P2/1q6 b - - 0 70 |
| late | OpenBench 33 / game 252 | 190 | 8/4pk2/6p1/8/4KP2/8/8/5r2 w - - 30 96 |
| late | OpenBench 33 / game 459 | 121 | 8/2Q5/4N3/p7/8/7K/k7/8 b - - 4 61 |
| late | OpenBench 33 / game 444 | 126 | 8/8/6pk/p1P3N1/P2b1P1p/5P2/3q2K1/8 w - - 3 64 |
| late | OpenBench 33 / game 358 | 113 | 5K2/5N1k/8/7p/3n4/6p1/8/8 b - - 3 57 |
| late | OpenBench 33 / game 299 | 104 | R7/8/3Q4/4P3/5kpp/8/6PP/7K w - - 3 53 |
| late | OpenBench 33 / game 567 | 195 | 8/6k1/6p1/K7/8/3q1b2/8/8 b - - 17 98 |
