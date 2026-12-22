"""Architecture figures, controlled comparisons and primary sources for the JEPAfish study."""
from html import escape
import json
from pathlib import Path

PUBLIC = Path(__file__).resolve().parents[1] / "public"
import chess
import chess.svg
from home_paper import COPY, install
from types import SimpleNamespace

REPO = "https://github.com/Justin-Diamond/JEPAfish"
BYLINE = f"""<p class="author"><b>Justin Diamond</b> · <a href="https://jepafish.com/">jepafish.com</a> · <a href="{REPO}">JEPAfish source code</a></p>
<p class="contact"><a href="mailto:justindiamondhq@gmail.com">justindiamondhq@gmail.com</a> · <a href="tel:+15165261021">516-526-1021</a> · <a href="https://x.com/justindiamondhq">X Account</a> · <a href="https://www.linkedin.com/in/justin-s-diamond/">LinkedIn</a></p>"""

SOURCES = [
    ("Y. LeCun", "A Path Towards Autonomous Machine Intelligence", "Position paper, version 0.9.2, 2022", "https://openreview.net/pdf/315d43ba26f55357a84cec9a7ed15a6610094f79.pdf"),
    ("M. Assran et al.", "Self-Supervised Learning from Images with a Joint-Embedding Predictive Architecture", "CVPR, 2023", "https://arxiv.org/abs/2301.08243"),
    ("A. Bardes et al.", "Revisiting Feature Prediction for Learning Visual Representations from Video", "arXiv 2404.08471, 2024", "https://arxiv.org/abs/2404.08471"),
    ("M. Assran et al.", "V-JEPA 2: Self-Supervised Video Models Enable Understanding, Prediction and Planning", "arXiv 2506.09985, 2025", "https://arxiv.org/abs/2506.09985"),
    ("A. Bardes, J. Ponce and Y. LeCun", "VICReg: Variance-Invariance-Covariance Regularization for Self-Supervised Learning", "ICLR, 2022", "https://arxiv.org/abs/2105.04906"),
    ("Y. Nasu", "Efficiently Updatable Neural-Network-based Evaluation Functions for Computer Shogi", "28th World Computer Shogi Championship, 2018, p. 12", "https://www.apply.computer-shogi.org/wcsc28/appeal/appeal_180501.pdf#page=12"),
    ("Stockfish contributors", "NNUE", "Stockfish documentation, NNUE PyTorch trainer", "https://official-stockfish.github.io/docs/nnue-pytorch-wiki/docs/nnue.html"),
    ("D. E. Knuth and R. W. Moore", "An analysis of alpha-beta pruning", "Artificial Intelligence 6(4), 293–326, 1975", "https://doi.org/10.1016/0004-3702(75)90019-3"),
    ("T. A. Marsland and F. Popowich", "Parallel Game-Tree Search", "IEEE TPAMI 7(4), 442–452, 1985, Fig. 1", "https://doi.org/10.1109/TPAMI.1985.4767683"),
    ("R. Shams, H. Kaindl and H. Horacek", "Using Aspiration Windows for Minimax Algorithms", "IJCAI, 192–196, 1991", "https://ijcai.org/proceedings/1991/29"),
    ("Stockfish contributors", "Iterative deepening and aspiration windows", "Stockfish 19 source, search.cpp", "https://github.com/official-stockfish/Stockfish/blob/sf_19/src/search.cpp"),
    ("D. Silver et al.", "A general reinforcement learning algorithm that masters chess, shogi, and Go through self-play", "Science 362, 1140–1144, 2018", "https://doi.org/10.1126/science.aar6404"),
    ("C. Koller, J. Fürnkranz and T. Bertram", "RePAIR: Predictive Self-Supervised Representation Learning in Chess", "IEEE Conference on Games, 2026", "https://arxiv.org/abs/2606.11860"),
    ("Antix5", "ChessJEPA, chapter 1. A first model", "Implementation and policy description, commit 43c9a62", "https://github.com/Antix5/ChessJEPA/blob/43c9a621def7448978e0f7bfc9c0e991ec8ffb0f/chapters/01-a-first-model.md"),
    ("fanXvirat", "LeWM-Chess, move selection", "Hugging Face Spaces, revision 9c73b24", "https://huggingface.co/spaces/fanXvirat/LeWM-chess/blob/9c73b242795650ba2e90ea97228abcd340657362/app.py#L26-L33"),
    ("Lichess", "Open database", "Annotated standard chess games", "https://database.lichess.org/"),
    ("A. Grant and contributors", "OpenBench", "Chess engine testing framework", "https://github.com/AndyGrant/OpenBench"),
    ("Computer Chess Index", "Ratings by time control", "E1, 21 December 2026", "https://computer-chess-index.github.io/cci/CCIRatings2.html"),
]


def cite(*numbers):
    return " ".join(f'<a href="{SOURCES[n-1][3]}">[{n}]</a>' for n in numbers)


def references():
    rows = "".join(f'<p><b>[{i}]</b> {author.rstrip(".")}. <a href="{link}">{escape(title)}</a>. {venue}.</p>'
                   for i,(author,title,venue,link) in enumerate(SOURCES,1))
    return f"""<section class="full references" id="references"><h2>References and reproducibility</h2>
<p>The Arena measured the games and timings. Its estimates use published CCI ratings [18] as reference points. <a href="https://github.com/computer-chess-index/cci/blob/main/METHODOLOGY.md">CCI methodology</a> explains the hardware and scale.</p>
<div class="prose">{rows}</div>
<h3>Eight additional explicit heuristics per side</h3>
<div class="prose"><p>Knight centrality is the sum of the knights’ distances to the nearest edge divided by six. Queen mobility counts attacked squares outside friendly occupancy and divides by 27. Each pawn beyond the first on its file counts as doubled. Exposed pieces are attacked, undefended non-kings. For both counts n, the target is 0.25 + 0.12n.</p>
<p>Isolated pawns lack a friendly pawn on adjacent files. Passed pawns have no enemy pawn ahead on their own or neighboring files. Each count is divided by eight. Two or more bishops give one. Rooks earn one on open files and half on files with only enemy pawns. The target is half that sum. All targets are capped at one.</p></div>
<h3>How to inspect the results</h3>
<div class="prose"><p><b>Implementation.</b> The <a href="{REPO}">JEPAfish repository</a> contains the engine, weights and training scripts. The <a href="{REPO}-arena">Arena repository</a> contains the website and study. The training objective is in training/train.py. The explicit heuristics and data pipeline are in training/dozen_width.py and training/dozen_million.py. The engine uses engine/search.hpp for search and engine/super384.py for the native build.</p>
<p><b>Evidence.</b> The <a href="./?openbench=1">public results</a> link to games with their recorded telemetry. The <a href="./study-data/flagship-curve.json">checkpoint manifest</a> includes hashes. The <a href="./study-data/flagship-mae.json">error measurements</a> and <a href="./study-data/flagship-ladder.json">calibration matches</a> are separate from the ranked tournament. Earlier <a href="./study-data/trials.json">pilot matches</a> compare alternative designs.</p></div>
<p class="caption"><b>Reuse and credit.</b> © 2026 Justin Diamond. Original paper, figures and analysis · <a href="https://creativecommons.org/licenses/by/4.0/">Creative Commons Attribution 4.0</a>. Credit Justin Diamond, link to the study and license, and indicate changes. The engine and weights have separate terms. <a href="{REPO}/blob/main/LICENSE">{COPY["credit"]}</a>. Third-party terms still apply.</p>
<p class="caption" role="doc-footnote">OpenAI GPT-6.3 Astra assisted with the development of JEPAfish.</p>
<footer><a href="./?play=1">Play JEPAfish</a><a href="{REPO}">JEPAfish source code</a><a href="{REPO}-arena">JEPAfish Arena code</a><a href="https://github.com/Justin-Diamond/JEPAfish/releases/download/v0.1.0/JEPAfish-Windows-x64.zip">Windows x64 engine</a><a href="./study-data/long-field.csv">Results</a><a href="./JEPAfish-60s-PGN.zip">Portable Game Notation (PGN) archive</a></footer></section>"""


COLORS = {"net": ("#e8eff4", "#304d62"), "jepa": ("#fff0d3", "#874600"),
          "rules": ("#e5efe6", "#31583e"), "ink": ("#292620", "#ffffff")}


class Diagram:
    """Vector artwork in the HTML and PDF, rendered at print resolution for Word."""
    def __init__(self, name, description, height=236):
        self.id = name
        self.parts = [f'<figure class="network"><svg viewBox="0 0 940 {height}" role="img" aria-label="{escape(description)}" font-family="Arial, sans-serif">'
                      f'<defs><marker id="{name}" markerWidth="6" markerHeight="6" refX="5.5" refY="3" orient="auto"><path d="M0 0L6 3L0 6Z" fill="#695f53"/></marker></defs>']

    def box(self, x, y, width, kind, title, *lines):
        bg, fg = COLORS[kind]
        self.parts.append(f'<rect x="{x}" y="{y}" width="{width}" height="88" rx="7" fill="{bg}"/>')
        for i, v in enumerate((title, *lines)):
            yy = y + (25 if len(lines) == 2 else 37) + i * 23
            self.parts.append(f'<text x="{x+width/2}" y="{yy}" fill="{fg}" font-size="{17 if i==0 else 15}" font-weight="{700 if not i else 400}" text-anchor="middle">{escape(v)}</text>')

    def arrow(self, d):
        self.parts.append(f'<path d="{d}" stroke="#695f53" fill="none" stroke-width="2.1" stroke-linejoin="round" marker-end="url(#{self.id})"/>')

    def figure(self, caption):
        return "".join(self.parts) + f'</svg><figcaption>{caption}</figcaption></figure>'


def train_figure():
    d = Diagram("train", "The NNUE encoder uses its current weights. Forecast error updates the encoder and the predictor. A moving average of the encoder supplies the target four plies later.")
    d.box(1, 8, 163, "net", "Context view", "Board at t", "Current position")
    d.box(200, 8, 190, "net", "NNUE encoder", "Current weights", "384 features z")
    d.box(426, 8, 240, "jepa", "Mask and predict", "Zero 12% in expectation", "384 → 64 → 384 + skip")
    d.box(708, 8, 231, "ink", "Predictive loss", "Mean squared error", "over all 384 features")
    d.box(1, 140, 163, "net", "Target view", "Board at t + 4", "Same game")
    d.box(200, 140, 190, "jepa", "Target encoder", "Moving average", "No gradient")
    d.box(426, 140, 240, "jepa", "Target vector", "384 unmasked features", "Training only")
    d.box(708, 140, 231, "rules", "Current supervision", "Score + 24 heuristic values", "from z before masking")
    for path in ("M164 52H197","M390 52H423","M666 52H705","M164 184H197","M390 184H423",
                 "M666 184H684V79H705","M296 96V116H823V137"):
        d.arrow(path)
    return d.figure("<b>Figure 2. Two observations from one game.</b> Forecast errors update the NNUE encoder and the predictor. The target encoder tracks a moving average of the online weights during training. The engine retains the JEPA-trained NNUE and the predictor for play.")


def eval_figure():
    d = Diagram("eval", "Evaluation of the board after 12…Bxd7. The neural and rule branches independently produce minus 87 and minus 36 centipawns. Integer averaging gives minus 61.")
    d.box(1, 74, 164, "ink", "12…Bxd7", "White to move", "Ply 24")
    d.box(201, 8, 222, "net", "JEPA-trained NNUE", "Two views of 192", "24 explicit, 360 latent")
    d.box(460, 8, 222, "net", "Learned value", "Linear readout of z", "−87 cp")
    d.box(201, 140, 222, "rules", "Piece inventory", "Material and location", "Phase from piece count")
    d.box(460, 140, 222, "rules", "Classical value", "White minus Black", "−36 cp")
    d.box(726, 74, 213, "ink", "Static evaluation", "Half of each score", "−61 cp")
    for path in ("M165 118H182V52H198","M165 118H182V184H198","M423 52H457","M423 184H457","M682 52H703V101H723","M682 184H703V135H723"):
        d.arrow(path)
    return d.figure('<b>Figure 3. Two independent scores for <a href="./?test=632&amp;game=1&amp;ply=24">the same board</a>.</b> The JEPA-trained NNUE learns from four-ply prediction errors, position scores and explicit heuristics. The green path uses classical material and placement rules. At a searched position the engine can compute both scores without calling the predictor.')


def search_figure():
    d = Diagram("search", "One forecast selects the half-width around the previous search score. Alpha-beta searches actual moves and retries a failed bound. The last complete search supplies the move.")
    d.box(1, 8, 176, "net", "Root features", "384 values z", "No masking")
    d.box(211, 8, 199, "jepa", "Forecast once", "Predict z at +4", "from this board")
    d.box(445, 8, 218, "jepa", "Mean squared change", "Average (prediction − z)²", "0.001676 in this game")
    d.box(698, 8, 241, "rules", "Choose half-width", "20, 40 or 60 cp", "Here ±40 cp")
    d.box(698, 140, 241, "rules", "Set bounds at depth ≥4", "Previous score ± width", "Use full bounds near mate")
    d.box(445, 140, 218, "rules", "Alpha-beta search", "Generate legal moves", "Use the static evaluation")
    d.box(211, 140, 199, "rules", "Check the result", "Outside or on a bound?", "Retry at full width")
    d.box(1, 140, 176, "ink", "Play 13.dxc5", "Depth 6", "+86 cp")
    for path in ("M177 52H208","M410 52H442","M663 52H695","M818 96V137","M698 184H666","M445 184H413","M211 184H180"):
        d.arrow(path)
    return d.figure('<b>Figure 4a. One prediction, three window attempts.</b> In <a href="./?test=632&amp;game=1&amp;ply=24">game 1 against NNUE Benchmark (2,478*) at 20 ms</a>, one attempt reached or exceeded the upper bound. After one retry, JEPAfish finished six plies and 14,215 nodes in 11 ms. The search score came from examining legal continuations.')


def training():
    return f"""<section class="full architecture" id="training-method"><h2>1 · What should a chess engine learn to predict?</h2>
<div class="prose"><p>Chess rules already specify how a move changes the board. JEPAfish learns how the evaluator’s representation will change {cite(1)}. Training rewards features that help predict the future. Search reuses the same predictor weights to estimate how much the position might change.</p>
<p>Among public engines reviewed, JEPAfish is the first to train its NNUE with one JEPA predictor and use that predictor’s estimated feature changes to set alpha-beta windows. <a href="https://github.com/vash-001/Saccadion/blob/521e7d6708574657a0fb607407f01ad1cc6a88d7/crates/saccadion-nn/src/stream_b.rs#L992-L1014">Saccadion</a> used forecasts to rank moves and a <a href="https://github.com/vash-001/Saccadion/blob/521e7d6708574657a0fb607407f01ad1cc6a88d7/crates/saccadion-search/src/search.rs#L1784-L1804">separate sharpness estimate</a> to set the window.</p></div>
{train_figure()}
<div class="prose"><h3>Which kind of JEPA?</h3>
<p>This is a single-horizon, action-free temporal JEPA. It predicts the board encoding four plies ahead. Alpha-beta compares legal moves.</p>
<p>Like image JEPA (I-JEPA) {cite(2)} and video JEPA (V-JEPA) {cite(3)}, JEPAfish uses a slowly updated target encoder. V-JEPA 2-AC {cite(4)} also takes actions as input. During play, JEPAfish’s predictor receives only the NNUE’s 384 features for the current position. They encode piece placement and whose turn it is. They also encode twelve essential chess heuristics (king safety, piece activity, etc.) per side. The predictor sees no move history or candidate moves.</p>
<p>During training, a random mask independently sets each feature of the current encoding z to zero with probability 0.12. The predictor takes this masked vector m, adds a learned change and clips the result to [0, 1]. The rectified linear unit (ReLU) sets negative inputs to zero.</p>
<p class="equation">P(m) = clip(m + W₂ ReLU(W₁m + b₁) + b₂)</p>
<p>The target encoder starts as a copy of the online encoder. It encodes the unmasked board four plies later and receives no gradients. At each step it keeps 97.5% of its weights and takes 2.5% from the updated online encoder.</p>
<h3>What each training term rewards</h3>
<p><b>Position score.</b> The learned value s = w·z + b and annotation y use pawns from the mover’s perspective, with y clipped to ±14. The loss combines smooth L1 error (β = 1.5) with six times the squared difference between σ(s/2) and σ(y/2), where σ is the logistic function.</p>
<p><b>Explicit heuristics.</b> A score alone leaves each neuron’s meaning unspecified. For interpretability and learning, 12 neurons per side estimate values calculated from the board. Material, space, activity and king safety give eight core values across both sides. The other eight heuristics give sixteen.</p>
<p>The trainer squares each normalized error and averages within each group. To prioritize the four main heuristics, it multiplies the core mean squared error (MSE) by 12 and the extra MSE by 16. Per value, the weights are 12/8 = 1.5 and 16/16 = 1. The same normalized error on king safety costs 50% more than on queen mobility. This ratio is a design choice. Its optimum is unknown. During play, the learned weights w determine each feature’s contribution to the neural score.</p>
<p><b>Future features.</b> The self-supervised JEPA term uses four times the MSE against the four-ply target. All 384 features count equally. There is no separate future score target.</p>
<p><b>Feature variation.</b> To discourage constant features, the loss adds twice the mean shortfall in batch standard deviation below 0.095. This adapts the variance term from variance-invariance-covariance regularization (VICReg) {cite(5)}, adding 0.00001 to population variance before taking its square root.</p></div>
<p class="equation">Total loss = smooth L1 + 6 × sigmoid MSE + 12 × core MSE + 16 × extra MSE + 4 × forecast MSE + 2 × variance penalty</p>
<p class="caption"><b>Training recipe.</b> One million annotated Lichess games {cite(16)} supplied 54,759,348 positions from ply six onward with at least four plies left. AdamW ran for ten epochs with seed 42, batches of up to 8,192, weight decay 0.01, a gradient norm limit of 5 and a cosine learning rate from 0.003 toward 0.00025. The trainer kept the checkpoint with the lowest validation sigmoid MSE.</p></section>"""


def evaluation():
    return f"""<section class="full architecture" id="evaluation"><h2>2 · How JEPAfish evaluates a position</h2>
<p>When alpha-beta needs a static evaluation of a position it reaches, JEPAfish averages the JEPA-trained NNUE score {cite(6,7)} and a classical score for material and piece placement. The four-ply predictor runs only at the root, before search explores replies.</p>
{eval_figure()}
<div class="prose"><h3>One shared table, two views</h3>
<p>Each piece selects one of 768 rows by color, piece type and square. Each row holds 192 learned values. The encoder sums the occupied rows and a shared bias vector for each side. For Black it swaps the colors and mirrors the ranks. Moving a piece subtracts its previous row and adds its new one. Captures also subtract the captured piece’s row.</p>
<p>The encoder clips each sum to [0, 1] and puts the mover’s view first, giving 384 values. The network sees piece locations and turn order. The rules engine separately maintains castling rights, en passant, the half-move clock and repetition history.</p>
<h3>Twelve explicit heuristics per side</h3>
<p>The explicit heuristics guide learning and make the evaluator easier to interpret. Each gives one neuron per side a training target that players can check against the board. The other 360 features are latent and have no individual labels. All 384 feed the value head and predictor.</p>
<p>After <a href="./?test=632&amp;game=1&amp;ply=24">12…Bxd7</a>, JEPAfish estimates White’s king safety at 81.3 out of 100 and forecasts 76.5 four plies later. That prediction is available before the engine plays 13.dxc5. It does not explain why search chose that move.</p>
<p>In each 192-unit view, indices 188–191 track the four main heuristics. <b>Material</b> divides the 1/3/3/5/9 piece count by 40. <b>Space</b> counts distinct attacked squares in the opposing half, divided by 32. <b>Activity</b> sums attacks by knights, bishops, rooks and queens excluding friendly occupancy, divided by 48 and capped at one.</p>
<p><b>King safety</b> starts at 0.65. Each adjacent friendly pawn adds 0.11. Each enemy-controlled square in the king’s neighborhood, including its own square, subtracts 0.16. The result is clipped to [0, 1].</p>
<h3>What the other eight heuristics capture</h3>
<p>Indices 180–187 track knight centrality, queen mobility, doubled, isolated and passed pawns, exposed pieces, the bishop pair and rook access to open files. The reproducibility section gives the target definitions. These heuristics use existing neurons.</p>
<h3>The independent classical score</h3>
<p>A pawn, knight, bishop, rook and queen are worth 100, 320, 330, 500 and 900 cp, respectively. A king contributes placement only. For file f and rank r, numbered 0–7 from the piece owner’s back rank, centrality C = 14 − |2f − 7| − |2r − 7|.</p>
<p>Placement adds 2r² + C for a pawn, 5C for a knight, 2C for a bishop, 20 for a rook on its seventh rank and zero for a queen. The king receives −3C, switching to +4C below 14 pieces. The score is the mover’s total minus the opponent’s.</p>
<p>JEPAfish converts the neural output to cp, clips it to ±20,000 and rounds to the nearest integer. It averages this with the classical score using integer division toward zero. On the board above, (−87 − 36) / 2 gives −61 cp. Search can overturn this assessment by examining the replies.</p></div></section>"""


def search_path(fish):
    return f"""<section class="full architecture" id="windows"><h2>3 · How a forecast guides alpha-beta search</h2>
<p>JEPAfish searches progressively deeper lines. At each depth it can save work by looking first within a range around the last completed score. This range is an <b>aspiration window</b>. A narrow window permits earlier cutoffs, but missing the range costs a second search {cite(10)}. The JEPA forecast guides the choice of width.</p>
{search_figure()}
<div class="prose"><h3>One prediction at the root</h3>
<p>The predictor runs once on the unmasked encoding of the position to play. Its horizon is always four plies, two moves per side. JEPAfish averages the squared differences between the forecast and the current 384 values. An equally large rise or fall in king safety has the same effect.</p>
<p>The two fixed thresholds are rounded quartiles from one position per game in 4,000 training games. A mean squared change ≤0.0008 selects ±20 cp. A change ≥0.0028 selects ±60 cp. The middle group gets ±40 cp.</p>
<p>Depths one to three use full bounds. From depth four, away from mate scores, JEPAfish centers the window on the last completed search score. If the result reaches or passes either limit, the engine repeats that depth at full bounds with the remaining clock, node budget and cache. At timeout it keeps the last completed result.</p>
<h3>Who decides which moves to examine?</h3>
<p>Negamax alpha-beta updates the best score so far and cuts off a line when the opponent already has a better alternative {cite(8)}. Principal variation search examines the first candidate with the current bounds and probes later candidates with a narrow window before re-searching promising ones {cite(9)}.</p>
<p>JEPAfish prioritizes a cached move, promotions and captures, then quiet moves that previously caused cutoffs. The 16 MiB transposition table stores moves, depths and score bounds. A quiet cutoff adds depth squared to that move’s history score.</p>
<p>At depth three or more, eligible quiet moves from the fifth onward receive a one-ply reduction. From the eleventh move at depth six or more the reduction reaches two. Checking moves and evasions are exempt. At eligible narrow-window nodes the engine tests a hypothetical pass from depth three. At depths one to three it can also stop if the static score clears the upper bound by 115 cp per remaining ply.</p>
<p>At the frontier, quiescence search follows captures and promotions, or all legal escapes in check. The evaluator scores actual boards. Search determines the best line, depth reached and final move.</p>
<h3>What sets the actual depth?</h3><p>With time T remaining, JEPAfish budgets T/30 plus half the increment, capped at T/3. At 60 + 0.6 the first budget is 2.3 seconds. For budgets of at least 500 ms, a stable move can stop deepening at 45% of the budget. A new best move or a half-pawn swing raises this threshold to 80%. The engine checks its limit every 128 nodes. It averaged {fish["depth"]:.2f} plies and {fish["nodes_per_move"]:,.0f} nodes per move.</p></div>
<p class="caption"><b>What the predictor controls.</b> Stockfish 19 (3,629) uses previous search statistics to adapt its window {cite(11)}. Here the width comes from predicted feature change. This can affect which branches survive alpha-beta and which iteration finishes. JEPA never deletes a move, extends the search by four plies or adds its forecast to the score.</p></section>"""


def tactical_example():
    trial = json.loads((PUBLIC/"study-data/leela-ne4.json").read_bytes())
    board = chess.Board(trial["fen"])
    attack = board.parse_san("Ne4")
    assert board.legal_moves.count()==41 and trial["recorded"]["depth"]==14
    assert [trial["policies"][k]["ne4"]["rank"] for k in ("greedy","multioracle")]==[28,26]
    assert all(x["trace"][1]["move"] == x["move"] == "Ne4" for x in trial["freshCache"].values())
    assert [v["cp"] for v in trial["stockfish19"][:2]]==[408,-81]
    line = board.copy()
    for san in ("Ne4","dxe4","Qxd7+","Kf8","Qd8+","Rxd8","Rxd8#"):
        line.push_san(san)
    assert line.is_checkmate()
    svg = chess.svg.board(board, size=260,
        arrows=[SimpleNamespace(tail=attack.from_square, head=attack.to_square, color="#16604b")],
        fill={chess.D5:"#ea9e7b",chess.D1:"#80b49a",chess.D3:"#80b49a"},
        colors={"square light":"#f3e1c0","square dark":"#b48860"})
    return f"""<figure class="boards tactic">{svg}<div><h3>18.Ne4! · A knightmare for the d-file</h3>
    <p class="byline">JEPAfish (2,709) vs. Leela Chess Zero (2,596) · Main Arena · Game 21 · 1–0</p>
    <p>White’s queen and rook line up on the d-file. Only the black pawn on d5 stands between the queen and the bishop on d7. The knight attacks Black’s queen on c5 and offers that pawn a tempting capture.</p>
    <p class="big">18.Ne4! dxe4 19.Qxd7+ Kf8 20.Qd8+ Rxd8 21.Rxd8#</p>
    <a href="./?test=875&amp;game=21&amp;ply=34">Inspect the position</a> · <a href="./?test=875&amp;game=21&amp;ply=36">Find the mate</a> · <a href="./study-data/leela-ne4.json">Replay data</a></div></figure>"""


def signed(value):
    return f"{value:+.1f}".replace("-", "−")


def interval(estimate):
    point = estimate["delta"] if "delta" in estimate else estimate["estimate"]
    return f'{signed(point)} Elo [{signed(estimate["lo"])}, {signed(estimate["hi"])}]'


def choices(table, data, interaction, omitted):
    effects = interaction["full"]["poolElo"]
    speed = json.loads((PUBLIC/"arena384/rated-speed-field.json").read_bytes())
    ratings = {r["name"]:r for r in speed["rows"]+speed["variants"]}
    gap = ratings["Super JEPAfish"]["estimate"] - ratings["Blind JEPAfish"]["estimate"]
    names = [("Super JEPAfish","JEPAfish","12 per side","JEPA window"),("Blind JEPAfish","Tiny Latent JEPAfish","None","Full bounds"),
             ("Super Blind JEPAfish","Latent JEPAfish","None","JEPA window"),("JEPAfish 384 (1M)","Tiny JEPAfish","12 per side","Full bounds")]
    cells = []
    for key,label,targets,search in names:
        r = ratings[key]
        cells.append([label, targets, search, f"{r['parameters']:,}",f"{r['mb']:.2f}",f"{r['elo']:,}*"])
    return f"""<section class="full experiments" id="design"><h2>4 · Why JEPAfish combines prediction and search</h2>
<p>Against Leela Chess Zero (2,596), JEPAfish (2,709) offered a knight to open the d-file. Searchless JEPAfish (1,393) preferred 18.Nxd5.</p>
{tactical_example()}
<div class="prose"><h3>What happens if Black declines?</h3>
<p>JEPAfish searched 14 plies and scored the position <b>+1.04</b> for White. Its main line began 18…Qb4 19.Nd6+ Kf8 20.Nxc8. The knight forks king and rook. In the game, Black took the knight instead. After 19.Qxd7+ Kf8, White gave up the queen on d8 to draw Black’s rook onto the mating square.</p>
<p>Stockfish 19 (3,629) checked three lines at 12 million nodes and ranked <b>18.Ne4 first at +4.08</b>. The runner-up, 18.Kb1, scored −0.81. Its preferred defense, 18…Qc7, also allows the fork but avoids the immediate mate.</p>
<h3>What found the move?</h3>
<p>With the same JEPA-trained evaluator, the searchless player ranked Ne4 <b>28th of 41</b>. It scored the board after the knight move without checking Black’s reply. In a fresh search with the recorded budget of 2,160,874 nodes, JEPAfish chose Kb1 at depth one and switched to Ne4 at depth two.</p>
<p>JEPA selected the default ±40 cp window. A fixed window and a separately supervised evaluator also found Ne4 at depth two. This example shows the value of checking replies. It cannot establish that JEPA was necessary for the move. Both alpha-beta {cite(11)} and Monte Carlo tree search {cite(12)} test replies.</p>
<h3>Why average the two scores?</h3>
<p>JEPAfish scored <a href="./?games=758">94.5% against classical evaluation alone</a>. That comparison also changed window selection. A second match isolated the classical term by removing it from one player’s static score. Both players kept the same learned weights and live search. The blend <a href="./?games=816">won 43, drew 31 and lost 26</a> at 8,000 nodes, scoring 58.5% (+60 match Elo, 95% interval −4 to +127).</p>
<p>The blend responds immediately to exchanges through the classical rules. The network distinguishes positions with similar material. The neural score alone fit the annotations better, and the match interval includes a tie. The best mixing weight remains open.</p></div>
<h3>A smaller alternative</h3>
{table(["JEPA-trained player","Explicit heuristics","Search","Parameters","Size (MB)","20 ms Elo"],cells)}
<p class="caption">* All 20 ms ratings are provisional. Each pool includes 17 external entries and the matched benchmark when available. Stockfish 19 (2,400 setting) anchors the scale at 2,400 because 20 ms is not a standard CCI clock.</p>
<div class="prose"><p><b>Tiny Latent JEPAfish (2,499*)</b> finished {gap:.0f} Elo behind JEPAfish (2,558*) with 25.1% fewer parameters and no explicit heuristic targets. It still used JEPA training. JEPAfish scored <a href="./?games=628">54% head to head</a> (40 wins, 28 draws, 32 losses). Tiny Latent is a strong choice for a tight size budget.</p>
<p>In the original 27-engine speed analysis, the field Elo difference with explicit heuristics was {signed(effects["labelsFull"]["estimate"])} with full bounds and {signed(effects["labelsLive"]["estimate"])} with live guidance. Direct scores were <a href="./?games=575">50.5%</a> and <a href="./?games=672">49%</a>. Omitting two outlier opponents reduced the apparent interaction from {signed(effects["interaction"]["estimate"])} to <a href="./study-data/concept-interaction.json">{interval(omitted["poolElo"]["interaction"])}</a>. The heuristics improve interpretability. Their strength benefit remains uncertain.</p></div></section>"""


def effects(attribution, trials, gaps):
    return f"""<section class="full experiments" id="effects"><h2>5 · What does JEPA contribute?</h2>
<p><b>JEPAfish’s head-to-head edge grew at the faster clock but remained modest.</b> JEPAfish (2,709) scored 51% against NNUE Benchmark (2,701) at 60 + 0.6 and <a href="./?games=632">56.5% at a flexible 20 ms per move</a> (2,558* vs. 2,478*). The 100 speed games yielded 38 wins, 37 draws and 25 losses. The 95% score interval (49–64%) includes an even match. The benchmark uses supervised training without JEPA, 201,481 parameters, 512 features, four explicit heuristics per side and full search bounds. The training comparison uses the earlier 20 ms event. The live test holds the evaluator fixed.</p>
{attribution}
<div class="prose"><p><b>Training.</b> Tiny JEPAfish (2,451*) and Tiny NNUE Benchmark (2,489*) each used 148,033 parameters and shared the same data order, initialization, explicit heuristics, classical rules and search. Only the former trained with the masked forecast objective and variance penalty. These terms changed many scores. Validation errors were 1.2051 and 1.2023 pawns, respectively. The former scored 49% directly, with a field difference of {interval(gaps["jepaVsNnue"])}.</p>
<p><b>Play.</b> JEPAfish used its live forecast to set the window. The control used identical weights and a fixed ±40 cp window. A <a href="./?games=743">fixed window alone</a> scored 58% against full bounds with supervised weights, so that distinction matters.</p></div>
<h3>Does the predictor save work?</h3>
{trials}
<p class="caption">Each row compares live JEPA with a fixed window. The 95% intervals resample opening pairs within cohorts. The last row uses 500 pairs and 5,000 resamples stratified by host type (732 local games, 268 cloud games).</p>
<div class="prose"><p>At 60 + 0.6, <a href="./study-data/retry-1000.json">1,000 separate games</a> showed 13.3% fewer full-window retries per move (95% interval 12.2–14.4%). Mean time changed by +0.54 ms [−0.96, +2.02]. Both versions searched about 2.29 million nodes per move. The earlier 20 ms test found 19.4% fewer retries.</p>
<p>At fixed depths five and six on the 500 boards, retries per position actually rose from 0.236 to 0.272 and from 0.320 to 0.368. The benefit depends on the search budget.</p><p>With full bounds, scores shifted at least 40 cp between successive depths (three to five) in 0.8%, 13.8% and 16.9% of transitions for narrow, middle and wide windows.</p>
<p>The 24 estimates of explicit heuristics account for 6.25% of the vector and 11.32% of total squared change. Excluding them from the average while holding everything else fixed <a href="./study-data/forecast-channels.json">changed 35 of 500 windows</a>. These estimates can therefore influence search.</p>
<p><a href="./?window=H0887">Seven choices changed</a> at 16,000 nodes. Three improved, three worsened and one tied. The change in average centipawn loss (ACPL) was +1.25 [−0.54, +4.34]. In one case an extra completed ply saved 100 cp. In another a lost ply cost 662 cp. The predictor reduced retries without a statistically clear gain in speed or strength.</p></div>
<p class="caption">Each search started with an empty cache on 500 paired boards, one per game. Stockfish 19 (3,629 in the Main Arena) judged moves at 60,000 nodes. Its top choice scored zero loss. The test compared each forced alternative with the unrestricted score and capped loss at 1,000 cp. A single seed leaves training variability unknown.</p></section>"""


def range_example():
    d = Diagram("bounds", "The last completed score was +0.30 pawns. A deeper score of +0.80 falls outside the fixed window and inside the wider window.", 209)
    def label(x, y, value, color="#302b26", weight=400, align="middle"):
        d.parts.append(f'<text x="{x}" y="{y}" text-anchor="{align}" font-weight="{weight}" fill="{color}" font-size="17">{value}</text>')
    # Every 0.10 pawn spans 45 units. Both windows have the same center.
    label(460, 24, "Previous score  +0.30", weight=700)
    label(685, 24, "Deeper score  +0.80", "#854b11", 700)
    for y, half, title, lo, hi, color, result in (
        (72, 180, "Fixed   ±0.40", "−0.10", "+0.70", "#465d68", "Retry"),
        (151, 270, "JEPA   ±0.60", "−0.30", "+0.90", "#985c1e", "Fits on first try"),
    ):
        label(12, y+6, title, color, 700, "start")
        d.parts.append(f'<path d="M164 {y}H760" stroke="#d8d5ce" stroke-width="2"/>'
                       f'<rect x="{460-half}" y="{y-9}" width="{2*half}" height="18" rx="3" fill="{color}"/>')
        label(460-half, y+33, lo, color)
        label(460+half, y+33, hi, color)
        label(784, y+6, result, color, 700, "start")
    d.parts.append('<path d="M460 34V170" stroke="#28231c" stroke-width="2"/>'
                   '<path d="M685 34V170" stroke="#854b11" stroke-width="2" stroke-dasharray="5 4"/>'
                   '<g stroke="#201d1a" stroke-width="2.5" fill="white"><circle cx="685" cy="72" r="7"/><circle cx="685" cy="151" r="7"/></g>')
    return d.figure("<b>How a wider window can avoid a retry.</b> In this example the last score was +0.30 pawns. A deeper search finds +0.80. The fixed window stops at +0.70 and triggers another search at the same depth. The wider window reaches +0.90, so one pass suffices. Alpha-beta finds the score. JEPA selects the width.")


def replay_effects():
    return f"""<section class="full experiments" id="replay-effects"><h2>5.1 · How often did the forecast change a move?</h2>
<p><b>JEPA changed the search range on nearly half the turns.</b> Two searches replayed each decision with equal budgets and chose different moves in <b>3.56% of positions</b>. The timed match measured game results separately.</p>
{range_example()}
<div class="prose"><h3>What happened on the clock?</h3>
<p>In the earlier 20 ms test, JEPAfish made 34,829 decisions after the opening moves in 500 games. The forecast selected ±20 centipawns on 3,763 turns, the default ±40 on 17,338 and ±60 on 13,728. It chose a nondefault width on 50.22% of turns.</p>
<p>The engine only tries a window if it reaches an eligible search depth. It actually tried a nondefault width on 16,782 turns (48.18%). In 1,068 decisions it never tried any window.</p>
<h3>What changed under equal budgets?</h3>
<p>Before each JEPAfish turn, the replay restored the game history and cleared the 16 MiB cache. Both searches used the same evaluator and a budget of 16,000 nodes. Only the window policy differed. One followed JEPA’s forecast and the other stayed at ±40 centipawns.</p>
<p>The moves differed 1,240 times. Of these, 1,054 followed a wider window and 186 a narrower one. The two searches agreed on all 17,338 default-width decisions. The separate sample of 500 boards in Section 5 gave seven disagreements.</p>
<p>At least one choice differed in 376 of the 500 games. Each replay resumed the recorded game after the comparison. Alternative moves would lead to different positions, so these tests cannot show how many game outcomes would have changed.</p>
<h3>Why did time barely change?</h3>
<p>A wider first pass can examine more positions before a cutoff. A retry can reuse work from the first pass. With a flexible time target, the engine can also spend spare time on the next depth.</p>
<p>At 60 + 0.6, live JEPA triggered 97,269 retries in 71,495 moves. The fixed window triggered 112,222 in 71,519 moves. That saved about one retry every five moves. The share of moves needing any retry fell from 44.8% to 42.6%.</p>
<p>The two versions averaged 1.084 seconds per move and reached depths of 14.70 and 14.68 plies. JEPAfish scored 48.85% [46.9%, 50.9%]. Fewer retries did not translate into a clear improvement in speed or playing strength.</p></div>
<p class="caption"><b>Scope.</b> The original 500 games used OpenBench tests 556 and 594 with a flexible 20 ms target. The replays used fresh caches and a fixed node budget. They isolate the effect of the window on those positions, without recreating the original clock or cache state.</p></section>"""


def feature_error():
    d = Diagram("feature-errors", "Four-ply mean squared feature error. JEPA beats copying on all groups. A simple per-feature average performs slightly better overall, while JEPA forecasts the explicit heuristics more accurately.", 244)
    def label(x, y, value, weight=400, color="#302b26", align="start"):
        d.parts.append(f'<text x="{x}" y="{y}" text-anchor="{align}" font-weight="{weight}" font-size="17" fill="{color}">{value}</text>')
    # Three groups share the same zero baseline and maximum, 0.014.
    series = [("Copy current values", "#797774"), ("JEPA forecast", "#995711"), ("Per-feature blend", "#315c67")]
    for i, (name, color) in enumerate(series):
        x = 126+i*259
        d.parts.append(f'<rect x="{x}" y="9" width="16" height="16" fill="{color}"/>')
        label(x+24, 23, name, 700, color)
    for i, (title, values) in enumerate((
        ("All 384 features", (.01320253, .01155744, .01141686)),
        ("360 latent features", (.01325224, .01161334, .01141452)),
        ("24 heuristic estimates", (.01245700, .01071890, .01145189)),
    )):
        x = 12 + i*313
        label(x+145, 70, title, 700, align="middle")
        for j, (value, (_, color)) in enumerate(zip(values, series)):
            y = 88 + j*42
            length = 206 * value / .014
            d.parts.append(f'<rect x="{x}" y="{y}" width="{length:.2f}" height="24" rx="2" fill="{color}"/>')
            label(x+length+9, y+18, f"{value:.5f}", 700 if value == min(values) else 400, color)
        d.parts.append(f'<path d="M{x} 82V204H{x+206}" stroke="#b4aaa0" fill="none"/>')
        label(x, 229, "0")
        label(x+206, 229, "0.014", align="middle")
    return d.figure("<b>Four-ply forecast error.</b> Lower is better. The same frozen encoder supplied the target features from the actual board four plies later. All panels show mean squared error on the same scale. The 12 explicit heuristics per side account for 24 of the 384 values.")


def representation_checks():
    return f"""<section class="full experiments" id="forecast-checks"><h2>5.2 · What did the predictor learn?</h2>
<p><b>The encoder distinguished positions, but the predictor used only part of its capacity.</b> A model that maps every board to nearly the same features can appear to predict the future accurately. The test for this failure, called representation collapse, covered <a href="./study-data/forecast-readout.json">106,199 positions from 2,000 validation games</a>.</p>
{feature_error()}
<div class="prose"><h3>Did the representation collapse?</h3>
<p>All 384 current features and all 384 forecast values varied across positions. Among the 360 latent features, the smallest standard deviation was 0.041 and the median was 0.115 on a scale from zero to one.</p>
<p>Features can vary together. Effective rank measures how many equally variable directions would give the same spread of variance. The latent features reached an effective rank of 110.8 in JEPAfish, 82.2 in Tiny NNUE Benchmark (2,489* at 20 ms) and 71.7 in the JEPA forecast. These values offer little evidence of wholesale collapse. They cannot establish how many chess concepts the engine understands.</p>
<p>The predictor adds a correction to the current vector. That shortcut can preserve variation even if the correction is weak. On unmasked inputs, 31 of 64 hidden units never activated. Six directions explained 90% of the correction’s variance before clipping. A smaller predictor is worth testing.</p>
<h3>Could a simple average do as well?</h3>
<p>JEPA reduced feature error by 12.46% [12.22%, 12.71%] relative to copying the current board’s features. A second baseline moved each feature partway toward its average future value. Four runs each fit those fractions on three groups of 500 games and tested them on the fourth. Every group served once as the test set.</p>
<p>This simple blend had 1.2% less error overall than JEPA. JEPA made more accurate forecasts for the explicit heuristics. This exploratory comparison reused the validation set. Neither error measure establishes which method plays better.</p>
<h3>Could search use a cheaper signal?</h3>
<p>A simple rule takes the larger of the two absolute score changes across depths one to three. It needs no extra neural computation. In 99 of <a href="./study-data/window-rule.json">500 positions</a>, the full-window score changed by at least 40 centipawns from depth three to four or four to five.</p>
<p>Given one such position and one stable position, the simple rule ranked the unstable one higher 74.9% of the time, versus 70.9% for JEPA. The difference was uncertain. A head-to-head match under identical budgets could test whether the learned predictor triggers fewer retries than this rule.</p></div>
<p class="caption"><b>Methods.</b> Effective rank equals the exponential of the entropy of the centered covariance matrix’s normalized eigenvalues. The forecast error analysis resampled whole games. The score test counted ties as half and resampled paired boards 10,000 times. The 95% interval for the simple rule’s advantage was −4.1 to +11.6 percentage points.</p></section>"""


def size(table, bars, footprint, rows):
    return f"""<section class="full experiments" id="size"><h2>7 · Where the 197,633 parameters go</h2>
<p>In a separate external-only fit, Latent JEPAfish (2,712) matched JEPAfish’s parameter count. Weiss 2 (3,030), a classical engine, scored higher with a smaller file. Smallbrain 7 ({rows["Smallbrain 7"]["estimate"]:,.0f}) uses 394,753 parameters, almost twice as many as JEPAfish.</p>
{table(["Component","Dimensions including biases","Learned parameters","Storage (bytes)"],[
    ["Shared piece-square table","768 × 192 + 192","147,648","590,592"],
    ["Scalar value","384 + 1","385","1,540"],
    ["Fixed heuristic selectors","8 × (384 + 1)","0","12,320"],
    ["JEPA projection","384 × 64 + 64","24,640","98,560"],
    ["JEPA return projection","64 × 384 + 384","24,960","99,840"],
    ["Total","32-bit floats","197,633","802,852"]])}
<p class="caption">The evaluator occupies 604,452 bytes. Fixed selector rows expose estimates of the four main heuristics per side. The other eight explicit heuristics are read directly. The 198,400-byte predictor adds 33.5% to the evaluator’s learned parameter count. The training teacher, optimizer and gradients stay off the playing device.</p>
<div class="methods"><div>{bars}<p class="caption"><b>Figure 6.</b> Learned parameters of selected neural players from both events, on a common scale starting at zero.</p></div>
<div><h3>File size and playing strength</h3><p>TinyPawn David ({rows["TinyPawn David"]["estimate"]:,.0f}) stores 880,538 parameters in a smaller package (1.19 MB). A file’s size depends on the number format, program and runtime it ships with. The alpha-beta code adds no learned parameters.</p>
<p>Other neural engines also ship in small packages, including <a href="https://github.com/jw1912/akimbo/releases/tag/v0.6.0">Akimbo 0.6.0</a>. This size comparison covers only entrants in these tournaments.</p></div></div>
<div class="prose">{footprint}
<h3>{COPY["efficiency"]}</h3>
<p>A stronger test would compare the smallest networks that reach the same score under matched processor loads. Each size would include several training seeds and a fixed-window control. A convincing gain would require lower total time, memory or energy at the same strength. Here the strongest evidence is a reduction in one kind of repeated work.</p></div>{install()}</section>"""


def discussion():
    return f"""<section class="full discussion" id="dashboard"><h2>8 · Reading a decision in the Arena</h2>
<figure><a class="snapshot" href="./?test=632&amp;game=1&amp;ply=24&amp;overview=1&amp;feature=192"><img src="./arena-study.png" alt="Three-column Arena after 12…Bxd7. History, moves and recorded search appear on the left, the board and search lines in the middle, and position scores and 384 neurons on the right."></a>
<a class="snapshot" href="./?test=632&amp;game=1&amp;ply=24&amp;overview=1&amp;feature=192"><img src="./arena-neuron.png" alt="Neuron 192, White’s king safety. Current 81.3, four-ply forecast 76.5, six-ply search line 85.6."></a>
<figcaption><b>Figure 7. OpenBench match 632, game 1 (20 ms).</b> After 12…Bxd7, JEPAfish scores the board −0.61 pawns and NNUE Benchmark (2,478*) −0.42. The bar shows JEPAfish’s recorded search score, +0.86. The small boards show searched lines. The close-up shows White’s king safety (neuron 192) now, as forecast four plies ahead and at the end of JEPAfish’s six-ply line. {COPY["explore"]}</figcaption></figure>
<div class="prose"><h3>{COPY["inside"]}</h3>
<p>{COPY["features"]}</p>
<p>After 12…Bxd7 the value head reads −0.87 pawns from current features and −0.67 from the predicted features four plies ahead. It makes the latter estimate without playing any moves. A future classical score requires a concrete board, so the Arena shows only the predicted neural value. Search never uses that value as a score.</p>
<p>Compared with copying the current vector, prediction reduced four-ply embedding error by 12.46%. Yet on <a href="./study-data/forecast-readout.json">106,199 validation starts</a>, future score error rose from 2.030 to 2.094 pawns. The more accurate feature forecast gave a less accurate scalar estimate.</p>
<h3>How much does a piece contribute?</h3>
<p>The heatmap shows how the score changes when the evaluator omits a piece’s inputs and holds turn and game phase fixed. After <a href="./?test=632&amp;game=1&amp;ply=16">8…O-O</a>, White’s queen on f3 contributed +9.49 pawns under the blend. The queen has no classical placement bonus. Its learned contribution was +9.98. These effects can overlap.</p>
<h3>Implications for chess</h3>
<p>AlphaZero (unrated here) combined learned evaluation with Monte Carlo tree search {cite(12)}. RePAIR reconstructed missing positions from game context {cite(13)}. The forecast flagged unstable positions, yet Oracle (1,298) missed forcing replies. These results suggest that JEPA can help train the evaluator and guide search. The study did not test a pure end-to-end JEPA player.</p></div>
<h2 id="roadmap">9 · Research roadmap</h2>
<div class="prose"><h3>1. How much classical evaluation?</h3>
<p>The 50% blend beat both endpoints. Test neural weights of 25%, 50% and 75%, then refine the best range. Check endgames separately because the placement rules change.</p>
<h3>2. How far ahead should JEPA predict?</h3>
<p>Train equal-size predictors for two, four, six and eight plies. Calibrate each on held-out positions to anticipate narrow-window failures. Vary search depth independently and include a fixed-window control.</p>
<h3>3. Can latent features do more?</h3>
<p>Compare an encoder trained without explicit heuristics with one trained only to predict future features. Freeze the second encoder before fitting its value head to test what prediction alone taught it.</p>
<h3>4. Other inquiries</h3>
<p>Vary the mix of training games, learning-rate schedule and sets of explicit heuristics one at a time. Compare the live and fixed windows again at 60 + 0.6. Do the shorter-clock savings in retries persist?</p>
<p>Repeat each test with several seeds and fresh opening pairs. Compare Elo, retries and time per move to see which improvements justify the predictor’s 49,600 parameters.</p></div></section>"""
