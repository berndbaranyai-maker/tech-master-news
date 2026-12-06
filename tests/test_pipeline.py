import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from PIL import Image

from tech_master import design, pipeline, video, writer
from tech_master.instagram import Instagram, InstagramError

CONFIG = json.loads(pipeline.CONFIG.read_text(encoding="utf-8"))


def art(title, summary="", url=None, publisher="Testmedium"):
    return {"title": title, "summary": summary, "url": url or f"https://example.org/{abs(hash(title))}",
            "publisher": publisher, "published": "2026-12-06T08:00:00+00:00", "body": ""}


class TestRanking(unittest.TestCase):
    def test_positive_beats_recall(self):
        good = art("Bosch präsentiert neue Feststoffbatterie mit mehr Reichweite")
        bad = art("Rückruf: Brandgefahr bei 30.000 Autos wegen Batterie")
        self.assertGreater(pipeline.rank(good, CONFIG), pipeline.rank(bad, CONFIG))
        self.assertLessEqual(pipeline.negative_score(bad, CONFIG), pipeline.HARD_EXCLUDE)

    def test_term_matching_uses_word_starts(self):
        self.assertIn("rückruf", pipeline.term_hits("Großer Rückrufe-Report", {"rückruf": -1}))
        self.assertNotIn("zoll", pipeline.term_hits("Ein 17-Zöller", {"zoll": -1}))
        self.assertNotIn("brandgefahr", pipeline.term_hits("brandneuer Motor", {"brandgefahr": -1}))

    def test_candidates_skip_seen_negative_and_reposted(self):
        a = art("ZF stellt effizienteren Elektroantrieb vor")
        b = art("Unfall auf der Autobahn: Insolvenz beim Zulieferer")
        c = art("Neue Ladetechnik: Schnellladen in zehn Minuten erstmals in Serie")
        state = {"seen": [pipeline.stable_key(a)], "posted": [], "reels_done": []}
        got = pipeline.pick_candidates([a, b, c], state, CONFIG)
        self.assertEqual([x["title"] for x in got], [c["title"]])
        state = {"seen": [], "posted": [{"title": "Schnellladen in zehn Minuten erstmals in Serie"}], "reels_done": []}
        self.assertNotIn(c, pipeline.pick_candidates([c], state, CONFIG))

    def test_similarity(self):
        self.assertTrue(pipeline.stories_similar(art("BMW zeigt neue Batteriezelle für Neue Klasse"),
                                                 art("Neue Klasse: BMW zeigt Batteriezelle")))
        self.assertFalse(pipeline.stories_similar(art("BMW zeigt Batteriezelle"), art("Audi testet Lidar")))

    def test_clean(self):
        self.assertEqual(pipeline.clean_text("<b>Motor</b> &amp; Sensor"), "Motor & Sensor")


class TestContent(unittest.TestCase):
    POST = {"category": "Batterie", "headline": "Neue Zelle lädt in 12 Minuten auf 80 Prozent",
            "subline": "Ein Zulieferer zeigt eine schnellere Zelle.",
            "facts": ["Fakt eins mit Zahl laut Hersteller.", "Fakt zwei.", "Fakt drei."],
            "why_it_matters": "Kürzere Ladestopps.", "caption": "Text\n\nQuelle: Testmedium",
            "hashtags": ["elektroauto", "#Akku", "#akku"]}

    def test_caption_hashtags_dedup_and_limit(self):
        cap = writer.build_caption(self.POST["caption"], self.POST["hashtags"])
        self.assertIn("#elektroauto", cap)
        self.assertEqual(cap.lower().count("#akku"), 1)
        self.assertLessEqual(len(cap), 2200)

    def test_carousel_renders_jpeg_4_5(self):
        post = pipeline.normalize_post(self.POST, art("x"))
        with tempfile.TemporaryDirectory() as tmp:
            slides = design.news_carousel(post, Path(tmp))
            self.assertEqual(len(slides), 3)
            for s in slides:
                with Image.open(s) as im:
                    self.assertEqual(im.format, "JPEG")
                    self.assertEqual(im.size, (1080, 1350))

    def test_long_headline_is_fitted(self):
        d = design.ImageDraw.Draw(Image.new("RGB", (10, 10)))
        fnt, lines = design.fit_text(d, "Wort " * 80, "ExtraBold", 900, 5, 92, 58)
        self.assertLessEqual(len(lines), 5)

    def test_component_queue_scripts_valid(self):
        queue = json.loads(pipeline.COMPONENTS.read_text(encoding="utf-8"))["queue"]
        self.assertGreaterEqual(len(queue), 20)
        for item in queue:
            script = item.get("script")
            if script:
                self.assertEqual(len(script["segments"]), 4)
                words = sum(len(s["voice"].split()) for s in script["segments"])
                words += len(script["hook"].split()) + len(script["outro"].split())
                self.assertLess(words, 190, item["component"])

    def test_next_component_skips_done(self):
        state = {"reels_done": ["Lambdasonde"]}
        self.assertEqual(pipeline.next_component(state)["component"], "Turbolader")

    def test_subtitle_chunks(self):
        chunks = video.subtitle_chunks("Das ist ein langer Satz mit vielen Wörtern, der geteilt werden muss. Ende gut.")
        self.assertTrue(all(len(c.split()) <= 9 for c in chunks))
        self.assertEqual(" ".join(chunks).split(), "Das ist ein langer Satz mit vielen Wörtern, der geteilt werden muss. Ende gut.".split())


class FakeResp:
    def __init__(self, body, status=200):
        self.body, self.status_code, self.text = body, status, json.dumps(body)

    def json(self):
        return self.body


class TestInstagram(unittest.TestCase):
    def make(self, responses):
        session = MagicMock()
        session.request.side_effect = [FakeResp(r) if isinstance(r, dict) else FakeResp(*r) for r in responses]
        return Instagram(token="t", user_id="42", version="v25.0", session=session, sleep=lambda s: None), session

    def test_carousel_flow(self):
        ig, session = self.make([
            {"id": "c1"}, {"status_code": "FINISHED"},
            {"id": "c2"}, {"status_code": "FINISHED"},
            {"id": "parent"}, {"status_code": "IN_PROGRESS"}, {"status_code": "FINISHED"},
            {"id": "media99"},
        ])
        self.assertEqual(ig.post_carousel(["https://x/1.jpg", "https://x/2.jpg"], "Hallo"), "media99")
        calls = session.request.call_args_list
        self.assertIn("42/media", calls[4].args[1])
        self.assertEqual(calls[4].kwargs["data"]["children"], "c1,c2")
        self.assertIn("media_publish", calls[-1].args[1])

    def test_error_raises(self):
        ig, _ = self.make([({"error": {"message": "Invalid token"}}, 400)])
        with self.assertRaises(InstagramError):
            ig.post_image("https://x/1.jpg", "Hallo")

    def test_publish_skips_without_token(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(pipeline, "OUT", Path(tmp)), \
                patch.dict("os.environ", {"INSTAGRAM_ACCESS_TOKEN": ""}):
            folder = Path(tmp) / pipeline.today()
            pipeline.write_json(folder / "news.json", {"status": "READY"})
            self.assertEqual(pipeline.run_publish("news", "https://example.org"), 0)


if __name__ == "__main__":
    unittest.main()
