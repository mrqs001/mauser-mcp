# Mauser MCP · live parts sourcing

An unofficial, read-only MCP design for turning an electronics project into a shopping list at [Mauser.pt](https://mauser.pt/).

**The design calls Mauser on demand for every search and stock check.** There is no catalogue download, local product index, background sync or cross-request price cache. An agent can keep the shopping list in the user's project. The server discards its working data when each call finishes.

## From a project idea to a list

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

**Implementation status** · The search and shopping-list logic are tested with synthetic inputs. The Mauser reader and MCP transport still need implementation. Direct requests to search, product and autocomplete routes received HTTP 403 in the development environment. The public web reader could display product pages. The autocomplete response format remains unverified, so suggestions are disabled by default.

## Offline tests

Use Python 3.11 or newer. These tests use synthetic observations and require no website connection.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install 'jsonschema>=4.18,<5'
.venv/bin/python -m unittest discover -s tests -v
```

The tests cover repeat calls with changing inventory, exact references and variants, duplicate lines, order multiples, discounts, per-store shortages, missing quantities, invalid URLs, partial failures and the proposed input schemas.

The project has no account, checkout or automatic ordering features. Keep retailer content, personal settings and HTTP captures out of source control.
