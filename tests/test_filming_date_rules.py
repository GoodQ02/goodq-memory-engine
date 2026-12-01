"""A shared month requires two valid, independent observations from one recording."""
from contextlib import closing
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import catalog
import filming_dates


class FilmingMonthTests(unittest.TestCase):
    def test_explicit_calendar_components(self):
        dates = filming_dates.explicit_dates
        self.assertEqual(dates("12th June 1994 or JUN. 18, 1994"), ["1994-06-12","1994-06-18"])
        self.assertEqual(dates("June 1994, 06/12/94, 1994-02-29"), [])
        self.assertEqual(dates("2000-02-29"), ["2000-02-29"])

    def test_source_scope_and_disagreement(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with closing(catalog.connect(root,True)) as db, db:
                for key in ("a","b"):
                    db.execute("INSERT INTO recordings VALUES(?,?,?,?,?)",(key,key,key,10,"{}"))
                for id_, job, kind, text in [
                    ("speech","a","speech","June 12, 1994"),
                    ("other-month","a","ocr","July 18, 1994"),
                    ("other-tape","b","ocr","June 18, 1994"),
                ]:
                    db.execute("INSERT INTO evidence VALUES(?,?,?,?,?,?,?)",(id_,job,kind,1,1,text,"{}"))
            for key, overlay in [("other-month","1994-07-18"),("other-tape","1994-06-18")]:
                with self.assertRaises(ValueError):
                    filming_dates.review(root,"a","speech","1994-06-12",key,overlay)
            self.assertEqual(filming_dates.read(root,"a")["decisions"], [])


if __name__ == "__main__":
    unittest.main()
