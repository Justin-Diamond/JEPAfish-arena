"""CPU-oriented FP32 lowering of the pinned Antix5 Difference network.

The upstream graph repeatedly sums four elements and broadcasts the result
for 260 small matrices. Use fixed 0/1 matrix products to vectorize these
reductions across matrices. Keep all learned tensors, every normalization
round, and the original legal-move selection and ordering.
"""
import argparse
from pathlib import Path
import sys
from hashlib import sha256

ROOT = Path(__file__).resolve().parents[1]
RIVAL = ROOT / ".rivals/chessjepa-antix5"
sys.path.insert(0, str(RIVAL / "runtime"))
import numpy as np
import onnx
from onnx.helper import make_node

SOURCE = "c2ecdbf9644b1e25e473c752913d614f8edd170bd7f37166daf82bde4282baf5"
OUTPUT = "a13acc0d4778243d0fe7eb8fb0b5b69dd9412a0a29fec20487955de2730ab0f4"


def constants():
    eye, one = np.eye(4, dtype=np.float32), np.ones((4, 4), dtype=np.float32)
    eye2, one2 = np.eye(2, dtype=np.float32), np.ones((2, 2), dtype=np.float32)
    # Columns sum four rows. Rows use (a+c)+(b+d) to preserve the floating
    # point evaluation order of ORT's reduction over a contiguous dimension.
    col = np.kron(one, eye)
    pair = np.kron(eye, np.kron(one2, eye2))
    grouped = np.kron(eye, np.kron(eye2, one2))
    # On all 16 basis matrices these two linear maps must agree with
    # broadcast(column sum) and broadcast(row sum), respectively.
    for flat in np.eye(16, dtype=np.float32):
        x = flat.reshape(4, 4)
        for axis, op in enumerate((col, grouped @ pair)):
            if not np.array_equal((op @ flat).reshape(4, 4), np.broadcast_to(x.sum(axis, keepdims=True), x.shape)):
                raise ValueError("Wrong normalization map")
    return dict(axis_0=col, pair=pair, axis_1=grouped, flat=np.array([16, 260], np.int64),
                back=np.array([4, 4, 4, 65], np.int64))


def graph():
    raw = (RIVAL / "chessjepa.bin").read_bytes()
    if sha256(raw).hexdigest() != SOURCE:
        raise ValueError("Expected original ChessJEPA 1750 Difference graph")
    model = onnx.load_model_from_string(raw)
    g = model.graph
    nodes = list(g.node)
    del g.node[:]
    del g.value_info[:]
    for name, values in constants().items():
        g.initializer.append(onnx.numpy_helper.from_array(values, name=name))
    skip = blocks = 0
    for i, node in enumerate(nodes):
        if i < skip:
            continue
        g.node.append(node)
        if node.op_type != "Clip":
            continue
        blocks += 1
        skip = i + 81
        prev = node.output[0]
        tmp = prev + "_transpose"
        g.node.append(make_node("Transpose", [prev], [tmp + "_unflat"], perm=[2, 3, 0, 1]))
        g.node.append(make_node("Reshape", [tmp + "_unflat", "flat"], [tmp]))
        for j in range(40):
            reduce, divide = nodes[i + j * 2 + 1:i + j * 2 + 3]
            if (reduce.op_type != "ReduceSum" or divide.op_type != "Div" or
                    reduce.input[0] != prev or list(divide.input) != [prev, reduce.output[0]]):
                raise ValueError("Unexpected normalization in the pinned graph")
            prev = divide.output[0]
            if j % 2:
                g.node.append(make_node("MatMul", ["pair", tmp], [tmp + "_pair"]))
            red = make_node("MatMul", [f"axis_{j % 2}", tmp + "_pair" if j % 2 else tmp], [reduce.output[0]])
            divide.input[0] = tmp
            if j == 39:
                divide.output[0] = prev + "_transpose"
            g.node.extend([red, divide])
            tmp = divide.output[0]
        g.node.append(make_node("Reshape", [tmp, "back"], [tmp + "_unflat"]))
        g.node.append(make_node("Transpose", [tmp + "_unflat"], [prev], perm=[2, 3, 0, 1]))
    if blocks != 24:
        raise ValueError("Wrong number of normalizations")
    onnx.checker.check_model(model)
    result = model.SerializeToString()
    if sha256(result).hexdigest() != OUTPUT:
        raise ValueError("Unexpected CPU graph, check ONNX 1.24.0 and the pinned weights")
    return result


def compare(path):
    import ltc_rivals_cpu as cpu
    a, b = cpu.load(RIVAL / "chessjepa.bin"), cpu.load(path)
    count = 0
    for line in (ROOT / "bench/final50.txt").read_text(encoding="utf-8-sig").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        board = cpu.chess.Board()
        for san in line.split("|")[1].split():
            board.push_san(san)
        moves = sorted(board.legal_moves, key=lambda m: m.uci())
        inputs = []
        for move in moves:
            board.push(move)
            inputs.append(cpu.features(board))
            board.pop()
        for i in range(0, len(inputs), 2):
            batch = {"boards": np.stack([inputs[i], inputs[min(i + 1, len(inputs)-1)]])}
            if not np.array_equal(a.run(["scores"], batch)[0], b.run(["scores"], batch)[0]):
                raise ValueError(f"CPU score mismatch in {line} at {i}")
        count += len(inputs)
    print(f"All {count * 2} scores identical for all {count} legal children across the opening book")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--verify", action="store_true", help="Compare every child in all 50 openings")
    p.add_argument("--out", type=Path, default=RIVAL / "chessjepa-cpu.bin")
    args = p.parse_args()
    if args.out.resolve() == RIVAL / "chessjepa.bin":
        p.error("The original network must remain untouched")
    args.out.write_bytes(graph())
    print(f"{args.out.name} {OUTPUT}", flush=True)
    if args.verify:
        compare(args.out)
