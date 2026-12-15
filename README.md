# Mauser MCP · design and catalogue audit

An unofficial, read-only design for sourcing electronics at [Mauser.pt](https://mauser.pt/). A useful first question is “Can I buy all the parts for a USB desk dial at one store, and what would I pay?”

**Status** · The site audit, proposed MCP tool definitions and offline experiments are ready. This repository does not run a live MCP server. It includes no retailer catalogue, account access or checkout integration.

## Why separate discovery from stock checks?

The published sitemap contained **44,602 distinct product references** in the 15 December 2026 audit. The words in the URLs are enough to find many candidates locally. Opening the individual product page lets an assistant check whether the price is per metre, how many units a store has and which manufacturer code matches the part.

For example, the [M5Stack Dial](https://mauser.pt/095-5996/m5stack-dial-v1-1-botao-rotativo-inteligente-com-m5stamps3a-e-ecra-tatil-redondo-1-28) and [USB-A to USB-C data cable](https://mauser.pt/047-6021/ugreen-60126-cabo-usb-a-usb-c-quick-charge-18w-480mbps-revestido-a-nylon-1-metro) showed €36.60 and €8.00 in separate page observations. That makes **€44.60** including displayed VAT, before delivery. The pages indicated positive online counts for both. Lisboa showed two cables and zero Dials. A pickup request there would have failed even though a simple online stock filter looked promising. Always recheck the selected channel.

| Start here | What you get |
| --- | --- |
| [Website audit](WEBSITE.md) | Coverage, real product edge cases, observed form behaviour and access limits |
| [MCP design](DESIGN.md) | Tool contracts, data flow, failure handling and implementation order |
| [Proposed tools/list response](tools.json) | Six tool descriptions, input schemas and read-only annotations |
| [Sitemap experiment](audit.py) | Local reference lookup and candidate search, with no network calls |
| [Pricing and inventory examples](rules.py) | Exact decimal arithmetic, sales multiples and Portuguese stock labels |

## Reproduce the offline experiment

Use Python 3.11 or newer. The audit uses the standard library. If you have local copies of the three XML files linked from the [sitemap index](https://mauser.pt/sitemap.xml), put them in a private directory as `products.xml`, `categories.xml` and `brands.xml`. Review [Mauser’s terms](https://mauser.pt/termos-e-condicoes) before using or retaining the data.

```sh
python3 audit.py /path/to/private-directory 'M5Stack Dial' 'K130-V11' 'SG90' '095-2178R1'
```

The result contains aggregate counts and up to five URLs per query. In the reviewed snapshot the four queries returned 1, 0, 4 and 1 candidates respectively. The second query is an example of a legitimate manufacturer identifier absent from the slug index. The experiment deliberately omits price and stock.

### Run the tests without a catalogue

```sh
python3 -m venv .venv
.venv/bin/python -m pip install 'jsonschema>=4.18,<5'
.venv/bin/python -m unittest discover -s tests -v
```

The tests use synthetic records. They exercise strict reference matching, Portuguese price and inventory parsing, sales multiples and tiers, URL rejection and the six proposed MCP input schemas. They make no requests to Mauser.

## Scope of a public release

Keep the integration local, deterministic and opt-in. Ask Mauser about supported programmatic access and acceptable reuse before running a shared service. Keep generated indexes, screenshots, full product descriptions, manuals, cookies and network captures out of source control. This independent project does not claim endorsement by Mauser.
