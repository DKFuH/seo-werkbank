from unittest import TestCase

from app.services.topic_groups import topic_groups


class TestTopicGroups(TestCase):
    def test_group_actual_headings_and_ranked_candidate(self):
        pages = [
            {"url": "https://example.test/a", "title": "Kitchen storage ideas", "pagerank": 1.0},
            {"url": "https://example.test/b", "h1": "Kitchen storage guide", "pagerank": 2.0},
            {"url": "https://example.test/c", "title": "Kitchen", "h1": "Storage"},
        ]
        result = topic_groups(pages)
        group = next(g for g in result["groups"] if g["term"] == "kitchen storage")
        self.assertEqual(group["observed_pages"], 2)
        self.assertEqual(group["candidate_url"], pages[1]["url"])
        self.assertEqual(group["examples"][0]["matched_fields"], ["h1"])
        self.assertEqual(topic_groups(list(reversed(pages))), result)

    def test_broad_site_terms_excluded(self):
        pages = [{"url": f"https://example.test/{i}", "title": f"Example brand topic{i}"} for i in range(10)]
        result = topic_groups(pages)
        self.assertGreater(result["excluded_broad_terms"], 0)
        self.assertFalse(any(g["term"] == "example brand" for g in result["groups"]))

    def test_duplicate_urls_not_counted(self):
        page = {"url": "https://example.test/a", "title": "Kitchen storage"}
        self.assertEqual(topic_groups([page, page])["total_groups"], 0)
        self.assertEqual(topic_groups([])["analyzed_pages"], 0)

    def test_questions_are_crawl_evidence_not_invented_questions(self):
        pages = [
            {"url": "https://example.test/a", "title": "Wie plane ich eine Küche?"},
            {"url": "https://example.test/b", "h1": "wie plane ich eine küche?"},
            {"url": "https://example.test/c", "h1": "Kitchen storage ideas"},
        ]
        result = topic_groups(pages)
        self.assertEqual(result["total_questions"], 1)
        self.assertEqual(result["questions"], [{"text": "Wie plane ich eine Küche?", "examples": [
            {"url": pages[0]["url"], "field": "title"}, {"url": pages[1]["url"], "field": "h1"},
        ]}])
        self.assertEqual(topic_groups(list(reversed(pages)))["questions"], result["questions"])

    def test_similar_titles_are_bounded_and_explainable(self):
        pages = [
            {"url": "https://example.test/a", "title": "Kitchen storage ideas design"},
            {"url": "https://example.test/b", "title": "Kitchen storage ideas design guide"},
            {"url": "https://example.test/c", "title": "Garden lighting inspiration"},
        ]
        result = topic_groups(pages)
        self.assertEqual(result["total_similar_title_pairs"], 1)
        pair = result["similar_title_pairs"][0]
        self.assertEqual((pair["url"], pair["other_url"], pair["similarity"]), (pages[0]["url"], pages[1]["url"], .8))
        self.assertEqual(pair["shared_terms"], ["design", "ideas", "kitchen", "storage"])
        self.assertEqual(topic_groups(list(reversed(pages)))["similar_title_pairs"], result["similar_title_pairs"])
        many = [{"url": f"https://example.test/{i:02}", "title": "Kitchen storage ideas design"} for i in range(10)]
        result = topic_groups(many)
        self.assertEqual(result["total_similar_title_pairs"], 45)
        self.assertEqual(len(result["similar_title_pairs"]), 20)
