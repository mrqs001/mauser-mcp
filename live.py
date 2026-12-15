"""Fresh Mauser search operations. This client has no persistent state or HAR input."""
from datetime import datetime, timezone
from time import monotonic, sleep

import httpx

from reader import FORM_ROUTE, ORIGIN, initial_state, parse_autocomplete, parse_listing, search_fields
from search import search_window
from shopping import SiteUnavailable

AUTOCOMPLETE = "/api/search/autocomplete"
AJAX = {"Accept": "application/xml, text/xml, */*; q=0.01", "Faces-Request": "partial/ajax",
        "X-Requested-With": "XMLHttpRequest", "Origin": ORIGIN, "Referer": ORIGIN + "/"}


def fetch(client, method, path, *, media, **kwargs):
    """Fixed destinations only. Never return error pages, private headers or remote diagnostics."""
    try:
        with client.stream(method, path, **kwargs) as response:
            if response.status_code == 429:
                raise SiteUnavailable("rate_limited")
            if response.status_code != 200 or response.headers.get("cf-mitigated") == "challenge":
                raise SiteUnavailable(f"site_unavailable (HTTP {response.status_code})")
            mime = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
            if mime not in media:
                raise SiteUnavailable("unexpected_response_type")
            data = bytearray()
            for chunk in response.iter_bytes():
                if len(data) + len(chunk) > 4_000_000:
                    raise SiteUnavailable("oversized_response")
                data.extend(chunk)
            return data.decode("utf-8-sig")
    except httpx.TimeoutException:
        raise SiteUnavailable("timeout") from None
    except (httpx.HTTPError, UnicodeError):
        raise SiteUnavailable("unreadable_response") from None


def search_products(query: str, *, preview: bool = False, limit: int = 8, offset: int = 0,
                    transport=None, interval: float = 1.0) -> dict:
    """Preview is intentionally separate from ranked, pageable search."""
    query = query.strip()
    if not 1 <= len(query) <= 128 or not 1 <= limit <= 20 or not 0 <= offset <= 72:
        raise ValueError("invalid_search")
    if preview and offset:
        raise ValueError("preview_has_no_pages")
    last = None

    with httpx.Client(base_url=ORIGIN, timeout=10, follow_redirects=False, transport=transport) as client:
        def request(*args, **kwargs):
            nonlocal last
            if last is not None:
                sleep(max(0.0, last + interval - monotonic()))
            last = monotonic()
            return fetch(client, *args, **kwargs)

        def suggest(term):
            data = request("GET", AUTOCOMPLETE, media={"application/json"},
                           params={"q": term}, headers={"Accept": "application/json"})
            return parse_autocomplete(data, term, limit)

        def submit(fields, *, more=False):
            body = request("POST", FORM_ROUTE, media={"application/xml", "text/xml"},
                           data=fields, headers=AJAX)
            return parse_listing(body, query, more=more)

        if preview:
            result = suggest(query)
        else:
            state = initial_state(request("GET", "/", media={"text/html"}))
            current = submit(search_fields(query, state))

            def more():
                nonlocal current
                if current.next_fields is None:
                    raise ValueError("missing_pagination")
                current = submit(current.next_fields, more=True)
                return current.page

            result = search_window(query, first=current.page, more=more,
                                   autocomplete=lambda q: suggest(q)["query_suggestions"],
                                   offset=offset, limit=limit)
            result.update(source="search", query=query, facets=current.facets)

        result["observed_at"] = datetime.now(timezone.utc).isoformat()
        return result
