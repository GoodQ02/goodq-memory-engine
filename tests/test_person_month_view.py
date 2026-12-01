"""Saved person filters require a reviewed face on a published, month-reviewed recording."""
from contextlib import closing
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import catalog
import filming_dates


class PersonMonthView(unittest.TestCase):
    def test_live_face_assignments_and_distinct_saved_views(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib = Path(tmp)
            with closing(catalog.connect(lib, True)) as db, db:
                for rec in ("appearance", "mention"):
                    db.execute("INSERT INTO recordings VALUES(?,?,?,?,?)", (rec,rec,rec,14,"{}"))
                    for kind, at, text in [("speech",0.85,"June 12, 1994. Alex."),("ocr",10,"June 18, 1994"),
                                           ("voice",1,""),("face",5,"")]:
                        db.execute("INSERT INTO evidence VALUES(?,?,?,?,?,?,?)",
                                   (rec+kind,rec,kind,at,at,text,"{}"))
            for rec in ("appearance","mention"):
                filming_dates.review(lib,rec,rec+"speech","1994-06-12",rec+"ocr","1994-06-18")
            person=catalog.person(lib,"Alex")["person_id"]
            other=catalog.person(lib,"Alex")["person_id"]
            catalog.assign(lib,"appearanceface",person)
            catalog.assign(lib,"mentionvoice",person)
            catalog.assign(lib,"mentionface",other)
            whole=filming_dates.save_view(lib,"June 1994")
            view=filming_dates.save_view(lib,"June 1994",person)
            self.assertNotEqual(view["key"],whole["key"])
            self.assertEqual(filming_dates.save_view(lib,"1994-06",str(person)),view)
            self.assertEqual(len(filming_dates.views(lib)),2)
            def hits():
                return filming_dates.open_view(lib,view["key"])["results"]
            hit,=hits()
            self.assertEqual(hit["recording"],"appearance")
            self.assertEqual([r["id"] for r in hit["appearances"]],["appearanceface"])
            self.assertIsNone(hit["parts"]["day"])
            self.assertEqual(len(filming_dates.open_view(lib,whole["key"])["results"]),2)
            with self.assertRaises(ValueError):
                filming_dates.open_view(lib,f'1994-06/person/{other}')
            catalog.assign(lib,"appearanceface","unknown")
            self.assertEqual(hits(),[])
            catalog.assign(lib,"mentionface",person)
            self.assertEqual([r["recording"] for r in hits()],["mention"])
            catalog.withdraw(lib,"mention")
            self.assertEqual(hits(),[])


if __name__ == "__main__":
    unittest.main()
