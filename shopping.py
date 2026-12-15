"""Request-scoped check_bom calculations with a fresh, verified detail reader."""
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
import re

from rules import coverage, order_quantity, quote_line, stock


@dataclass(frozen=True)
class Product:
    """One reader observation. Only confirmed VAT-inclusive EUR tiers belong here."""
    sku: str
    url: str
    name: str
    observed_at: str
    unit: str | None
    step: int | None
    tiers: dict[int, Decimal] | None
    online: str
    stores: dict[str, str]
    stock_time_label: str | None = None
    pack_contents: str | None = None
    warnings: tuple[str, ...] = ()


class SiteUnavailable(Exception):
    """Stop the operation on access denial, a challenge, a timeout or a rate limit."""


class UnverifiedProduct(ValueError):
    """A missing or inconsistent product affects only one line of a bill."""


def matches(sku: str, url: str) -> bool:
    return bool(re.fullmatch(r"https://mauser\.pt/" + re.escape(sku) + r"/[a-zA-Z0-9-]+", url))


def merge(lines: list[dict]) -> dict[str, dict]:
    """The public input schema runs first. Check cross-field constraints before any fetch."""
    if not 1 <= len(lines) <= 12:
        raise ValueError("invalid_line_count")
    grouped = {}
    for item in lines:
        sku, unit, count = item["sku"], item["unit"], item["quantity"]
        if not re.fullmatch(r"[0-9]{3}-[0-9]{4}(R[0-9]+)?", sku) or unit not in {"und", "m"}:
            raise ValueError("invalid_reference_or_unit")
        line = grouped.setdefault(sku, {"sku": sku, "unit": unit, "requested": 0})
        if line["unit"] != unit:
            raise ValueError("mixed_units")
        if type(count) is not int or count < 1 or count + line["requested"] > 10000:
            raise ValueError("invalid_quantity")
        line["requested"] += count
        if "url" in item:
            if not matches(sku, item["url"]) or line.get("url", item["url"]) != item["url"]:
                raise ValueError("mismatched_url")
            line["url"] = item["url"]
    return grouped


def assess(line: dict, item: Product) -> None:
    line.update(name=item.name, url=item.url, observed_at=item.observed_at,
                stock_time_label=item.stock_time_label, pack_contents=item.pack_contents,
                warnings=list(item.warnings))
    if item.unit != line["unit"]:
        line["issue"] = "unit_unverified"
        return
    if type(item.step) is not int or item.step < 1:
        line["issue"] = "step_unverified"
        return
    ordered = order_quantity(line["requested"], item.step)
    line.update(order_quantity=ordered, extra=ordered - line["requested"], step=item.step)
    for channel, label in {**item.stores, "online": item.online}.items():
        state, qty = stock(label)
        line["stock"][channel] = {
            "state": state, "quantity": qty, "coverage": coverage(ordered, (state, qty)),
            "missing": max(0, ordered - qty) if qty is not None else None,
        }
    try:
        line.update(quote_line(line["requested"], item.step, item.tiers or {}))
    except ValueError:
        line["issue"] = "price_unverified"


def summarize(lines: list[dict], channel: str) -> str:
    levels = {line["stock"].get(channel, {}).get("coverage", "unknown") for line in lines}
    if levels & {"short", "special_order"}:
        return "incomplete"
    return "complete" if levels == {"enough"} else "unknown"


def check_bom(lines: list[dict], *, fetch_product: Callable[[str], Product | None],
              channel: str = "all", store: str | None = None) -> dict:
    """Every invocation re-reads each distinct product. No shared inventory or result cache."""
    if channel not in {"all", "online", "store"} or (store is not None) != (channel == "store"):
        raise ValueError("invalid_channel")
    if store is not None and (not store.strip() or store.strip().casefold() == "online"):
        raise ValueError("invalid_store")
    grouped = merge(lines)
    halted = False
    locations = set()
    missing_stores = False
    for sku, line in grouped.items():
        line.update(stock={}, line_eur=None)
        if halted:
            line["issue"] = "unchecked"
            continue
        try:
            item = fetch_product(line.get("url", sku))
        except UnverifiedProduct as exc:
            line["issue"] = str(exc)
            continue
        except SiteUnavailable as exc:
            halted = True
            line["issue"] = "site_unavailable"
            line["reason"] = str(exc) or "site_unavailable"
            continue
        if item is None:
            line["issue"] = "unverified"
        elif item.sku != sku or not matches(sku, item.url):
            line["issue"] = "identity_mismatch"
        else:
            missing_stores |= not item.stores
            locations.update(item.stores.keys() - {"online"})
            assess(line, item)

    rows = list(grouped.values())
    if channel == "all":
        channels = ["online", *sorted(locations)]
    elif channel == "store":
        channels = [next((key for key in locations if key.casefold() == store.strip().casefold()),
                         store.strip())]
    else:
        channels = ["online"]
    summary = {key: summarize(rows, key) for key in channels}
    complete = all(line["line_eur"] is not None for line in rows)
    subtotal = sum((Decimal(row["line_eur"]) for row in rows if row["line_eur"] is not None),
                   start=Decimal(0))
    amount = str(subtotal.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    return {
        "lines": rows, "currency": "EUR", "shipping_included": False,
        "pricing_complete": complete, "priced_subtotal_eur": amount,
        "estimate_eur": amount if complete else None, "coverage": summary,
        "complete_channels": [k for k, result in summary.items() if result == "complete"],
        "unresolved": [{"sku": row["sku"], "issue": row["issue"]} for row in rows if "issue" in row],
        "partial": (channel == "all" and missing_stores) or any("issue" in row or any(
            row["stock"].get(k, {}).get("coverage", "unknown") == "unknown" for k in channels
        ) for row in rows),
    }
