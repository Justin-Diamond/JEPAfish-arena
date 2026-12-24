"""Run with python -m unittest discover -s bench -p test_minnow.py."""
import hashlib
import json
import unittest

import numpy as np

from minnow import FIELD, MINNOW, opponents, pairings
from minnow_results import PUBLIC, fit, draws, INPUT, interval


class MinnowTest(unittest.TestCase):
    def test_isolation(self):
        pairs = pairings()
        self.assertEqual(pairs[0], MINNOW)
        self.assertEqual(len(set(pairs)), 35)
        self.assertEqual(set(pairs[1:]), {(a, b) for a in MINNOW for b in opponents()})
        field = json.loads(FIELD.read_text())
        self.assertFalse(set(opponents()) & {p['name'] for p in field['variants']})
        self.assertFalse(set(opponents()) & {"Super JEPAfish", "Classic Benchmark NNUE"})

    def test_reproduces_existing_variant(self):
        field = json.loads(FIELD.read_text())
        source = json.loads(INPUT.read_bytes())
        previous = ["JEPAfish 384 (1M)", "Benchmark NNUE 384 (1M)"]
        names = dict(zip(MINNOW,previous))
        scores = []
        for a,b in pairings():
            dev,base = names[a],names.get(b,b)
            leg = next(m for m in field["variantMatches"] if {m["dev"],m["base"]}=={dev,base})
            s = source["scores"][str(leg["id"])]
            pts = np.fromiter(map(int,s),float).reshape(50,2)/2
            scores.append(pts if leg["dev"]==dev else 1-pts)
        ratings = fit(field,source,scores,draws())
        for i,name in enumerate(previous):
            row = next(r for r in field["variants"] if r["name"]==name)
            self.assertEqual(interval(ratings[:,i]), [row["estimate"],*row["openingCI"]])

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
