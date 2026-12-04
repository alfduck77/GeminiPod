import unittest
from unittest.mock import patch
from model_pipeline import generate_section, validate_section, length_plan, SectionUnavailable, TOTAL_MIN, normalized_numbers, salvage_section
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

    def test_number_equivalence_and_units(self):
        source=normalized_numbers("$1.5 billion, December 3, three companies, one-quarter",source=True)
        claim=normalized_numbers("$1,500 million, 12/03, 3 companies, 25 percent")
        self.assertTrue(claim <= source, (claim,source))
        self.assertNotIn("pct:25",normalized_numbers("25 percentage points"))
        self.assertNotIn("money:USD:1500000000",normalized_numbers("€1.5 billion"))
        self.assertNotEqual(normalized_numbers("-3 percent"),normalized_numbers("3 percent"))

    def test_transition_allowlist(self):
        raw="HOST1: News. [S001]\nHOST2: That's interesting. What does that mean for consumers?\nHOST1: Update. [S002]"
        errors,refs,count=validate_section(raw,ARTICLES,1,100)
        self.assertEqual(errors,[])
        self.assertEqual(refs,{"S001","S002"})
        raw+="\nHOST2: Did the company lose money?"
        self.assertTrue(validate_section(raw,ARTICLES,1,100)[0])

    def test_salvage_preserves_only_valid_turns(self):
        raw="HOST1: News. [S001]\nHOST2: Sales rose 999 percent. [S001]\nHOST2: Update. [S002]"
        fixed,errors,refs,count,details=salvage_section(raw,ARTICLES,1,100)
        self.assertFalse(errors)
        self.assertNotIn("999",fixed)
        self.assertEqual(details[0]["line"],2)
        self.assertIn("pct:999",details[0]["unsupported_numbers"])
        self.assertEqual(refs,{"S001","S002"})

    def test_normalized_checkpoint(self):
        raw="HOST1: Revenue reached $1,500 million. [S001]\nHOST2: "+"update "*220+"[S002]"
        cp={"sections":{"business":{"text":raw,"sha256":hashlib.sha256(raw.encode()).hexdigest(),
              "sources":ARTICLES,"number_format":"normalized-v2",
              "numeric_evidence":{"S001":["money:USD:1500000000"],"S002":[]}}}}
        self.assertIsNotNone(restore_section("business",cp))

    def test_sentence_final_number_and_ordinal_still_checked(self):
        self.assertIn("num:15",normalized_numbers("Sales reached 15."))
        self.assertIn("pct:15",normalized_numbers("Sales rose 15%."))
        self.assertIn("literal:3",normalized_numbers("Finished 3rd."))
        raw="HOST1: Sales rose 999%. [S001]\nHOST2: Update. [S002]"
        self.assertTrue(validate_section(raw,ARTICLES,1,100)[0])
