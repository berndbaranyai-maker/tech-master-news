import json
import tempfile
import unittest
from pathlib import Path

from tech_master.review import assert_publishable, decide


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "post.json"
        self.media = self.path.parent / "card.png"
        self.media.write_bytes(b"original graphic")
        self.path.write_text(json.dumps({"status": "PENDING_REVIEW", "caption": "Test",
                                        "media": ["card.png"], "sources_checked": True}))

    def test_unapproved_and_rejected_cannot_publish(self):
        with self.assertRaises(ValueError):
            assert_publishable(self.path)
        decide(self.path, "REJECTED", "Owner")
        with self.assertRaises(ValueError):
            assert_publishable(self.path)

    def test_approval_invalidated_by_media_change(self):
        decide(self.path, "APPROVED", "Owner")
        assert_publishable(self.path)
        self.media.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            assert_publishable(self.path)

    def test_approval_invalidated_by_caption_change(self):
        decide(self.path, "APPROVED", "Owner")
        post = json.loads(self.path.read_text())
        post["caption"] = "changed"
        self.path.write_text(json.dumps(post))
        with self.assertRaises(ValueError):
            assert_publishable(self.path)

    def test_missing_source_check_or_media_rejected(self):
        post = json.loads(self.path.read_text())
        post["sources_checked"] = False
        self.path.write_text(json.dumps(post))
        with self.assertRaises(ValueError):
            decide(self.path, "APPROVED", "Owner")

    def test_duplicate_publication_blocked(self):
        decide(self.path, "APPROVED", "Owner")
        post = json.loads(self.path.read_text())
        post["publication"] = {"metricool_id": "123"}
        self.path.write_text(json.dumps(post))
        with self.assertRaises(ValueError):
            assert_publishable(self.path)

    def test_path_traversal_blocked(self):
        post = json.loads(self.path.read_text())
        post["media"] = ["../outside.png"]
        self.path.write_text(json.dumps(post))
        with self.assertRaises(ValueError):
            decide(self.path, "APPROVED", "Owner")
