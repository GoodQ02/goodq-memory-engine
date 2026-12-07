"""Live first sightings on mirrored recordings, with review and publication boundaries."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import catalog
import filming_dates
import sequence


class SequenceTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        with closing(catalog.connect(self.root, True)) as db, db:
            for key in ("A", "B", "C"):
                db.execute("INSERT INTO recordings VALUES(?,?,?,?,?)", (key, key, key + ".mp4", 12, "{}"))
            observations = [
                ("A", "object", 0, 0, "cup"), ("A", "object", 1, 1, "cup"),
                ("A", "object", 6, 6, "cat"), ("A", "object", 0, 0, "dining table"),
                ("A", "speech", 2, 4, "The hotdog is here."), ("A", "speech", 4, 5, "Dog stayed home."),
                ("A", "caption", 0, 0, "dog"), ("B", "object", 0, 0, "cat"), ("B", "object", 6, 6, "cup"),
                ("C", "ocr", 1, 1, "cup"), ("A", "speech", 4, 6, "June 12, 1994"),
                ("A", "ocr", 5, 5, "June 18, 1994"), ("A", "speech", 5.5, 7, "Horse runs."),
            ]
            for i, (recording, kind, start, end, text) in enumerate(observations):
                detail = {"frame_id":i+1} if kind != "speech" else {}
                db.execute("INSERT INTO evidence VALUES(?,?,?,?,?,?,?)",
                           (str(i), recording, kind, start, end, text, json.dumps(detail)))

    def rows(self, *args):
        return sequence.compare(self.root, *args)["results"]

    def test_first_observations_and_direction(self):
        forward = self.rows(" Cup ", "cat")
        reverse = self.rows("cat", "cup")
        self.assertEqual([r["status"] for r in forward], ["a_first", "b_first", "missing"])
        self.assertEqual([r["status"] for r in reverse], ["b_first", "a_first", "missing"])
        self.assertEqual([r["a"]["id"] for r in forward[:2]], ["0", "8"])
        self.assertEqual([r["b"]["id"] for r in reverse[:2]], ["0", "8"])
        self.assertEqual(self.rows("cup", "Dining  Table", "A")[0]["status"], "tied")
        self.assertIsNone(forward[2]["a"])
        self.assertIsNone(forward[2]["b"])

    def test_separate_spoken_sources_and_live_changes(self):
        dbpath = self.root / "catalog.sqlite"
        before = hashlib.sha256(dbpath.read_bytes()).digest()
        row, = self.rows("dog", "cat", "A")
        self.assertEqual(row["status"], "missing")
        self.assertIsNone(row["a"])
        self.assertEqual(row["spoken_a"]["id"], "5")
        self.assertEqual(hashlib.sha256(dbpath.read_bytes()).digest(), before)
        catalog.correct(self.root, "2", "DOG")
        row, = self.rows("dog", "cat", "A")
        self.assertEqual((row["a"]["id"], row["a"]["original"], row["a"]["reviewed"]), ("2", "cat", True))
        self.assertIsNone(row["spoken_a"])
        self.assertIsNone(row["b"])
        catalog.correct(self.root, "5", "The cat stayed home.")
        self.assertEqual(self.rows("dog", "cat", "A")[0]["spoken_b"]["id"], "5")
        catalog.withdraw(self.root, "A")
        self.assertEqual(self.rows("dog", "cat", "A"), [])
        self.assertEqual([r["recording"] for r in self.rows("dog", "cat")], ["B", "C"])

    def test_only_current_reviewed_intervals(self):
        review = ("A", "10", "1994-06-12", "11", "1994-06-18")
        filming_dates.review(self.root, *review, start=1, end=6)
        self.assertEqual(sequence.scopes(self.root)["intervals"], [{"recording":"A","start":1,"end":6}])
        row, = self.rows("cup", "cat", "A", "1", "6")
        self.assertEqual((row["status"], row["a"]["id"], row["b"]), ("missing", "1", None))
        self.assertIsNone(self.rows("horse", "cat", "A", 1, 6)[0]["spoken_a"])
        for args in [("A", 0, 6), ("B", 1, 6), (None, 1, 6), ("A", "NaN", 6), ("A", 1, None)]:
            with self.assertRaises(ValueError):
                self.rows("cup", "cat", *args)
        filming_dates.review(self.root, *review, remove=True)
        with self.assertRaises(ValueError):
            self.rows("cup", "cat", "A", 1, 6)

    def test_invalid_labels(self):
        for pair in [("cup", "CUP "), ("", "cat"), ("cup", " " * 4), ("cat", "x"*129)]:
            with self.assertRaises(ValueError):
                self.rows(*pair)


if __name__ == "__main__":
    unittest.main()
