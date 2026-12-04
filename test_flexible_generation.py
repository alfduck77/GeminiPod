import unittest
from unittest.mock import patch
from model_pipeline import generate_section, validate_section, length_plan, SectionUnavailable, TOTAL_MIN
from production import restore_section
import hashlib

def sample(n):
    first=n//2
    return "HOST1: "+"news "*first+"[S001]\nHOST2: "+"update "*(n-first)+"[S002]"

ARTICLES=[{"id":"S001","title":"news","summary":"","body":"","category":"business"},
          {"id":"S002","title":"update","summary":"","body":"","category":"business"}]

class FlexibleGenerationTests(unittest.TestCase):
    def test_gradual_lengths(self):
        self.assertEqual([x[1] for x in length_plan("business")],[620,450,350,250,200])
        self.assertEqual(TOTAL_MIN,1200)

    @patch("model_pipeline.section_prompt",return_value="prompt")
    @patch("model_pipeline.invoke")
    def test_short_valid_draft_retained(self,invoke,prompt):
        invoke.side_effect=[sample(419),sample(403),sample(122),sample(104),sample(110)]
        result,refs,count=generate_section("business",ARTICLES,[],provider="gemini")
        self.assertEqual(count,419)
        self.assertEqual(refs,{"S001","S002"})

    @patch("model_pipeline.section_prompt",return_value="prompt")
    @patch("model_pipeline.invoke")
    def test_invalid_numbers_never_accepted(self,invoke,prompt):
        invoke.return_value=sample(300).replace("news","999 news",1)
        with self.assertRaises(SectionUnavailable):
            generate_section("business",ARTICLES,[],provider="gemini")

    def test_checkpoint_validated_on_restore(self):
        raw=sample(300)
        cp={"sections":{"business":{"text":raw,"sha256":hashlib.sha256(raw.encode()).hexdigest(),
             "sources":ARTICLES,"numeric_evidence":{"S001":[],"S002":[]}}}}
        self.assertEqual(restore_section("business",cp)[2],300)
        cp["sections"]["business"]["text"]+=" 999"
        self.assertIsNone(restore_section("business",cp))
