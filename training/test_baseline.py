import gzip
import json
import unittest
import numpy as np
from board import decode, OPENING, threats, vcf
from features import features, line_shapes
from train import ROOT
from play import candidates, line_moves


def mask(*cells):
    return sum(1 << i for i in cells)


class BaselineTests(unittest.TestCase):
    def test_cross_outranks_plain_open_four(self):
        # Both ends of the horizontal three create an open four; only cell 77
        # also makes a vertical open three. Check attack and preventive defense.
        stones = mask(74,75,76,53,65)
        self.assertEqual(candidates(stones, 0, 1), [mask(77)])
        self.assertEqual(candidates(0, stones, 1), [mask(77)])
        self.assertEqual(candidates(stones, mask(0,1,2,3), 16), [mask(4)])

    def test_overlapping_windows_share_reply(self):
        # Playing cell 3 makes a four, blocked on the left by the board edge.
        ranks = {i: replies for i, _, replies, _ in line_moves("1110000")}
        self.assertEqual(ranks[3], 1)
    def test_broken_four_and_counterwin(self):
        self.assertEqual(threats(mask(0,1,3,4), 0)[0], mask(2))
        self.assertEqual(vcf(mask(26,27,28), mask(0,1,2,3)), (0,0))

    def test_distinct_ends_and_edge(self):
        self.assertEqual(threats(mask(13,14,15,16), 0)[0], mask(12,17))
        self.assertEqual(line_shapes("00111100")[1:5], [1,0,0,0])
        self.assertEqual(line_shapes("21110")[3], 0)
        self.assertEqual(line_shapes("00101100")[3], 1)

    def test_proof_in_five(self):
        with gzip.open(ROOT/"data/pilot-v1/train.jsonl.gz","rt") as f:
            r = next(r for r in map(json.loads,f) if r["game_id"] == "20261146" and r["ply"] == 29)
        black, white = decode(r["board"])
        self.assertEqual(vcf(white,black,3), (0,0))
        attack, length = vcf(white,black,5)
        self.assertEqual(length, 5)
        block, _ = threats(white | attack, black)
        self.assertEqual(block.bit_count(), 1)
        self.assertEqual(vcf(white | attack, black | block,3)[1], 3)

    def test_feature_rotation(self):
        own, rival = OPENING
        own |= mask(2,4,15,44)
        def rotate(stones):
            return sum(1 << (12*(i%12)+11-i//12) for i in range(144) if stones & (1 << i))
        np.testing.assert_array_equal(features(own,rival,1), features(rotate(own),rotate(rival),1))

if __name__ == "__main__":
    unittest.main()
