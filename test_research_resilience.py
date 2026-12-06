"""Regression tests for external services without network access."""
import datetime as dt
import unittest
import sys
from unittest.mock import Mock, patch
from chronology import scoreboard, CENTRAL
import story_pipeline as sp

NOW=dt.datetime(2026,12,6,9,tzinfo=CENTRAL)

class ResearchResilienceTests(unittest.TestCase):
    def test_espn_requests_individual_days(self):
        def get(url,params,timeout):
            self.assertRegex(params["dates"],r"^\d{8}$")
            response=Mock()
            response.json.return_value={"events":[]}
            return response
        mock=Mock(side_effect=get)
        result=scoreboard("nfl",NOW,mock)
        self.assertEqual(result["status"],"ok")
        self.assertEqual(mock.call_count,6)
        self.assertEqual(len(result["requests"]),6)

    def test_espn_partial_is_not_complete(self):
        def get(url,params,timeout):
            if params["dates"]=="20261206":
                raise TimeoutError()
            response=Mock()
            response.json.return_value={"events":[]}
            return response
        result=scoreboard("nfl",NOW,get)
        self.assertEqual(result["status"],"partial")
        self.assertEqual(sum(r["status"]=="ok" for r in result["requests"]),5)

    def test_meaningful_search_terms(self):
        self.assertNotIn("you",sp.query_for({"title":"You can now trade stocks almost around the clock"}).lower().split())
        self.assertIn("stocks",sp.query_for({"title":"You can now trade stocks almost around the clock"}))

    def test_gdelt_circuit_after_timeouts(self):
        with patch.object(sp,"_search_disabled",False),patch.object(sp,"_search_failures",0),patch.object(sp,"_search_cache",{}),patch.object(sp,"_last_search",0),patch("story_pipeline.time.sleep"),patch.dict(sys.modules,{"requests":Mock(get=Mock(side_effect=TimeoutError))}):
            get=sys.modules["requests"].get
            for i in range(2):
                _,report=sp.targeted_search("business",{"title":"Federal Reserve interest rate decision"},NOW)
                self.assertEqual(report["status"],"error")
            _,report=sp.targeted_search("business",{"title":"New banking regulation proposed"},NOW)
            self.assertEqual(report["status"],"circuit_open")
            self.assertEqual(get.call_count,2)

if __name__=="__main__":
    unittest.main()
