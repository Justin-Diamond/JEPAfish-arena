"""Pair the selected HQ evaluator and four-ply auxiliary predictor for the Arena."""

import hashlib
import json
import shutil
from pathlib import Path

MODELS = Path(__file__).resolve().parents[1] / "models"


def deploy():
    train = json.loads((MODELS / "hq-jepa.json").read_text())
    compare = json.loads((MODELS / "horizons.json").read_text())
    if compare["source"] != "hq-jepa":
        raise ValueError("Forecast must be trained for this encoder")
    sources = [
        ("hq-jepa.nnue", "arena.nnue", 201481),
        ("horizon4.pred", "arena.nnue.pred", 66112),
    ]
    hashes = {}
    for src, dst, count in sources:
        content = (MODELS / src).read_bytes()
        if len(content) != 4 * count:
            raise ValueError(f"Unexpected size of {src}")
        hashes[dst] = hashlib.sha256(content).hexdigest()
    for src, dst, _ in sources:
        if (MODELS / dst).exists() and (MODELS / dst).read_bytes() == (
            MODELS / src
        ).read_bytes():
            continue
        temp = MODELS / (dst + ".tmp")
        shutil.copyfile(MODELS / src, temp)
        temp.replace(MODELS / dst)
    meta = {
        "label": "HQ tuned",
        "mode": "tuned",
        "evaluation": "50% supervised value from JEPA encoder, 50% handcrafted",
        "components": ["Material", "Space", "Activity", "King safety"],
        "training_positions": train["training_positions"],
        "seed": train["seed"],
        "epochs": train["epochs"],
        "selected_epoch": train["metrics"]["selected_epoch"],
        "validation_mae_pawns": train["metrics"]["mae_pawns"],
        "parameters": 201481,
        "predictor_parameters": 66112,
        "forecast_plies": 4,
        "forecast": compare["horizons"]["4"],
        "forecast_validation_positions": compare["validation_positions"],
        "files_sha256": hashes,
    }
    (MODELS / "arena.json").write_text(
        json.dumps(meta, indent=2) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    deploy()
