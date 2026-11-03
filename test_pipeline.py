import unittest
from tech_master.pipeline import clean_text, stable_key, rank


class TestPipeline(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
