import unittest

from search import Page, search_window
from shopping import SiteUnavailable


def page(*refs, total=4, more=True):
    return Page([{"sku": x} for x in refs], total, more)


class SearchTests(unittest.TestCase):
    def test_existing_results_need_no_extra_requests(self):
        result = search_window("shel", first=page("A", "B"), more=self.fail,
                               limit=2, autocomplete=self.fail)
        self.assertEqual(result["next_offset"], 2)
        self.assertEqual(result["query_suggestions"], [])

    def test_only_confirmed_empty_search_can_suggest(self):
        empty = page(total=0, more=False)
        result = search_window("shel", first=empty, more=self.fail,
                               autocomplete=lambda q: [q+"ly", "shelly", "  ", "x" * 129])
        self.assertEqual(result["query_suggestions"], ["shelly"])
        self.assertEqual(result["products"], [])
        self.assertEqual(result["total"], 0)
        self.assertIsNone(result["next_offset"])
        for options in ({"filters": {"in_stock": True}}, {"offset": 4}, {"sort": "price_asc"}):
            search_window("shel", first=empty, more=self.fail, autocomplete=self.fail, **options)
        self.assertEqual(search_window("shel", first=empty, more=self.fail)["query_suggestions"], [])

    def test_invalid_page_cannot_be_a_search_miss(self):
        for invalid in (page(total=None), page(total=1), page(total=0), page("A", total=0)):
            with self.assertRaises(ValueError):
                search_window("shel", first=invalid, more=self.fail, autocomplete=self.fail)

    def test_more_results_handles_cumulative_and_incremental_fragments(self):
        for refs in (("A", "B", "C", "D"), ("C", "D")):
            result = search_window("test", first=page("A", "B"), offset=1, limit=3,
                                   more=lambda: page(*refs, more=False))
            self.assertEqual([x["sku"] for x in result["products"]], ["B", "C", "D"])
            self.assertIsNone(result["next_offset"])
            self.assertFalse(result["partial"])

    def test_stop_when_repeated_or_changed(self):
        for update, warning in [(page("A"), "no_progress"), (page("B", total=7), "results_changed"),
                                (page("B", more=False), "missing_pagination")]:
            result = search_window("test", first=page("A"), more=lambda: update)
            self.assertTrue(result["partial"])
            self.assertEqual(result["warnings"], [warning])
            self.assertIsNone(result["next_offset"])

    def test_budget_is_three_followups(self):
        updates = iter([page("B", total=5), page("C", total=5), page("D", total=5)])
        result = search_window("test", first=page("A", total=5), more=lambda: next(updates))
        self.assertEqual(result["warnings"], ["page_budget"])
        self.assertEqual(len(result["products"]), 4)

    def test_offset_limit_is_reported_when_more_results_exist(self):
        first = page(*(str(n) for n in range(96)), total=100)
        result = search_window("test", first=first, more=self.fail, offset=72, limit=20)
        self.assertEqual(result["warnings"], ["offset_limit"])
        self.assertIsNone(result["next_offset"])

    def test_denial_stops_without_an_alternate_request(self):
        def denied():
            raise SiteUnavailable
        with self.assertRaises(SiteUnavailable):
            search_window("shel", first=page("A"), more=denied, autocomplete=self.fail)
