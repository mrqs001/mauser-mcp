"""One live search invocation. The site reader owns HTML, form state and HTTP."""
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Page:
    """A verified result fragment. Cards can be cumulative or just newly appended."""
    products: list[dict]
    total: int | None
    has_more: bool


def search_window(query: str, *, first: Page, more: Callable[[], Page],
                  autocomplete: Callable[[str], list[str]] | None = None,
                  offset: int = 0, limit: int = 8, filters: dict | None = None,
                  sort: str = "relevance") -> dict:
    """Take a bounded window after the reader has applied the requested filters and sort.

    The optional autocomplete callback provides
    query hints on a confirmed empty lookup, never product or stock evidence.
    Access errors from the reader propagate. Nothing here persists across calls.
    """
    if not query.strip() or not 1 <= limit <= 20 or not 0 <= offset <= 72:
        raise ValueError("invalid_search")
    target = offset + limit
    seen = {}
    updates = 0
    warning = None
    page = first
    total = first.total
    while True:
        previous = len(seen)
        if page.total is not None:
            if total is not None and total != page.total:
                warning = "results_changed"
                break
            total = page.total
        for card in page.products:
            sku = card.get("sku")
            if not isinstance(sku, str) or not sku.strip():
                raise ValueError("invalid_product_reference")
            seen[sku] = card
        if total is not None and (len(seen) > total or (total == 0 and page.has_more)):
            raise ValueError("inconsistent_total")
        if not seen and total != 0:
            raise ValueError("unverified_empty_response")
        if updates and len(seen) == previous:
            warning = "no_progress"
            break
        if len(seen) >= target or len(seen) == total:
            break
        if not page.has_more:
            break
        if updates == 3:
            warning = "page_budget"
            break
        page = more()
        updates += 1

    hints = []
    if (autocomplete is not None and total == 0 and offset == 0
            and not filters and sort == "relevance"):
        for hint in autocomplete(query):
            label = " ".join(hint.split())
            if label and len(label) <= 128 and label not in hints:
                hints.append(label)
            if len(hints) == 5:
                break

    if total is not None and len(seen) < total and not page.has_more and not warning:
        warning = "missing_pagination"
    has_more = len(seen) > target or (len(seen) == target and page.has_more
                                     and (total is None or total > target))
    if has_more and target > 72 and not warning:
        warning = "offset_limit"
    return {
        "products": list(seen.values())[offset:target],
        "total": total,
        "query_suggestions": hints,
        "next_offset": target if has_more and target <= 72 and not warning else None,
        "partial": bool(warning),
        "warnings": [warning] if warning else [],
    }
