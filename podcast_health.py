"""Check the local episode and public feed without using Gemini or Kokoro."""
import argparse
import datetime as dt
import logging
import os
from pathlib import Path
import subprocess
import time
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

BASE = "https://alfduck77.github.io/GeminiPod"
MIN_BYTES = 100_000
MIN_SECONDS = 120
LOG = logging.getLogger("podcast")


def today():
    return dt.datetime.now(ZoneInfo("America/Chicago")).date().isoformat()


def retry(label, operation, attempts=3, delay=10):
    for attempt in range(1, attempts + 1):
        start = time.monotonic()
        try:
            LOG.info("%s: attempt %d/%d", label, attempt, attempts)
            result = operation()
            LOG.info("%s: success in %.1fs", label, time.monotonic() - start)
            return result
        except Exception as exc:
            LOG.warning("%s: attempt %d failed: %s", label, attempt, exc)
            if attempt == attempts:
                raise
            time.sleep(delay * 2 ** (attempt - 1))


def feed_entry(xml, slug):
    url = f"{BASE}/episodes/{slug}.mp3"
    root = ET.fromstring(xml)
    matches = [item for item in root.findall("./channel/item")
               if item.findtext("guid") == url]
    if len(matches) != 1:
        raise ValueError(f"Expected one feed entry for {slug}, found {len(matches)}")
    enclosure = matches[0].find("enclosure")
    if enclosure is None or enclosure.get("url") != url or enclosure.get("type") != "audio/mpeg":
        raise ValueError("Missing or invalid MP3 enclosure")
    size = int(enclosure.get("length", "0"))
    if size < MIN_BYTES:
        raise ValueError(f"MP3 is unexpectedly small: {size} bytes")
    return url, size


def local_check(slug, root=Path("."), probe=False):
    audio = root / "docs" / "episodes" / f"{slug}.mp3"
    script = root / "scripts" / f"{slug}.txt"
    if not script.is_file() or not script.read_text(encoding="utf-8").strip():
        raise ValueError(f"Missing or empty script for {slug}")
    _, expected_size = feed_entry((root / "docs/feed.xml").read_bytes(), slug)
    if audio.stat().st_size != expected_size:
        raise ValueError("Local audio size does not match feed")
    if probe:
        duration = float(subprocess.check_output(
            ["ffprobe", "-v", "error", "-select_streams", "a:0",
             "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(audio)],
            text=True).strip())
        if not MIN_SECONDS <= duration:
            raise ValueError(f"Audio duration is too short or invalid: {duration}")
        subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(audio),
                        "-map", "0:a:0", "-f", "null", "-"], check=True)
        LOG.info("Validated MP3: %.1f seconds, %d bytes", duration, expected_size)
    LOG.info("Local script, MP3 and RSS entry match for %s", slug)


def public_check(slug):
    # A cache-busting query avoids mistaking an old cached RSS document for the current feed.
    nonce = time.time_ns()
    headers = {"User-Agent": "GeminiPod-health/1.0", "Cache-Control": "no-cache"}
    with urlopen(Request(f"{BASE}/feed.xml?v={nonce}", headers=headers), timeout=25) as response:
        url, size = feed_entry(response.read(), slug)
    with urlopen(Request(f"{url}?v={nonce}", method="HEAD", headers=headers), timeout=25) as response:
        actual = int(response.headers.get("Content-Length", "0"))
        if actual != size:
            raise ValueError(f"Public MP3 size {actual} does not match RSS size {size}")
    LOG.info("Public feed and MP3 verified for %s (%d bytes)", slug, size)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["local", "public", "preflight"])
    parser.add_argument("--date", default=today())
    parser.add_argument("--probe", action="store_true")
    parser.add_argument("--attempts", type=int, default=1)
    parser.add_argument("--delay", type=int, default=15)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    dt.date.fromisoformat(args.date)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.mode == "preflight":
        needed = args.force
        if not needed:
            try:
                local_check(args.date)
            except (OSError, ValueError, ET.ParseError) as exc:
                LOG.info("Generation required: %s", exc)
                needed = True
        LOG.info("Generation required: %s", needed)
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            output.write(f"needed={str(needed).lower()}\n")
        return
    operation = (lambda: local_check(args.date, probe=args.probe)) if args.mode == "local" else (lambda: public_check(args.date))
    retry(f"{args.mode} publication check", operation, args.attempts, args.delay)


if __name__ == "__main__":
    main()
