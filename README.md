# Mauser MCP · live parts sourcing

An unofficial, read-only MCP server for [Mauser.pt](https://mauser.pt/). Give your agent a project brief, compare real components and check whether one store can supply the whole shopping list.

> I want a USB volume dial for my PC with a 3D-printed enclosure. I have a printer and filament, and I'd like to avoid soldering. Find a board with a rotary encoder, check whether it comes with a USB data cable, and give me a shopping list under €60 with pickup options.

Your agent plans the project. This server supplies catalogue evidence, calculates what to order and checks availability. It needs no model, API key, account or browser profile. It cannot reserve stock or place orders.

## Run locally

Use Python 3.11 or newer. Clone the repository and install the dependencies in a virtual environment.

```sh
git clone https://github.com/mrqs001/mauser-mcp.git
cd mauser-mcp
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

If you use `uv`, replace the last two commands with `uv venv .venv` and `uv pip install --python .venv/bin/python -r requirements.txt`.

For Codex, run this from the cloned directory and start a new session.

```sh
codex mcp add mauser -- "$PWD/.venv/bin/python" "$PWD/server.py"
```

For a client using `mcpServers`, replace both absolute paths below with the paths on your machine. The client launches the server over stdio.

```json
{
  "mcpServers": {
    "mauser": {
      "command": "/absolute/path/to/mauser-mcp/.venv/bin/python",
      "args": ["/absolute/path/to/mauser-mcp/server.py"]
    }
  }
}
```

## Live tools

| Tool | Example arguments | Use |
| --- | --- | --- |
| `mauser_status` | `{}` | Check access to the homepage and search form |
| `list_categories` | `{}` or `{"parent":"/desenvolvimento-e-maker"}` | Discover departments and child paths |
| `browse_category` | `{"path":"/desenvolvimento-e-maker","page":2}` | Inspect a category, its products, facets and adjacent pages |
| `search_products` | `{"query":"oled","filters":{"in_stock":true},"sort":"price_asc","limit":8}` | Search listings, then reuse the returned facet values and `next_offset` |
| `get_product` | `{"sku_or_url":"095-5996"}` | Verify specs, contents, documentation, prices, unit, discounts and per-location stock |
| `check_bom` | See the bill below | Recheck every distinct SKU, calculate costs and identify where the entire list is available |

Use `{"query":"shel","preview":true}` with `search_products` for autocomplete. Its suggestions and count can differ from the full search. Full search supports brand, category, store, in-stock and promotion filters. Use up to 20 results per call and offsets from 0 to 72. At the limit, narrow the search or browse category pages. A listing's stock hint cannot confirm a quantity.

## Example shopping list

Pass this to `check_bom` for an [M5Stack Dial](https://mauser.pt/095-5996) and a [USB-A to USB-C data cable](https://mauser.pt/047-6021). Check the PC's connector and the kit contents first.

```json
{
  "lines": [
    {"sku": "095-5996", "quantity": 1, "unit": "und"},
    {"sku": "047-6021", "quantity": 1, "unit": "und"}
  ]
}
```

- Up to 12 input lines. Use `und` for one listed sales unit, including a pack, and `m` for whole metres. Duplicate SKUs merge before rounding to order multiples and applying quantity tiers.
- `complete_channels` lists the individual stores or online channel that have enough of every part. The server never pools stock. Use `"channel":"store","store":"Lisboa"` to focus on one shop, or `"channel":"online"` for delivery.
- `estimate_eur` is VAT-inclusive and excludes shipping. It stays null if any price is unverified. `priced_subtotal_eur` counts only verified lines. Check `partial`, `unresolved`, per-line warnings and missing quantities before relying on a quote.
- Inventory can change after `observed_at`. A retailer clock without a date stays separate. The agent still needs to check compatibility, propose alternatives and rerun the bill after any substitutions.

## A suggestion for Mauser.pt

Please explicitly allow low-volume, read-only automated requests from AI agents helping shoppers. In [our tests](WEBSITE.md#december-search-captures), even a single autocomplete request returned HTTP 403. Publishing which endpoints agents can use, how to identify themselves and what rate limits to follow would make access more predictable.

A batch API could answer “Can I pick up everything for this build in Porto today?” in one request. Given SKUs and quantities, it could return VAT-inclusive prices, order multiples, discounts and timestamped stock by store.

## Access and tests

The [direct client](transport.py) uses `curl_cffi` with the Chrome profile and proxies disabled. Each call opens a fresh anonymous session. The server keeps no catalogue, price cache, cookies across calls or saved searches. Only public Mauser pages and the site's search form are requested. Images and documents are returned as links. An HTTP denial, challenge or rate limit stops further requests in that operation. A basket keeps completed lines and marks remaining products unchecked.

Run the offline suite with synthetic data.

```sh
.venv/bin/python -m unittest discover -s tests -v
```

Run the optional [live smoke test](tests/smoke_live.py) to start the server over stdio and exercise all six tools. It contacts Mauser and depends on the sample items and category still existing.

```sh
.venv/bin/python tests/smoke_live.py
```

See the [tool schemas](tools.json), [implementation notes](DESIGN.md) and [website audit](WEBSITE.md). Keep captures, private settings and catalogue data out of source control.
