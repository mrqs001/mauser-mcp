# Mauser.pt catalogue audit

Reviewed 15 December 2026. All counts describe observations. Page captures came from different times, so a price, quantity or ranking can differ on the next visit.

## Historical coverage study

The sitemap counts below were measured once during research. The server works entirely from live searches and detail pages. It has no sitemap dependency.

[Mauser's robots file](https://mauser.pt/robots.txt) points to a [sitemap index](https://mauser.pt/sitemap.xml). I fetched the three published XML documents and parsed the primary Portuguese `loc` in each URL record. Alternate-language links and image locations refer to the same entry. Counting them as products would inflate coverage.

| Source | Measured coverage | Useful for |
| --- | --- | --- |
| [Products](https://mauser.pt/sitemap/products) | 44,602 distinct references in 35,964,671 bytes. All had a modification field, 44,313 an image element. | Reference → canonical URL, candidate words, change hints |
| [Categories](https://mauser.pt/sitemap/categories) | 2,596 URLs including the homepage, 23 first-level paths, depth up to six. 2,579 entries carried a modification field. | Navigating known destinations and validating paths |
| [Brands](https://mauser.pt/sitemap/brands) | 585 distinct landing pages, 542 with a modification field | Recognising brand spellings and links |

The product feed supplies no price, available quantity, sales unit, verified manufacturer number or category memberships. A modification time does not establish when stock changed. Some products have no listed image. Use manufacturer documentation for engineering decisions.

### Identity and search traps

- 44,581 primary paths had an eight-character reference. Another 21 ended in `R1`. In 17 cases the base reference was also present. [095-2178R1](https://mauser.pt/095-2178R1/xiaomi-pfj4151eu-xiaomi-tv-box-s-2-geracao-4k-google-tv-recondicionado) is a separately listed refurbished item. Preserve the suffix and verify the condition on the page.
- 700 references share 302 repeated slugs. Even a perfect textual match cannot safely merge two references. For example, `096-6653` and `096-6711` have identical slugs for a Grove encoder.
- A literal substring search for `SG90` returns five paths, including a `PSG9080` signal generator. Whole-token matching leaves four candidates, with 180° and 360° variants and both single and twin packs. Check motion type, connectors and pack contents before proposing a substitute.
- `M5Stack Dial` gives one URL candidate. `K130-V11` gives zero. The [Dial page](https://mauser.pt/095-5996/m5stack-dial-v1-1-botao-rotativo-inteligente-com-m5stamps3a-e-ecra-tatil-redondo-1-28) uses that manufacturer identifier inside its specifications and `095-5996` as its Mauser reference. The same page lists device and package dimensions separately, plus links to [manufacturer documentation](https://docs.m5stack.com/en/core/Dial_v1.1) and videos.
- The [USB data cable](https://mauser.pt/047-6021/ugreen-60126-cabo-usb-a-usb-c-quick-charge-18w-480mbps-revestido-a-nylon-1-metro) exposes three separate identifiers. The Mauser reference is `047-6021`, the UGREEN model is `60126` and the EAN is `6957303861262`. Keep them as strings with evidence.

### Where to look for parts

The [homepage](https://mauser.pt/) displayed 22 department links. The category sitemap has an additional first-level `/peliculas` path. Across the tree, 34 paths had no immediate parent URL in that file. Within the Maker prefix there were 118 paths including the root and 25 direct children. A menu can also point outside its own subtree. Following Servos from [Maker → Motors](https://mauser.pt/desenvolvimento-e-maker/motores) led to [Electronics → Motors → Servos](https://mauser.pt/eletronica/motores/servos). Follow the links the current menu supplies, even when they cross departments.

| Shopping intent | Destination | Page total observed |
| --- | --- | ---: |
| Prototyping, development boards and modules | [Maker](https://mauser.pt/desenvolvimento-e-maker?page=2) | 3,661 |
| Integrated displays and controllers | [M5Stack](https://mauser.pt/desenvolvimento-e-maker/m5stack-kits-esp32) | 233 |
| Physical inputs and sensing | [Sensors](https://mauser.pt/desenvolvimento-e-maker/sensores) · [Encoders](https://mauser.pt/desenvolvimento-e-maker/sensores/encoders-codificadores) | 560 · 3 |
| Motion | [Motors](https://mauser.pt/desenvolvimento-e-maker/motores) · [Servos](https://mauser.pt/eletronica/motores/servos) | 131 · 16 |
| Housings | [Project boxes](https://mauser.pt/desenvolvimento-e-maker/caixas-p-montagens) | 104 |
| Discrete parts, passives, ICs | [Electronics](https://mauser.pt/eletronica) | 16,428 |
| Connectors and cables | [Fichas e Cabos](https://mauser.pt/fichas-e-cabos) | 7,194 |
| Adapters and converters | [Power supplies](https://mauser.pt/fontes-de-alimentacao) | 1,599 |
| Filament and printer accessories | [3D printing](https://mauser.pt/impressao-3d) | 594 |

These totals overlap. A brand facet can also encompass products outside a similarly named subcategory. The Maker page showed 253 items under the M5Stack brand facet, while its dedicated category showed 233. Search across the catalogue before narrowing to one department.

## What pages and interactions actually provide

**Pagination.** I checked Maker pages [1](https://mauser.pt/desenvolvimento-e-maker), [2](https://mauser.pt/desenvolvimento-e-maker?page=2) and [3](https://mauser.pt/desenvolvimento-e-maker?page=3). Each returned 24 references. The 72 were distinct and all 72 appeared in the product sitemap. Page 2's previous and next links targeted the base category and page 3. A client can request page 2 directly. Treat 24 as an observation. Verify returned page identity and detect repeats. The sample does not establish stable ordering or identical behaviour for text search.

**Listing controls.** Sampled pages exposed price bounds, promotion and stock toggles, location, brand and category values. Counts are conditional on the result set. A label, a query parameter and a server-side filter token can all be different. The page also has a VAT display toggle. Product cards can show a reference price alongside an offer. Use the actual sale field and check the tax basis on the product page.

**Stock.** A listing may only invite the reader to check stock. The detail page can show an online count, a separate row for each of [seven stores](https://mauser.pt/stores), and a clock time. The [400-contact breadboard](https://mauser.pt/096-7935/placa-de-ensaio-bread-board-400-contactos) showed online unavailability and six in Funchal. Some sold-out rows displayed negative numbers. The [SG90](https://mauser.pt/096-6477/motor-micro-servo-4-8v-6v-dc-sg90-180) showed the same pattern, plus a datasheet link. Preserve an explicit sold-out state as zero sellable units. Keep missing or ambiguous quantities unknown. A clock without a date cannot establish UTC freshness.

**Pricing and sale units.** Each of the following changes a real bill of materials.

| Page | Observation | Implication |
| --- | --- | --- |
| [Protoboard](https://mauser.pt/096-6400/placa-protoboard-50x70mm-432-furos) | €0.95 normally, €0.57 each at 20, €0.54 at 50 | Twenty boards cost an estimated €11.40. Select the final tier value, never the saving column. |
| [0603 resistor](https://mauser.pt/104-0063/resistencia-smd-0603-10kr-100mw) | €0.098 each, multiples of 10, by request | Twelve requested would imply 20 units and €1.96 if supplied. Keep the special-order warning. |
| [Coaxial cable](https://mauser.pt/016-0762/cabo-coaxial-rg11-tripla-blindagem-75-10-16mm-preto-metro-teleste-s1160beft) | €1.97 per metre, multiples of five, by request | Three metres would require five and cost an estimated €9.85. |
| [Maker page 2](https://mauser.pt/desenvolvimento-e-maker?page=2) | A set of ten jumper wires is sold as one unit | Keep pack contents separate from the number of sales units. |

## Technical evidence and remaining limits

### December search captures

Two user-supplied network traces provided eight successful autocomplete responses and seven successful partial form responses, including a pagination action. The checks read the captures offline. No trace, session token or captured page is required by the server.

- [Autocomplete](https://mauser.pt/api/search/autocomplete?q=shel) returned JSON with `q`, `corrected`, `queries`, `categories`, `brands`, `products`, `total` and `withTaxes`. The nonempty examples returned four product candidates, six suggested queries, three categories and two brands each. The service may return different counts for other queries. Candidates include title, reference, relative link, thumbnail, display price, sales unit and a cart flag. They carry no stock counts.
- The full search used a form input event posted to [index.xhtml](https://mauser.pt/index.xhtml). XML updates included the result content and refreshed form state. For `ole`, autocomplete reported 103 candidates while the full listing reported 313. For `ol`, the listing explicitly returned no matches while autocomplete still had suggestions. Keep the two scopes separate.
- For `oled`, both sources reported 103. Autocomplete's four references and prices matched the first four full-search cards. The first page contained 24 distinct cards. The second trace included the actual “Mostrar Mais” action, which returned an updated result form with 48 distinct cards, including the same first 24. Across the 48, 40 asked the user to check stock and eight indicated unavailability. None confirmed a quantity.
- The request builder matched the decoded fields of all seven recorded submissions when supplied with their immediately preceding form state. Mocked HTTP playback independently checked preview, first-page search and retrieval from offset 24. The reader ignores executable script blocks.
- The initial HTTP client encountered HTTP 403 on a fresh autocomplete request. The direct client was tested separately after the capture analysis.

### Live integration check

The [direct client](transport.py) completed a live stdio run of all six tools on 15 December 2026. Checks covered autocomplete, an in-stock search sorted by price with offset 24, the second Maker page, a product detail and a two-line bill. Separate calls verified store and brand filters, a promotion, cross-department navigation to Servos and a bill containing order multiples and quantity discounts. These observations apply to the sampled routes and time of the test.

The site uses different messages for an empty search and an empty filtered result. Both are recognized. An empty filtered result keeps its constraints. Product forms can also contain recommended items with their own prices and identifiers. The reader scopes sale terms and stock to the primary product.

### Earlier audit

The July 2026 protocol audit covered one retained full catalogue HTML response. The capture has 748 requests across five page states. Of these, 455 went to the CDN and 232 to the main site. Fourteen were XML responses from `POST /index.xhtml`. The 14 response bodies are absent from this capture. Only request fields, response metadata and the retained HTML support the conclusions below. No cookies or request bodies are included here.

- The retained leaf page yielded 16 parsed references against a declared 16, seven stores, seven brands, two category tokens and five sort choices. The sorts were relevance, new arrivals, ascending price, descending price and best sellers.
- The recorded browser sent Jakarta Faces partial form requests with view state, source, execute and render targets. Four "more" requests showed growing response sizes from 331,650 to 754,694 bytes. A slider submission changed the lower bound and two checkbox submissions toggled the stock token. Sizes alone cannot prove the contents of those XML updates.
- Direct HTTPS probes of search and product detail routes both returned HTTP 403 from the development machine. The public web reader could display product pages with online and store-level quantities. A failed request cannot establish that an item is unavailable.
- The synthetic tests guard against two-decimal truncation, suffix loss and substring matching where `Sem stock` could be mistaken for an available item. They also cover missing quantities, duplicate lines and stock changing between calls.

## Publication boundary

[Mauser’s terms](https://mauser.pt/termos-e-condicoes) cover price and stock changes in section 2 and require written permission for copying or reproducing website, catalogue and manual content in section 7. A sitemap describes discoverability. It does not settle reuse rights. Keep the public project to original code, links, analysis and synthetic fixtures. Clarify permitted automated use, retention and any feed or API arrangements with Mauser before operating a shared service or redistributing data. No catalogue mirror, photos, manuals, credentials, private routing details or network captures belong in the repository.
