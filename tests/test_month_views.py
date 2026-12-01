"""Reviewed-month filters and saved views follow the current published library."""
from contextlib import closing
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
import catalog
import filming_dates


class MonthViews(unittest.TestCase):
    def test_live_review_filter(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with closing(catalog.connect(root, True)) as db, db:
                for key, year in [("one",1994),("two",1994),("later",1995)]:
                    db.execute("INSERT INTO recordings VALUES(?,?,?,?,?)",(key,key,key+".mp4",15,"{}"))
                    for kind, day, at in [("speech",12,1),("ocr",18,10)]:
                        id_ = key+kind
                        db.execute("INSERT INTO evidence VALUES(?,?,?,?,?,?,?)",
                                   (id_,key,kind,at,at,f"June {day}, {year}","{}"))
            def review(key, year, **kwargs):
                return filming_dates.review(root,key,key+"speech",f"{year}-06-12",key+"ocr",f"{year}-06-18",**kwargs)
            review("one",1994)
            review("later",1995)
            hits = filming_dates.search_month(root," June 1994 ")["results"]
            self.assertEqual([r["recording"] for r in hits],["one"])
            with self.assertRaises(ValueError):
                filming_dates.open_view(root,"1994-06")
            view = filming_dates.save_view(root,"June 1994")
            self.assertEqual(view,filming_dates.save_view(root,"1994-06"))
            self.assertEqual(filming_dates.views(root),[view])
            review("two",1994)
            def ids():
                return [r["recording"] for r in filming_dates.open_view(root,view["key"])["results"]]
            self.assertEqual(ids(),["one","two"])
            catalog.withdraw(root,"one")
            self.assertEqual(ids(),["two"])
            review("two",1994,remove=True)
            self.assertEqual(ids(),[])
            self.assertEqual(filming_dates.views(root),[view])
            for invalid in ("June 12, 1994","1994-13","June 0000","June","1994"):
                with self.assertRaises(ValueError):
                    filming_dates.save_view(root,invalid)
            self.assertEqual(filming_dates.views(root),[view])


if __name__=="__main__":
    unittest.main()
