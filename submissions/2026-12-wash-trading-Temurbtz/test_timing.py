import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tape import Fill
from timing import STEP, distance, mark, outside_prints, write_timing


class TimingTests(unittest.TestCase):
    def test_each_fill_excludes_both_participants_in_either_role(self):
        rows = [Fill(2, 0, 100, 3, 1, 2), Fill(3, 0, 100, 1, 2, 3),
                Fill(4, 0, 100, 2, 4, 1), Fill(5, 0, 100, 1, 3, 4),
                Fill(6, 1, 100, 1, 5, 6)]
        self.assertEqual(outside_prints(rows), {2: 5, 3: 4, 4: 3, 5: 2})

    def test_rounding_and_closest_print(self):
        self.assertEqual(mark(STEP // 2 - 1), 0)
        self.assertEqual(mark(STEP // 2), STEP)
        self.assertEqual(distance([20, 30], 29), 1)
        self.assertEqual(distance([20, 30], 35), 5)
        self.assertEqual(distance([20, 30], 10), 10)
        self.assertIsNone(distance([], 25))

    def test_first_missed_mark_and_disjoint_references(self):
        rows = [
            Fill(2, 100, 99, 1, 3, 4),   # wrong price
            Fill(3, 100, 100, 1, 3, 1),  # shared maker with the pair
            Fill(4, 100, 100, 5, 1, 2),
            Fill(5, STEP - 5000, 100, -1, 3, 4),
            Fill(6, STEP, 100, -1, 2, 3),  # shared taker
            Fill(7, STEP, 100, 1, 3, 4),
            Fill(8, 2 * STEP, 100, -1, 3, 4),
            Fill(9, 3 * STEP - 100, 100, -5, 1, 2),
            Fill(10, 3 * STEP - 100, 100, 1, 3, 4),  # wrong side
            Fill(11, 3 * STEP - 100, 100, -2, 3, 4),
            Fill(12, 4 * STEP, 100, 5, 1, 2),
            Fill(13, 5 * STEP, 100, -5, 1, 2),
        ]
        with TemporaryDirectory() as folder:
            write_timing(rows, {1, 2}, Path(folder), outside_prints(rows))
            with (Path(folder) / "timing.csv").open() as f:
                delayed, immediate = csv.DictReader(f)
        self.assertEqual(delayed["marks_apart"], "3")
        self.assertEqual(delayed["skipped_same_ms"], "5000")
        self.assertEqual(delayed["skipped_opposite_ms"], "0")
        self.assertEqual(delayed["close_same_ms"], "100")
        self.assertEqual(delayed["second_error_ms"], "-100")
        self.assertEqual(delayed["first_reference"], "")
        self.assertEqual(delayed["second_reference"], "11")
        self.assertEqual(immediate["skipped_same_ms"], "")
        self.assertEqual(immediate["skipped_opposite_ms"], "")

    def test_rejects_incomplete_or_colliding_marks(self):
        first = Fill(2, 0, 100, 5, 1, 2)
        for rows in ([first], [first, Fill(3, 50, 100, -5, 1, 2)]):
            with self.assertRaises(ValueError):
                write_timing(rows, {1, 2}, None, {})
