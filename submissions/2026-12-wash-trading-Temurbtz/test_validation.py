import tempfile
import unittest
from pathlib import Path

from analysis import compare_levels, references, screen
from tape import Fill, SPLIT, batches, read_tape
from validate import CHARTS, TABLES, compare_outputs, read_rows


class BoundaryTests(unittest.TestCase):
    def test_allocation_ignores_order_splits_and_scale(self):
        earlier = [Fill(2, 0, 10, 20, 1, 2), Fill(3, 0, 11, 30, 1, 3)]
        later = [Fill(4, 1, 11, 50, 4, 5), Fill(5, 1, 10, 40, 4, 5),
                 Fill(6, 1, 11, 10, 4, 6)]
        self.assertEqual(compare_levels(later, earlier),
                         ("10.0", "5.0", True, 0, "0.000000000", True, True))

    def test_allocation_requires_same_prices_and_includes_boundary(self):
        a = [Fill(2, 0, 10, 500, 1, 2), Fill(3, 0, 11, 500, 1, 3)]
        for difference, expected in [(1, (True, True)), (10, (True, False)), (11, (False, False))]:
            b = [a[0]._replace(qty=500+difference), a[1]._replace(qty=500-difference)]
            self.assertEqual(compare_levels(a, b)[-2:], expected)
        self.assertFalse(compare_levels(a, a + [Fill(4, 0, 12, 1, 1, 2)])[-2])

    def test_screen_can_restart_at_split(self):
        groups = list(batches([Fill(2, 1, 5, 3, 2, 1), Fill(3, 1, 5, 2, 2, 3),
                               Fill(4, SPLIT, 5, 3, 1, 2), Fill(5, SPLIT, 5, 2, 1, 3)]))
        self.assertEqual(screen(groups, minimum=1, end=SPLIT+1)[1], {1, 2})
        self.assertFalse(screen(groups, minimum=1, start=SPLIT, end=SPLIT+1)[1])

    def test_longer_lag_preserves_strict_boundary(self):
        groups = list(batches([Fill(2, 0, 50, 3, 1, 2), Fill(3, 4999, 50, 2, 4, 5),
                               Fill(4, 5000, 50, 3, 4, 5)]))
        self.assertEqual(references(groups, {4}, 1, 5000), {3: (4999, (2,))})
        self.assertFalse(references(groups, {4}, 1))


class ValidationTests(unittest.TestCase):
    def test_bad_checksum_stops_before_parsing(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "untrusted.csv"
            path.write_bytes(b"wrong input")
            with self.assertRaisesRegex(ValueError, "unmodified"):
                read_tape(path)

    def test_invalid_result_table(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "findings").mkdir()
            for data in ("", "a,b\n", "a,b\n1\n", "a,b\n1,2,3\n"):
                (root / "findings/broken.csv").write_text(data)
                with self.assertRaises(ValueError):
                    read_rows(root, "broken")

    def test_validation_rejects_changes_without_repair(self):
        with tempfile.TemporaryDirectory() as folder:
            fresh, saved = (Path(folder) / name for name in ("clean", "saved"))
            for root in (fresh, saved):
                (root / "findings").mkdir(parents=True)
                (root / "REPORT.md").write_bytes(b"original")
                for name in TABLES:
                    (root / "findings" / (name + ".csv")).write_bytes(b"original")
                for name in CHARTS:
                    (root / (name + ".svg")).write_bytes(b"original")
            (saved / "REPORT.md").write_bytes(b"modified")
            (saved / "coverage.svg").unlink()
            (saved / "findings/controls.csv").write_bytes(b"modified")
            (saved / "findings/stale.csv").touch()
            with self.assertRaises(ValueError) as error:
                compare_outputs(fresh, saved)
            for message in ("changed: REPORT.md", "missing: coverage.svg",
                            "changed: findings/controls.csv", "unexpected: stale.csv"):
                self.assertIn(message, str(error.exception))
            self.assertEqual((saved / "REPORT.md").read_bytes(), b"modified")
            self.assertFalse((saved / "coverage.svg").exists())
