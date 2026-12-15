"""Executable design examples for the easy-to-miss Portuguese catalogue cases."""
from decimal import Decimal
import re


def price_eur(label: str) -> Decimal:
    """Parse one selected sale-price field. Refuse ranges or combined old/new prices."""
    match = re.fullmatch(r"€\s*((?:[0-9]{1,3}(?:\.[0-9]{3})+|[0-9]+)(?:,[0-9]+)?)", label.strip())
    if not match:
        raise ValueError("ambiguous_price")
    return Decimal(match[1].replace(".", "").replace(",", "."))


def stock(label: str) -> tuple[str, int | None]:
    """Parse one stock label, independent of all other sales channels."""
    value = " ".join(label.casefold().split())
    if re.fullmatch(r"(?:-?[0-9]+ )?(?:esgotado|indisponível|sem stock)", value):
        return "unavailable", 0
    if value.startswith("por encomenda"):
        return "special_order", None
    if value == "em stock":
        return "available", None
    match = re.fullmatch(r"ver stock \(([0-9]+) unidades? online\)|([0-9]+) unidades?", value)
    if match:
        qty = int(match[1] or match[2])
        return ("available" if qty else "unavailable"), qty
    return "unknown", None


def order_quantity(requested: int, step: int) -> int:
    if type(requested) is not int or type(step) is not int or requested < 1 or step < 1:
        raise ValueError("invalid_sales_terms")
    return ((requested + step - 1) // step) * step


def coverage(ordered: int, availability: tuple[str, int | None]) -> str:
    state, qty = availability
    if state == "available" and type(qty) is int and qty >= 0:
        return "enough" if qty >= ordered else "short"
    if state == "unavailable":
        return "short"
    if state == "special_order":
        return "special_order"
    return "unknown"


def quote_line(requested: int, step: int, tiers: dict[int, Decimal]) -> dict:
    """Price a confirmed VAT-inclusive EUR sale unit, independently of stock."""
    ordered = order_quantity(requested, step)
    if 1 not in tiers or any(type(k) is not int or k < 1 or not v.is_finite() or v < 0
                             for k, v in tiers.items()):
        raise ValueError("invalid_sales_terms")
    threshold = max(n for n in tiers if n <= ordered)
    price = tiers[threshold]
    return {
        "requested": requested, "order_quantity": ordered, "extra": ordered - requested,
        "tier_from": threshold, "unit_price_eur": str(price),
        "line_eur": str(price * ordered),
    }
