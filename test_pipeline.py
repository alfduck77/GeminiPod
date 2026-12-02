import json
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET
from model_pipeline import validate_section, word_count
from research_pipeline import canonical, similarity, rank
from site_state import validate, update_feed, BASE
from production import draft_valid


class PipelineTests(unittest.TestCase):
    def test_source_checks(self):
        a={"id":"S001","title":"Bank reports 25 percent growth","summary":"","body":""}
        b={"id":"S002","title":"Bank filings confirm growth","summary":"","body":""}
        good="HOST1: The bank reports 25 percent growth. [S001]\nHOST2: The filings confirm growth. [S002]"
        errors,used,count=validate_section(good,[a,b],5,100)
        self.assertFalse(errors)
        self.assertEqual(used,{"S001","S002"})
        self.assertEqual(count,word_count(good))
        self.assertTrue(validate_section(good.replace("25","35"),[a,b],5,100)[0])
        self.assertTrue(validate_section(good.replace("[S001]","[S999]"),[a,b],5,100)[0])
        self.assertTrue(validate_section(good.replace("HOST2:","Narrator:"),[a,b],5,100)[0])

    def test_research_deduplication(self):
        self.assertEqual(canonical("https://example.com/story?utm_source=x&x=2#top"),"https://example.com/story?x=2")
        self.assertEqual(similarity("The bank reports growth","Bank reports growth"),1)
        items=[{"url":"https://example.com/a","title":"Bank reports growth","age_hours":2,"publisher":"A"},
               {"url":"https://example.com/a","title":"Bank reports growth","age_hours":5,"publisher":"A"},
               {"url":"https://example.org/b","title":"Bank reports growth","age_hours":4,"publisher":"B"}]
        result=rank(items,["Bank reports growth"])
        self.assertEqual(len(result),2)
        self.assertTrue(result[0]["previously_covered"])
        self.assertTrue(result[0]["corroborating_publishers"])

    def test_retention_and_preserved_dates(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"site"
            records=Path(d)/"records"
            (root/"episodes").mkdir(parents=True)
            records.mkdir()
            tree=ET.Element("rss")
            channel=ET.SubElement(tree,"channel")
            for day in range(8,0,-1):
                slug=f"2026-11-{day:02d}"
                audio=root/"episodes"/f"{slug}.mp3"
                audio.write_bytes(b"x"*100001)
                item=ET.SubElement(channel,"item")
                url=BASE+f"/episodes/{slug}.mp3"
                ET.SubElement(item,"guid").text=url
                ET.SubElement(item,"pubDate").text="original"
                ET.SubElement(item,"enclosure",url=url,length=str(audio.stat().st_size),type="audio/mpeg")
            ET.ElementTree(tree).write(root/"feed.xml")
            self.assertEqual(len(validate(root)),8)
            new="2026-11-09"
            (root/"episodes"/f"{new}.mp3").write_bytes(b"x"*100002)
            (records/f"{new}-sources.json").write_text(json.dumps({"sources":[]}))
            (records/f"{new}-report.json").write_text(json.dumps({"spoken_words":2000,"sections":{}}))
            update_feed(new,root,records)
            slugs=validate(root)
            self.assertEqual(slugs[0],new)
            self.assertEqual(len(slugs),8)
            self.assertFalse((root/"episodes/2026-11-01.mp3").exists())
            self.assertEqual(ET.parse(root/"feed.xml").findall("./channel/item")[1].findtext("pubDate"),"original")
            (root/"episodes"/f"{new}.mp3").write_bytes(b"x")
            with self.assertRaises(ValueError):
                validate(root)

    def test_missing_draft_is_not_valid(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(draft_valid("2026-12-02",Path(d)))


if __name__=="__main__":
    unittest.main()
