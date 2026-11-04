import unittest
from types import SimpleNamespace
from unittest.mock import patch

from tech_master.pipeline import CONFIG, ROOT, STATE, clean_text, editorial_signals, rank, read_feeds, stable_key, stories_similar, story_key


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

    def test_rank_prioritizes_safety_over_generic_technology(self):
        safety = {"title": "Rückruf wegen Brandgefahr", "summary": "", "published": "2026-11-04"}
        generic = {"title": "Neue Elektro-Technik vorgestellt", "summary": "", "published": "2026-11-04"}
        self.assertGreater(rank(safety, ["Elektro", "Technik", "Rückruf"]), rank(generic, ["Elektro", "Technik", "Rückruf"]))
        self.assertEqual(editorial_signals(safety), ["rückruf", "brandgefahr"])

    def test_story_key_ignores_publisher_suffix(self):
        direct = {"title": "Technikmeldung", "publisher": "Beispiel"}
        syndicated = {"title": "Technikmeldung - Beispiel", "publisher": "Beispiel"}
        self.assertEqual(story_key(direct), story_key(syndicated))

    def test_similar_recall_titles_are_deduplicated(self):
        first = {"title": "Rückruf wegen Takata-Airbag: Opel weitet Fahrstopp aus", "publisher": "Quelle A"}
        second = {"title": "Opel-Rückruf wegen Takata-Airbags: Für Fahrzeuge gilt Fahrstopp", "publisher": "Quelle B"}
        self.assertTrue(stories_similar(first, second))

    def test_read_feeds_skips_http_errors(self):
        failed_feed = SimpleNamespace(status=503, entries=[], bozo=False)
        config = {"rss": ["https://example.org/feed"], "topics": []}
        with patch("feedparser.parse", return_value=failed_feed):
            self.assertEqual(read_feeds(config), [])


if __name__ == "__main__":
    unittest.main()
