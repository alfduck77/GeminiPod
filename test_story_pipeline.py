import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import production
import story_pipeline as sp
from model_pipeline import validate_section, clean, word_count

def source(i,title,body=""):
    return {"id":f"S{i:03d}","category":"business","title":title,"body":body,
        "summary":"","url":f"https://example{i}.com/news","publisher":f"Source {i}",
        "age_hours":2,"published":"2026-12-04"}


def item(category,slot,n):
    return {"category":category,"slot":slot,"words":n,
            "lead":{"title":f"topic{slot}","url":f"https://example.org/{slot}"},
            "text":"HOST1: "+"word "*n}


def assemble(rows):
    return "\n".join(x["text"] for x in rows)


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
                self.assertEqual(word_count(assemble(rows)),2700)
                self.assertTrue(saved)
                self.assertEqual(events[-1]["words"],2700)
                self.assertTrue(events[-1]["minimum_met"])
                if initial==2642:
                    self.assertEqual(len(saved),1)
                sp.repair_short_script(rows,assemble,lambda *args:self.fail("unexpected expansion"),
                    lambda *args:self.fail("unexpected extra"),saved.append,[])

    def test_extra_story_fallback_and_no_unnecessary_repair(self):
        rows=[item("business",0,2642)]
        saved=[]
        events=[]
        sp.repair_short_script(rows,assemble,lambda *args:None,
            lambda category,slot,items:item(category,slot,300),saved.append,events)
        self.assertEqual(word_count(assemble(rows)),2942)
        self.assertEqual([s["slot"] for s in saved],[12])
        sp.repair_short_script(rows,assemble,lambda *args:self.fail("unexpected expansion"),
            lambda *args:self.fail("unexpected extra"),saved.append,[])

    def test_two_extra_stories_total_even_after_resume(self):
        categories=["business"]*3+["politics"]*2+["nfl"]*2+["mlb"]+["college"]
        rows=[item(k,i,sp.PLAN[k][2]) for i,k in enumerate(categories)]
        initial=word_count(assemble(rows))
        saved=[]
        def extra(category,slot,items):
            self.assertLess(slot,14)
            return item(category,slot,300)
        for _ in range(2):
            sp.repair_short_script(rows,assemble,lambda *args:None,extra,saved.append,[])
            self.assertEqual([s["slot"] for s in saved],[12,13])
            self.assertEqual(word_count(assemble(rows)),initial+600)
            with self.assertRaisesRegex(ValueError,"Full script"):
                sp.quality_gate(assemble(rows),rows)

    def test_draft_recovers_from_short_checkpoint_with_validated_extra_story(self):
        # Exercise the real production callback, pack selection and story validation.
        def dialogue(ref,n):
            return ("HOST1: "+"news "*(n//2)+f"[{ref}]\nHOST2: "+
                    "update "*(n-n//2)+f"[{ref}]")
        slug="2026-12-15"
        saved={}
        for category,(amount,_,minimum,_) in sp.PLAN.items():
            for _ in range(amount):
                slot=len(saved)
                lead=dict(source(slot,f"topic{slot}","news "*400),category=category)
                pack=sp.pack_ids([lead],slot)
                ref=pack[0]["id"]
                saved[str(slot)]=sp.saved_story(category,slot,lead,pack,
                    (dialogue(ref,minimum),{ref},minimum))
        pools={"business":[source(50,"Headline alone"),source(51,"Bank merger","news "*400)]}
        ref=sp.pack_ids(pools["business"][1:],len(saved))[0]["id"]
        with tempfile.TemporaryDirectory() as directory, \
             patch.dict(os.environ,MODEL_PROVIDER="gemini"), \
             patch.object(production,"RECORDS",Path(directory)), \
             patch("generate_podcast.fetch_yorkville_weather",side_effect=RuntimeError("HTTP 429")), \
             patch("generate_podcast.fetch_nws_weather",side_effect=TimeoutError("NWS unavailable")), \
             patch.object(sp,"expand_story",return_value=None), \
             patch.object(sp,"collect_pools",return_value=(pools,[],None)), \
             patch.object(sp,"request_story",side_effect=[(dialogue(ref,100),{}),(dialogue(ref,300),{})]):
            production.save_json(Path(directory)/f"{slug}-stories.json",
                {"date":slug,"pipeline_version":sp.VERSION,"stories":saved})
            production.draft(slug)
            self.assertTrue(production.draft_valid(slug,Path(directory)))
            report=json.loads((Path(directory)/f"{slug}-report.json").read_text())
            self.assertEqual(report["weather"]["status"],"unavailable")
            self.assertIn("local weather forecast is unavailable",(Path(directory)/f"{slug}.txt").read_text())
            self.assertEqual(report["story_count"],13)
            self.assertEqual([a["status"] for a in report["attempts"]],["rejected","validated"])
            self.assertEqual(report["sections"]["business"][-1]["title"],"Bank merger")
            self.assertEqual(report["sections"]["business"][-1]["words"],300)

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
