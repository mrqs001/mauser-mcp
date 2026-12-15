"""Small synthetic exchanges. No recorded site markup, cookies or HTTP traffic."""
import json
import unittest
from urllib.parse import parse_qs

import httpx
from jsonschema import Draft202012Validator

from live import search_products
from reader import INPUT, STATE, initial_state, parse_autocomplete, parse_listing
from server import search_spec
from shopping import SiteUnavailable

HOME = """<form id="searchForm" action="/index.xhtml">
<input name="searchForm:searchInput">
<input name="jakarta.faces.ViewState" value="initial">
</form>"""


def hints():
    return {
        "q": "demo", "withTaxes": True, "corrected": None, "queries": ["demo module"],
        "brands": [{"name": "Sample", "url": "/sample", "products": 3}],
        "categories": [{"name": "Parts", "url": "/parts", "products": 2}],
        "products": [{"sku": "000-0001", "title": "Module", "url": "/000-0001/module",
                      "price": "€ 0,025", "unit": "/und", "cart": True}],
        "total": 9,
    }


def fragment(ids, state, *, more=False, query="demo"):
    target = "resultList" if more else "content"
    cards = "".join(f"""
        <div class="showcase-product">
          <a class="title" href="/000-000{i}/demo">Module {i}</a>
          <span class="sku-copy">000-000{i}</span><span class="status">Ver stock</span>
          <div class="prices"><span class="pvp">€ 2,35</span><span class="unit">/und</span></div>
        </div>""" for i in ids)
    count = '<span class="showing-products__count">4</span>' if ids else 'não encontrámos o produto'
    button = f'<a id="resultList:generated_{len(ids)}"><span>Mostrar Mais</span></a>' if 0 < len(ids) < 4 else ""
    return f"""<partial-response><changes>
    <update id="{target}"><![CDATA[
     <form id="resultList" action="/index.xhtml">
       <div id="resultList:counter-results">{count}</div>
       <div id="resultList:products-pn-flat" data-search-q="{query}">{cards}</div>
       <select name="resultList:sort_input"><option value="RELEVANCE" selected>Sort</option></select>
       <input type="text" name="resultList:minimum" value="0.025">
       <div id="filter-group-body-static-BRAND">
         <input type="checkbox" name="resultList:brand" id="b" value="a"><label for="b">Example (4)</label>
       </div>
       <div id="resultList:pagination-pn">{button}</div>
     </form>]]></update>
    <update id="page:jakarta.faces.ViewState:1"><![CDATA[{state}]]></update>
    <eval>never_execute()</eval>
    </changes></partial-response>"""


def run(handler, **options):
    return search_products("demo", transport=httpx.MockTransport(handler), interval=0, **options)


class ReaderTests(unittest.TestCase):
    def test_preview_has_distinct_total_and_no_stock_promise(self):
        def handler(req):
            self.assertEqual(str(req.url), "https://mauser.pt/api/search/autocomplete?q=demo")
            return httpx.Response(200, json=hints())
        out = run(handler, preview=True)
        self.assertEqual(out["suggested_total"], 9)
        self.assertNotIn("total", out)
        self.assertEqual(out["products"][0]["listing_price_eur"], "0.025")
        self.assertIsNone(out["products"][0]["stock_quantity"])
        self.assertEqual(out["categories"][0]["path"], "/parts")
        self.assertEqual(out["brands"][0]["count"], 3)
        self.assertNotIn("cart", out["products"][0])

    def test_rolling_state_and_cumulative_cards(self):
        calls = []
        def handler(req):
            calls.append(req.url.path)
            if req.method == "GET":
                return httpx.Response(200, text=HOME, headers={"content-type": "text/html"})
            self.assertEqual(req.headers["faces-request"], "partial/ajax")
            fields = parse_qs(req.content.decode())
            n = len(calls) - 1
            if n == 1:
                self.assertEqual(fields[STATE], ["initial"])
                self.assertEqual(fields[INPUT], ["demo"])
            else:
                self.assertEqual(fields[STATE], [f"private-{n-1}"])
                self.assertEqual(fields["jakarta.faces.source"], [f"resultList:generated_{n-1}"])
                self.assertEqual(fields["jakarta.faces.partial.render"], ["resultList"])
                self.assertEqual(fields["resultList:minimum"], ["0.025"])
                self.assertNotIn("resultList:brand", fields)
            return httpx.Response(200, headers={"content-type": "text/xml; charset=utf-8"},
                                  text=fragment(range(1, n+1), f"private-{n}", more=n > 1))
        out = run(handler, offset=1, limit=2)
        self.assertEqual(calls, ["/"] + ["/index.xhtml"] * 3)
        self.assertEqual([p["sku"] for p in out["products"]], ["000-0002", "000-0003"])
        self.assertEqual(out["next_offset"], 3)
        self.assertEqual(out["facets"]["brands"][0]["count"], 4)
        self.assertNotIn("private-", json.dumps(out))
        self.assertNotIn("never_execute", json.dumps(out))

    def test_short_prefix_hints_do_not_replace_zero_results(self):
        replies = iter([httpx.Response(200, headers={"content-type": "text/html"}, text=HOME),
                        httpx.Response(200, headers={"content-type": "text/xml"}, text=fragment([], "next")),
                        httpx.Response(200, json=hints())])
        out = run(lambda req: next(replies))
        self.assertEqual(out["total"], 0)
        self.assertEqual(out["products"], [])
        self.assertEqual(out["query_suggestions"], ["demo module"])

    def test_denial_redirect_and_challenge_are_errors(self):
        for status in (403, 429, 302, 200):
            with self.assertRaises(SiteUnavailable):
                run(lambda req: httpx.Response(status, headers={"content-type": "text/html",
                    "location": "https://example.org/"}, text="<html></html>"), preview=True)

    def test_mismatched_response_and_invalid_origins(self):
        with self.assertRaises(ValueError):
            initial_state(HOME.replace("/index.xhtml", "//example.org/index.xhtml"))
        with self.assertRaises(ValueError):
            parse_listing(fragment([1], "s", query="other"), "demo")
        with self.assertRaises(ValueError):
            parse_listing("<partial-response><redirect/></partial-response>", "demo")
        with self.assertRaises(ValueError):
            parse_autocomplete(json.dumps(hints()), "other")
        for path in ("/000-0002/demo", "//example.org/000-0001/demo", "/000-0001/../"):
            data = hints()
            data["products"][0]["url"] = path
            with self.assertRaises(ValueError):
                parse_autocomplete(json.dumps(data), "demo")

    def test_live_schema_exposes_only_verified_controls(self):
        v = Draft202012Validator(search_spec().inputSchema)
        self.assertTrue(v.is_valid({"query": "abc", "preview": True}))
        self.assertTrue(v.is_valid({"query": "abc", "offset": 24}))
        for invalid in ({"preview": True, "offset": 1}, {"filters": {}}, {"sort": "relevance"},
                        {"transport": "arbitrary"}):
            self.assertFalse(v.is_valid({"query": "abc", **invalid}))
