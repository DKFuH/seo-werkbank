"""Provider-free page-type suggestions, including ambiguous crawl evidence."""
import unittest

from app.audit.page_types import rule_context, suggest_page_type


def classify(path, *, data=None, **extra):
    return suggest_page_type({"url": "https://example.test" + path, "is_html": True,
                              "status_code": 200, "data": data or {}, **extra})


class TestPageTypes(unittest.TestCase):
    def test_home_and_utility(self):
        self.assertEqual(classify("/")["type"], "home")
        self.assertEqual(classify("/contact/")["type"], "utility")
        self.assertEqual(classify("/?page_id=2")["type"], "unknown")

    def test_schema_and_evidence(self):
        hint = classify("/example", data={"jsonld": [{"@type": ["WebPage", "https://schema.org/Product"]}]})
        self.assertEqual(hint["type"], "product")
        self.assertEqual(hint["evidence"], [{"type": "product", "source": "jsonld", "value": "Product"}])

    def test_open_graph(self):
        self.assertEqual(classify("/example", data={"og": {"og:type": "article"}})["type"], "article")

    def test_local_business_markup_not_enough(self):
        self.assertEqual(classify("/example", data={"jsonld": [{"@type": "LocalBusiness"}]})["type"], "unknown")
        self.assertEqual(classify("/standorte/berlin")["type"], "location")

    def test_conflict_is_unknown(self):
        hint = classify("/ratgeber/example", data={"jsonld": [{"@type": "Product"}]})
        self.assertEqual(hint["type"], "unknown")
        self.assertEqual(len(hint["evidence"]), 2)
        self.assertIsNone(hint["review_hint"])

    def test_empty_or_broad_paths(self):
        self.assertEqual(classify("/blog")["type"], "unknown")
        self.assertEqual(classify("/my-ratgeber-article")["type"], "unknown")
        self.assertEqual(classify("/services/consulting")["type"], "service")
        self.assertEqual(classify("/lp/offer")["type"], "landing")
        self.assertEqual(classify("/category/shoes")["type"], "listing")
        self.assertEqual(classify("/blog/post")["type"], "article")

    def test_failed_or_non_html_is_not_classified(self):
        for extra in ({"blocked_by_robots": True}, {"error": "timeout"}):
            self.assertEqual(classify("/product/abc", **extra)["type"], "unknown")
        self.assertEqual(suggest_page_type({"url": "https://example.test/", "is_html": False})["type"], "unknown")
        self.assertEqual(suggest_page_type({"url": "https://example.test/", "status_code": 404})["type"], "unknown")

    def test_context_is_advisory_and_unknown_is_not_exempt(self):
        self.assertIn("unklar", rule_context("thin_content", "unknown"))
        self.assertIn("Funktionsseite", rule_context("thin_content", "utility"))
        self.assertIsNone(rule_context("http_4xx", "article"))

    def test_schema_review_uses_type_without_promising_search_results(self):
        self.assertIn("Product", rule_context("schema_none", "product"))
        self.assertIn("Article", rule_context("schema_none", "article"))
        self.assertIn("keine Garantie", rule_context("schema_none", "product"))
        self.assertIn("unklar", rule_context("schema_none", "unknown"))
        self.assertIsNone(rule_context("schema_invalid_json", "product"))
