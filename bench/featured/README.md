# The queen capture that changed the result

[Replay game 22 from the critical board](https://justin-diamond.github.io/JEPAfish/?test=274&game=22&ply=53) · [All 14 wins](wins.pgn) · [Position checks](wins.json)

The million-game JEPAfish scored 14 wins, 10 draws and 76 losses in OpenBench calibration match 274 against Stockfish 19 with strength limiting enabled and UCI Elo set to 2800. Both players were asked for 20 ms per move. These calibration games sit outside the round robin.

Game 22 was the shortest win at 58 plies. With White, the limited Stockfish played 27.Rfc1 and expected 27...gxf2+ 28.Kf1. **JEPAfish instead played 27...Qxf2+!** The queen covers f1, and the pawn stays on g3 to guard h2. After the forced 28.Kh1, **28...Rxh3+!** drew the bishop off g2. White had to play 29.Bxh3, clearing the way for 29...Qh2#.

JEPAfish reported the entire mate at depth five after 6,097 nodes. It applied zero forecast correction to the mating score. The unrestricted judge preferred 27.d4 for White (+527 cp) and found mate against 27.Rfc1. This is a selected example of tactical search following a mistake. It cannot establish an advantage from forecasting or a rating of 2800.

## Review method

We replayed all 14 winning PGNs. For each win we checked eight JEPAfish decisions, five evenly spaced from the first post-book turn through the fourth-last turn, then the last three. We used a 60,000-node limit per search. We also checked nine selected positions from games 22 and 10 at a 600,000-node limit. Game 10 features a rook sacrifice on d1 to win a queen.

The judge was unrestricted Stockfish 19 on one thread with a 16 MiB hash. Each search started fresh with the full game history. We first allowed every legal move, then forced the played move in a separate search. For selected positions we also searched all alternatives together with the played move excluded. Node limits are requests. The JSON stores actual node counts and lines. Head-to-head move agreement is descriptive because the sample includes only wins and overrepresents mating turns.

The JSON counts plies already played. Judge scores are from the mover’s perspective. The original replay fields in `recorded` use White’s perspective. For example, `mate: -3` in Black’s original report and `mate: 3` in the review both mean Black mates in three. Separate searches can yield different scores for the same move.

Run `python bench/featured/review.py --verify` with python-chess installed to check all games, moves, variations and the featured line offline. Running without the flag regenerates the files from the original local match, replays, model files and matching judge binary. The search cache resides under `runs/featured-274/`.
