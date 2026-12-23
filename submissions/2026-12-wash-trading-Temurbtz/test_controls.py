import unittest

from controls import BatchInfo, assign, sensitivity, standardized_difference
from tape import DAY, SPLIT


def batch(line, ms=0, qty=100, activity=2):
    return BatchInfo(line, SPLIT + ms, qty, activity, 2, True)


class ControlTests(unittest.TestCase):
    def test_sequential_exclusions_and_no_replacement(self):
        cases = [batch(1), batch(2)]
        peers = [batch(3, 4999), batch(4, 5000, 151), batch(5, 7000, activity=5),
                 batch(6, 1800000, 150, 4)]
        rows = list(assign(cases, {(True, 2): peers}, "nearest"))
        self.assertEqual(rows[0][1:], (peers[-1], (3, 2, 1, 1)))
        self.assertEqual(rows[1][1:], (None, (3, 2, 1, 0)))

    def test_zero_activity_and_similar_size(self):
        case = batch(1, activity=0)
        peers = [batch(2, 5000, 100, 1), batch(3, 5001, 150, 0), batch(4, 6000, 100, 0)]
        pool = {(True, 2): peers}
        self.assertEqual(next(assign([case], pool, "nearest"))[1], peers[1])
        self.assertEqual(next(assign([case], pool, "similarity"))[1], peers[2])

    def test_separate_reserves_both_windows(self):
        cases = [batch(1), batch(2, 1), batch(3, 20000)]
        pool = {(True, 2): [batch(4, 10000), batch(5, 10001), batch(6, 30000)]}
        choices = [x.first_line if x else None for _, x, _ in assign(cases, pool, "separate")]
        self.assertEqual(choices, [4, None, 6])

    def test_standardized_difference_and_constant_columns(self):
        self.assertEqual(standardized_difference([1, 2, 3], [2, 3, 4], float), "-1.00000")
        self.assertIsNone(standardized_difference([1, 1], [2, 2], float))

    def test_strict_lags_shared_reference_and_day_omission(self):
        pairs = [(batch(1), batch(2)), (batch(3, DAY), batch(4, DAY))]
        hits = {1: (499, (11,)), 2: (2500, (12,)), 3: (500, (11,))}
        rows = {r[1]: r for r in sensitivity("example", pairs, hits, {})}
        self.assertEqual(rows[500][3:5], (1, 0))
        self.assertEqual(rows[2500][3:5], (2, 0))
        self.assertEqual(rows[5000][3:5], (2, 1))
        self.assertEqual(rows[2500][-3], 1)
        self.assertEqual(rows[500][-2:], ("0.00", "100.00"))
