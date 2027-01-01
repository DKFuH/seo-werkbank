from unittest import TestCase

from app.audit.intent_page_review import intent_page_review


class TestIntentPageReview(TestCase):
    def test_explicit_mismatch_is_review_not_error(self):
        for intent, kind in (("informational", "product"), ("transactional", "article")):
            result = intent_page_review({"intent": intent}, {"type": kind})
            self.assertEqual(result["status"], "review")

    def test_mixed_and_unknown_not_flagged(self):
        self.assertEqual(intent_page_review({"intent": "transactional", "secondary": ["commercial"]},
                                           {"type": "article"})["status"], "mixed")
        self.assertEqual(intent_page_review({"intent": "unknown"}, {"type": "product"})["status"], "unknown")
        self.assertEqual(intent_page_review({"intent": "transactional"}, None)["status"], "unknown")

    def test_conservative_compatibility(self):
        self.assertEqual(intent_page_review({"intent": "commercial"}, {"type": "article"})["status"], "plausible")
        self.assertEqual(intent_page_review({"intent": "informational"}, {"type": "service"})["status"], "unknown")
