"""Voice review uses only other published recordings and leaves identity decisions to the owner."""
from contextlib import closing
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import catalog


class VoiceSuggestions(unittest.TestCase):
    def test_excludes_origin_before_limiting_and_keeps_one_playable_sample_per_recording(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with closing(catalog.connect(root, True)) as db, db:
                for rec in ("anchor", "other", "unknown", "gone"):
                    db.execute("INSERT INTO recordings VALUES(?,?,?,?,?)", (rec,rec,rec,30,"{}"))
                def add(key, rec, vector, kind="voice"):
                    db.execute("INSERT INTO evidence VALUES(?,?,?,?,?,?,?)",
                               (key,rec,kind,1,2,key,json.dumps({"vector":vector})))
                voice = [1.0] + [0.0] * 255
                add("query","anchor",voice)
                for i in range(21):
                    add(str(i),"anchor",voice)
                add("a","other",voice)
                add("b","other",voice)
                add("c","gone",voice)
                add("d","unknown",[-x for x in voice])
                add("face","other",[1,0],"face")
                db.execute("INSERT INTO withdrawn VALUES(?)", ("gone",))
            hits = catalog.matches(root, "query", voice_suggestions=True)
            self.assertEqual([r["id"] for r in hits], ["a"])
            self.assertNotIn("vector", hits[0]["detail"])
            self.assertEqual(catalog.matches(root, "d", voice_suggestions=True), [])
            self.assertEqual(catalog.people(root), [])
            with self.assertRaises(ValueError):
                catalog.matches(root, "face", voice_suggestions=True)
            self.assertEqual(len(catalog.matches(root, "query")), 20)

            # A verifier rejection takes precedence even if the older model
            # produces a perfect similarity. Older rows still participate.
            verified = [1.0] + [0.0] * 191
            with closing(catalog.connect(root, True)) as db, db:
                for key, old, new in (("query",voice,verified), ("a",voice,[-x for x in verified]),
                                      ("d",[-x for x in voice],verified)):
                    db.execute("UPDATE evidence SET detail=? WHERE id=?",
                               (json.dumps({"vector":old,"ecapa_v1":new}), key))
            hits = catalog.matches(root, "query", voice_suggestions=True)
            self.assertEqual([(r["id"],r["method"]) for r in hits],
                             [("d","ecapa_v1"),("b","wespeaker_centered")])
            self.assertTrue(all("ecapa_v1" not in r["detail"] and "vector" not in r["detail"] for r in hits))


if __name__ == "__main__":
    unittest.main()
