# Engine artwork and dashboard markers

**JEPAfish logos** · [Transparent](../jepafish-paper.png) · [White](../jepafish-white.png) · [Cream](../jepafish.png)

All three PNGs use the same 1,254 × 1,254 artwork. The Arena uses cream and the whitepaper uses the transparent original. The engine downloads contain no logo files.

**Share JEPAfish** · [X and link preview, 1,280 × 640](https://jepafish.com/logos/jepafish-share.png?v=5) · [Instagram Story, 1,080 × 1,920](https://jepafish.com/logos/jepafish-story.png?v=5) · [Captions](https://github.com/Justin-Diamond/JEPAfish-arena/blob/main/public/logos/social-posts.md)

Link to [jepafish.com](https://jepafish.com/) when posting. Both graphics include a QR code to the Arena. The record covers [100 games against Stockfish 19 at its 2,400 setting](https://jepafish.com/?games=840).

The Windows executable in the [v0.1.0 release](https://github.com/Justin-Diamond/JEPAfish/releases/tag/v0.1.0) is 1,460,736 bytes (1.46 MB). The ZIP download is 1.02 MB. The [2,414 Elo rating](https://jepafish.com/?leaderboard=all) is local to the Arena.

“First” refers to one specific use of JEPA in public chess engines reviewed through December 20, 2026. JEPAfish [trains and exports a four-ply predictor alongside its NNUE](https://github.com/Justin-Diamond/JEPAfish/blob/0474b8efa285ff95c85d6b23432414de6a6bd611/training/dozen_million.py#L217-L248). At each turn, [the predicted change across 384 features sets the initial alpha-beta window](https://github.com/Justin-Diamond/JEPAfish/blob/0474b8efa285ff95c85d6b23432414de6a6bd611/engine/search.hpp#L647-L670). An earlier project, Saccadion, [uses forecasts to rank moves](https://github.com/vash-001/Saccadion/blob/521e7d6708574657a0fb607407f01ad1cc6a88d7/crates/saccadion-nn/src/stream_b.rs#L992-L1014) and [sets its window using a separate sharpness estimate](https://github.com/vash-001/Saccadion/blob/521e7d6708574657a0fb607407f01ad1cc6a88d7/crates/saccadion-search/src/search.rs#L1784-L1804). Earlier undocumented implementations may exist.

The original JEPAfish artwork and Arena markers follow the [JEPAfish Personal and Research License](https://github.com/Justin-Diamond/JEPAfish/blob/main/LICENSE). Retain credit to **Justin Diamond, JEPAfish** when sharing. [Commercial use requires a separate license](mailto:justindiamondhq@gmail.com?subject=JEPAfish%20commercial%20license). Third-party marks retain their own terms.

The dashboard uses project artwork to identify the engines in the comparison. The images below are unchanged copies. Each project or artist retains its rights. These links document the source of the artwork. They do not imply sponsorship or grant separate permission to reuse the marks.

| Engine | Displayed image | Source and credit |
| --- | --- | --- |
| JEPAfish and local research variants | [Leopardfish holding a pawn](../jepafish.png) | The JEPAfish project uses one family icon. The adjacent name identifies the exact model. |
| Stockfish 16, 19, Lite and rating settings | [Stockfish icon](stockfish.png) | [Stockfish](https://stockfishchess.org/) credits Klein Maetschke. The [official README](https://github.com/official-stockfish/Stockfish#readme) uses this [128 px icon](https://stockfishchess.org/images/logo/icon_128x128.png). |
| Arasan | [Arasan wordmark](arasan.gif) | Jon Dart, [Arasan](https://www.arasanchess.org/). [Site header](https://www.arasanchess.org/arasan2.gif). |
| Koivisto | [Koivisto logo](koivisto.png) | [Koivisto project](https://github.com/Luecx/Koivisto). [Logo file in the project repository](https://github.com/Luecx/Koivisto/blob/6de225ad856d35c365ec5dd5789351ba1374bf59/logo/KoivistoLogo.png). |
| Reckless | [Reckless image](reckless.png) | [Reckless project](https://github.com/codedeliveryservice/Reckless#readme). [README artwork](https://github.com/user-attachments/assets/545d3859-c813-49b4-ba0c-9d79d0da89ce). |
| Lc0 | [Leela Chess Zero logo](lc0.svg) | [Leela Chess Zero](https://lczero.org/). [Homepage logo](https://lczero.org/images/logo_v2.svg). |
| ChessJEPA Difference | [ChessJEPA banner](chessjepa.png) | [Antix5, ChessJEPA](https://github.com/Antix5/ChessJEPA#readme). [README banner](https://github.com/Antix5/ChessJEPA/blob/43c9a621def7448978e0f7bfc9c0e991ec8ffb0f/figures/knight.png). |
| RubiChess | [RubiChess preview](rubichess.png) | [Andreas Matthies, RubiChess](https://github.com/Matthies/RubiChess). [Project repository preview image](https://repository-images.githubusercontent.com/98617239/0015db00-ba4a-11ea-9bdd-ae4dcfe49112). |

## Dashboard-only markers

The [network rook](benchmark-nnue.svg) is an original JEPAfish Arena marker for NNUE Benchmark and earlier supervised baselines. Its three linked nodes represent the neural evaluator.

The [ChessDux marker](chessgpt.svg) identifies the autoregressive Transformer in JEPAfish Arena.

The [masked bishop](lewm.svg) is an original Arena marker for LeWM-Chess in the Arena.

The JEPAfish dashboard uses its own geometric indicators for [TinyPawn](https://github.com/Xtardy/tinypawn). The [D pawn](tinypawn-david.svg) indicates David and the [G pawn](tinypawn-goliath.svg) indicates Goliath. These are unofficial interface symbols.

The dashboard displays initials for [Berserk](https://github.com/jhonnold/berserk), [PlentyChess](https://github.com/Yoshie2000/PlentyChess), [Smallbrain](https://github.com/Disservin/Smallbrain), [Stormphrax](https://github.com/Ciekce/Stormphrax) and [Weiss](https://github.com/TerjeKir/weiss). It also generates initials for unknown labels. It never loads remote images from a game record.
