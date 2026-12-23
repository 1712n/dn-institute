import unittest

from analysis import Fill, SPLIT, batches, in_band, references, screen, triangles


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


if __name__ == "__main__":
    unittest.main()
