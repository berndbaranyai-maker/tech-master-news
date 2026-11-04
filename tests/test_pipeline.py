import unittest
from types import SimpleNamespace
from unittest.mock import patch

from tech_master.pipeline import CONFIG, ROOT, STATE, clean_text, read_feeds, stable_key, rank


class TestPipeline(unittest.TestCase):
    def test_project_paths(self):
        self.assertEqual(CONFIG, ROOT / "config" / "feeds.json")
        self.assertEqual(STATE, ROOT / "data" / "state.json")
        self.assertTrue(CONFIG.is_file())
        self.assertTrue(STATE.is_file())

    def test_clean(self):
        self.assertEqual(clean_text("<b>Motor</b> &amp; Sensor"), "Motor & Sensor")

    def test_stable_key(self):
        a = {"title": "A", "url": "https://example.org/a"}
        self.assertEqual(stable_key(a), stable_key(dict(a)))
        self.assertNotEqual(stable_key(a), stable_key({"url": "https://example.org/b"}))

    def test_rank(self):
        high = {"title": "Neue Batterie Technik", "summary": "", "published": None}
        low = {"title": "Autonews", "summary": "", "published": None}
        self.assertGreater(rank(high, ["Batterie", "Technik"]), rank(low, ["Batterie", "Technik"]))

    def test_read_feeds_skips_http_errors(self):
        failed_feed = SimpleNamespace(status=503, entries=[], bozo=False)
        config = {"rss": ["https://example.org/feed"], "topics": []}
        with patch("feedparser.parse", return_value=failed_feed):
            self.assertEqual(read_feeds(config), [])


if __name__ == "__main__":
    unittest.main()
