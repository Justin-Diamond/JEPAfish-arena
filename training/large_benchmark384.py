"""Train the 1,040-activation, twelve-concept supervised control for JEPAfish Large.

Use --cache <the same root as large384.py> and optionally --resume. The two
arms can run in either order. --check verifies both completed exports and the
matching training configurations without importing Torch. --smoke uses a
temporary two-block training and restart test.
"""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "models/benchmark-large384-million"
TWIN = ROOT / "models/large384-million"
SHARED = ("epochs", "batch", "seed", "device", "train_hashes", "validation_hashes", "source_hashes")


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def compare(a, b, keys):
    differences = [k for k in keys if a[k] != b[k]]
    if differences:
        raise ValueError(f"Training inputs differ in {differences}")


def verify(folder, require_twin=False):
    config = read(folder / "config.json")
    meta = read(folder / "large.json")
    net = folder / "large.nnue"
    assert config["mode"] == meta["mode"] == "baseline" and config["match_jepa_rng"]
    assert meta["sha256"] == digest(net) and net.stat().st_size == 4 * 409249
    assert not net.with_suffix(".nnue.pred").exists() and not net.with_suffix(".predictor").exists()
    assert meta["size"] == 1040 and meta["trainable_evaluator_parameters"] == 400921
    assert meta["training_only_predictor_parameters"] == meta["temporal_weight"] == 0
    assert meta["concept_supervision"] and meta["concept_outputs_valid"] and meta["explicit_per_side"] == 12
    assert len(meta["named_terms"]) == 12 and "predicted_latent_mse" not in meta["metrics"]
    assert len(meta["history"]) == config["epochs"]
    assert meta["selected_epoch"] == min(meta["history"], key=lambda h:h["metrics"]["sigmoid_mse"])["epoch"]
    compare(meta, config, ("size", "epochs", "batch", "seed", "initial_sha256", "initial_evaluator_sha256"))
    if folder == DEST:
        assert meta["training_games"] == 1000000 and meta["training_positions"] == 54759348
        assert meta["validation_games"] == 2000 and meta["validation_positions"] == 106199
        if require_twin or (TWIN / "config.json").is_file():
            compare(config, read(TWIN / "config.json"), (*SHARED, "size", "initial_sha256"))
        if require_twin or (TWIN / "large.json").is_file():
            twin = read(TWIN / "large.json")
            assert twin["mode"] == "jepa" and twin["sha256"] == digest(TWIN / "large.nnue")
            compare(meta, twin, ("training_games", "training_positions", "training_boards",
                    "validation_games", "validation_positions", "width_per_side", "initial_sha256",
                    "explicit_per_side", "definitions", "selection", "trainable_evaluator_parameters",
                    "evaluator_parameters", "streaming"))
            for name, term in meta["named_terms"].items():
                assert term["indices"] == twin["named_terms"][name]["indices"]
            print("Matched Large initialization, training blocks, validation, schedule and concept slots.")
    return meta


def run(folder, data, valid, epochs, resume=False):
    import torch
    import benchmark384 as benchmark
    import large384 as large

    data.reset(False)
    ref = read(large.REFERENCE.with_suffix(".json"))
    assert digest(large.REFERENCE) == ref["sha256"]
    model, initial = large.make(large.WIDTH)
    # Use exactly the JEPA model's seed and initialization, including the RNG
    # consumed by constructing the training head. Remove it before any optimizer.
    assert sum(p.numel() for p in model.predictor.parameters()) == 134224
    del model.predictor
    assert sum(p.numel() for p in model.parameters()) == 400921
    assert all("predictor" not in k for k in model.state_dict())
    slots = large.slots(large.WIDTH)
    assert slots[:8] == [516, 1036, 517, 1037, 518, 1038, 519, 1039]
    rows = [*model.encoder.parameters(), *model.head.rows()]
    assert sum(p.numel() for p in rows) == 409249
    evaluator_initial = sha256(b"".join(p.detach().cpu().numpy().astype("<f4").tobytes() for p in rows)).hexdigest()
    model.to(large.DEVICE)
    config = dict(size=large.SIZE, epochs=epochs, batch=large.BATCH, seed=large.SEED, device=large.DEVICE,
                  train_hashes=data.inputs, initial_sha256=initial, initial_evaluator_sha256=evaluator_initial,
                  validation_hashes=[digest(ROOT / f"data/shard{i:03}.npz") for i in range(4)],
                  source_hashes={k:digest(ROOT / "training" / (k+".py")) for k in large.SOURCES},
                  arm="benchmark-large", mode="baseline", concept_supervision=True, match_jepa_rng=True,
                  trainer_sha256=digest(Path(__file__)), large_trainer_sha256=digest(Path(large.__file__)),
                  benchmark_trainer_sha256=digest(Path(benchmark.__file__)))
    if folder == DEST:
        for peer in (large.trainer.DEST, benchmark.DEST, TWIN):
            if (peer / "config.json").is_file():
                keys = (*SHARED, "size", "initial_sha256") if peer == TWIN else SHARED
                compare(config, read(peer / "config.json"), keys)
    manifest = folder / "config.json"
    checkpoints = sorted(folder.glob("epoch-*.pt"))
    if manifest.is_file():
        if not resume or read(manifest) != config:
            raise ValueError("Resume settings, sources or training data differ")
    elif checkpoints:
        raise ValueError("Checkpoint configuration is missing")
    else:
        large.write(manifest, config)
    cp = benchmark.TwinCheckpoint(folder, data, config, checkpoints[-1] if checkpoints else None)
    args = SimpleNamespace(batch=large.BATCH, weight=0., best=True, match_jepa_rng=True,
                           extra_full=True, extra_targets=data, epoch_checkpoint=cp)
    began = time.monotonic()
    selected = large.fit(model, data, valid, "baseline", args, epochs)
    torch.set_float32_matmul_precision("highest")
    metrics = large.evaluate(model, valid, False)
    terms = large.assess(model, valid, data.baseline(), slots)
    assert len(terms) == 12 and [i for t in terms.values() for i in t["indices"]] == slots
    assert "predicted_latent_mse" not in metrics
    net = folder / "large.nnue"
    if net.with_suffix(".nnue.pred").exists() or net.with_suffix(".predictor").exists():
        raise FileExistsError("A supervised benchmark must not have a forecast sidecar")
    temp = net.with_suffix(".nnue.part")
    large.retry(large.save_bin, temp, [*model.encoder.parameters(), *model.head.rows()])
    assert temp.stat().st_size == 4 * 409249
    large.retry(temp.replace, net)
    meta = dict(kind="benchmark-large384-million" if folder == DEST else "benchmark-large384-smoke",
                mode="baseline", size=large.SIZE, width_per_side=large.WIDTH, explicit_per_side=12,
                general_joint_per_side=large.WIDTH-12, unlabeled_per_side=0, concept_supervision=True,
                concept_outputs_valid=True, trainable_evaluator_parameters=400921, evaluator_parameters=409249,
                training_only_predictor_parameters=0, temporal_weight=0., batch=large.BATCH,
                epochs=epochs, seed=large.SEED, training_games=(data.description["end_exclusive"]-4)*500,
                training_positions=data.count, training_boards=data.nboards, validation_positions=len(valid[2]),
                validation_games=2000, streaming=data.description, device=large.DEVICE, initial_sha256=initial,
                initial_evaluator_sha256=evaluator_initial, metrics=metrics, selected_epoch=selected["selected_epoch"],
                selection="lowest validation sigmoid_mse", selected_metrics=selected, history=cp.history,
                named_terms=terms, definitions=ref["definitions"], notes=ref["notes"], sha256=digest(net),
                objective="Supervised value and twelve concepts per side. Mask draws align minibatches only.",
                elapsed_s=round(time.monotonic()-began, 2))
    large.write(net.with_suffix(".json"), meta)
    verify(folder)
    large.write(data.log, dict(status="complete", size=large.SIZE, epochs=epochs,
                              selected_epoch=selected["selected_epoch"], metrics=metrics))
    print("Complete", net, "best", selected["selected_epoch"], "validation", metrics, flush=True)
    return meta


def smoke(valid):
    import benchmark384 as benchmark
    with tempfile.TemporaryDirectory(prefix="benchmark-large-smoke-") as tmp:
        folder = Path(tmp)
        data = benchmark.SharedCorpus(ROOT, folder / "labels", True)
        first = run(folder, data, valid, 2)
        assert len(data.groups) == data.fresh == data.reused == 2
        replay = folder / "replay"
        replay.mkdir()
        for name in ("config.json", "epoch-01.pt"):
            (replay / name).write_bytes((folder / name).read_bytes())
        resumed = run(replay, data, valid, 2, True)
        compare(first, resumed, ("initial_sha256", "sha256", "history", "metrics", "selected_epoch"))
        print("Verified restart, cache reuse and matching benchmark weights.")


def main():
    if not __debug__:
        raise RuntimeError("Verification requires Python assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=ROOT)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--smoke", action="store_true")
    mode.add_argument("--resume", action="store_true")
    mode.add_argument("--check", action="store_true")
    opts = parser.parse_args()
    os.chdir(ROOT)
    if opts.check:
        verify(DEST, require_twin=True)
        return
    if not opts.smoke:
        if (DEST / "large.json").exists() and opts.resume:
            verify(DEST)
            print("Already complete", DEST)
            return
        if not opts.resume and DEST.is_dir() and any(DEST.iterdir()):
            raise FileExistsError("Previous benchmark run detected. Use --resume to continue.")
        if not (opts.cache / "data/shard2003.npz").is_file():
            raise FileNotFoundError("Expected --cache root with data/shard2003.npz")
    import torch
    import benchmark384 as benchmark
    import large384 as large
    assert TWIN == large.DEST and large.SIZE == 1040 and large.WIDTH == 520
    large.trainer.write = large.write
    torch.set_num_threads(2)
    if opts.smoke and large.DEVICE == "cuda":
        total = torch.cuda.get_device_properties(0).total_memory
        torch.cuda.set_per_process_memory_fraction(min(1., 1280*1024**2/total))
    valid = large.dataset(0, 4)
    assert len(valid[2]) == 106199
    if opts.smoke:
        return smoke(valid)
    DEST.mkdir(exist_ok=True)
    large.write(DEST / "progress.json", dict(status="loading", size=large.SIZE, epochs=large.EPOCHS))
    data = benchmark.SharedCorpus(opts.cache, opts.cache / "dozen-labels-v1", False)
    run(DEST, data, valid, large.EPOCHS, opts.resume)


if __name__ == "__main__":
    main()
