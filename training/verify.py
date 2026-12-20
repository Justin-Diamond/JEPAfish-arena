"""Cross-check engine and Python inference using actual weights and random positions."""

import argparse
import json
import random
import subprocess
from pathlib import Path

import chess
import numpy as np
from prepare import encode


def unpack(path, *shapes):
    a = np.fromfile(path, dtype="<f4")
    arrays = []
    for shape in shapes:
        n = int(np.prod(shape))
        arrays.append(a[:n].reshape(shape))
        a = a[n:]
    assert not len(a)
    return arrays


def expected(network, predictor, b, weights=None):
    feature, bias, head, c = network
    ids, _ = encode(b)
    ids = np.array([i for i in ids if i < 768])
    x0 = feature[ids].sum(0) + bias
    x1 = feature[((ids + 384) % 768) ^ 56].sum(0) + bias
    x = np.concatenate((x0, x1) if b.turn else (x1, x0)).clip(0, 1)

    def concepts(z):
        scores = (head @ z + c)[1:].reshape(4, 2)
        scores = scores * np.array([40, 100, 100, 100])[:, None]
        return (scores if b.turn else scores[:, ::-1]).clip(0, 100)

    results = {"current": concepts(x)}
    if predictor:
        w, a, v, d = predictor
        results["forecast"] = concepts((x + v @ (w @ x + a).clip(min=0) + d).clip(0, 1))
    out = head @ x + c
    value = out[0]
    if weights is not None:
        parts = np.r_[(out[1::2] - out[2::2]) * weights, out[0]]
        results["breakdown"] = parts * (100 if b.turn else -100)
        value = parts.sum()
    return round(float(value) * 100), results


def verify(name, engine="engine/jepa.exe"):
    path = Path("models", name + ".nnue")
    model = unpack(path, (768, 256), (256,), (9, 512), (9,))
    sidecar = Path(str(path) + ".pred")
    pred = (
        unpack(sidecar, (64, 512), (64,), (512, 64), (512,))
        if sidecar.exists()
        else None
    )
    additive = Path(str(path) + ".add")
    weights = (
        unpack(additive, (4,))[0]
        if additive.exists() and name != "structural-jepa"
        else None
    )
    rng = random.Random(707)
    with subprocess.Popen(
        [engine], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    ) as uci:

        def send(msg):
            print(msg, file=uci.stdin, flush=True)

        def receive(prefix):
            for line in uci.stdout:
                if line.startswith("info string ERROR"):
                    raise ValueError(line)
                if line.startswith(prefix):
                    return line[len(prefix) :]
            raise ValueError("Engine exited")

        send("setoption name Model value " + str(path.resolve()))
        b = chess.Board()
        for i in range(48):
            if b.is_game_over():
                b.reset()
            cp, concepts = expected(model, pred, b, weights)
            send("position fen " + b.fen())
            send("eval")
            actual = int(receive("eval "))
            assert abs(actual - cp) <= 1, (b.fen(), cp, actual)
            send("go nodes 500")
            result = json.loads(receive("info string jepa "))
            structural = name in ("structural", "structural-only", "structural-jepa")
            assert result.get("conceptSet") == ("structural" if structural else None)
            move = receive("bestmove ").strip()
            assert chess.Move.from_uci(move) in b.legal_moves
            if weights is not None:
                assert (
                    sum(result["breakdown"])
                    == result["staticCp"]
                    == actual * (1 if b.turn else -1)
                )
                assert (
                    np.max(abs(concepts.pop("breakdown") - result["breakdown"])) < 1.01
                )
            for key in concepts:
                assert np.max(abs(concepts[key] - result[key])) < 0.051, (
                    key,
                    concepts[key],
                    result[key],
                )
            b.push(rng.choice(list(b.legal_moves)))
        send("quit")
    print(
        name, "48 positions passed: value, concepts, legal move and available forecasts"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("models", nargs="+")
    p.add_argument("--engine", default="engine/jepa.exe")
    args = p.parse_args()
    for model in args.models:
        verify(model, args.engine)
