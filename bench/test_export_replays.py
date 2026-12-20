"""Check archive identities and projection prerequisites without publishing."""

import gzip
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import URLError

import export_replays as archive


class ReplayExportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.output = self.root / "official"
        self.output.mkdir()
        self.runs = self.root / "runs"
        override = patch.object(archive, "RUNS", self.runs)
        override.start()
        self.addCleanup(override.stop)

    def test_ids_keep_featured_game_separate(self):
        archive.validate_ids([{"id": 81}, {"id": 83}])
        with self.assertRaisesRegex(ValueError, "#82 is reserved"):
            archive.validate_ids([{"id": 82}])
        with self.assertRaisesRegex(ValueError, "Duplicate OpenBench test IDs.*145"):
            archive.validate_ids([{"id": 145}, {"id": 145}])

    def test_supplement_batches_match_audited_pgn_and_stay_separate(self):
        games = self.runs / "replays"
        games.mkdir(parents=True)
        dev, base = "JEPAfish (supplement)", "LeWM-Chess"
        entries = []
        for n in range(1, 13):
            white, black = (dev, base) if n % 2 else (base, dev)
            pgn = (f'[White "{white}"]\n[Black "{black}"]\n[Result "1-0"]\n'
                   f'[Opening "Start {n}"]\n\n1. e4 e5 1-0')
            entries.append(pgn)
            (games / f"400-{n}.json").write_text(json.dumps({
                "testId": 400, "gameNumber": n, "pgn": pgn,
                "frames": [{"engines": [{}, {}]}],
            }))
        output = self.root / "supplement"
        output.mkdir()
        rows = archive.pack_match(output, 400, dev, base, 12, entries)
        self.assertEqual([g["id"] for g in rows], [f"400-{i}" for i in range(1, 13)])
        self.assertEqual(list(self.output.iterdir()), [])
        sizes = [len(json.loads(gzip.decompress(p.read_bytes()))) for p in sorted(output.glob("*.bin"))]
        self.assertEqual(sizes, [10, 2])
        with self.assertRaisesRegex(ValueError, "PGN mismatch"):
            archive.pack_match(output, 400, dev, base, 12, entries[::-1])

    def test_original_replay_survives_without_ignored_local_files(self):
        with self.assertRaisesRegex(FileNotFoundError, "historic.bin"):
            archive.historic_assets(self.output)
        game = {
            "testId": 82,
            "gameNumber": 81,
            "pgn": '[White "JEPAfish"]\n[Black "Stockfish 19"]\n[Result "1-0"]\n\n40. Qg5# 1-0',
            "frames": [{"engines": [{}, {}]}] * 80,
        }
        projections = {"62/chosen": {"model": "flex6.nnue", "candidate": "a6b7"}}
        archive.store(self.output, "examples", projections)
        (self.runs / "replays").mkdir(parents=True)
        raw = self.runs / "replays" / "82-81.json"
        raw.write_text(json.dumps(game), encoding="utf8")
        archive.historic_assets(self.output)
        raw.unlink()
        path = self.output / "historic.bin"
        original = path.read_bytes()
        with patch.object(archive, "urlopen", side_effect=AssertionError):
            archive.historic_assets(self.output)
        self.assertEqual(original, path.read_bytes())
        changed = json.loads(gzip.decompress(original))
        changed["gameNumber"] = 82
        archive.store(self.output, "historic", changed)
        with self.assertRaisesRegex(ValueError, "#82/81"):
            archive.historic_assets(self.output)

    def test_projection_preflight_rejects_wrong_weights_and_missing_vite(self):
        (self.runs / "replays").mkdir(parents=True)
        frames = [{"engines": [{}, {}]} for _ in range(26)]
        frames[24]["engines"][0] = {"ply": 24, "forecast": [1]}
        manifest = {"config": {"dev_model": "JEPAfish-v1.nnue"}}
        (self.runs / "match-303.json").write_text(json.dumps(manifest))
        (self.runs / "replays/303-1.json").write_text(json.dumps({"frames": frames}))
        with patch.object(archive, "urlopen", side_effect=URLError("connection refused")):
            with self.assertRaisesRegex(RuntimeError, "npm run dev"):
                archive.examples_for(303, 1)
        with patch.object(archive, "urlopen", side_effect=lambda *_a, **_k: io.BytesIO(b"null")):
            with self.assertRaisesRegex(RuntimeError, "models/JEPAfish-v1.nnue"):
                archive.examples_for(303, 1)
        with patch.object(archive, "urlopen", return_value=io.BytesIO(b'{"model":"flex6.nnue","ply":24}')):
            with self.assertRaisesRegex(ValueError, "Projection mismatch"):
                archive.examples_for(303, 1)
        data = b'{"model":"JEPAfish-v1.nnue","ply":24}'
        with patch.object(archive, "urlopen", side_effect=lambda *_a, **_k: io.BytesIO(data)):
            self.assertEqual(set(archive.examples_for(303, 1)), {"24", "24/chosen"})

    def test_black_feature_requires_both_forecast_views_at_focus(self):
        (self.runs / "replays").mkdir(parents=True)
        frames = [{"engines": [{}, {}]} for _ in range(55)]
        frames[53]["engines"][1] = {"ply": 53, "forecast": [1]}
        manifest = {"config": {"dev_model": "JEPAfish-v1.nnue"}}
        (self.runs / "match-274.json").write_text(json.dumps(manifest))
        (self.runs / "replays/274-22.json").write_text(json.dumps({"frames": frames}))
        data = b'{"model":"JEPAfish-v1.nnue","ply":53}'
        with patch.object(archive, "urlopen", side_effect=lambda *_a, **_k: io.BytesIO(data)):
            self.assertEqual(set(archive.examples_for(274, 22, focus=53)), {"53", "53/chosen"})
        with patch.object(archive, "urlopen", side_effect=[io.BytesIO(data), io.BytesIO(b'null')]):
            with self.assertRaisesRegex(RuntimeError, "53/chosen"):
                archive.examples_for(274, 22, focus=53)


if __name__ == "__main__":
    unittest.main()
