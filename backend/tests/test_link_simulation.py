from unittest import TestCase

from app.audit.link_simulation import simulate_link


def page(i, **kwargs):
    return {"id": i, "url": f"https://example.test/{i}", "indexable": True,
            "is_html": True, "status_code": 200, "redirect_to": None, **kwargs}


class TestLinkSimulation(TestCase):
    def setUp(self):
        self.pages = [page(i) for i in range(1, 4)]
        self.source = self.pages[0]["url"]
        self.target = self.pages[2]["url"]

    def test_follow_edge_and_dangling_nodes(self):
        links = [(1, self.pages[1]["url"], False), (2, self.source, False)]
        result = simulate_link(self.pages, links, self.source, self.target)
        self.assertGreater(result["target"]["after"], result["target"]["before"])
        self.assertEqual(result["nodes"], 3)
        self.assertEqual(len(links), 2)
        self.assertEqual(result, simulate_link(self.pages, links, self.source, self.target))

    def test_existing_link_even_nofollow_rejected(self):
        for nofollow in (False, True):
            with self.assertRaises(ValueError):
                simulate_link(self.pages, [(1, self.target, nofollow)], self.source, self.target)

    def test_duplicate_edges_and_external_unknown_targets_ignored(self):
        links = [(1, self.pages[1]["url"], False)]
        a = simulate_link(self.pages, links, self.source, self.target)
        b = simulate_link(self.pages, links + links + [(1, "https://unknown.test", False)],
                          self.source, self.target)
        for key in ("source", "target", "other_changes"):
            self.assertEqual(a[key], b[key])

    def test_invalid_page_and_same_page(self):
        self.pages[2]["indexable"] = False
        for target in (self.source, self.target, "https://missing.test/"):
            with self.assertRaises(ValueError):
                simulate_link(self.pages, [], self.source, target)

    def test_redirect_edges_and_nofollow(self):
        self.pages.append(page(4, redirect_to=self.source, status_code=301, indexable=False))
        links = [(4, self.target, False), (2, self.target, True)]
        a = simulate_link(self.pages, links, self.source, self.target)
        b = simulate_link(self.pages, [], self.source, self.target)
        self.assertEqual(a["target"], b["target"])
