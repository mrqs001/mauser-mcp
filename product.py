"""Verify one public Mauser product and separate sale terms from stock observations."""
from decimal import Decimal, InvalidOperation
import json
import re
from urllib.parse import parse_qs, urljoin, urlsplit

from bs4 import BeautifulSoup

from live import now
from reader import ORIGIN, text
from rules import price_eur, stock
from shopping import Product, UnverifiedProduct, matches, check_bom as evaluate
from transport import Session

SKU = r"[0-9]{3}-[0-9]{4}(?:R[0-9]+)?"
PRODUCT_URL = re.compile(r"https://mauser\.pt/(" + SKU + r")/[a-zA-Z0-9-]+")


def structured_product(soup):
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(script.string or "")
        except (ValueError, TypeError):
            continue
        if isinstance(data, dict) and data.get("@type") == "Product":
            return data
    return {}


def sale_terms(form, offer, warnings):
    """Use only the current PVP and final-unit column. Never price from a savings amount."""
    unit = text(form.select_one(".pvp .unit")).lstrip("/") or None
    tax = text(form.select_one(".tax"))
    included = True if "iva incluído" in tax.casefold() else None
    if "sem iva" in tax.casefold() or "não incluído" in tax.casefold():
        included = False
    rate = re.search(r"(\d+(?:,\d+)?)\s*%", tax)
    terms = {"currency": "EUR", "unit": unit, "vat_included": included,
             "vat_rate_percent": rate[1].replace(",", ".") if rate else None}
    terms["promotion"] = text(form.select_one(".promo-details"))[:300] or None
    terms["reference_price_eur"] = None
    if reference := form.select_one(".last-pvp"):
        try:
            terms["reference_price_eur"] = str(price_eur(text(reference)))
        except ValueError:
            warnings.append("unverified_reference_price")
    step_note = text(form.select_one(".sold-in-multiples__disclaimer"))
    step = 1 if unit in ("und", "m") else None
    if step_note or form.select_one(".sold-in-multiples"):
        match = re.fullmatch(r"Vendido em múltiplos de ([1-9][0-9]*)", step_note, re.I)
        step = int(match[1]) if match else None
    terms.update(step=step, step_source=("explicit" if step_note else "standard_sale_unit") if step else None)
    if step is None:
        warnings.append("unknown_order_multiple")
    price = None
    tiers = {}
    try:
        price = price_eur(text(form.select_one(".pvp > span")))
        if offer.get("priceCurrency", "EUR") != "EUR" or (
                offer.get("price") is not None and price != Decimal(str(offer["price"]))):
            price = None
            raise ValueError("conflicting_price")
        tiers[1] = price
        rows = form.select(".discounts .d-row.line")
        if not rows and text(form.select_one(".discounts")):
            raise ValueError("unrecognized_discount_table")
        for row in rows:
            threshold = re.fullmatch(r"([1-9][0-9]*)\s*\+", text(row.select_one(".quantity")))
            final = price_eur(text(row.select_one(".end-col")))
            if not threshold or int(threshold[1]) in tiers or final > price:
                raise ValueError("unverified_tier")
            tiers[int(threshold[1])] = final
    except (ValueError, InvalidOperation):
        tiers.clear()
        warnings.append("unverified_price_or_tiers")
    terms["unit_price_eur"] = str(price) if price is not None else None
    terms["tiers"] = [{"from": n, "unit_price_eur": str(tiers[n])} for n in sorted(tiers)]
    if not included:
        warnings.append("vat_inclusive_price_unverified")
    return terms, tiers if tiers and included else None


def availability(label):
    state, quantity = stock(label)
    return {"state": state, "quantity": quantity, "label": label or None}


def technical_details(form):
    """Keep ordered, repeated technical keys together with the headings giving them meaning."""
    section = None
    specs, included, notes = [], [], []
    node = form.select_one(".html-specs")
    if not node:
        return specs, included, notes
    for line in node.get_text("\n", strip=True).splitlines():
        raw = " ".join(line.split())
        value = raw.lstrip("•●◾·▪-– ").strip()
        if not value or value.startswith("▶"):
            continue
        if value.strip(":").casefold() in {"inclui", "incluído", "conteúdo da embalagem", "inclui na embalagem"}:
            section = "INCLUI"
        elif value.endswith(":") or (len(value) < 70 and value.isupper() and ":" not in value):
            section = value.rstrip(":")
        elif section == "INCLUI":
            included.append(value[:300])
        elif ":" in value and len(value.partition(":")[0]) <= 90:
            key, _, content = value.partition(":")
            specs.append({"section": section, "key": key.strip(), "value": content.strip()[:500]})
        elif raw.startswith("◾") and len(value) < 70:
            section = value
        elif len(value) <= 240:
            notes.append({"section": section, "value": value})
    return specs[:100], included[:30], notes[:35]


def resources(form, structured):
    raw_images = structured.get("image", [])
    if not isinstance(raw_images, list):
        raw_images = [raw_images]
    raw_images = [*raw_images, *(a["href"] for a in form.select(".gallery a[href]"))]
    images = list(dict.fromkeys(url for url in raw_images if isinstance(url, str)
                                and url.startswith("https://cdn.mauser.pt/")))
    links = {}
    for link in form.select('.html-specs a[href], a[href^="/product-files/"], a.video-facade[href]'):
        try:
            href = urljoin(ORIGIN, link["href"])
            parsed = urlsplit(href)
        except ValueError:
            continue
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username is not None
                or "\\" in href or any(ord(char) < 32 for char in href)):
            continue
        label = text(link).lstrip("▶ ") or parse_qs(parsed.query).get("filename", [""])[0]
        if parsed.path.startswith("/product-files/") or ".pdf" in href.lower():
            kind = "document"
        elif "youtube" in parsed.hostname or parsed.path.endswith(".mp4"):
            kind = "video"
        else:
            kind = "reference"
        links[href] = {"url": href, "label": label[:150] or None, "type": kind}
    return images[:16], list(links.values())[:24]


def parse_detail(html, sku, url):
    soup = BeautifulSoup(html, "html.parser")
    form = soup.select_one("#detail-form")
    # The same form also includes related items with their own SKUs and prices.
    primary = form.select_one(".details-r") if form else None
    structured = structured_product(soup)
    canonical = soup.select_one('link[rel="canonical"][href]')
    if (not matches(sku, url) or not primary or text(primary.select_one(".sku-copy")) != sku
            or structured.get("sku", sku) != sku or not canonical or canonical["href"] != url):
        raise UnverifiedProduct("identity_mismatch")
    name = text(primary.select_one("h1"))
    if not name:
        raise UnverifiedProduct("missing_product_title")
    warnings = []
    offer = structured.get("offers")
    offer = offer if isinstance(offer, dict) else {}
    pricing, tiers = sale_terms(primary, offer, warnings)
    online = text(primary.select_one(".stock-status .status"))
    stores = {}
    for row in primary.select(".stock-line"):
        location, label = text(row.select_one(".warehouse")), text(row.select_one(".desc"))
        if not location or location.casefold() == "online" or location in stores:
            raise UnverifiedProduct("invalid_store_row")
        if label.startswith("-"):
            warnings.append("negative_inventory:" + location)
        if "sold-out" in row.get("class", []) and stock(label)[0] != "unavailable":
            label = "Esgotado"
            warnings.append("sold_out_override:" + location)
        stores[location] = label
    if not stores:
        warnings.append("store_inventory_missing")
    time_match = re.search(r"\b\d{1,2}:\d{2}\b", text(primary.select_one(".stock-stores__updated-at")))
    clock = time_match[0] if time_match else None
    specs, included, notes = technical_details(form)
    images, documents = resources(form, structured)
    brand = structured.get("brand")
    ean = re.search(r"\bEAN\s*(\d{8,14})\b", text(primary.select_one(".ids")))
    package = re.search(r"(?:conjunto|pack|kit)\s+(?:de\s+)?\d+\s+[^,;]+", name, re.I)
    pack = package[0] if package else None
    code = next((s["value"] for s in specs if s["key"].upper() == "SKU"), None)
    observed = now()
    item = Product(sku, url, name, observed, pricing["unit"], pricing["step"], tiers,
                   online, stores, clock, pack, tuple(warnings))
    detail = {
        "source": url, "url": url, "observed_at": observed, "sku": sku, "name": name,
        "brand": brand.get("name") if isinstance(brand, dict) else brand,
        "mpn": structured.get("mpn"), "manufacturer_sku": code,
        "ean": ean[1] if ean else structured.get("gtin13"),
        "condition": str(offer.get("itemCondition", "")).rsplit("/", 1)[-1] or None,
        "summary": text(primary.select_one(".short-description"))[:1200],
        "breadcrumbs": [text(n) for n in soup.select("li.p-level") if text(n)],
        "pricing": pricing, "pack_contents": pack,
        "stock_time_label": clock, "online": availability(online),
        "delivery_estimate": text(primary.select_one(".estimation")) or None,
        "stores": [{"store": key, **availability(label)} for key, label in stores.items()],
        "specs": specs, "included": included, "technical_notes": notes, "images": images,
        "documents": documents, "warnings": warnings,
    }
    detail["partial"] = (not stores or not tiers or not pricing["step"] or
                         any(row["state"] in {"available", "unknown"} and row["quantity"] is None
                             for row in [detail["online"], *detail["stores"]]))
    return item, detail


def lookup(session, value):
    """Resolve the short SKU route and accept only canonical redirects for that exact SKU."""
    if re.fullmatch(SKU, value):
        sku, path = value, "/" + value
    elif m := PRODUCT_URL.fullmatch(value):
        sku, path = m[1], value.removeprefix(ORIGIN)
    else:
        raise ValueError("invalid_product_url")
    html, target = session.request(path, redirect=True)
    url = ORIGIN + path
    if target is not None:
        url = ORIGIN + target if target.startswith("/") else target
        if not matches(sku, url):
            raise UnverifiedProduct("identity_mismatch")
        html = session.request(url.removeprefix(ORIGIN))
    elif path == "/" + sku:
        canonical = BeautifulSoup(html, "html.parser").select_one('link[rel="canonical"][href]')
        url = canonical["href"] if canonical else ""
    return parse_detail(html, sku, url)


def get_product(sku_or_url, *, transport=None, interval=1.0):
    with Session(transport=transport, interval=interval) as session:
        return lookup(session, sku_or_url)[1]


def check_bom(lines, *, channel="all", store=None, transport=None, interval=1.0):
    with Session(transport=transport, interval=interval) as session:
        def read(reference):
            try:
                return lookup(session, reference)[0]
            except ValueError as exc:
                if str(exc) == "not_found":
                    raise UnverifiedProduct("not_found") from None
                raise
        output = evaluate(lines, fetch_product=read, channel=channel, store=store)
        priced = any(line["line_eur"] is not None for line in output["lines"])
        output.update(source=ORIGIN, observed_at=now(), vat_included=True if priced else None)
        return output
