"""Offline menu, transport and MCP boundary checks."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from curl_cffi import CurlOpt
import httpx

from live import browse_category, list_categories, mauser_status
from shopping import SiteUnavailable
from transport import DirectTransport, Session

ROOT = """<form id="searchForm" action="/index.xhtml">
<input name="searchForm:searchInput"><input name="jakarta.faces.ViewState" value="s">
</form><a class="category-item" href="/parts">Parts</a>
<a class="category-menu-btn" href="/parts">Parts</a>
<a class="category-item" href="//example.org">Ignore</a>"""


def category(path, links=""):
    return f"""<link rel="canonical" href="https://mauser.pt{path}">
    <h1>Components</h1>{links}
    <form id="resultList">
      <div id="resultList:counter-results">Total 3 produtos</div>
      <div id="resultList:products-pn-flat" data-search-q="">
        <div class="showcase-product"><a class="title" href="/000-0001/sample">Sample</a>
        <span class="sku-copy">000-0001</span></div>
      </div>
      <div class="pagination"><a href="/parts/sub">1</a><a href="/parts/sub?page=3">3</a></div>
    </form>"""


class MenuTests(unittest.TestCase):
    def setUp(self):
        self.paths = []
        self.pages = {"/": ROOT, "/parts": category("/parts",
            '<a class="subcategory" href="/parts/sub">Sub</a>'
            '<a class="subcategory" href="/other/example">Across departments</a>'),
            "/parts/sub?page=2": category("/parts/sub?page=2")}

    def respond(self, req):
        path = req.url.raw_path.decode()
        self.paths.append(path)
        return httpx.Response(200, text=self.pages[path], headers={"content-type": "text/html"})

    def options(self):
        return {"interval": 0, "transport": httpx.MockTransport(self.respond)}

    def test_scoped_navigation_and_adjacent_links(self):
        self.assertTrue(mauser_status(**self.options())["ok"])
        self.assertEqual(list_categories(**self.options())["count"], 1)
        result = list_categories("/parts", **self.options())
        self.assertEqual([x["path"] for x in result["categories"]], ["/parts/sub", "/other/example"])
        info = browse_category("/parts/sub", page=2, **self.options())
        self.assertEqual(self.paths[-3:], ["/", "/parts", "/parts/sub?page=2"])
        self.assertEqual((info["previous_page"], info["next_page"], info["total"]), (1, 3, 3))
        self.assertEqual(info["products"][0]["sku"], "000-0001")

    def test_unknown_paths_and_canonical_mismatch(self):
        for path in ("/parts/../other", "//example.org", "/parts/unlisted", "/account"):
            with self.assertRaises(ValueError):
                browse_category(path, **self.options())
        self.assertEqual(self.paths, ["/", "/parts", "/"])
        self.pages["/parts/sub?page=2"] = category("/parts/sub")
        with self.assertRaisesRegex(ValueError, "unverified_category_page"):
            browse_category("/parts/sub", 2, **self.options())


class TransportTests(unittest.TestCase):
    @patch("transport.requests.Session")
    def test_direct_is_default_and_closes_each_time(self, factory):
        def wire(method, url, *, content_callback, **kw):
            self.assertEqual((method, url), ("GET", "https://mauser.pt/"))
            content_callback(ROOT.encode())
            return SimpleNamespace(status_code=200, headers={"content-type": "text/html"})

        factory.return_value.request.side_effect = wire
        with patch.dict("os.environ", {"HTTPS_PROXY": "http://example.invalid:1234"}):
            for _ in range(2):
                self.assertTrue(mauser_status()["ok"])
        self.assertEqual(factory.call_count, 2)
        cfg = factory.call_args.kwargs
        self.assertEqual(cfg["impersonate"], "chrome")
        self.assertFalse(cfg["trust_env"])
        self.assertFalse(cfg["allow_redirects"])
        self.assertEqual(cfg["curl_options"][CurlOpt.PROXY], b"")
        self.assertEqual(factory.return_value.close.call_count, 2)

    @patch("transport.requests.Session")
    def test_block_invalid_requests_before_wire(self, factory):
        with DirectTransport() as transport:
            for method, url in (("GET", "https://mauser.pt.example/"), ("GET", "http://mauser.pt/"),
                                ("POST", "https://mauser.pt/checkout"), ("PUT", "https://mauser.pt/"),
                                ("GET", "https://example@mauser.pt/"), ("GET", "https://mauser.pt:8443/")):
                with self.assertRaisesRegex(ValueError, "invalid_destination"):
                    transport.handle_request(httpx.Request(method, url))
        factory.return_value.request.assert_not_called()

    @patch("transport.MAX_BODY", 5)
    @patch("transport.requests.Session")
    def test_large_data_never_returns_truncated_html(self, factory):
        def wire(*args, content_callback, **kw):
            content_callback(b"short")
            content_callback(b"+")
            return SimpleNamespace(status_code=200, headers={"content-type": "text/html"})
        factory.return_value.request.side_effect = wire
        with self.assertRaisesRegex(SiteUnavailable, "oversized_response"):
            mauser_status()

    def test_no_retry_after_challenge_or_denial(self):
        for status, headers, error in [(403, {}, "403"), (429, {}, "rate_limited"),
                                       (200, {"cf-mitigated": "challenge"}, "site_challenge")]:
            calls = []
            def handler(request):
                calls.append(request)
                return httpx.Response(status, headers=headers)
            with Session(transport=httpx.MockTransport(handler), interval=0) as session:
                with self.assertRaisesRegex(SiteUnavailable, error):
                    session.request("/")
            self.assertEqual(len(calls), 1)
