"""Synthetic owner-reviewed references, date scopes and revisable event sources."""
from contextlib import closing
from pathlib import Path
import json
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import catalog
import filming_dates
import history
import sightings
import snapshot


def seed(root):
    with closing(catalog.connect(root, True)) as db, db:
        for key in ("early", "late", "similar", "move"):
            db.execute("INSERT INTO recordings VALUES(?,?,?,?,?)", (key, key, key + ".mp4", 12, "{}"))
        def add(recording, kind, t, text, suffix=None):
            key = recording + "-" + (suffix or kind)
            db.execute("INSERT INTO evidence VALUES(?,?,?,?,?,?,?)", (key, recording, kind, t, t, text, "{}"))
            if text:
                db.execute("INSERT INTO words VALUES(?,?)", (key, text))
        for key, month in (("early", "04"), ("late", "06"), ("similar", "06")):
            add(key, "object", 4, "cup")
            add(key, "speech", 2, "Filmed 1994-" + month + "-03")
            add(key, "ocr", 3, "1994-" + month + "-01")
        add("move", "speech", 2, "We moved to Oak Room on May 15, 1994.")
        add("move", "ocr", 3, "OAK ROOM · May 15, 1994")
        add("move", "face", 4, "")
        add("move", "voice", 5, "Speaker 1")
        add("move", "ocr", 6, "June 2, 1994", "dispute")
        add("early", "speech", 5, "June 5, 1994", "june-speech")
        add("early", "ocr", 6, "June 6, 1994", "june-ocr")
    for key, month in (("early", "04"), ("late", "06")):
        filming_dates.review(root, key, key + "-speech", "1994-" + month + "-03",
                            key + "-ocr", "1994-" + month + "-01")
    sightings.review(root, "early-object", "late-object", "confirmed")
    sightings.review(root, "early-object", "similar-object", "rejected")


class HistoryComparison(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        seed(self.root)
        self.event = catalog.event(self.root, "Move", "move-speech", "move-ocr", "move-face", "move-voice")["id"]
        self.bounds = dict(start_source="move-speech", start_date="1994-05-15",
                           end_source="move-ocr", end_date="1994-05-15")

    def compare(self):
        return history.compare(self.root, "early-object", self.event)

    def positions(self):
        return {r["moment"]["id"]: r["position"] for r in self.compare()["moments"]}

    def test_owner_sources_and_revisions(self):
        a, b = [catalog.person(self.root, "Alex")["person_id"] for _ in range(2)]
        catalog.assign(self.root, "move-face", a)
        catalog.assign(self.root, "move-voice", b)
        history.review(self.root, self.event, recollection="I remember moving in July.")
        self.assertEqual(self.compare()["status"], "insufficient_evidence")
        with self.assertRaises(ValueError):
            history.review(self.root, self.event, **self.bounds)
        history.review(self.root, self.event, revision=1, place="Oak Room", place_source="move-ocr",
                       recollection="I remember moving in July.", **self.bounds)
        data = self.compare()
        self.assertEqual(data["status"], "before_and_after")
        self.assertEqual(self.positions(), {"early-object":"before", "late-object":"after"})
        self.assertEqual(data["event"]["decision"]["recollection"], "I remember moving in July.")
        sources = {s["id"]:s for s in data["event"]["sources"]}
        self.assertEqual(sources["move-face"]["person"], {"id":a, "name":"Alex"})
        self.assertEqual(sources["move-voice"]["person"], {"id":b, "name":"Alex"})
        catalog.assign(self.root, "move-face", "unknown")
        self.assertIsNone(next(r for r in self.compare()["event"]["sources"] if r["id"] == "move-face")["person"])
        history.review(self.root, self.event, clear=True, revision=2)
        self.assertEqual(self.compare()["event"]["decision"], {})
        self.assertEqual(self.compare()["status"], "insufficient_evidence")
        with self.assertRaises(ValueError):
            history.review(self.root, self.event, revision=2, **self.bounds)

    def test_calendar_scopes_conflicts_and_corrected_sources(self):
        history.review(self.root, self.event, **self.bounds)
        args = (self.root, "early", "early-speech", "1994-04-03", "early-ocr", "1994-04-01")
        filming_dates.review(*args, 2, 4)
        self.assertEqual(self.positions()["early-object"], "missing_filming_date")
        filming_dates.review(*args, 2, 6)
        filming_dates.review(self.root, "early", "early-june-speech", "1994-06-05", "early-june-ocr", "1994-06-06")
        self.assertEqual(self.positions()["early-object"], "conflicting_filming_dates")
        filming_dates.review(self.root, "early", "early-june-speech", "1994-06-05", "early-june-ocr", "1994-06-06", remove=True)
        catalog.correct(self.root, "late-ocr", "Copy made 1994-06-01")
        self.assertEqual(self.positions()["late-object"], "filming_source_changed")
        catalog.correct(self.root, "move-speech", "The copy was made May 15, 1994.")
        self.assertEqual(self.compare()["event"]["interval_status"], "source_changed")
        self.assertEqual(self.compare()["status"], "insufficient_evidence")

    def test_duplicate_titles_and_links_do_not_assign_identity(self):
        history.review(self.root, self.event, **self.bounds)
        sightings.review(self.root, "early-object", "similar-object", "confirmed")
        self.assertEqual(self.positions()["similar-object"], "missing_filming_date")
        sightings.review(self.root, "early-object", "similar-object", "candidate")
        sightings.review(self.root, "late-object", "early-object", "rejected")
        self.assertEqual(self.positions()["late-object"], "conflicting_link")
        self.assertEqual(self.compare()["status"], "insufficient_evidence")
        sightings.review(self.root, "late-object", "early-object", "candidate")
        catalog.correct(self.root, "early-object", "False cup detection")
        self.assertEqual(set(self.positions().values()), {"object_label_changed"})
        catalog.correct(self.root, "early-object", "cup")
        sightings.review(self.root, "early-object", "late-object", "candidate")
        self.assertEqual(self.compare()["status"], "insufficient_evidence")
        self.assertEqual(list(self.positions()), ["early-object"])

    def test_reviewing_corrected_sources_and_link_restores_comparison(self):
        state = history.review(self.root, self.event, **self.bounds)
        catalog.correct(self.root, "move-ocr", "Oak Room, May 15, 1994")
        with self.assertRaises(ValueError):
            history.review(self.root, self.event, **self.bounds, revision=1, basis=state["basis"])
        history.review(self.root, self.event, **self.bounds, revision=1)
        catalog.correct(self.root, "early-object", "The striped mug")
        self.assertEqual(self.compare()["status"], "insufficient_evidence")
        with self.assertRaises(ValueError):
            sightings.review(self.root, "early-object", "late-object", "confirmed", expected_texts=["cup", "cup"])
        sightings.review(self.root, "early-object", "late-object", "confirmed",
                         expected_texts=["The striped mug", "cup"])
        catalog.correct(self.root, "late-speech", "June 3, 1994 was the filming day.")
        self.assertEqual(self.compare()["status"], "insufficient_evidence")
        args = self.root, "late", "late-speech", "1994-06-03", "late-ocr", "1994-06-01"
        with self.assertRaises(ValueError):
            filming_dates.review(*args, expected_texts=["Filmed 1994-06-03", "1994-06-01"])
        filming_dates.review(*args)
        self.assertEqual(self.compare()["status"], "before_and_after")
        self.assertEqual(len(filming_dates.search_month(self.root, "1994-06")["results"]), 1)

    def test_legacy_reviews_validate_against_originals_until_reconfirmed(self):
        history.review(self.root, self.event, **self.bounds)
        with closing(catalog.connect(self.root, True)) as db, db:
            # Reproduce the old tables before any write upgraded their schemas.
            db.execute('ALTER TABLE sighting_reviews DROP COLUMN reference_text')
            db.execute('ALTER TABLE sighting_reviews DROP COLUMN candidate_text')
            db.execute('ALTER TABLE filming_month_reviews DROP COLUMN spoken_text')
            db.execute('ALTER TABLE filming_month_reviews DROP COLUMN overlay_text')
        self.assertEqual(self.compare()['status'], 'before_and_after')
        catalog.correct(self.root, 'late-object', 'The chipped cup')
        self.assertEqual(self.positions()['late-object'], 'object_label_changed')
        sightings.review(self.root, 'early-object', 'late-object', 'confirmed')
        catalog.correct(self.root, 'late-speech', 'Filmed June 3, 1994')
        self.assertEqual(self.positions()['late-object'], 'filming_source_changed')
        filming_dates.review(self.root, 'late', 'late-speech','1994-06-03', 'late-ocr','1994-06-01')
        self.assertEqual(self.compare()['status'], 'before_and_after')

    def test_export_backup_and_scoped_forget(self):
        # Use legal manifest IDs so backup and forget exercise their actual guards.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "original"
            first, second = "a" * 64, "b" * 64
            for key in (first, second):
                folder = root / "jobs" / key
                folder.mkdir(parents=True)
                manifest = {"id":key, "source_sha":key, "status":"staged", "stages":{}, "policy":{"version":1}}
                (folder / "job.json").write_text(json.dumps(manifest))
                with closing(catalog.connect(root, True)) as db, db:
                    db.execute("INSERT INTO recordings VALUES(?,?,?,?,?)", (key,key,key,10,"{}"))
                    db.execute("INSERT INTO evidence VALUES(?,?,?,?,?,?,?)",
                               (key+"-date",key,"speech",1,2,"Oak Room - 1994-05-15","{}"))
                event = catalog.event(root, "Move", key+"-date")["id"]
                history.review(root, event, key+"-date","1994-05-15", key+"-date","1994-05-15",
                               place="Oak Room",place_source=key+"-date",recollection="I recall July.")
            def exported(library, key):
                result, = catalog.export(library, key)["owner_event_reviews"]
                self.assertEqual(result["interval_status"], "reviewed")
                self.assertEqual(result["decision"]["start_source"], key+"-date")
                self.assertEqual(result["decision"]["place"], "Oak Room")
                self.assertEqual(result["decision"]["recollection"], "I recall July.")
                return result
            dest = Path(tmp).resolve() / "copy"
            snapshot.backup(root, dest)
            self.assertEqual(exported(root, first), exported(dest, first))
            catalog.forget(dest, first, first)
            with closing(catalog.connect(dest)) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM history_event_reviews").fetchone()[0], 1)
            self.assertEqual(exported(dest, second), exported(root, second))
            exported(root, first)

    def test_withdrawn_and_republished(self):
        history.review(self.root, self.event, **self.bounds)
        catalog.withdraw(self.root, "late")
        self.assertEqual(list(self.positions()), ["early-object"])
        self.assertEqual(self.compare()["status"], "insufficient_evidence")
        with closing(catalog.connect(self.root, True)) as db, db:
            db.execute("DELETE FROM withdrawn WHERE recording='late'")
        self.assertEqual(self.compare()["status"], "before_and_after")
        catalog.withdraw(self.root, "move")
        self.assertEqual(history.options(self.root)["events"], [])
        with self.assertRaises(ValueError):
            self.compare()

    def test_date_overlap_and_conflicting_event_citations(self):
        self.event = catalog.event(self.root, "Move?", "move-speech", "move-ocr", "move-dispute")["id"]
        history.review(self.root, self.event, **self.bounds)
        self.assertEqual(self.compare()["event"]["interval_status"], "conflicting_event_dates")
        self.assertEqual(self.compare()["status"], "insufficient_evidence")
        history.review(self.root, self.event, revision=1, **{**self.bounds,
                       "end_source":"move-dispute", "end_date":"1994-06-02"})
        self.assertEqual(self.positions()["late-object"], "overlapping_dates")
        for overrides in ({"end_source":"late-ocr"}, {"end_date":"1994-05-03"}, {"end_source":"move-face"}):
            with self.assertRaises(ValueError):
                history.review(self.root, self.event, revision=2, **{**self.bounds, **overrides})


if __name__ == "__main__":
    unittest.main()
