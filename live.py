"""Public catalogue operations. Each tool closes its own anonymous session."""
from datetime import datetime, timezone
import re

from bs4 import BeautifulSoup

from reader import (
    FORM_ROUTE, ORIGIN, apply_change, change_fields, initial_state, parse_autocomplete,
    parse_listing, read_listing, refinements, search_fields, text, verify_refinements,
)
from search import search_window
from transport import Session

AUTOCOMPLETE = "/api/search/autocomplete"
CATEGORY_PATH = re.compile(r"(?:/[a-zA-Z0-9-]+){1,6}")


def now():
    return datetime.now(timezone.utc).isoformat()


def search_products(query: str, *, preview: bool = False, limit: int = 8, offset: int = 0,
                    filters=None, sort="relevance", transport=None, interval: float = 1.0) -> dict:
    query = query.strip()
    if not 1 <= len(query) <= 128 or not 1 <= limit <= 20 or not 0 <= offset <= 72:
        raise ValueError("invalid_search")
    if preview and (offset or filters is not None or sort != "relevance"):
        raise ValueError("preview_has_no_filters_or_pages")
    filters = filters or {}
    with Session(transport=transport, interval=interval) as session:
        def suggest(term):
            data = session.request(AUTOCOMPLETE, media={"application/json"},
                                   params={"q": term}, headers={"Accept": "application/json"})
            return parse_autocomplete(data, term, limit)

        if preview:
            return {**suggest(query), "observed_at": now()}

        state = initial_state(session.request("/"))
        current = parse_listing(session.submit(search_fields(query, state)), query)
        for group, values in refinements(filters, sort):
            fields = change_fields(current, group, values)
            current = apply_change(current, session.submit(fields), query, group, values)
        verify_refinements(current, filters, sort)

        def more():
            nonlocal current
            if current.next_fields is None:
                raise ValueError("missing_pagination")
            current = parse_listing(session.submit(current.next_fields), query, more=True)
            verify_refinements(current, filters, sort)
            return current.page

        result = search_window(query, first=current.page, more=more, offset=offset, limit=limit,
                               autocomplete=lambda q: suggest(q)["query_suggestions"],
                               filters=filters, sort=sort)
        result.update(source="search", query=query, facets=current.facets, sort=sort,
                      applied_filters=filters, observed_at=now())
        return result


def category_links(soup, *, roots=False):
    selector = "a.category-item[href], a.category-menu-btn[href]" if roots else "a.subcategory[href]"
    paths = {}
    for link in soup.select(selector):
        path = link["href"]
        if not CATEGORY_PATH.fullmatch(path) or not text(link) or (roots and path.count("/") != 1):
            continue
        paths[path] = {"name": text(link), "path": path, "url": ORIGIN + path}
    return list(paths.values())


def category_page(session, path, page):
    """Follow current menu relationships. A submitted string alone cannot authorize a URL."""
    if not CATEGORY_PATH.fullmatch(path) or not 1 <= page <= 1000:
        raise ValueError("invalid_category")
    links = category_links(BeautifulSoup(session.request("/"), "html.parser"), roots=True)
    for _ in range(6):
        candidates = [x["path"] for x in links if path == x["path"] or path.startswith(x["path"] + "/")]
        if not candidates:
            raise ValueError("unknown_category")
        current = max(candidates, key=len)
        number = page if current == path else 1
        suffix = f"?page={number}" if number > 1 else ""
        soup = BeautifulSoup(session.request(current, params={"page": number} if suffix else None), "html.parser")
        canonical = soup.select_one('link[rel="canonical"][href]')
        if not canonical or canonical["href"] != ORIGIN + current + suffix or not soup.find(id="resultList"):
            raise ValueError("unverified_category_page")
        links = category_links(soup)
        if current == path:
            return soup, links, canonical["href"]
    raise ValueError("unknown_category")


def list_categories(parent=None, *, transport=None, interval=1.0):
    with Session(transport=transport, interval=interval) as session:
        if parent is None:
            url = ORIGIN + "/"
            links = category_links(BeautifulSoup(session.request("/"), "html.parser"), roots=True)
            if not links:
                raise ValueError("missing_menu")
        else:
            _, links, url = category_page(session, parent, 1)
        return {"source": url, "parent": parent, "categories": links,
                "count": len(links), "observed_at": now()}


def browse_category(path, page=1, *, transport=None, interval=1.0):
    with Session(transport=transport, interval=interval) as session:
        soup, links, url = category_page(session, path, page)
        form = soup.find("form", id="resultList")
        listing = read_listing(form, "")
        adjacent = {a["href"] for a in form.select(".pagination a[href]")}
        back = path if page == 2 else f"{path}?page={page-1}"
        return {"source": url, "path": path, "name": text(soup.find("h1")), "page": page,
                "previous_page": page-1 if page > 1 and back in adjacent else None,
                "next_page": page+1 if f"{path}?page={page+1}" in adjacent else None,
                "total": listing.page.total, "products": listing.page.products,
                "children": links, "facets": listing.facets, "observed_at": now()}


def mauser_status(*, transport=None, interval=1.0):
    with Session(transport=transport, interval=interval) as session:
        initial_state(session.request("/"))
        return {"source": ORIGIN + "/", "ok": True, "verified": ["homepage", "search_form"],
                "observed_at": now()}
