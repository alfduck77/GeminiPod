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

    def test_underlength_recovery(self):
        def item(category,slot,n):
            return {"category":category,"slot":slot,"words":n,
                    "lead":{"title":f"topic{slot}","url":f"https://example.org/{slot}"},
                    "text":"HOST1: "+"word "*n}
        def assemble(rows):
            return "\n".join(x["text"] for x in rows)
        for initial in (2642,2200):
            with self.subTest(initial=initial):
                rows=[item(k,i,initial//12) for i,k in enumerate(
                    k for k,(n,*_) in sp.PLAN.items() for _ in range(n))]
                rows[0]=item("business",0,rows[0]["words"]+initial%12)
                saved=[]
                events=[]
                sp.repair_short_script(rows,assemble,
                    lambda old,target:item(old["category"],old["slot"],target),
                    lambda *args:self.fail("Expansion should suffice"),saved.append,events)
                self.assertEqual(word_count(assemble(rows)),3200)
                self.assertTrue(saved)
                self.assertEqual(events[-1]["words"],3200)

    def test_extra_story_fallback_and_no_unnecessary_repair(self):
        def item(category,slot,n):
            return {"category":category,"slot":slot,"words":n,
                    "lead":{"title":f"topic{slot}","url":f"https://example.org/{slot}"},
                    "text":"HOST1: "+"word "*n}
        rows=[item("business",0,2642)]
        def assemble(rows):
            return "\n".join(x["text"] for x in rows)
        saved=[]
        events=[]
        sp.repair_short_script(rows,assemble,lambda *args:None,
            lambda category,slot,items:item(category,slot,300),saved.append,events)
        self.assertEqual(word_count(assemble(rows)),3242)
        self.assertEqual([s["slot"] for s in saved],[12,13])
        sp.repair_short_script(rows,assemble,lambda *args:self.fail("unexpected expansion"),
            lambda *args:self.fail("unexpected extra"),saved.append,[])

    def test_unavailable_evidence_keeps_hard_floor(self):
        rows=[{"category":"business","slot":0,"words":250,"text":"HOST1: "+"word "*250}]
        events=[]
        sp.repair_short_script(rows,lambda r:r[0]["text"],lambda *args:None,
            lambda *args:None,lambda *args:self.fail("unexpected save"),events)
        self.assertFalse(events[-1]["minimum_met"])
        with self.assertRaises(ValueError):
            sp.quality_gate(rows[0]["text"],rows)

    def test_expansion_keeps_original_when_evidence_unavailable(self):
        item={"category":"business","words":250,"sources":[source(1,"news")]}
        with patch("story_pipeline.research.extract",return_value=source(1,"news")), \
             patch("story_pipeline.request_story") as request:
            self.assertIsNone(sp.expand_story(item,300,[],"gemini"))
            request.assert_not_called()
