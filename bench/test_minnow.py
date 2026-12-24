"""Run with python -m unittest discover -s bench -p test_minnow.py."""
import hashlib
import json
import unittest

import numpy as np

from minnow import FIELD, MINNOW, opponents, pairings
from minnow_results import PUBLIC, fit


class MinnowTest(unittest.TestCase):
    def test_isolation(self):
        pairs = pairings()
        self.assertEqual(pairs[0], MINNOW)
        self.assertEqual(len(set(pairs)), 35)
        self.assertEqual(set(pairs[1:]), {(a, b) for a in MINNOW for b in opponents()})
        field = json.loads(FIELD.read_text())
        self.assertFalse(set(opponents()) & {p['name'] for p in field['variants']})
        self.assertFalse(set(opponents()) & {"Super JEPAfish", "Classic Benchmark NNUE"})

    def test_symmetric_fit(self):
        anchors = np.full(17, 2500.)
        ratings = fit(np.array([[900,900],[950,850],[850,950]]), anchors)
        np.testing.assert_allclose(ratings[0], [2500,2500])
        np.testing.assert_allclose(ratings[1], ratings[2,::-1])
        self.assertGreater(ratings[1,0], ratings[1,1])
        np.testing.assert_array_equal(anchors, np.full(17,2500.))

    def test_public_data(self):
        data = json.loads((PUBLIC/"results.json").read_text())
        self.assertEqual(data['fieldSHA256'],hashlib.sha256(FIELD.read_bytes()).hexdigest())
        self.assertEqual(data['fixed'],{r['name']:r['estimate'] for r in
            json.loads(FIELD.read_bytes())['rows'] if r['name'] in opponents()})
        self.assertEqual([(m['player'], m['opponent']) for m in data['matches']],pairings())
        for m in data['matches']:
            self.assertEqual(m['w'] + m['d'] + m['l'], 100)
            self.assertEqual(m['score'][0], m['w'] + m['d']/2)
        self.assertEqual(data['games'], 3500)
        for p in data['players']:
            self.assertEqual(p['w'] + p['d'] + p['l'], 1800)
