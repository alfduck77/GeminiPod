import sys
import unittest
from unittest.mock import Mock, patch

from generate_podcast import fetch_nws_weather
from production import weather_intro


class WeatherFallbackTests(unittest.TestCase):
    @patch("generate_podcast.fetch_nws_weather")
    @patch("generate_podcast.fetch_yorkville_weather", return_value="Sunny.\nClear.")
    def test_primary_success_does_not_call_backup(self, primary, backup):
        report = {}
        intro = weather_intro("Thursday, December 17, 2026", report)
        primary.assert_called_once()
        backup.assert_not_called()
        self.assertIn("Sunny.", intro[0])
        self.assertEqual(intro[1], "HOST2: Clear.")
        self.assertEqual(report["weather"]["source"], "Open-Meteo")

    @patch("generate_podcast.fetch_nws_weather", return_value="NWS forecast: Snow.")
    @patch("generate_podcast.fetch_yorkville_weather", side_effect=RuntimeError("HTTP 429"))
    def test_rate_limit_uses_backup(self, primary, backup):
        report = {}
        intro = weather_intro("Thursday, December 17, 2026", report)
        primary.assert_called_once()
        backup.assert_called_once()
        self.assertIn("NWS forecast: Snow.", intro[0])
        self.assertEqual(report["weather"]["source"], "National Weather Service")
        self.assertEqual(report["weather"]["failures"][0]["source"], "Open-Meteo")
        self.assertEqual(len(intro), 1)

    @patch("generate_podcast.fetch_nws_weather", side_effect=TimeoutError("NWS timeout"))
    @patch("generate_podcast.fetch_yorkville_weather", side_effect=RuntimeError("HTTP 429"))
    def test_both_fail_produces_valid_news_intro(self, primary, backup):
        report = {}
        intro = weather_intro("Thursday, December 17, 2026", report)
        self.assertEqual(len(intro), 1)
        self.assertTrue(intro[0].startswith("HOST1: Welcome"))
        self.assertIn("unavailable today", intro[0])
        self.assertEqual(report["weather"]["status"], "unavailable")
        self.assertIsNone(report["weather"]["source"])
        self.assertEqual(len(report["weather"]["failures"]), 2)

    @patch("generate_podcast.fetch_nws_weather", return_value="NWS forecast")
    @patch("generate_podcast.fetch_yorkville_weather", return_value="  ")
    def test_empty_primary_uses_backup(self, primary, backup):
        report = {}
        weather_intro("Thursday", report)
        backup.assert_called_once()
        self.assertEqual(report["weather"]["source"], "National Weather Service")

    def test_nws_point_lookup_and_forecast(self):
        get = Mock()
        point, forecast = Mock(), Mock()
        forecast_url = "https://api.weather.gov/gridpoints/LOT/1,2/forecast"
        point.json.return_value = {"properties": {"forecast": forecast_url}}
        forecast.json.return_value = {"properties": {"periods": [
            {"name": "Today", "detailedForecast": "Snow likely. High near 32."},
            {"name": "Tonight", "detailedForecast": "Mostly cloudy."},
            {"name": "Friday", "detailedForecast": "Sunny."},
            {"name": "Friday Night", "detailedForecast": "Clear."},
        ]}}
        get.side_effect = [point, forecast]
        with patch.dict(sys.modules, {"requests": Mock(get=get)}):
            weather = fetch_nws_weather()
        self.assertIn("National Weather Service forecast for Yorkville", weather)
        self.assertIn("Today: Snow likely.", weather)
        self.assertIn("Friday: Sunny.", weather)
        self.assertNotIn("Friday Night", weather)
        self.assertNotIn("currently", weather)
        self.assertEqual(get.call_args_list[1].args[0], forecast_url)
        self.assertIn("User-Agent", get.call_args_list[0].kwargs["headers"])
        point.raise_for_status.assert_called_once()
        forecast.raise_for_status.assert_called_once()

    def test_empty_nws_forecast_rejected(self):
        get = Mock()
        point, forecast = Mock(), Mock()
        point.json.return_value = {"properties": {"forecast": "https://api.weather.gov/forecast"}}
        forecast.json.return_value = {"properties": {"periods": []}}
        get.side_effect = [point, forecast]
        with patch.dict(sys.modules, {"requests": Mock(get=get)}):
            with self.assertRaises(ValueError):
                fetch_nws_weather()
