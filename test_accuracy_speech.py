import datetime as dt
import unittest
from unittest.mock import Mock
from chronology import CENTRAL, chronology_errors, scoreboard
from generate_podcast import weather_sentences
from speech_prep import prepare_speech, transition

NOW=dt.datetime(2026,12,4,10,45,tzinfo=CENTRAL)
GAME={"id":"test","start":"2026-12-03T19:15:00-06:00","state":"post","completed":True,"teams":[{"name":"Kansas City Chiefs","short":"Chiefs","score":"24"},{"name":"Los Angeles Rams","short":"Rams","score":"21"}]}

class AccuracySpeechTests(unittest.TestCase):
    def test_central_midnight(self):
        utc=dt.datetime(2026,12,5,2,tzinfo=dt.timezone.utc)
        self.assertEqual(utc.astimezone(CENTRAL).date().isoformat(),"2026-12-04")

    def test_completed_game_preview(self):
        story="HOST1: The Kansas City Chiefs have released their official inactive list for tonight’s Week 13 matchup against the Los Angeles Rams at SoFi Stadium."
        self.assertTrue(chronology_errors(story,NOW,"nfl",{"status":"ok","games":[GAME]}))

    def test_completed_game_recap_allowed(self):
        self.assertFalse(chronology_errors("The Chiefs beat the Rams yesterday.",NOW,"nfl",{"status":"ok","games":[GAME]}))

    def test_future_game_allowed(self):
        game=dict(GAME,state="pre",completed=False,start="2026-12-04T19:15:00-06:00")
        self.assertFalse(chronology_errors("The Chiefs will face the Rams tonight.",NOW,"nfl",{"status":"ok","games":[game]}))

    def test_scoreboard_unavailable(self):
        self.assertTrue(chronology_errors("The Chiefs will face the Rams tonight.",NOW,"nfl",{"status":"unavailable","games":[]}))

    def test_lockout_regression(self):
        line="The league did not present its first proposal until January 13, roughly six weeks later."
        self.assertTrue(chronology_errors(line,NOW,"mlb"))
        self.assertFalse(chronology_errors("During the previous lockout in 2022, the league presented its proposal on January 13.",NOW,"mlb"))

    def test_explicit_future_date(self):
        self.assertTrue(chronology_errors("The meeting was held January 13, 2027.",NOW,"politics"))

    def test_scoreboard_fixture(self):
        response=Mock()
        response.json.return_value={"events":[{"id":"1","date":"2026-12-04T01:15Z","competitions":[{"status":{"type":{"state":"post","completed":True,"description":"Final"}},"competitors":[{"team":{"displayName":"Kansas City Chiefs","name":"Chiefs"},"score":"24"},{"team":{"displayName":"Los Angeles Rams","name":"Rams"},"score":"21"}]}]}]}
        get=Mock(return_value=response)
        result=scoreboard("nfl",NOW,get=get)
        self.assertEqual(result["status"],"ok")
        self.assertTrue(result["games"][0]["completed"])
        self.assertEqual(result["games"][0]["teams"][0]["score"],"24")
        self.assertTrue(result["games"][0]["start"].startswith("2026-12-03"))
        get.side_effect=TimeoutError
        self.assertEqual(scoreboard("nfl",NOW,get=get)["status"],"unavailable")

    def test_python_weather(self):
        data={"current":{"temperature_2m":32,"apparent_temperature":19,"weather_code":3,"wind_speed_10m":15},"daily":{"weather_code":[3,71],"temperature_2m_max":[32,28],"temperature_2m_min":[19,15],"precipitation_probability_max":[20,80],"wind_speed_10m_max":[15,18]}}
        text=weather_sentences(data)
        for phrase in ("32 degrees Fahrenheit","15 miles per hour","20 percent","Tomorrow,"):
            self.assertIn(phrase,text)
        self.assertNotIn("°F",text)

    def test_speech_units(self):
        self.assertEqual(prepare_speech("32°F, 15 mph, 2.35 ERA, 52%, $2.4B, a 9-3 record.",{}),
                         "32 degrees Fahrenheit, 15 miles per hour, 2.35 earned run average, 52 percent, 2.4 billion dollars, a record of 9 wins and 3 losses.")

    def test_present_tense_unverified_preview(self):
        self.assertTrue(chronology_errors("The Buffalo Bills visit New England today.",NOW,"nfl",{"status":"unavailable","games":[]}))

    def test_editorial_exclusions(self):
        from story_pipeline import excluded_editorial, editorial_errors
        self.assertTrue(excluded_editorial({"url":"https://www.cbssports.com/betting/news/game","title":"NFL Week 13"}))
        self.assertTrue(excluded_editorial({"title":"The best baseball players born on Dec. 6"}))
        self.assertFalse(excluded_editorial({"title":"Hall of Fame committee vote"}))
        self.assertTrue(editorial_errors("Prop betting markets are drawing attention.", "nfl"))
        self.assertFalse(editorial_errors("The Chiefs beat the Rams.", "nfl"))

    def test_dates_and_dollars(self):
        self.assertEqual(prepare_speech('2026-12-05 and $25.',{}),'December fifth, 2026 and 25 dollars.')

    def test_roman_numeral_titles_and_names(self):
        self.assertEqual(prepare_speech("King Charles III met Joe Milton III. Super Bowl LX; World War II; Division III.",{}),
                         "King Charles the third met Joe Milton the third. Super Bowl 60; World War 2; Division 3.")

    def test_roman_numerals_do_not_change_acronyms(self):
        self.assertEqual(prepare_speech("MI6, civil rights, I agree, IV therapy, Super Bowl IIX.",{}),
                         "MI6, civil rights, I agree, IV therapy, Super Bowl IIX.")

    def test_retirement_accounts(self):
        self.assertEqual(prepare_speech("401(k) plans and 401 (K)s.",{}),"four-oh-one K plans and four-oh-one Ks.")

    def test_game_clock(self):
        self.assertEqual(prepare_speech("11:55 remaining; 1:01 left; 0:30 to go; 2:00 remaining.",{}),
                         "11 minutes and 55 seconds remaining; 1 minute and 1 second left; 30 seconds to go; 2 minutes remaining.")
        self.assertEqual(prepare_speech("At 11:55 a.m. or 9:30 p.m.",{}),"At 11:55 A M or 9:30 P M.")

    def test_meridiem_in_sentence(self):
        self.assertEqual(prepare_speech("At 11:55 a.m. the market opens. At 4 p.m. Eastern Time, it closes.",{}),
                         "At 11:55 A M the market opens. At 4 P M Eastern Time, it closes.")
        self.assertEqual(prepare_speech("At 7 p.m. Sunday and 9 AM Monday.",{}),
                         "At 7 P M Sunday and 9 A M Monday.")
        self.assertEqual(prepare_speech("From 9am to 5pm, daily.",{}),"From 9 A M to 5 P M, daily.")

    def test_meridiem_sentence_boundaries(self):
        self.assertEqual(prepare_speech("The game begins at 7 p.m. Fans will arrive early.\nHOST2: It ends at 10 p.m.",{}),
                         "The game begins at 7 P M. Fans will arrive early.\nHOST2: It ends at 10 P M.")
        self.assertEqual(prepare_speech("At 8 a.m., the doors open; at 9 a.m. they close.",{}),
                         "At 8 A M, the doors open; at 9 A M they close.")

    def test_meridiem_unrelated_text(self):
        self.assertEqual(prepare_speech("I am ready. AM radio and PM duties. 11:55 remaining.",{}),
                         "I am ready. AM radio and PM duties. 11 minutes and 55 seconds remaining.")

    def test_team_record_not_score(self):
        self.assertEqual(prepare_speech("The 3-8 Saints and 9–3 Chiefs. A 34-17 victory.",{}),
                         "The 3 and 8 Saints and 9 and 3 Chiefs. A 34-17 victory.")

    def test_spoken_month_dates(self):
        self.assertEqual(prepare_speech("December 2, January 1, November 29 and March 31.",{}),
                         "December second, January first, November twenty-ninth and March thirty-first.")
        self.assertEqual(prepare_speech("May 2026; December 32.",{}),"May 2026; December 32.")

    def test_resume_noun_not_verb(self):
        self.assertEqual(prepare_speech("Utah had a resume featuring wins. Play will resume.",{}),
                         "Utah had a résumé featuring wins. Play will resume.")

    def test_new_dictionary_overrides(self):
        text=prepare_speech("Shough and the Los Angeles Rams. Notre Dame has a resume. Play will resume.")
        for expected in ("[Shough](/ʃˈʌk/)","[Los Angeles](/lɔs ˈænʤələs/)","[Notre Dame](/nˈOɾəɹ dˈAm/)","[résumé](/ɹˈɛzəmˌA/)","Play will resume."):
            self.assertIn(expected,text)

    def test_override(self):
        self.assertEqual(prepare_speech("Kelce and Kelceville.",{"Kelce":{"phonemes":"kˈɛlsi"}}),
                         "[Kelce](/kˈɛlsi/) and Kelceville.")

    def test_transition(self):
        for category in ("business","politics","nfl","mlb","college"):
            text=transition(category)
            self.assertTrue(text.startswith("HOST2: "))
            self.assertGreater(len(text.split()),7)
            self.assertTrue(text.endswith("."))

if __name__=="__main__":
    unittest.main()
