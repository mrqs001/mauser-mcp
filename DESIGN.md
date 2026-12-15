# Live Mauser MCP design

**Invariant** · Each invocation reads the relevant public page at request time. No persistent catalogue, sitemap import, database, saved queries or product cache. Coalesce duplicate references only within the current bill. Even a bill immediately following `get_product` must fetch each distinct item again.

A local stdio process provides deterministic tools. The calling agent handles project planning, compatibility checks, alternatives and presentation. No model key or customer account is required by the server.

## Live tools

[tools.json](tools.json) defines the six tools exposed by the [MCP server](server.py). The server checks the registry against its handlers at startup and validates arguments before dispatch. It returns structured data over stdio. All six tools are read-only and contact the public site.

| Tool | Fresh request | Primary result |
| --- | --- | --- |
| `search_products` | Search by terms, model, brand or exact reference. Optional filters, sort, offset and limit. | Candidate names, references, URLs, brief specifications, listing prices, sale units and stock hints when present. Include total, applied filters, available facets and next offset. |
| `list_categories` | Open the homepage or a selected parent. | Current category names and paths, including menu links across departments. |
| `browse_category` | Open a category page. The second Maker page maps to `{"path":"/desenvolvimento-e-maker","page":2}`. | Child links, products, facets, result count and adjacent page numbers. |
| `get_product` | Fetch the canonical product URL or resolve the exact SKU through its short path and verify the canonical destination. | Identity, sale terms, stock by channel, technical facts, package contents, documents and source metadata. |
| `check_bom` | Reopen each distinct product. Default to `all`, optionally focus on `online` or one `store`. | Line quantities, applied tiers, prices, stock counts, shortages and whole-basket coverage by channel. |
| `mauser_status` | Check the homepage on demand. | Tested route, time and result. Search and detail availability stay unverified by this probe. |

Successful calls include a source and UTC observation time. Check warnings and partial flags on searches, products and bills. Distinguish the fetch time from `stock_time_label`, the retailer's displayed clock. A clock without a date cannot establish when the stock was measured. Preserve leading zeros and suffixes in references.

### Agent workflow

1. Ask only for missing requirements that change the bill. Identify components the user owns, budget, PC connectors, soldering preferences, dimensions and fulfilment constraints. Keep project context in the agent. Send only product search terms, references, quantities and selected filters to the tools.
2. Build a provisional list by function. Include cabling, connectors, fasteners, power and adapters. Separate optional upgrades and consumables. Search with exact model numbers and try Portuguese names such as `encoder rotativo` and `caixa para montagens` when useful.
3. Inspect detail pages for the shortlist. Record the evidence for matching requirements. Check package contents before adding accessories separately. Consult manufacturer links for critical unknowns. For example, a cable that charges a board might lack data conductors. A continuous-rotation servo can be unsuitable for holding an angle.
4. Send only selected SKUs and actual sales units to `check_bom`. Reuse an exact product URL from the last result as a navigation hint. The tool ignores any earlier price or stock. Search separately for replacements if needed, explain the trade-off and check the revised bill again.
5. Present a linked checklist with required and optional items, purpose, exact variant, quantity needed and ordered, pack sizes, extras, VAT-inclusive unit price, line cost and subtotal. Include channels covering the full list, location-specific gaps, unknowns, timestamps, technical caveats and any excluded cost. Separate “can I buy these parts?” from “will this design work?”.

## Search and pagination

[Search logic](search.py) operates on verified, normalized result fragments. The [live reader](live.py) supplies the first page and a `more()` callback bound to the same live session. Callers use the existing `search_products` tool. They never supply form data or choose internal routes.

### Autocomplete

With `preview=true`, request [autocomplete](https://mauser.pt/api/search/autocomplete?q=shel) directly and return product candidates, term suggestions, brand and category links, the VAT flag and a separate `suggested_total`. A cart button cannot establish quantity. No pagination or sorting is applied to previews. The ordinary flow uses the full results form and its own count.

For a confirmed empty first search, the reader requests autocomplete once to obtain optional query hints. This avoids an extra request on every successful product lookup. A filtered miss may simply mean a store lacks stock. Never loosen those constraints silently. Keep up to five short, distinct hints in `query_suggestions`. Leave `products` and `total` unchanged. The agent may choose to issue a fresh search for a suggested term.

The reader must distinguish malformed responses, challenges and denials from valid empty results. Stop on access denial. Never use autocomplete to recover from a denied search or to infer price, stock or the full result count.

### More results

Opening [index.xhtml](https://mauser.pt/index.xhtml) with a plain GET resolved to the homepage during review. For a live “Mostrar Mais” action, use the result form's current POST action only after checking its origin and route. The observed action is `/index.xhtml`. Carry forward the form's current view state, the discovered pagination control and the partial update targets. Preserve filters, sorting and cookies within the invocation. Parse the returned update, refresh state and re-discover the next control before another POST. Abort on an expired view, missing result fragment, login redirect or challenge. Never hard-code generated control IDs.

The captured action returned 48 cards with the first 24 repeated in order. [Synthetic tests](tests/test_search.py) cover accumulated and incremental card lists. Merge by exact SKU in first-seen order and replace repeated card values with the newest ones. Stop as soon as the requested window is available. If no new SKU appears, the total changes, the control disappears prematurely or the three-update budget is exhausted, surface a partial result and warning. Do not retry the same cursor indefinitely.

### Search validation

- Start from the live search page with the current query. Scope candidates to the result container. Treat a card's stock as a hint. Preserve model distinctions, voltage, connector gender and package counts. Never treat a fuzzy match or an alternative SKU as the requested product.
- Discover facet names and values from the page. Return `{value,label,count,selected}` for each option. Validate submitted tokens against this response. Verify that every requested filter and sort was applied. Return an explicit unsupported-filter error when the site cannot apply it.
- Rebuild any necessary view state within the invocation. Discover live form controls by label and decoded configuration. Use the same session for its partial updates and replace the returned form fragments and state. Discard forms, cookies and response bodies at the end of the invocation. Never execute scripts or return raw session data.
- Prefer ordinary category page links. For text search, replay at most three additional result pages to reach a bounded offset, deduplicate reference strings, detect repeated pages and stop on missing progress. Rankings may shift between calls. Return `partial` and a reason if the requested window cannot be reached. A zero result is valid only on a recognized, successful search response.

## Product evidence

Expose detailed facts when the page supplies them. A missing field stays unknown. Preserve enough context for the agent to make a technical comparison without copying whole pages.

| Group | Returned fields and interpretation |
| --- | --- |
| Identity | Exact Mauser SKU, canonical URL, name, brand, manufacturer part number, EAN, condition and breadcrumbs. Check heading, reference and any structured product record for conflicts. |
| Pricing | Currency, decimal strings, VAT basis and rate, base sale price, sale unit, step, pack description when recognized, quantity breaks, promotional text and a separate reference price when shown. A missing or ambiguous price cannot produce a complete bill. |
| Supply | Online and a separate row per reported store with normalized state, nullable quantity, retailer stock clock, lead time and warnings. Never derive online inventory by adding stores. |
| Technical details | Ordered `{section,key,value}` facts with units in the value, plus technical notes. Sections distinguish repeated labels such as device and package dimensions. All refer to the product URL. |
| Supporting information | Included parts when labelled, image links, documentation links and videos. Return links without fetching arbitrary documents. |

Use `available`, `unavailable`, `special_order` or `unknown`. An explicit sold-out row gives zero sellable units even when the displayed count is negative. Flag anomalous input. `Ver stock` on its own does not verify supply. `Em stock` without a count cannot guarantee a requested quantity. A missing location is unknown.

## Bill of materials

Example for a USB dial project, assuming the PC has a USB-A port and the user needs a data cable.

```json
{
  "channel": "all",
  "lines": [
    {"sku": "095-5996", "quantity": 1, "unit": "und"},
    {"sku": "047-6021", "quantity": 1, "unit": "und"}
  ]
}
```

[shopping.py](shopping.py) and [rules.py](rules.py) implement the calculation. The [site adapter](product.py) supplies one freshly verified `Product` per distinct item. A product record contains already separated stock labels, a verified source URL and observation time, confirmed sale unit and step, and an optional map from quantity thresholds to VAT-inclusive EUR decimal prices.

1. Validate up to 12 input lines and merge identical references before rounding. Reject combined quantities over 10,000, conflicting URLs and mixed units before any lookup. Sales units are whole metres or listed units, which can be packs. For an ambiguous pack, ask for clarification. If one set contains ten wires, one set is a single sales unit.
2. Validate returned reference and URL. If the step or unit is unknown, withhold order quantity, cost and coverage. The reader uses a step of one for units and metres unless the multiple marker appears. An unreadable multiple blocks the quote. Other purchasing restrictions may surface at checkout.
3. Round up to a permitted multiple. Compare the resulting quantity with each channel independently. Select the highest qualifying price tier. Preserve fractional cents until the subtotal, then round half-up to cents. Exclude shipping, payment fees and checkout adjustments.
4. Each line contains its URL, observation time, order quantity, extras, tier, price and channel-level `quantity`, `coverage` and `missing` when available. Coverage is `enough`, `short`, `special_order` or `unknown`. A known shortage or special order makes that channel `incomplete`. Otherwise any unknown makes it `unknown`. Only a channel covering every item is `complete`. A requested store missing on every page is still reported as unknown.
5. The response includes `coverage` by channel, `complete_channels`, `pricing_complete`, `priced_subtotal_eur` and `estimate_eur`. A price gap leaves the estimate null. Verified stock can still be useful. A priced list can have no complete supply option. Report missing items even when the subtotal is within budget.
6. On site denial, timeout or rate limiting, stop the batch and mark remaining rows unchecked. Keep verified rows and identify partial results. The agent must never describe a partial check as a complete list or a reservation.

## Access and failure boundaries

- Validate URLs and every redirect against the exact HTTPS Mauser origin and the expected public route. Reject credentials, nonstandard ports, encoded traversal and unrelated form actions. Enforce category scope using live menu relationships. A valid-looking path alone cannot authorize a request. Validate the final reference again after redirects.
- Keep one active request at a time, pace requests and respect retry instructions. Use bounded timeouts and a per-call budget. On a challenge or HTTP 403 report `site_unavailable`. Surface throttling, malformed pages and identity conflicts separately. Never silently replace failed checks with old results.
- Redact requests, credentials, cookies and page contents from logs. Keep product text inert. No customer accounts, upload, checkout, inventory reservation or automatic substitutions. The server persists no project or retailer data. A host application may retain its conversation under its own settings.

## Runtime and verification

[transport.py](transport.py) uses a direct curl_cffi Chrome session for each invocation. It disables environment and explicit proxy routing, disables automatic redirects and passes only the required form headers to the session. HTTPX handles request encoding and the synthetic test transport. The server serializes tool calls. Each session spaces request starts by one second, uses a 12-second request timeout, stops starting requests after 55 seconds and rejects bodies larger than 4 MB.

The [offline suite](tests) exercises synthetic responses, redirect boundaries, filter and pagination state, partial bills and changing inventory. The optional [stdio smoke test](tests/smoke_live.py) starts a separate server process and exercises all six tools against Mauser. It requires live catalogue access. The earlier capture analysis is documented in the [audit](WEBSITE.md).
