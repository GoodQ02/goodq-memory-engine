"""Stale identity writes, legacy assignments and half-open date interval boundaries."""
from contextlib import closing
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import catalog
import filming_dates


class ReviewBoundaries(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        with closing(catalog.connect(self.root,True)) as db, db:
            db.execute("INSERT INTO recordings VALUES('r','sha','movie',30,'{}')")
            for key,kind,t,text in [("a","face",2,""),("b","face",12,""),("v","voice",4,""),
                                   ("s","speech",3,"June 12, 1994"),("o","ocr",8,"June 18, 1994")]:
                db.execute("INSERT INTO evidence VALUES(?,?,?,?,?,?,?)",(key,"r",kind,t,t,text,"{}"))
        self.person=catalog.person(self.root,"Alex")["person_id"]

    def test_legacy_assignment_stale_review_and_undo(self):
        with closing(catalog.connect(self.root,True)) as db, db:
            db.execute("INSERT INTO assignments VALUES(?,?)",("a",self.person))
            db.execute("DROP TABLE identity_history")
        self.assertIsNone(catalog.identity(self.root,"a")["undo"])
        catalog.assign(self.root,"a",None,revision=0,new_name="Alex")
        after=catalog.identity(self.root,"a")
        self.assertNotEqual(after["person"],self.person)
        with self.assertRaises(ValueError):
            catalog.assign(self.root,"a",None,revision=0,new_name="Stale")
        self.assertEqual(len(catalog.people(self.root)),2)
        catalog.assign(self.root,"a",None,revision=after["revision"],undo=True)
        final=catalog.identity(self.root,"a")
        self.assertEqual(final["person"],self.person)
        self.assertIsNone(final["undo"])
        self.assertEqual(len(final["history"]),2)

    def test_only_face_sample_inside_reviewed_interval_matches(self):
        args=(self.root,"r","s","1994-06-12","o","1994-06-18")
        for bounds in [(None,12),(-1,12),(2,8),(4,12),(2,31),(0,float("nan"))]:
            with self.assertRaises(ValueError):
                filming_dates.review(*args,*bounds)
        unbounded=filming_dates.review(*args)
        self.assertNotIn("interval",unbounded)
        filming_dates.review(*args,2,12)
        for key in ("a","b","v"):
            catalog.assign(self.root,key,self.person)
        view=filming_dates.save_view(self.root,"June 1994",self.person)
        hit,=filming_dates.open_view(self.root,view["key"])["results"]
        self.assertEqual([r["id"] for r in hit["appearances"]],["a"])
        self.assertEqual(filming_dates.review(*args)["interval"],{"start":2,"end":12})
        catalog.assign(self.root,"a","unknown")
        self.assertEqual(filming_dates.open_view(self.root,view["key"])["results"],[])
