"""Decode public search results. Never evaluate scripts or return form state to a caller."""
from dataclasses import dataclass, field
from decimal import Decimal
import json
import re
from xml.etree import ElementTree as ET

from bs4 import BeautifulSoup, Tag

from rules import price_eur
from search import Page

ORIGIN = "https://mauser.pt"
FORM_ROUTE = "/index.xhtml"
STATE = "jakarta.faces.ViewState"
INPUT = "searchForm:searchInput"


def text(node):
    return " ".join(node.get_text(" ", strip=True).split()) if node is not None else ""


def reference(sku, path):
    if (not isinstance(sku, str) or not re.fullmatch(r"[0-9]{3}-[0-9]{4}(R[0-9]+)?", sku)
            or not isinstance(path, str) or not re.fullmatch("/" + re.escape(sku) + "/[a-zA-Z0-9-]+", path)):
        raise ValueError("identity_mismatch")
    return ORIGIN + path


def card(sku, path, title, price, unit, image):
    if not isinstance(title, str) or not title.strip():
        raise ValueError("missing_product_title")
    try:
        price = str(price_eur(price)) if isinstance(price, str) else None
    except ValueError:
        price = None
    return {
        "sku": sku, "url": reference(sku, path), "name": title.strip(),
        "listing_price_eur": price, "unit": unit.lstrip("/") if isinstance(unit, str) and unit else None,
        "image_url": image if isinstance(image, str) and image.startswith("https://cdn.mauser.pt/") else None,
        "stock_quantity": None,
    }


def suggestions(data):
    links = []
    for item in data:
        if not isinstance(item, dict):
            raise ValueError("invalid_suggestion")
        path, count, label = item.get("url"), item.get("products"), item.get("name")
        if (not isinstance(path, str) or not re.fullmatch(r"(/[a-zA-Z0-9-]+){1,6}", path)
                or type(count) is not int or count < 0 or not isinstance(label, str)):
            raise ValueError("invalid_suggestion")
        links.append({"name": " ".join(label.split()), "path": path, "count": count})
    return links


def parse_autocomplete(body: str, query: str, limit: int = 8) -> dict:
    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        raise ValueError("invalid_autocomplete") from None
    if (not isinstance(payload, dict) or payload.get("q") != query
            or not all(isinstance(payload.get(k), list) for k in ("products", "categories", "brands", "queries"))
            or not all(isinstance(q, str) for q in payload["queries"])
            or type(payload.get("total")) is not int or payload["total"] < 0
            or type(payload.get("withTaxes")) is not bool
            or not isinstance(payload.get("corrected"), (str, type(None)))):
        raise ValueError("invalid_autocomplete")
    items = []
    for p in payload["products"][:limit]:
        if not isinstance(p, dict):
            raise ValueError("invalid_suggestion")
        # A cart button gives no evidence about inventory or requested quantity.
        items.append(card(p.get("sku"), p.get("url"), p.get("title"), p.get("price"),
                          p.get("unit"), p.get("image")))
    return {
        "source": "autocomplete", "query": query, "products": items,
        "suggested_total": payload["total"], "vat_included": payload["withTaxes"],
        "corrected": payload.get("corrected"), "query_suggestions": payload["queries"],
        "categories": suggestions(payload["categories"]), "brands": suggestions(payload["brands"]),
    }


def initial_state(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    form = soup.find("form", id="searchForm", action=FORM_ROUTE)
    if not form or not form.find("input", attrs={"name": INPUT}):
        raise ValueError("search_form_missing")
    state = form.find("input", attrs={"name": STATE})
    if not state or not state.get("value"):
        raise ValueError("state_missing")
    return state["value"]


def partial(source, render, state):
    return {"jakarta.faces.partial.ajax": "true", "jakarta.faces.source": source,
            "jakarta.faces.partial.execute": source, "jakarta.faces.partial.render": render,
            STATE: state}


def search_fields(query: str, state: str) -> dict:
    return {**partial(INPUT, "searchForm:searchBtn", state),
            "jakarta.faces.behavior.event": "input", "jakarta.faces.partial.event": "input",
            INPUT: query, "searchForm_SUBMIT": "1"}


def result_fields(form) -> dict:
    """Read only successful result controls. The partial XML carries the fresh view state."""
    fields = {}
    for control in form.select("select[name], input[name]"):
        key = control["name"]
        if not key.startswith("resultList:") or control.has_attr("disabled"):
            continue
        if control.name == "select":
            option = control.select_one("option[selected]") or control.find("option")
            if option:
                fields[key] = option.get("value", "")
        elif control.get("type") == "checkbox":
            if control.has_attr("checked"):
                fields.setdefault(key, []).append(control.get("value", ""))
        elif control.get("type", "text") in ("text", "hidden"):
            fields[key] = control.get("value", "")
    fields["resultList_SUBMIT"] = "1"
    return fields


GROUPS = {"special": "BEST_CHOICES", "stores": "WAREHOUSE", "brands": "BRAND", "categories": "CATEGORY"}


def facets(form):
    result = {}
    for name, key in GROUPS.items():
        group = form.find(id="filter-group-body-static-" + key)
        if not group:
            continue
        entries = []
        labels = {node["for"]: text(node) for node in group.select("label[for]")}
        for node in group.select('input[type="checkbox"][id][value]'):
            label = labels.get(node["id"], node["value"])
            count = re.search(r"\s*\(([0-9.]+)\)$", label)
            entries.append({"value": node["value"], "label": label[:count.start()] if count else label,
                            "count": int(count[1].replace(".", "")) if count else None,
                            "selected": node.has_attr("checked")})
        result[name] = entries
    return result


@dataclass
class Listing:
    page: Page
    facets: dict
    state: str = field(repr=False)
    next_fields: dict | None = field(repr=False)
    form: Tag = field(repr=False)


def decode_updates(body: str):
    if "<!DOCTYPE" in body or "<!ENTITY" in body:
        raise ValueError("invalid_partial_response")
    try:
        root = ET.fromstring(body)
    except ET.ParseError:
        raise ValueError("invalid_partial_response") from None
    if root.tag != "partial-response" or root.find("error") is not None or root.find("redirect") is not None:
        raise ValueError("invalid_partial_response")
    updates = {node.get("id", ""): node.text or "" for node in root.findall("./changes/update")}
    state = next((v for k, v in updates.items() if STATE in k), "")
    if not state:
        raise ValueError("state_missing")
    return updates, state


def parse_listing(body: str, query: str, *, more: bool = False) -> Listing:
    updates, state = decode_updates(body)
    fragment = updates.get("resultList" if more else "content")
    if not fragment:
        raise ValueError("missing_update")
    soup = BeautifulSoup(fragment, "html.parser")
    form = soup.find("form", id="resultList", action=FORM_ROUTE)
    return read_listing(form, query, state)


def read_listing(form, query, state="") -> Listing:
    grid = form.find(id="resultList:products-pn-flat") if form else None
    if not grid or grid.get("data-search-q") != query:
        raise ValueError("unverified_query")
    counter = form.find(id="resultList:counter-results")
    count = text(counter.select_one(".showing-products__count")) if counter else ""
    if re.fullmatch(r"[0-9]+(?:\.[0-9]{3})*", count):
        total = int(count.replace(".", ""))
    elif match := re.search(r"^Total\s*([0-9.]+)\s*produtos?", text(counter), re.I):
        total = int(match[1].replace(".", ""))
    elif any(phrase in text(counter).casefold() for phrase in
             ("não encontrámos o produto", "nenhum produto corresponde aos filtros")):
        total = 0
    else:
        raise ValueError("missing_result_count")
    products = []
    for row in grid.select(".showcase-product"):
        link = row.select_one("a.title[href]")
        image = row.select_one(".showcase-thumbnail img[src]")
        sku = text(row.select_one(".sku-copy"))
        p = card(sku, link["href"] if link else "", text(link), text(row.select_one(".prices .pvp")),
                 text(row.select_one(".prices .unit")), image["src"] if image else None)
        p["summary"] = text(row.select_one(".short-description"))
        p["stock_hint"] = text(row.select_one(".status")) or None
        products.append(p)
    if (total > 0) != bool(products) or len(products) > total:
        raise ValueError("inconsistent_results")
    pager = form.find(id="resultList:pagination-pn")
    button = next((a for a in pager.select("a[id]") if text(a).casefold() == "mostrar mais"), None) if pager else None
    fields = None
    if button:
        source = button["id"]
        if not re.fullmatch(r"resultList:[A-Za-z0-9_:.-]+", source):
            raise ValueError("invalid_pagination_control")
        fields = {**partial(source, "resultList", state), source: source, **result_fields(form)}
    return Listing(Page(products, total, fields is not None), facets(form), state, fields, form)


SORTS = {"relevance": "RELEVANCE", "newest": "ARRIVED_DATE_DESC", "price_asc": "PRICE_ASC",
         "price_desc": "PRICE_DESC", "best_selling": "SALES_DESC"}


def change_fields(listing, group, values):
    """Submit only the selected control, using its current generated ID and render targets."""
    if group == "sort":
        control = listing.form.select_one('select[name$=":sortMenu_input"]')
        if not control or values not in {o.get("value") for o in control.select("option")}:
            raise ValueError("unsupported_sort")
    else:
        panel = listing.form.find(id="filter-group-body-static-" + GROUPS[group])
        controls = {c["value"]: c for c in panel.select('input[type="checkbox"][name][value]')} if panel else {}
        if not values or not set(values).issubset(controls):
            raise ValueError("unknown_" + group + "_filter")
        control = controls[values[0]]
        if any(controls[v]["name"] != control["name"] for v in values):
            raise ValueError("inconsistent_facet")
    name = control["name"]
    source = name.removesuffix("_input") if group == "sort" else name
    config = control.get("onchange", "")
    render = re.search(r'\bu:"([a-zA-Z0-9_:, -]+)"', config)
    if not render or not source.startswith("resultList:") or f's:"{source}"' not in config:
        raise ValueError("unknown_control")
    targets = render[1].replace(",", " ").split()
    if not all(t.startswith("resultList:") for t in targets):
        raise ValueError("unknown_target")
    return {**partial(source, " ".join(targets), listing.state),
            "jakarta.faces.behavior.event": "change", "jakarta.faces.partial.event": "change",
            name: values, "resultList_SUBMIT": "1"}


def apply_change(listing, body, query, group, values):
    updates, state = decode_updates(body)
    if "resultList" in updates:
        return parse_listing(body, query, more=True)
    required = {"resultList:products-pn-flat", "resultList:counter-results", "resultList:pagination-pn"}
    if not required.issubset(updates):
        raise ValueError("incomplete_filter_update")
    form = listing.form
    for target in (*required, "resultList:filters:bb"):
        if target not in updates:
            continue
        old = form.find(id=target)
        replacement = BeautifulSoup(updates[target], "html.parser").find(id=target)
        if old is None or replacement is None:
            raise ValueError("missing_filter_fragment")
        old.replace_with(replacement)
    if group == "sort":
        # The select is outside the fragments refreshed by a sort event.
        for option in form.select('select[name$=":sortMenu_input"] option'):
            if option.get("value") == values:
                option["selected"] = "selected"
            else:
                option.attrs.pop("selected", None)
    return read_listing(form, query, state)


def refinements(filters, sort):
    if set(filters) - {"on_sale", "in_stock", "stores", "brands", "categories"}:
        raise ValueError("unsupported_filter")
    special = [key.replace("_", "-") for key in ("on_sale", "in_stock") if filters.get(key)]
    if special:
        yield "special", special
    for group in ("stores", "brands", "categories"):
        if filters.get(group):
            yield group, filters[group]
    if sort != "relevance":
        if sort not in SORTS:
            raise ValueError("unsupported_sort")
        yield "sort", SORTS[sort]


def verify_refinements(listing, filters, sort):
    for group, values in refinements(filters, sort):
        if group == "sort":
            selected = listing.form.select_one('select[name$=":sortMenu_input"] option[selected]')
            if not selected or selected.get("value") != values:
                raise ValueError("sort_unconfirmed")
            if sort.startswith("price_"):
                prices = [Decimal(p["listing_price_eur"])
                          for p in listing.page.products if p["listing_price_eur"]]
                if prices != sorted(prices, reverse=sort == "price_desc"):
                    raise ValueError("sort_unconfirmed")
        else:
            actual = {f["value"] for f in listing.facets.get(group, []) if f["selected"]}
            if set(values) != actual:
                raise ValueError("unconfirmed_" + group + "_filter")
