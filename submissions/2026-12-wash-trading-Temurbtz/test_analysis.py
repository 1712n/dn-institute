import unittest

from analysis import compare_levels, in_band, references, screen, triangles
from controls import match_controls
from flow import episodes, imbalance, ledger, pair_resets, shuffle_sizes
from tape import Fill, SPLIT, batches


class AnalysisTests(unittest.TestCase):
    def test_split_fills_and_role_reversal(self):
        rows = [
            Fill(2, 0, 100, 3, 1, 2),
            Fill(3, 0, 100, 10, 1, 3),
            Fill(4, 0, 100, -40, 1, 3),  # opposite side belongs to another batch
            Fill(5, 0, 101, 7, 1, 2),
            Fill(6, 1, 100, 10, 2, 1),
            Fill(7, 1, 100, 5, 2, 3),
            Fill(8, SPLIT, 100, 1, 1, 2),  # outside selection period
            Fill(9, SPLIT, 100, 50, 1, 3),
        ]
        groups = list(batches(rows))
        self.assertEqual(screen(groups, minimum=1), ([(1, 2, 1, 1, .5, True)], {1, 2}))
        self.assertEqual(screen(groups, minimum=2), ([], set()))

    def test_reference_is_one_outside_batch(self):
        rows = [
            Fill(2, 0, 100, 5, 1, 2),
            Fill(3, 0, 101, 5, 1, 3),
            Fill(4, 100, 100, 5, 4, 2),
            Fill(5, 100, 101, 5, 4, 9),  # member as maker, exclude this price
            Fill(6, 200, 101, 5, 5, 2),  # cannot combine with line 4
            Fill(7, 2499, 100, 1, 9, 2),
            Fill(8, 2499, 101, 1, 9, 2),
            Fill(9, 2500, 100, 1, 9, 2),
            Fill(10, 2500, 101, 1, 9, 2),
        ]
        hits = references(list(batches(rows)), {9}, 1)
        self.assertEqual(hits[7], (2499, (2, 3)))
        self.assertNotIn(9, hits)

    def test_strict_time_side_and_identity(self):
        groups = list(batches([
            Fill(2, 0, 100, 5, 1, 2),
            Fill(3, 0, 100, 5, 3, 4),
            Fill(4, 1, 100, -5, 3, 2),
            Fill(5, 2, 100, 5, 1, 2),
        ]))
        self.assertEqual(references(groups, set(), 1), {5: (2, (3,))})
        self.assertEqual(references(groups, set(), -1), {3: (2, (5,))})

    def test_triangle_needs_directed_flow(self):
        rows = [Fill(2, 0, 100, -10, 1, 2), Fill(3, 5, 100, 10, 1, 3),
                Fill(4, 5000, 100, -8, 2, 3)]
        self.assertEqual(list(triangles(rows)), [tuple(rows)])
        for change in (dict(qty=8), dict(ms=5001), dict(price=101)):
            self.assertEqual(list(triangles(rows[:2] + [rows[2]._replace(**change)])), [])

    def test_quantity_band(self):
        self.assertEqual([in_band(100, r) for r in (0, 4, 5, 50, 51)],
                         [False, False, True, True, False])

    def test_controls_do_not_reuse_or_match_outcomes(self):
        def batch(i, offset, taker, qty=10, maker=5):
            return [Fill(i, SPLIT + offset, p, qty, taker, maker) for p in (100, 101)]

        groups = [batch(2, 0, 1), batch(4, 1, 1), batch(6, 4999, 2),
                  batch(8, 5100, 2, maker=1), batch(10, 5200, 3, qty=16),
                  batch(12, 5300, 4, qty=15)]
        matches = list(match_controls(groups, {1}))
        self.assertEqual(matches[0][2].first_line, 12)
        self.assertIsNone(matches[1][2])

    def test_controls_match_pre_window_activity(self):
        groups = [
            [Fill(2, SPLIT, 100, 10, 1, 3), Fill(3, SPLIT, 101, 10, 1, 3)],
            [Fill(4, SPLIT + 1000, 100, 10, 3, 4)],
            [Fill(5, SPLIT + 6000, 100, 10, 2, 3), Fill(6, SPLIT + 6000, 101, 10, 2, 3)],
        ]
        # No preceding activity for the case, one outside batch for the control.
        self.assertIsNone(next(match_controls(groups, {1}))[2])

    def test_balanced_counts_can_hide_quantity_risk(self):
        rows = [Fill(2, 0, 100, 10, 1, 2), Fill(3, 1, 100, -6, 1, 3),
                Fill(4, 2, 100, 8, 2, 3), Fill(5, 3, 100, 1, 2, 3)]
        blocks = list(episodes(rows))
        self.assertEqual(blocks, [rows[:3]])
        # Positions are +4, -2, -2 in tenths. The fourth row is still open.
        self.assertEqual(imbalance(blocks[0]), 4)

    def test_permutation_keeps_episodes_separate(self):
        blocks = [[Fill(2, 0, 100, 10, 1, 2), Fill(3, 1, 100, -6, 1, 2)],
                  [Fill(4, 2, 100, 6, 1, 2), Fill(5, 3, 100, -10, 1, 2)]]
        observed, movable, draws = shuffle_sizes(blocks, lambda j, x: (j, x.qty > 0), 20)
        self.assertEqual((observed, movable), (8, 0))
        self.assertEqual(draws, [8] * 20)
        result = shuffle_sizes(blocks, lambda j, x: x.qty > 0, 20)
        self.assertEqual(result[:2], (8, 4))
        self.assertEqual(set(result[2]), {0, 8})
        self.assertEqual(result, shuffle_sizes(blocks, lambda j, x: x.qty > 0, 20))

    def test_bilateral_ties_and_incomplete_tail(self):
        rows = [Fill(2, 0, 100, 3, 1, 2), Fill(3, 0, 100, -4, 2, 1),
                Fill(4, 1, 100, 7, 2, 1), Fill(5, 2, 100, 6, 1, 2)]
        self.assertEqual(pair_resets(rows), (3, 1, 1, 14))
        self.assertIsNone(pair_resets(rows + [Fill(6, 2, 100, -1, 1, 2)]))

    def test_pooled_cash_cancels_internal_and_retains_both_fees(self):
        rows = [Fill(2, 0, 100, 10, 1, 2), Fill(3, 1, 110, 5, 1, 3),
                Fill(4, 2, 120, 5, 3, 2), Fill(5, 3, 100, 30, 3, 4)]
        self.assertEqual(ledger(rows, {1, 2}), (0, 50, 1550, 1600, 1000))


if __name__ == "__main__":
    unittest.main()
