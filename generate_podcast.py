"""Weather retrieval and Kokoro rendering. Production orchestration lives in production.py."""
import re
import subprocess
from pathlib import Path

EPISODES_DIR = Path("site/episodes")
SAMPLE_RATE = 24000
PAUSE_SECONDS = 0.35
VOICE_MAP = {"HOST1": "af_heart", "HOST2": "bm_george"}
DEFAULT_VOICE = "af_heart"

WMO_CODES = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Depositing rime fog", 51: "Light drizzle", 53: "Moderate drizzle",
    55: "Dense drizzle", 61: "Slight rain", 63: "Moderate rain", 65: "Heavy rain",
    71: "Slight snow", 73: "Moderate snow", 75: "Heavy snow", 77: "Snow grains",
    80: "Rain showers", 81: "Moderate rain showers", 82: "Heavy rain showers",
    85: "Snow showers", 86: "Heavy snow showers", 95: "Thunderstorm",
}

def fetch_yorkville_weather() -> str:
    import requests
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
    return weather_sentences(data)


def fetch_nws_weather() -> str:
    """Use NWS forecast periods, never presenting forecast values as observations."""
    import requests
    headers = {
        "User-Agent": "GeminiPod/1.0 (+https://github.com/alfduck77/GeminiPod)",
        "Accept": "application/geo+json",
    }
    point = requests.get("https://api.weather.gov/points/41.6411,-88.4473",
                         headers=headers, timeout=15)
    point.raise_for_status()
    forecast_url = point.json()["properties"]["forecast"]
    forecast = requests.get(forecast_url, headers=headers, timeout=15)
    forecast.raise_for_status()
    periods = forecast.json()["properties"]["periods"][:3]
    if not periods:
        raise ValueError("NWS returned no forecast periods")
    lines = []
    for period in periods:
        name = period["name"].strip()
        detail = " ".join(period["detailedForecast"].split())
        if not name or not detail:
            raise ValueError("NWS returned an incomplete forecast period")
        lines.append(f"{name}: {detail}")
    return "The National Weather Service forecast for Yorkville, Illinois: " + "\n".join(lines)


def weather_sentences(data):
    cur=data['current']
    daily=data['daily']
    def desc(code):
        return WMO_CODES.get(code, 'mixed conditions').lower()
    return (
        f"In Yorkville, Illinois, it is currently {round(cur['temperature_2m'])} degrees Fahrenheit "
        f"and it feels like {round(cur['apparent_temperature'])} degrees Fahrenheit. "
        f"Current conditions: {desc(cur['weather_code'])}. "
        f"Winds are blowing at {round(cur['wind_speed_10m'])} miles per hour.\n"
        f"Today, expect {desc(daily['weather_code'][0])}, with a high of {round(daily['temperature_2m_max'][0])} degrees Fahrenheit "
        f"and a low of {round(daily['temperature_2m_min'][0])} degrees Fahrenheit. "
        f"The chance of precipitation is {daily['precipitation_probability_max'][0]} percent, with winds up to {round(daily['wind_speed_10m_max'][0])} miles per hour.\n"
        f"Tomorrow, expect {desc(daily['weather_code'][1])}, with a high of {round(daily['temperature_2m_max'][1])} degrees Fahrenheit "
        f"and a low of {round(daily['temperature_2m_min'][1])} degrees Fahrenheit. "
        f"The chance of precipitation is {daily['precipitation_probability_max'][1]} percent, with winds up to {round(daily['wind_speed_10m_max'][1])} miles per hour."
    )


def render_audio(script_text: str, slug: str) -> Path:
    import numpy as np
    import soundfile as sf
    from kokoro import KPipeline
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

if __name__ == "__main__":
    from production import main
    main()
