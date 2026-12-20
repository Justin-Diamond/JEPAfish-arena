"""Held-out one-ply JEPA tests. Requires the four-epoch pure.jpp and jepa-pure.exe.

No game, move or position data is written to the output. Results measure matching
played moves and solving mates in one, not strength against an opponent.
"""
import hashlib
import itertools
import json
from pathlib import Path
import random
import re
import subprocess
import tempfile

import chess
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "runs/conv-pilot/pure-checks.json"
MODEL = ROOT / "models/conv-pilot/pure.jpp"
EXE = ROOT / "engine/jepa-pure.exe"
SEED = 65124
MOVES = re.compile(r"(\d+)\.(\.\.)?\s+(\S+)")


def key(fen):
    return " ".join(fen.split()[:4])


def frames(line):
    board = chess.Board()
    for number, black, san in MOVES.findall(line):
        if board.fullmove_number != int(number) or board.turn == bool(black):
            break
        try:
            move = board.parse_san(san.rstrip("!?"))
        except ValueError:
            break
        yield board, move
        board.push(move)


def mates(board):
    winners = set()
    for move in list(board.legal_moves):
        if board.gives_check(move):
            board.push(move)
            if board.is_checkmate():
                winners.add(move.uci())
            board.pop()
    return winners


def samples():
    with (ROOT/"data/lines.txt").open(encoding="utf8") as file:
        games = list(itertools.islice(file, 2000))
    reserved = {int(line.split()[0][1:]) for line in
                (ROOT/"bench/final50.txt").read_text(encoding="utf-8-sig").splitlines()
                if line.startswith("H")}
    assert len(games) == 2000 and len(reserved) == 50
    used = {key(row["fen"]) for row in
            json.loads((ROOT/"bench/move_quality.json").read_bytes())["boards"]}
    rng = random.Random(SEED)
    ids = sorted(set(range(1, 2001)) - reserved)
    rng.shuffle(ids)
    puzzles, human, chosen = [], [], set()
    # Use naturally played checkmates with at least two legal choices. Any
    # immediate mate counts, including alternatives to the recorded move.
    for source in ids:
        line = games[source-1]
        if not re.search(r"#[!?]*\s+(1-0|0-1)", line):
            continue
        for b, move in frames(line):
            if not b.gives_check(move):
                continue
            b.push(move)
            checkmate = b.is_checkmate()
            b.pop()
            if checkmate and b.legal_moves.count() > 1:
                fen = b.fen()
                if key(fen) not in used:
                    winners = mates(b)
                    assert move.uci() in winners
                    puzzles.append((fen, winners))
                    chosen.add(source)
                    used.add(key(fen))
                break
        if len(puzzles) == 200:
            break
    assert len(puzzles) >= 100, len(puzzles)
    # One randomly sampled, nonforced move per source. Keep the two sets
    # disjoint and exclude the final tactical shot used for the mate task.
    other = [s for s in ids if s not in chosen]
    rng.shuffle(other)
    for source in other:
        trajectory = [(b.copy(stack=False), move) for b, move in frames(games[source-1])
                      if b.ply() >= 12]
        rng.shuffle(trajectory)
        for b, move in trajectory:
            fen = b.fen()
            if key(fen) in used or b.legal_moves.count() < 2 or b.is_game_over():
                continue
            b.push(move)
            if b.is_checkmate():
                continue
            human.append((fen, {move.uci()}))
            used.add(key(fen))
            break
        if len(human) == 1000:
            break
    assert len(human) == 1000
    return human, puzzles


def policy(weights, rows):
    cmds = [f"setoption name EvalFile value {weights.resolve()}"]
    for fen, _ in rows:
        cmds += ["position fen "+fen, "policy", "go"]
    cmds.append("quit")
    result = subprocess.run([str(EXE)], text=True, input="\n".join(cmds)+"\n",
                            capture_output=True, check=True, timeout=90)
    lines = iter(result.stdout.splitlines())
    for fen, wanted in rows:
        scores = json.loads(next(lines).removeprefix("policy "))
        assert set(scores) == {m.uci() for m in chess.Board(fen).legal_moves}
        assert wanted <= scores.keys()
        order = sorted(scores, key=lambda m: (scores[m], m))
        assert next(lines).startswith("info depth 1 ")
        assert next(lines) == "bestmove "+order[0]
        yield order
    assert next(lines, None) is None


def summary(rows, pred, copy):
    n = len(rows)
    a = np.array([order[0] in target for order, (_,target) in zip(pred, rows)])
    b = np.array([order[0] in target for order, (_,target) in zip(copy, rows)])
    chance = np.array([len(t)/len(o) for (_,t), o in zip(rows, pred)])
    assert len(a) == len(b) == n and len(chance) == n
    diff = np.column_stack([a.astype(float)-b, a-chance])
    rng = np.random.default_rng(SEED)
    samples = np.concatenate([diff[rng.integers(n,size=(100,n))].mean(axis=1)
                              for _ in range(50)])
    ci = np.quantile(samples,[.025,.975],axis=0)*100
    return dict(positions=n, mean_legal_moves=np.mean(list(map(len, pred))),
                jepa_hits=int(a.sum()), copy_hits=int(b.sum()), chance_hits=chance.sum(),
                jepa_pct=100*a.mean(), copy_pct=100*b.mean(), chance_pct=100*chance.mean(),
                jepa_only_hits=int((a & ~b).sum()), copy_only_hits=int((b & ~a).sum()),
                changed=sum(x[0]!=y[0] for x,y in zip(pred, copy)),
                over_copy_pp=100*diff[:,0].mean(), over_copy_ci95_pp=ci[:,0].tolist(),
                over_chance_pp=100*diff[:,1].mean(), over_chance_ci95_pp=ci[:,1].tolist())


def compare_mates(puzzles, orders):
    # A one-ply alpha-beta search already has access to explicit mate detection.
    # This measures the entire system, and cannot isolate encoder quality.
    from conv_inspect import explain
    choices={"pure":[o[0] for o in orders]}
    for name in ("concept","future","frozen","direct"):
        weights=MODEL.parent/(name+".jpc")
        cmds=["setoption name EvalFile value "+str(weights.resolve())]
        for fen,_ in puzzles:
            cmds.extend(["position fen "+fen,"go depth 1"])
        result=subprocess.run([str(EXE.parent/"jepa-conv.exe")],text=True,
                input="\n".join(cmds+["isready","quit"])+"\n",capture_output=True,check=True,timeout=45)
        choices[name]=[s.split()[1] for s in result.stdout.splitlines() if s.startswith("bestmove ")]
        assert len(choices[name])==len(puzzles)
    hits={k:sum(m in wanted for m,(_,wanted) in zip(sequence,puzzles)) for k,sequence in choices.items()}
    case=next(i for i,(_,wanted) in enumerate(puzzles)
              if choices["pure"][i] not in wanted and choices["concept"][i] in wanted)
    b=chess.Board(puzzles[case][0])
    example=dict(fen=b.fen(),moves={k:b.san(chess.Move.from_uci(v[case])) for k,v in choices.items()},
                 evaluation=explain(b))
    output=dict(positions=len(puzzles),mate_hits=hits,example=example)
    OUTPUT.with_name("checkmate.json").write_text(json.dumps(output,indent=2)+"\n",encoding="utf8")


def main():
    meta = json.loads(MODEL.with_suffix(".json").read_bytes())
    raw = MODEL.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    if meta["epochs"] != 4 or sha != meta["sha256"]:
        raise RuntimeError("Need four complete epochs and a matching model digest")
    assert raw[:8] == b"JPPURE01" and len(raw) == 8+9184*4
    human, puzzles = samples()
    rows = human+puzzles
    n = len(human)
    pred = list(policy(MODEL, rows))
    # Set the residual predictor weights and biases to zero so the target is
    # exactly the current embedding. The encoder and tie breaking stay fixed.
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)/"copy.jpp"
        end = 8+4016*4
        path.write_bytes(raw[:end]+bytes(len(raw)-end))
        copy = list(policy(path, rows))
    assert MODEL.read_bytes() == raw
    results = dict(seed=SEED, weights_sha256=sha,
                   engine_sha256=hashlib.sha256(EXE.read_bytes()).hexdigest(),
                   source="Held-out games 1-2000 excluding final50. One unique game per board. "
                   "Exclude earlier move-quality boards and forced moves. "
                   "Human moves sampled after ply 12 excluding checkmating moves. "
                   "Mate positions precede recorded checkmates. Any mate in one is correct.",
                   controls="Same encoder with zero residual predictor. Uniform legal expectation. "
                   "95% intervals use 5000 paired board bootstrap draws, in percentage points.",
                   human=summary(human, pred[:n], copy[:n]),
                   mate_in_one=summary(puzzles, pred[n:], copy[n:]))
    text = json.dumps(results, indent=2, allow_nan=False)
    OUTPUT.parent.mkdir(parents=True,exist_ok=True)
    OUTPUT.write_text(text+"\n",encoding="utf8")
    if (MODEL.parent/"concept.jpc").exists():
        compare_mates(puzzles, pred[n:])
    print(text)


if __name__ == "__main__":
    main()
