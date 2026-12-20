"""Cross-check the batched pawn structure labels with individual chess boards."""

import random
import unittest

import chess
import numpy as np
import torch
from prepare import encode
from structure import targets


def reference(board, side):
    pawns = board.pieces(chess.PAWN, side)
    enemy = board.pieces(chess.PAWN, not side)
    extra = len(pawns) - len({sq % 8 for sq in pawns})
    isolated = backward = 0
    direction = 1 if side else -1
    for sq in pawns:
        adjacent = [p for p in pawns if abs(p % 8 - sq % 8) == 1]
        if not adjacent:
            isolated += 1
        elif all((p // 8 - sq // 8) * direction > 0 for p in adjacent):
            push = sq + direction * 8
            if board.attackers(not side, push) & enemy:
                backward += 1
    return max(0, 1 - (extra + 0.75 * isolated + 0.5 * backward) / 8)


def features(board):
    ids, _ = encode(board)
    opposite = [((i + 384) % 768) ^ 56 if i < 768 else 768 for i in ids]
    return [ids, opposite] if board.turn else [opposite, ids]


class TestStructure(unittest.TestCase):
    def check_positions(self, boards, expected):
        x = torch.from_numpy(np.asarray([features(b) for b in boards], dtype=np.int16))
        actual = targets(x).tolist()
        self.assertEqual(len(actual), len(boards))
        for board, row, label in zip(boards, actual, expected):
            self.assertEqual(row, label, board.fen())

    def test_weaknesses(self):
        # Middle six ranks, White penalty, Black penalty before normalization.
        cases = [
            ("8/8/8/8/8/8", 0, 0),
            ("8/8/8/8/8/P6P", 1.5, 0),  # a and h are not neighbors
            ("8/8/8/8/P7/P7", 2.5, 0),  # doubled and isolated
            ("8/8/8/8/P7/PP6", 1, 0),  # doubled with support
            ("8/8/8/P7/P7/P7", 4.25, 0),  # three on one file
            ("8/8/8/4p3/2P5/3P4", 0.5, 0.75),  # d2 is backward
            ("8/8/8/4p3/2PN4/3P4", 0.5, 0.75),  # even with d3 blocked
            ("8/8/8/4p3/2P5/3PP3", 0, 0.75),  # e2 protects d3
            ("8/8/8/4p3/8/3P4", 0.75, 0.75),  # isolated only
            ("P7/P7/P7/P7/P6P/P6P", 12, 0),  # saturate at zero
        ]
        boards, expected = [], []
        for middle, white, black in cases:
            pair = [max(0, 1 - penalty / 8) for penalty in (white, black)]
            for turn in ("w", "b"):
                board = chess.Board(f"4k3/{middle}/4K3 {turn} - - 0 1")
                boards.extend((board, board.mirror()))
                expected.extend([pair if board.turn else pair[::-1]] * 2)
        self.check_positions(boards, expected)

    def test_random_legal_play(self):
        rng = random.Random(81)
        boards, expected = [], []
        for _ in range(5):
            board = chess.Board()
            for _ in range(100):
                pair = [reference(board, side) for side in (board.turn, not board.turn)]
                boards.extend((board.copy(stack=False), board.mirror()))
                expected.extend([pair, pair])
                if board.is_game_over():
                    break
                board.push(rng.choice(list(board.legal_moves)))
        self.check_positions(boards, expected)


if __name__ == "__main__":
    unittest.main(verbosity=2)
