"""Question support is specific to the source, wording and reviewed interval."""
import json
from contextlib import closing
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import catalog
import claims
import filming_dates


class ClaimTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.first, self.second = "1"*64, "2"*64
        with closing(catalog.connect(self.root,True)) as db, db:
            for key in (self.first,self.second):
                db.execute("INSERT INTO recordings VALUES(?,?,?,?,?)",(key,key,key,30,"{}"))

    def add(self, id_, kind, text, t=1, second=False):
        with closing(catalog.connect(self.root,True)) as db, db:
            db.execute("INSERT INTO evidence VALUES(?,?,?,?,?,?,?)",
                       (id_,self.second if second else self.first,kind,t,t,text,"{}"))
            db.execute("INSERT INTO words VALUES(?,?)",(id_,text))
        return id_

    def ask(self, query):
        return catalog.ask(self.root,query)

    def test_shown_action_requires_a_reviewed_explicit_assertion_and_identity_remains_unknown(self):
        key = self.add("visual","caption","A person opened the gate.")
        self.add("speech","speech","I never opened the gate.")
        self.add("irrelevant","object","gate")
        self.assertEqual(self.ask("Who opened the gate?")["status"],"related_passages")
        catalog.correct(self.root,key,"A person opened the gate.",expected_text="A person opened the gate.")
        for query in ("Did anyone open the gate?", "Who opened the gate?"):
            result = self.ask(query)
            action, *rest = result["claims"]
            self.assertEqual(action["citation_ids"],[key])
            self.assertEqual(action["status"],"supported")
            if rest:
                self.assertEqual(rest[0]["status"],"unsupported")
                self.assertEqual(result["status"],"related_passages")
        for correction in ("A person never opened the gate.","A person opened the gate in a dream.",
                           "A person closed the gate.","Would a person have opened the gate?"):
            catalog.correct(self.root,key,correction)
            self.assertEqual(self.ask("Who opened the gate?")["claims"][0]["status"],"unsupported")
        self.assertEqual(self.ask("Who repaired the lighthouse?")["status"],"insufficient_evidence")

    def test_mentioned_negated_and_captioned_are_not_sightings(self):
        self.add("spoken","speech","There was no forklift.")
        result = self.ask("Show me the forklift on screen.")
        self.assertEqual(result["status"],"insufficient_evidence")
        self.assertEqual([r["id"] for r in result["related_mentions"]],["spoken"])
        self.assertEqual(self.ask("What did they say about the forklift?")["citations"][0]["kind"],"speech")
        result = self.ask("Did they say there was no forklift?")
        self.assertEqual(result["status"],"related_passages")
        self.assertEqual(result["claims"][-1]["status"],"unsupported")
        self.add("caption","caption","A forklift in a warehouse.")
        result = self.ask("Is there a forklift?")
        self.assertEqual(result["status"],"related_passages")
        self.assertEqual(result["citations"][0]["source_kind"],"generated_caption")
        self.add("object","object","forklift")
        self.assertEqual(self.ask("Is there a forklift?")["claims"][0]["citation_ids"],["object"])

    def test_dedup_review_and_withdrawal(self):
        for i in range(105):
            self.add(str(i),"caption","A covered wagon.",i/10)
        self.add("other","caption","A covered wagon.",second=True)
        result = self.ask("wagon")
        self.assertEqual({r["id"] for r in result["citations"]},{"0","other"})
        catalog.correct(self.root,"other","A wooden wagon.",expected_text="A covered wagon.")
        with self.assertRaisesRegex(ValueError,"text changed"):
            catalog.correct(self.root,"other","Different.",expected_text="A covered wagon.")
        catalog.reindex(self.root)
        row = next(r for r in self.ask("wagon")["citations"] if r["id"]=="other")
        self.assertEqual((row["text"],row["original"],row["review_state"]),
                         ("A wooden wagon.","A covered wagon.","owner_corrected"))
        catalog.withdraw(self.root,self.second)
        self.assertEqual([r["id"] for r in self.ask("wagon")["citations"]],["0"])

    def test_date_support_changes_across_title_appearances_and_after_corrections(self):
        self.add("title1","ocr","Bridge tour",1)
        self.add("title2","ocr","Bridge tour",12)
        self.add("sp","speech","June 2, 1991",13)
        self.add("ocr","ocr","June 3, 1991",14)
        def months():
            return self.ask("When was Bridge tour filmed?")["claims"]
        filming_dates.review(self.root,self.first,"sp","1991-06-02","ocr","1991-06-03",10,20)
        outside, inside = months()
        self.assertEqual((outside["anchor"],outside["status"]),("title1","unsupported"))
        self.assertEqual((inside["anchor"],inside["month"]),("title2","1991-06"))
        self.add("sp2","speech","August 2, 1991",15)
        self.add("ocr2","ocr","August 3, 1991",16)
        filming_dates.review(self.root,self.first,"sp2","1991-08-02","ocr2","1991-08-03",10,20)
        self.assertEqual(months()[1]["review_outcome"],"conflicting_filming_dates")
        catalog.correct(self.root,"sp","Names of the crew")
        self.assertEqual(months()[1]["review_outcome"],"filming_source_changed")
        self.assertTrue(all(c["status"]=="unsupported" for c in months()))

    def test_reverse_order_returns_only_affirmative_pairs(self):
        for second, names in ((False,("suitcase","bench")),(True,("bench","suitcase"))):
            for t,name in enumerate(names):
                self.add(name+str(second),"object",name,t,second)
        forward = self.ask("Which recording shows the suitcase before the bench?")
        reverse = self.ask("Which recording shows the suitcase after the bench?")
        for result,key in ((forward,self.first),(reverse,self.second)):
            self.assertEqual(result["status"],"supported")
            self.assertEqual(len(result["citations"]),2)
            self.assertEqual({r["recording"] for r in result["citations"]},{key})

    def test_semantic_suggestion_gates(self):
        query = "Where did they say the route was blocked?"
        self.assertEqual(claims.speech_focus(query),"the route was blocked")
        passage = (.48, "a", "Snow closed the route.")
        unrelated = (.17, "b", "We took a ferry.")
        self.assertEqual(claims.speech_candidate(query,[passage,unrelated]),[passage])
        self.assertEqual(claims.speech_candidate("antique silver whistle",[passage,unrelated]),[])
        self.assertEqual(claims.speech_candidate(query,[passage,(.47,"c","The route was clear.")]),[])
        other = (.47,"c","The route was clear.")
        repeated = (.475,"d",passage[2])
        unrelated = (.46,"e","The ferry was working.")
        self.assertEqual(claims.speech_candidate(query,[unrelated,other,repeated,passage],alternatives=True),
                         [passage,other])


if __name__=="__main__":
    unittest.main()
