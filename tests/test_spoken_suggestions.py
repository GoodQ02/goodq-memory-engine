"""Exercise ranking, corrections and withdrawal without model downloads."""
from contextlib import closing
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
import catalog


class SpokenSuggestions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.key = "a" * 64
        job = self.root/"jobs"/self.key
        job.mkdir(parents=True)
        items = []
        with closing(catalog.connect(self.root, True)) as db, db:
            db.execute("INSERT INTO recordings VALUES(?,?,?,?,?)", (self.key,"sha","movie",20,"{}"))
            for i in range(22):
                key = str(i)
                speech = i == 21
                db.execute("INSERT INTO evidence VALUES(?,?,?,?,?,?,?)",
                           (key,self.key,"speech" if speech else "ocr",i/2,i/2+1,"Original","{}"))
                items.append({"id":key, "vector":[0.8,0.6] if speech else [1.0,0.0]})
        (job/"text.json").write_text(json.dumps({"items":items}), encoding="utf-8")

    def search(self):
        return catalog.semantic(self.root, "remembered words", speech_only=True, query_vector=[1,0])

    def test_candidates_are_filtered_before_ranking(self):
        self.assertEqual([r["id"] for r in self.search()], ["21"])
        rows = catalog.semantic(self.root, "remembered words", query_vector=[1,0])
        self.assertEqual(len(rows), 20)
        self.assertTrue(all(r["kind"] == "ocr" for r in rows))

    def test_correction_supersedes_stored_vector_and_blank_text_abstains(self):
        catalog.correct(self.root, "21", "Owner's wording")
        with patch.object(catalog, "encode_texts", return_value=[{"id":"21","vector":[0,1]}]) as encode:
            self.assertEqual(self.search(), [])
            encode.assert_called_once_with([{"id":"21","text":"Owner's wording"}])
        with patch.object(catalog, "encode_texts", return_value=[{"id":"21","vector":[1,0]}]):
            hit, = self.search()
            self.assertEqual(hit["text"], "Owner's wording")
            self.assertTrue(hit["reviewed"])
        catalog.correct(self.root, "21", "")
        self.assertEqual(self.search(), [])

    def test_withdrawal_excludes_staged_speech(self):
        catalog.withdraw(self.root, self.key)
        self.assertEqual(self.search(), [])


if __name__ == "__main__":
    unittest.main()
