from unittest import TestCase

from app.services.audit_distribution import AUDIT_URL_SAMPLE_LIMIT, audit_directory_evidence


class TestAuditDistribution(TestCase):
    def test_count_paths_and_ignore_query(self):
        evidence = audit_directory_evidence([
            "https://example.test/blog/a?token=private",
            "https://example.test/shop/a",
            "https://example.test/blog/b",
            "https://example.test/blog/b",
            "https://example.test/contact",
        ], 9)
        self.assertEqual(evidence[0]["value"], "4 von 9 betroffenen URLs")
        self.assertEqual(evidence[1]["value"], "/blog/ (2); / (1); /shop/ (1)")
        self.assertNotIn("private", str(evidence))

    def test_bounded_and_deterministic(self):
        urls = [f"https://example.test/blog/{i:04}" for i in range(AUDIT_URL_SAMPLE_LIMIT + 10)]
        self.assertEqual(audit_directory_evidence(urls, len(urls)),
                         audit_directory_evidence(list(reversed(urls)), len(urls)))
        self.assertIn(f"{AUDIT_URL_SAMPLE_LIMIT} von", audit_directory_evidence(urls, len(urls))[0]["value"])

    def test_no_page_evidence(self):
        self.assertEqual(audit_directory_evidence([], 0), [])

