import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from podcast_health import BASE, feed_entry, local_check, retry

SLUG = "2026-12-02"
URL = f"{BASE}/episodes/{SLUG}.mp3"
SIZE = 150000
ITEM = f'<item><guid>{URL}</guid><enclosure url="{URL}" length="{SIZE}" type="audio/mpeg"/></item>'


def feed(items):
    return f"<rss><channel>{items}</channel></rss>".encode()


class HealthTests(unittest.TestCase):
    def test_feed(self):
        self.assertEqual(feed_entry(feed(ITEM), SLUG), (URL, SIZE))

    def test_reject_missing_and_duplicate(self):
        for items in ("", ITEM + ITEM):
            with self.assertRaises(ValueError):
                feed_entry(feed(items), SLUG)

    def test_reject_wrong_size(self):
        with self.assertRaises(ValueError):
            feed_entry(feed(ITEM.replace(str(SIZE), "5")), SLUG)

    def test_local_checks(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "docs/episodes").mkdir(parents=True)
            (root / "scripts").mkdir()
            (root / "docs/feed.xml").write_bytes(feed(ITEM))
            script = root / "scripts" / f"{SLUG}.txt"
            audio = root / "docs/episodes" / f"{SLUG}.mp3"
            script.write_text("HOST1: test")
            audio.write_bytes(b"x" * SIZE)
            local_check(SLUG, root)
            audio.write_bytes(b"x")
            with self.assertRaises(ValueError):
                local_check(SLUG, root)
            script.unlink()
            with self.assertRaises(ValueError):
                local_check(SLUG, root)

    @patch("podcast_health.time.sleep")
    def test_retry(self, sleep):
        outcomes = iter([None, "ok"])
        def operation():
            result = next(outcomes)
            if result is None:
                raise OSError("temporary")
            return result
        self.assertEqual(retry("test", operation, attempts=2), "ok")
        sleep.assert_called_once()


if __name__ == "__main__":
    unittest.main()
