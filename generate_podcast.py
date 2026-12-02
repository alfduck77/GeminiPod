import datetime
import email.utils
import os
import logging
import time
import re
import subprocess
from pathlib import Path
from zoneinfo import ZoneInfo
from xml.sax.saxutils import escape
from xml.etree import ElementTree as ET
from podcast_health import retry, local_check

import feedparser
import numpy as np
import requests
import soundfile as sf
from bs4 import BeautifulSoup
from google import genai
from kokoro import KPipeline

BASE_URL = "https://alfduck77.github.io/GeminiPod"
PODCAST_TITLE = "Gemini Daily Briefing"
PODCAST_DESC = "Daily 15-minute briefing covering Yorkville weather, business, nonpartisan politics, NFL, MLB, and college football."
MODEL_CANDIDATES = [
    "gemini-3.5-flash-lite",
    "gemini-3.6-flash",
    "gemini-3.8-flash",
    "gemini-3.1-flash-lite",
]

TZ = ZoneInfo("America/Chicago")
EPISODES_DIR = Path("docs/episodes")
SCRIPTS_DIR = Path("scripts")
FEED_PATH = Path("docs/feed.xml")
MAX_EPISODES = 30

SAMPLE_RATE = 24000
PAUSE_SECONDS = 0.35
VOICE_MAP = {
    "HOST1": "af_heart",
    "HOST2": "bm_george",
}
DEFAULT_VOICE = "af_heart"

FEEDS = {
    "Business": [
        "https://feeds.npr.org/1006/rss.xml",
        "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=10001147",
        "https://feeds.bbci.co.uk/news/business/rss.xml",
        "https://feeds.content.dowjones.io/public/rss/WSJcomUSBusiness",
    ],
    "Politics": [
        "https://feeds.npr.org/1014/rss.xml",
        "https://thehill.com/homenews/feed/",
        "https://feeds.bbci.co.uk/news/world/us_and_canada/rss.xml",
    ],
    "NFL": [
        "https://www.espn.com/espn/rss/nfl/news",
        "https://news.google.com/rss/search?q=Kansas+City+Chiefs+when:1d&hl=en-US&gl=US&ceid=US:en",
    ],
    "MLB": [
        "https://www.espn.com/espn/rss/mlb/news",
        "https://news.google.com/rss/search?q=Kansas+City+Royals+when:1d&hl=en-US&gl=US&ceid=US:en",
    ],
    "College Football": [
        "https://www.espn.com/espn/rss/ncf/news",
    ],
}

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; GeminiPod/1.0)"}

WMO_CODES = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Depositing rime fog", 51: "Light drizzle", 53: "Moderate drizzle",
    55: "Dense drizzle", 61: "Slight rain", 63: "Moderate rain", 65: "Heavy rain",
    71: "Slight snow", 73: "Moderate snow", 75: "Heavy snow", 77: "Snow grains",
    80: "Rain showers", 81: "Moderate rain showers", 82: "Heavy rain showers",
    85: "Snow showers", 86: "Heavy snow showers", 95: "Thunderstorm",
}


def fetch_yorkville_weather() -> str:
    url = (
        "https://api.open-meteo.com/v1/forecast"
        "?latitude=41.6411&longitude=-88.4473"
        "&current=temperature_2m,apparent_temperature,weather_code,wind_speed_10m"
        "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,wind_speed_10m_max"
        "&temperature_unit=fahrenheit&wind_speed_unit=mph&timezone=America/Chicago&forecast_days=2"
    )
    response = requests.get(url, timeout=15)
    response.raise_for_status()
    data = response.json()
    cur = data["current"]
    daily = data["daily"]

    def desc(code: int) -> str:
        return WMO_CODES.get(code, "Mixed conditions")

    return (
        f"Current in Yorkville, IL: {round(cur['temperature_2m'])}°F "
        f"(feels like {round(cur['apparent_temperature'])}°F), {desc(cur['weather_code'])}, "
        f"wind {round(cur['wind_speed_10m'])} mph.\n"
        f"Today ({daily['time'][0]}): {desc(daily['weather_code'][0])}, "
        f"high {round(daily['temperature_2m_max'][0])}°F, low {round(daily['temperature_2m_min'][0])}°F, "
        f"precip chance {daily['precipitation_probability_max'][0]}%, max wind {round(daily['wind_speed_10m_max'][0])} mph.\n"
        f"Tomorrow ({daily['time'][1]}): {desc(daily['weather_code'][1])}, "
        f"high {round(daily['temperature_2m_max'][1])}°F, low {round(daily['temperature_2m_min'][1])}°F, "
        f"precip chance {daily['precipitation_probability_max'][1]}%, max wind {round(daily['wind_speed_10m_max'][1])} mph."
    )


def fetch_article_text(url: str, max_chars: int = 1600) -> str:
    if any(skip in url for skip in ("wsj.com", "news.google.com")):
        return ""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=10)
        if resp.status_code != 200:
            return ""
        soup = BeautifulSoup(resp.text, "html.parser")
        paragraphs = [
            p.get_text(" ", strip=True)
            for p in soup.find_all("p")
            if len(p.get_text(strip=True)) > 60
        ]
        return " ".join(paragraphs)[:max_chars]
    except Exception:
        return ""


def collect_news() -> str:
    sections = []
    for category, urls in FEEDS.items():
        items_text = []
        seen_titles = set()
        for feed_url in urls:
            try:
                response = retry("RSS download", lambda: requests.get(feed_url, headers=HEADERS, timeout=15), attempts=2, delay=3)
                response.raise_for_status()
                parsed = feedparser.parse(response.content)
                print(f"RSS {category}: {len(parsed.entries)} entries from {feed_url}", flush=True)
                for entry in parsed.entries[:4]:
                    title = entry.get("title", "").strip()
                    if not title or title in seen_titles:
                        continue
                    seen_titles.add(title)
                    summary = BeautifulSoup(entry.get("summary", ""), "html.parser").get_text(" ", strip=True)
                    published = entry.get("published", "")
                    body = fetch_article_text(entry.get("link", ""))
                    block = f"- TITLE: {title}\n  PUBLISHED: {published}\n  SUMMARY: {summary[:500]}"
                    if body:
                        block += f"\n  ARTICLE EXCERPT: {body}"
                    items_text.append(block)
            except Exception as exc:
                print(f"Feed error ({feed_url}): {exc}")
        sections.append(f"=== {category.upper()} ===\n" + "\n".join(items_text))
    return "\n\n".join(sections)


def generate_script(weather: str, news_bundle: str, today_str: str) -> str:
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    prompt = f"""You are writing the daily script for "{PODCAST_TITLE}" for {today_str}.
Target length: 2,000 to 2,200 words (about 14 to 15 minutes of spoken audio).

Structure the episode in this exact order:
1. Yorkville, Illinois weather for today and tomorrow (1 minute).
2. Business and financial news, prioritizing the freshest morning reports (4–5 minutes).
3. Nonpartisan politics—stick strictly to verified facts, votes, and stated positions from both sides without editorializing (3–4 minutes).
4. Sports—strictly NFL (including any Kansas City Chiefs news if present), MLB (including any Kansas City Royals news if present), and College Football. Do not cover other sports (5 minutes).

Strict formatting and accuracy rules:
- Use ONLY facts present in the source material below. Never invent stats, scores, quotes, or records.
- Write as a natural two-host dialogue using ONLY "HOST1:" and "HOST2:" prefixes on each turn.
- Go deep on the strongest stories rather than rattling off shallow one-liners.
- Do NOT include stage directions, sound effects, markdown bold/italics, bullet points, URLs, or section headers.
- Spell out symbols and awkward abbreviations for clean text-to-speech (e.g., write "percent" instead of "%", "dollars" instead of "$", "degrees" instead of "°F").

WEATHER DATA:
{weather}

NEWS SOURCES:
{news_bundle}
"""
    last_error = None
    for model_id in MODEL_CANDIDATES:
        try:
            print(f"Trying model: {model_id}")
            response = client.models.generate_content(model=model_id, contents=prompt)
            text = (response.text or "").strip()
            if text and len(text.split()) >= 500 and "HOST1:" in text and "HOST2:" in text:
                print(f"Script accepted: {len(text.split())} words from {model_id}", flush=True)
                return text
            last_error = RuntimeError(f"{model_id} returned an empty, too short or improperly formatted script")
            print(last_error, flush=True)
        except Exception as exc:
            print(f"Model {model_id} failed: {exc}")
            last_error = exc

    raise RuntimeError(f"All models failed. Last error: {last_error}")


def render_audio(script_text: str, slug: str) -> Path:
    pipeline = KPipeline(lang_code="a")
    pause = np.zeros(int(SAMPLE_RATE * PAUSE_SECONDS), dtype=np.float32)
    segments = []

    for raw_line in script_text.splitlines():
        line = re.sub(r"[*_#`]", "", raw_line).strip()
        if not line:
            continue

        voice = DEFAULT_VOICE
        text = line
        if ":" in line:
            label, remainder = line.split(":", 1)
            key = label.strip().upper()
            if key in VOICE_MAP:
                voice = VOICE_MAP[key]
                text = remainder.strip()

        if not text:
            continue

        for _, _, audio in pipeline(text, voice=voice, speed=1.0):
            if audio is not None:
                segments.append(np.asarray(audio, dtype=np.float32))
        segments.append(pause)

    if not segments:
        raise RuntimeError("No audio segments generated.")

    EPISODES_DIR.mkdir(parents=True, exist_ok=True)
    wav_path = Path(f"/tmp/{slug}.wav")
    mp3_path = EPISODES_DIR / f"{slug}.mp3"

    sf.write(wav_path, np.concatenate(segments), SAMPLE_RATE)
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(wav_path), "-b:a", "128k", str(mp3_path)],
        check=True,
    )
    return mp3_path


def prune_old_episodes() -> None:
    mp3s = sorted(EPISODES_DIR.glob("*.mp3"), reverse=True)
    for old in mp3s[MAX_EPISODES:]:
        old.unlink(missing_ok=True)


def rebuild_feed() -> None:
    mp3_files = sorted(EPISODES_DIR.glob("*.mp3"), reverse=True)
    items = []
    previous_dates = {}
    if FEED_PATH.exists():
        try:
            previous_dates = {item.findtext("guid"): item.findtext("pubDate")
                              for item in ET.parse(FEED_PATH).findall("./channel/item")}
        except ET.ParseError:
            logging.warning("Previous RSS is invalid; rebuilding it")

    for mp3 in mp3_files:
        size = mp3.stat().st_size
        mtime = datetime.datetime.fromtimestamp(mp3.stat().st_mtime, tz=datetime.timezone.utc)
        pub_date = email.utils.format_datetime(mtime)
        url = f"{BASE_URL}/episodes/{mp3.name}"
        pub_date = previous_dates.get(url) or pub_date
        title = escape(f"{PODCAST_TITLE} - {mp3.stem}")

        items.append(
            f"""    <item>
      <title>{title}</title>
      <guid isPermaLink="false">{url}</guid>
      <pubDate>{pub_date}</pubDate>
      <enclosure url="{url}" length="{size}" type="audio/mpeg" />
    </item>"""
        )

    rss = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
  <channel>
    <title>{escape(PODCAST_TITLE)}</title>
    <link>{BASE_URL}</link>
    <description>{escape(PODCAST_DESC)}</description>
    <language>en-us</language>
    <itunes:block>yes</itunes:block>
{os.linesep.join(items)}
  </channel>
</rss>
"""
    FEED_PATH.parent.mkdir(parents=True, exist_ok=True)
    FEED_PATH.write_text(rss, encoding="utf-8")


def main() -> None:
    now = datetime.datetime.now(TZ)
    slug = now.strftime("%Y-%m-%d")
    today_str = now.strftime("%A, %B %d, %Y")

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    started = time.monotonic()
    requested_date = os.environ.get("PODCAST_DATE", slug)
    if requested_date != slug:
        raise RuntimeError("Central date changed during workflow; rerun for the current date")
    weather = retry("Weather", fetch_yorkville_weather)
    news_bundle = collect_news()
    if "- TITLE:" not in news_bundle:
        raise RuntimeError("No news sources returned; refusing to publish an empty briefing")
    script_text = retry("Gemini script generation", lambda: generate_script(weather, news_bundle, today_str), attempts=2, delay=30)

    SCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
    (SCRIPTS_DIR / f"{slug}.txt").write_text(script_text, encoding="utf-8")

    retry("Audio rendering", lambda: render_audio(script_text, slug), attempts=2, delay=10)
    prune_old_episodes()
    rebuild_feed()
    local_check(slug, probe=True)
    print(f"Episode {slug} generated and validated in {time.monotonic() - started:.1f}s; ready to commit", flush=True)


if __name__ == "__main__":
    main()
