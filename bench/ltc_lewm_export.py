"""Export the exact encoder, projection and move head used by LeWM-Chess v2.

Run from the original Arena venv. The offline CPU adapter can then reproduce
the player on machines without CUDA, PyTorch or external model access.
"""
import hashlib
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
RIVAL = ROOT / ".rivals/lewm-chess"
if hashlib.sha256((RIVAL / "adapter.py").read_bytes()).hexdigest() != (
        "749684c85ebfa8dcfd2d6626962cf053c736350782d049a5458783fdee1b61d3"):
    raise RuntimeError("LeWM adapter differs from match 684")
sys.path.insert(0, str(RIVAL))
import adapter  # verifies the pinned train.py and checkpoint on load
from adapter import chess, torch, upstream
sys.path.insert(0, str(ROOT / ".rivals/chessjepa-antix5/runtime"))
import ltc_rivals_cpu as cpu


def patches(size):
    # The upstream renderer draws each piece strictly within a square, with
    # two background colors. Cache all 26 possible normalized input patches.
    table = {}
    width = size // 8
    for sq in (chess.A8, chess.B8):
        for piece in [None] + [chess.Piece(i, c) for i in range(1, 7) for c in (True, False)]:
            b = chess.Board.empty()
            if piece:
                b.set_piece_at(sq, piece)
            img = upstream.fen_to_tensor(b.fen(), size)
            x = chess.square_file(sq) * width
            table[cpu.cell(piece, sq)] = img[:, :width, x:x + width]
    return torch.stack([table[i] for i in range(26)])


class Policy(torch.nn.Module):
    def __init__(self, model):
        super().__init__()
        self.model = model
        self.size = model.cfg.img_size
        self.register_buffer("tiles", patches(self.size))

    def image(self, cells):
        width = self.size // 8
        grid = self.tiles[cells].reshape(8, 8, 3, width, width)
        return grid.permute(2, 0, 3, 1, 4).reshape(3, self.size, self.size)

    def forward(self, cells):
        x = self.image(cells).unsqueeze(0).unsqueeze(0)
        return self.model.policy_head(self.model.encode(x)[:, 0])


def positions():
    yield chess.Board()
    yield chess.Board("k7/4P3/8/8/8/8/8/7K w - - 0 1")
    yield chess.Board("7K/8/8/8/8/8/4p3/k7 b - - 0 1")
    for line in (ROOT / "bench/final50.txt").read_text(encoding="utf-8-sig").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        b = chess.Board()
        for san in line.split("|")[1].split():
            b.push_san(san)
        yield b
        b.push(next(iter(b.legal_moves)))
        yield b


@torch.no_grad()
def main():
    path = RIVAL / "lewm.bin"
    candidate = path.with_suffix(".tmp")
    model = adapter.load()
    policy = Policy(model).eval()
    boards = list(positions())
    for i, b in enumerate(boards):
        image = policy.image(torch.from_numpy(cpu.cells(b)))
        if not torch.equal(image, upstream.fen_to_tensor(b.fen(), model.cfg.img_size)):
            raise RuntimeError(f"Pixel mismatch at {i}")
    torch.onnx.export(policy, (torch.from_numpy(cpu.cells(chess.Board())),), candidate,
                      dynamo=False, opset_version=18, input_names=["cells"],
                      output_names=["logits"])
    session = cpu.load(candidate)
    for i, b in enumerate(boards):
        expected = adapter.choose(model, b)
        actual, _ = cpu.lewm(session, b)
        if expected != actual:
            raise RuntimeError(f"Move mismatch at {i}: {actual}, expected {expected}")
    candidate.replace(path)
    print(f"{len(boards)} positions, all input pixels and all first moves identical")
    print(f"{path.name} {path.stat().st_size} {hashlib.sha256(path.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
