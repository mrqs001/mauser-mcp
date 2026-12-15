# Read-only Mauser MCP design

**Decision.** Run a small local stdio process. Use a user-controlled sitemap snapshot for discovery and request product pages only for selected candidates. Keep the two capabilities independent. A part can be discoverable even when prices cannot be verified.

The user’s coding assistant handles natural-language planning. The server handles deterministic retrieval, evidence and arithmetic. It needs no model API key, browser login, embedding service or purchase permission.

## Component boundaries

1. **Index builder, outside MCP.** Accept the three XML files from a trusted local operator. Validate origin, structure, identifiers, size and completeness. Stage an entire generation before replacing the previous one. Store only reference, path, folded tokens and source metadata locally. Start with an in-memory lookup and one small local database if persistence is needed. Keep this explicit, with no background crawl at startup.
2. **Discovery.** Resolve exact references first, preserving leading zeros and suffixes. Search normalized slug words next. Return distinct products keyed by reference and record how each was found. Known manufacturer IDs or EANs can come from explicitly verified detail pages. Keep these in a separate many-to-many lookup with source and date. A URL slug is a search hint, never a trusted product title.
3. **Site reader.** Fetch approved Mauser category and product pages on demand. Keep a separate adapter for the stateful search form. Return typed facts with observation times and source URLs. Do not fetch files, follow documentation links, log in or open carts.
4. **Parts-list evaluator.** Merge exact duplicate lines, verify sales units, select prices and check one channel. This is a pure calculation over verified records. Run it independently of transport or model choice.
5. **MCP adapter.** Use one registry for validation and dispatch on every supported Python version. A small stdio server using the [official Python SDK](https://github.com/modelcontextprotocol/python-sdk) fits the existing project. Validate the [MCP tools contract](https://modelcontextprotocol.io/specification/latest/server/tools) against the pinned SDK at release. A separate transport must pass the same contract tests.

## Proposed tool surface

[tools.json](tools.json) is the intended `tools/list` result body. These are **proposed** signatures. They are separate from the five tools previously wired into the local prototype. Keep old clients on their existing version until the schema change is announced.

| Tool | Inputs and behaviour | Main result fields |
| --- | --- | --- |
| `search_products` | `query`, optional `mode`, `cursor`, `limit`. Index mode by default. Site mode enables sort and facets. | `products[]` with reference, canonical URL, match evidence and optional observed card data, `total_candidates`, `next_cursor`, optional `facets` |
| `list_categories` | No arguments for roots, optional `parent` for immediate indexed children. | `categories[]` with path, label or slug hint, `source`, `has_indexed_children` |
| `browse_category` | Known category `path` and one-based `page`. Translate the supplied Maker link to `{"path":"/desenvolvimento-e-maker","page":2}`. | Live `children[]`, `products[]`, `page`, `total`, `next_page`, `facets` |
| `get_product` | Exact `sku_or_url`. Verify returned identity. | `sku`, `name`, `condition`, `brand`, `mpn`, `ean`, `pricing`, `online`, `stores[]`, `specs[]`, `documents[]` |
| `check_bom` | Up to 12 explicit `{sku,quantity,unit}` lines, `channel`, and a store name for pickup. | `lines[]`, `priced_subtotal_eur`, `estimate_eur`, `pricing_complete`, `coverage`, `unresolved[]` |
| `mauser_status` | No arguments, local diagnostics only. | `index_built_at`, `index_size`, `last_site_result`, `last_site_checked_at`, `cooldown_until` |

Return one structured object plus a concise text representation. Use the same keys and values in both for machine-readable facts. Include `source`, `observed_at` (UTC or null), `warnings[]` and `partial` on each catalogue response. Put the canonical URL, page-check time and cache age on every priced line. A sitemap date is `source_lastmod`. The stock clock is `stock_time_label`. Neither substitutes for the time a live page was read. Display a missing value as unknown. Return timestamps on cached facts from their original fetch.

### Discovery and filters

- Compare exact reference strings before matching words. For words use accent and case folding, token boundaries, and a phrase/length/reference tie-break. Short model codes need token boundaries. Add a small curated bilingual lexicon for terms such as rotary encoder → encoder rotativo, enclosure → caixa, and breadboard → placa de ensaio. Mark expanded matches and keep literal results first. Preserve values such as 3.3 V, 5 V, 180°, 360° and connector gender when verifying a part.
- Index mode never sends queries to Mauser. A miss returns `no_index_match` plus suggested actions. Site mode is explicit. Never silently omit a requested filter on a transport failure.
- Return facets as `{value,label,count,selected}` scoped to the current query. Discover tokens from the current page. Reject unknown tokens with a short list of valid options. A narrow, exact count beats dumping hundreds of facet labels into the assistant context. Return applied values and mark any truncated option list.
- Bind opaque cursors to query, filter set, ordering, mode and index generation or unexpired site session. Reject expired cursors. Keep a small seen-reference set per search and stop on repeated pages. Never put cookies, form state or caller-selected URLs in a cursor.
- Limit listing cards to the result container. Reject navigation, cross-sell blocks and mismatched reference/URL pairs. Keep menu edges even when the child is elsewhere in the taxonomy. A missing indexed parent can be displayed as a non-clickable grouping.

### Product record

Prefer explicit product-page references and current sale fields. Cross-check structured product data when present. On disagreement between two current prices, differing VAT bases or conflicting SKUs, withhold the disputed value and report the conflict. Old recommended retail prices, saving amounts and discount percentages are separate fields.

| Field | Contract |
| --- | --- |
| `pricing` | EUR decimal strings, `vat_included`, `vat_rate`, `unit`, `step`, optional `pack_contents`, verified `tiers[{from,unit_price_eur}]`. Unknowns stay null. |
| `online` and each store | `state` of `available`, `unavailable`, `special_order` or `unknown`. Nullable sellable `quantity`, short source label and optional delivery text. Keep a separate record per store. |
| `specs[]` | Ordered facts containing `section`, `key`, `value`, optional normalized `unit` and evidence URL. Preserve repeated labels, distinguish device from packaging, and keep sleep current separate from operating current. |
| `documents[]` | Label, type and URL for datasheets, manufacturer information and manuals. Separate videos and images. Links are inert data. No automatic download. |

For a Portuguese label, classify explicit whole states before extracting a quantity. `Sem stock` and `Em stock` are different. `Ver stock` alone says nothing about quantity. Reject negative quantities as supply. For a negative count paired with a sold-out label, use zero sellable units and flag the anomaly. Preserve special orders as a distinct state. Never sum store counts to estimate online supply.

### A parts list that gives an honest answer

A client that already holds exact references could call `check_bom` with the following arguments.

```json
{
  "channel": "online",
  "lines": [
    {"sku": "095-5996", "quantity": 1, "unit": "und"},
    {"sku": "047-6021", "quantity": 1, "unit": "und"}
  ]
}
```

1. Validate each reference. Merge duplicate lines before checking quantity breaks or stock. Reject mixed units for a single reference. Quantities use the actual sales unit, including a packaged set. Require clarification for loose-piece requests, ambiguous packaging or fractional lengths.
2. Check each distinct product at most once per operation. Require an identical detail-page reference and documented unit. Apply the smallest permitted order multiple at or above the requested quantity. Expose both quantities and the extra amount. Withhold an estimate if the step cannot be established.
3. Use the highest qualifying threshold for the resulting order quantity. Calculate with decimal arithmetic at the displayed precision. Sum unrounded lines, then round the displayed estimate to cents using half-up rounding. Shipping, payment fees and checkout-specific rounding are excluded. Compare only verified VAT-inclusive EUR prices.
4. Select only the requested channel. A store missing from the result is unknown. A positive flag with no count cannot confirm the requested quantity. Mark each line `enough`, `short`, `special_order` or `unknown`. Never substitute one reference, channel or store for another.
5. Report aggregate coverage as `complete` only if every line has enough. Use `incomplete` for any known shortage or special order, otherwise `unknown`. A fully priced but unavailable basket can have an estimate. A missing price sets `estimate_eur` to null and leaves a clearly labelled subtotal for priced lines. Include references and reasons for all unresolved items.
6. On rate limiting or a challenge, stop the batch and mark remaining items unchecked. Retain the completed lines. Avoid a twelve-request retry loop. Stock is observational and cannot reserve an item.

[Rules](rules.py) exercise individual label parsing and one verified pricing line. The multi-line workflow above is the server design. The code does not perform checkout or infer electrical compatibility.

## Access, failure and cost controls

- Only allow HTTPS on the exact Mauser origin. Construct paths from a validated sitemap or menu entry. Validate every redirect before following it, verify path type, and reject credentials, nonstandard ports, encoded traversal and arbitrary form actions. A supplied product URL is a reference hint. Resolve its official URL independently.
- For a plain category, use its known path, adding only the page number. Prefer a site's next-page link when valid. For stateful sorting and refinement, discover controls by visible label, current value and decoded form configuration. Maintain one session per operation. Reapply form fragments and refreshed state, check the selected values and returned count, then discard the session. Do not evaluate page scripts. Require a verified replay fixture before enabling a control.
- Suggested conservative defaults for a personal client are one active site request, at least one second between requests, ten-second timeout, 30-second tool budget, three partial updates per search, 12 detail lookups per bill and a two-minute maximum reuse window for stock. Respect longer upstream retry instructions. These are client-side design choices. I found no published retailer limits in the pages reviewed.
- Conditional sitemap refresh can be an explicit operator action. Keep the prior valid index on failure, surface its age and avoid per-query downloads. Redact network configuration, cookies, user queries and private addresses from errors and telemetry. A configured proxy policy stays in force on all routes. Do not retry through other identities when access is denied.
- Treat all product text as untrusted. Keep structured facts short. Strip markup, scripts and control characters. No account data, upload, checkout, favourites, notifications, arbitrary URL fetching or code execution. Make the tool registry enforce these boundaries independently of annotation hints.

| Situation | Result and recovery |
| --- | --- |
| No indexed candidate | Successful empty result with scope. Suggest broader words or explicit site mode. |
| Missing index, unsupported filter, expired cursor | Typed tool error with one corrective action. |
| Access denied, challenge, timeout or rate limit | `site_unavailable`, `timeout` or `rate_limited`. An indexed link can still be returned separately. |
| Missing result form, unexpected page, ambiguous SKU | `layout_changed` or `identity_mismatch`. Suppress unverified facts. |
| Partial bill or one missing field | Return successes with warnings and unresolved details, never an invented zero. |

## Implementation order

1. Ship local discovery and status first. Require sitemap audits and collision tests to pass. Use only a temporary local snapshot for initial validation.
2. Verify simple category GETs and SKU detail pages from an approved network. Test two pages, a variant, a missing SKU, VAT, store-only stock, three-decimal pricing and source clocks. Use synthetic markup in public CI.
3. Add `check_bom` after the price and quantity tests pass. Validate duplicate merging, step and tier boundaries, store shortages, stale stock and partial failure. Run a real two-item smoke test with timestamps before advertising live availability.
4. Gate stateful filters and site search behind a verified, current interaction test. Test pagination, changed component IDs, expired views and rate limits. Keep both transports on the same schemas if both are retained.

The public release should identify itself as unofficial, provide a reproducible installation and stdio handshake test, and contain no local proxy defaults, session captures or retailer data. Publish only after checking the project license and the intended data-use terms.
