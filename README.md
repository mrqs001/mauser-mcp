# Mauser MCP · live parts sourcing

An unofficial, read-only MCP project for turning an electronics project into a shopping list at [Mauser.pt](https://mauser.pt/).

**The design calls Mauser on demand for every search and stock check.** There is no catalogue download, local product index, background sync or cross-request price cache. An agent can keep the shopping list in the user's project. The server discards its working data when each call finishes.

## Current release

[server.py](server.py) exposes one tool, `search_products`, over stdio. The [HTTP client](live.py) and [response reader](reader.py) support autocomplete, full text search and “Mostrar Mais”. Search returns listing prices and stock hints. Quantities require a separate product-detail check. Applying filters and sorting, detail retrieval and the other proposed tools remain future work.

The client reproduced the captured OLED search and next page in offline playback. **Live access remains unverified.** Mauser returned HTTP 403 to a fresh request here. Access failures surface as tool errors. The service never loads recordings, imports browser sessions or serves saved results.

### Run locally

Use Python 3.11 or newer. From this directory run

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python server.py
```

For a stdio client, use the absolute path to the virtual environment's Python interpreter as the command and the absolute path to `server.py` as its sole argument. The process waits for MCP messages on standard input.

| Example arguments | Result |
| --- | --- |
| `{"query":"oled","preview":true}` | Short autocomplete candidates, term suggestions, brand and category hints |
| `{"query":"oled","limit":8}` | First eight products, full search count, facets and next offset |
| `{"query":"oled","offset":24,"limit":8}` | Fresh search followed by “Mostrar Mais” when needed, then eight distinct products from offset 24 |

## Planned project-to-list workflow

> I want a USB desk robot with a rotating screen, a printed enclosure and minimal soldering. I own a printer and filament. Can I get everything else from one shop for under €60?

1. The agent turns the brief into requirements, identifies what the user already owns and separates required parts from optional upgrades.
2. It searches Mauser, opens promising product pages and checks dimensions, interfaces, power, package contents and links to manufacturer documentation. A USB cable needs a data rating for this example. The agent should confirm the PC connector.
3. It submits the chosen references and quantities to `check_bom`. Every distinct reference gets a fresh detail check. The response distinguishes online availability from each store, applies sales multiples and discounts and reports missing information.
4. The agent returns a linked shopping list with a reason for each part, quantity, unit and line prices, VAT basis, subtotal, pickup options, missing parts, assumptions and proposed alternatives. It should recheck any replacement. A full basket means enough stock for the listed references. The agent still has to verify that the design works.

## What exists here

| File | Purpose |
| --- | --- |
| [Website audit](WEBSITE.md) | Historical coverage measurements and real catalogue edge cases |
| [Server design](DESIGN.md) | Live request flow, product fields, failure handling and agent workflow |
| [Tool definitions](tools.json) | Proposed input schemas for six read-only tools |
| [Search logic](search.py) | Bounded pagination, duplicate handling and optional query suggestions |
| [Shopping list](shopping.py) and [pricing rules](rules.py) | Executable multi-item calculation with an injected product reader |

## Offline tests

After installing the requirements, run the tests using synthetic records. No website or HAR files are needed.

```sh
.venv/bin/python -m unittest discover -s tests -v
```

The tests cover repeat calls with changing inventory, exact references and variants, duplicate lines, order multiples, discounts, per-store shortages, missing quantities, invalid URLs, partial failures and the proposed input schemas.

The project has no account, checkout or automatic ordering features. Keep retailer content, personal settings and HTTP captures out of source control.
