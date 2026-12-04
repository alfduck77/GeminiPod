import unittest
from unittest.mock import patch
import story_pipeline as sp
from model_pipeline import validate_section, clean, word_count

def source(i,title,body=""):
    return {"id":f"S{i:03d}","category":"business","title":title,"body":body,
        "summary":"","url":f"https://example{i}.com/news","publisher":f"Source {i}",
        "age_hours":2,"published":"2026-12-04"}

class StoryPipelineTests(unittest.TestCase):
    def test_grouped_citations(self):
        articles=[source(1,"news"),source(2,"update")]
        raw="HOST1: News. [S001, S002]\nHOST2: Update. [S002]"
        self.assertEqual(validate_section(raw,articles,1,100)[0],[])
        self.assertNotIn("S001",clean(raw))
        self.assertEqual(word_count(raw),2)

    def test_grouped_unknown_rejected(self):
        articles=[source(1,"news"),source(2,"update")]
        raw="HOST1: News. [S001, S999]\nHOST2: Update. [S002]"
        self.assertTrue(validate_section(raw,articles,1,100)[0])

    def test_pack_disallows_headline_only(self):
        a=source(1,"Federal Reserve interest rate decision","detail "*400)
        b=source(2,"Federal Reserve interest rate decision")
        self.assertEqual(sp.select_pack(a,[a,b]),[a])

    def test_related_topics(self):
        self.assertTrue(sp.related(source(1,"Federal Reserve interest rate decision"),source(2,"Federal Reserve interest rate decision explained")))
        self.assertFalse(sp.related(source(1,"Federal Reserve interest rate decision"),source(2,"Royals sign new pitcher")))

    def test_longest_valid_story_retained(self):
        pack=[source(1,"news"),source(2,"update")]
        def script(n):
            return "HOST1: "+"news "*(n//2)+"[S001]\nHOST2: "+"update "*(n-n//2)+"[S002]"
        with patch("story_pipeline.request_story",side_effect=[(script(270),{}),(script(235),{}),(script(100),{}),(script(245),{})]):
            best=sp.generate_story("business",pack[0],pack,[],"gemini")
        self.assertEqual(best[2],270)

    def test_quality_floor(self):
        with self.assertRaises(ValueError):
            sp.quality_gate("HOST1: "+"news "*1041,[])
        rows=[{"category":k} for k,(n,*_) in sp.PLAN.items() for _ in range(n)]
        self.assertEqual(sp.quality_gate("HOST1: "+"news "*3300,rows),3300)

    def test_slot_ids_do_not_collide(self):
        a=source(1,"news")
        self.assertNotEqual(sp.pack_ids([a],0)[0]["id"],sp.pack_ids([a],11)[0]["id"])
