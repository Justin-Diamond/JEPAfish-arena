"""Package a position-dependent forecast with the deployed HQ four-ply control."""

from pathlib import Path

MODELS = Path(__file__).resolve().parents[1] / "models"


def package(models=MODELS, six=False):
    # Keep the exact evaluator and 4-ply predictor from the fixed engine.
    # The other heads were trained on the frozen HQ representation.
    net = (models / "arena.nnue").read_bytes()
    files = (
        ("arena.nnue.pred", "horizon6.pred", "horizon8.pred")
        if six
        else (
            "horizon2.pred",
            "arena.nnue.pred",
            "horizon8.pred",
        )
    )
    heads = [(models / file).read_bytes() for file in files]
    if len(net) != 201481 * 4 or any(len(p) != 66112 * 4 for p in heads):
        raise ValueError("Unexpected HQ weights or predictor dimensions")
    name = "flex6" if six else "flex"
    (models / f"{name}.nnue").write_bytes(net)
    (models / f"{name}.nnue.pred").write_bytes(b"".join(heads))
    if six:
        (models / "fixed6.nnue").write_bytes(net)
        (models / "fixed6.nnue.pred").write_bytes(heads[1])


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--six", action="store_true", help="Build the 4/6/8 and fixed-six controls"
    )
    package(six=parser.parse_args().six)
