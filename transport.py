"""One direct, anonymous session per tool invocation. No user browser state or proxy."""
from time import monotonic, sleep

import httpx
from curl_cffi import CurlOpt, requests
from curl_cffi.curl import CURL_WRITEFUNC_ERROR

from reader import ORIGIN, FORM_ROUTE
from shopping import SiteUnavailable

MAX_BODY = 4_000_000
TIMEOUT = 12
HTML = {"text/html"}
AJAX = {"Accept": "application/xml, text/xml, */*; q=0.01", "Faces-Request": "partial/ajax",
        "X-Requested-With": "XMLHttpRequest", "Origin": ORIGIN, "Referer": ORIGIN + "/"}


class DirectTransport(httpx.BaseTransport):
    """Use curl for the wire request and cookies. HTTPX provides form encoding and mockability."""

    def __init__(self):
        self.session = requests.Session(
            impersonate="chrome", trust_env=False, curl_options={CurlOpt.PROXY: b""},
            allow_redirects=False, timeout=TIMEOUT,
        )

    def handle_request(self, request):
        if (request.url.scheme != "https" or request.url.host != "mauser.pt"
                or request.url.port is not None or request.url.userinfo
                or request.method not in {"GET", "POST"}
                or (request.method == "POST" and request.url.path != FORM_ROUTE)):
            raise ValueError("invalid_destination")
        allowed = {"accept", "content-type", "origin", "referer", "faces-request", "x-requested-with"}
        headers = {k: v for k, v in request.headers.items() if k.lower() in allowed}
        body = bytearray()
        oversized = False

        def receive(chunk):
            nonlocal oversized
            if len(body) + len(chunk) > MAX_BODY:
                oversized = True
                return CURL_WRITEFUNC_ERROR
            body.extend(chunk)
            return len(chunk)

        try:
            response = self.session.request(
                request.method, str(request.url), headers=headers, data=request.read() or None,
                content_callback=receive,
            )
        except requests.exceptions.Timeout:
            raise SiteUnavailable("timeout") from None
        except requests.RequestsError:
            if oversized:
                raise SiteUnavailable("oversized_response") from None
            raise SiteUnavailable("unreadable_response") from None
        if oversized:
            raise SiteUnavailable("oversized_response")
        selected = {k: v for k, v in response.headers.items()
                    if k.lower() in {"content-type", "cf-mitigated", "location"}}
        return httpx.Response(response.status_code, headers=selected, content=bytes(body))

    def close(self):
        self.session.close()


class Session:
    def __init__(self, *, transport=None, interval=1.0):
        self.client = httpx.Client(base_url=ORIGIN, trust_env=False, follow_redirects=False,
                                   transport=transport if transport is not None else DirectTransport())
        self.interval = interval
        self.last = None
        self.deadline = monotonic() + 55

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.client.close()

    def request(self, path, *, media=HTML, data=None, params=None, headers=None, redirect=False):
        if not path.startswith("/") or path.startswith("//") or "\\" in path:
            raise ValueError("invalid_destination")
        if self.last is not None:
            sleep(max(0, self.last + self.interval - monotonic()))
        self.last = monotonic()
        if self.last > self.deadline:
            raise SiteUnavailable("request_budget")
        try:
            response = self.client.request("GET" if data is None else "POST", path,
                                           headers=headers, data=data, params=params)
            if response.status_code == 429:
                raise SiteUnavailable("rate_limited")
            if response.headers.get("cf-mitigated") == "challenge":
                raise SiteUnavailable("site_challenge")
            if redirect and response.status_code in {301, 302, 307, 308}:
                return None, response.headers.get("location", "")
            if response.status_code == 404:
                raise ValueError("not_found")
            if response.status_code != 200:
                raise SiteUnavailable(f"site_unavailable (HTTP {response.status_code})")
            if response.headers.get("content-type", "").split(";", 1)[0].strip().lower() not in media:
                raise SiteUnavailable("unexpected_response_type")
            if len(response.content) > MAX_BODY:
                raise SiteUnavailable("oversized_response")
            html = response.content.decode("utf-8-sig")
            return (html, None) if redirect else html
        except (httpx.HTTPError, UnicodeError):
            raise SiteUnavailable("unreadable_response") from None

    def submit(self, fields):
        return self.request(FORM_ROUTE, media={"application/xml", "text/xml"}, data=fields, headers=AJAX)
