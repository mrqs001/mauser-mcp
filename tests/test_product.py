"""Synthetic listings with a primary product, related products and store rows."""
from decimal import Decimal
import unittest

import httpx

from product import check_bom, get_product, parse_detail

SKU = "000-0001R1"
PATH = f"/{SKU}/sample"
URL = "https://mauser.pt" + PATH
DETAIL = f"""
<link rel="canonical" href="{URL}">
<script type="application/ld+json">
{{"@type":"Product","sku":"{SKU}","brand":{{"name":"Example"}},"mpn":"M-1",
"offers":{{"price":"0.098","priceCurrency":"EUR","itemCondition":"https://schema.org/RefurbishedCondition"}}}}
</script>
<form id="detail-form" class="detail-content">
  <div class="details-r"><div class="details sold-in-multiples">
    <h1>Example board</h1><div class="ids"><span class="sku-copy">{SKU}</span> EAN 0012345678901</div>
    <div class="short-description">Example summary</div>
    <div class="pvp"><span>€ 0,098</span><span class="unit">/und</span></div>
    <div class="last-pvp">€ 0,12</div>
    <div class="tax">IVA Incluído à Taxa de 23%<div class="promo-details">Example promotion</div></div>
    <div class="sold-in-multiples__disclaimer">Vendido em múltiplos de 10</div>
    <div class="discounts"><div class="d-row line">
      <span class="quantity">20+</span><span>€ 0,013</span><span class="end-col">€ 0,085</span>
    </div></div>
    <div class="stock-status"><div class="status">Ver stock (19 unidades online)</div></div>
    <div class="stock-stores__updated-at">Atualizado 11:06</div>
    <div class="stock-line"><b class="warehouse">North</b><span class="desc">20 Unidades</span></div>
    <div class="stock-line sold-out"><b class="warehouse">South</b><span class="desc">-2 Esgotado</span></div>
  </div></div>
  <div class="html-specs">HARDWARE:<br>• SKU: E01<br>• Size: 30 mm<br>
    PACKAGING:<br>• Size: 60 mm<br>INCLUI:<br>• 1 module<br>
    <a href="/product-files/file.pdf">▶ Manual</a><a href="javascript:invalid()">▶ Invalid</a>
  </div>
  <div class="gallery"><a href="https://cdn.mauser.pt/example.jpg">Photo</a></div>
  <div class="related"><span class="sku-copy">000-0009</span>
    <div class="pvp"><span>€ 9,00</span></div><div class="stock-line">Ignore</div>
  </div>
</form>"""


def page(html=DETAIL):
    return httpx.Response(200, text=html, headers={"content-type": "text/html"})


def line(sku=SKU, quantity=1):
    return {"sku": sku, "unit": "und", "quantity": quantity}


class ProductTests(unittest.TestCase):
    def test_exact_reference_technical_details_and_commercial_fields(self):
        item, d = parse_detail(DETAIL, SKU, URL)
        self.assertEqual(item.tiers, {1: Decimal("0.098"), 20: Decimal("0.085")})
        self.assertEqual(d["pricing"]["reference_price_eur"], "0.12")
        self.assertEqual(d["pricing"]["promotion"], "Example promotion")
        self.assertEqual(d["pricing"]["vat_rate_percent"], "23")
        self.assertEqual((item.step, item.unit, item.stock_time_label), (10, "und", "11:06"))
        self.assertEqual(d["online"]["quantity"], 19)
        self.assertEqual([s["quantity"] for s in d["stores"]], [20, 0])
        self.assertIn("negative_inventory:South", d["warnings"])
        self.assertEqual((d["brand"], d["mpn"], d["manufacturer_sku"]), ("Example", "M-1", "E01"))
        self.assertEqual(d["ean"], "0012345678901")
        self.assertEqual(d["condition"], "RefurbishedCondition")
        self.assertEqual([s["section"] for s in d["specs"] if s["key"] == "Size"], ["HARDWARE", "PACKAGING"])
        self.assertEqual(d["included"], ["1 module"])
        self.assertEqual(len(d["documents"]), 1)
        self.assertEqual(d["documents"][0]["url"], "https://mauser.pt/product-files/file.pdf")
        self.assertEqual(len(d["images"]), 1)
        self.assertFalse(d["partial"])

    def test_missing_or_conflicting_terms_never_cost_a_basket(self):
        for old, new in (("IVA Incluído", "Sem IVA"), ("0.098", "0.120"),
                         ("20+", "?"), ("múltiplos de 10", "lotes"), ("€ 0,098", "")):
            with self.subTest(old=old):
                out = check_bom([line()], interval=0,
                                transport=httpx.MockTransport(lambda req: page(DETAIL.replace(old, new))))
                self.assertIsNone(out["estimate_eur"])
                self.assertIsNone(out["vat_included"])
                self.assertTrue(out["partial"])

    def test_reject_stale_identity_and_wrong_destination(self):
        for old in (f'href="{URL}"', f'"sku":"{SKU}"', f'>{SKU}</span>'):
            with self.assertRaisesRegex(ValueError, "identity_mismatch"):
                parse_detail(DETAIL.replace(old, old.replace("R1", "")), SKU, URL)
        for target in ("https://example.org" + PATH, "//example.org" + PATH,
                       PATH.replace("R1", ""), PATH + "?other=1"):
            def handler(req):
                self.assertEqual(req.url.path, "/" + SKU)
                return httpx.Response(301, headers={"location": target})
            with self.assertRaisesRegex(ValueError, "identity_mismatch"):
                get_product(SKU, transport=httpx.MockTransport(handler), interval=0)

    def test_resolve_once_then_recheck_next_invocation(self):
        paths = []
        def handler(req):
            paths.append(req.url.path)
            if req.url.path == "/" + SKU:
                return httpx.Response(301, headers={"location": PATH})
            return page()
        lines = [line(quantity=9), line(quantity=3)]
        for _ in range(2):
            out = check_bom(lines, interval=0, transport=httpx.MockTransport(handler))
            self.assertEqual(out["estimate_eur"], "1.70")
            self.assertEqual(out["complete_channels"], ["North"])
            self.assertEqual(out["lines"][0]["stock"]["online"]["missing"], 1)
        self.assertEqual(paths, ["/"+SKU, PATH] * 2)
        out = check_bom([dict(line(), url=URL)], channel="store", store=" north ",
                        interval=0, transport=httpx.MockTransport(handler))
        self.assertEqual(out["coverage"], {"North": "complete"})
        self.assertEqual(len(paths), 5)

    def test_bad_products_are_isolated_but_a_site_failure_stops_the_batch(self):
        responses = iter([httpx.Response(404), page(), page(), httpx.Response(429)])
        out = check_bom([line("000-0002"), line("000-0003"), line(), line("000-0004"),
                         line("000-0005")], interval=0,
                        transport=httpx.MockTransport(lambda req: next(responses)))
        self.assertEqual([row.get("issue") for row in out["lines"]],
                         ["not_found", "identity_mismatch", None, "site_unavailable", "unchecked"])
        self.assertEqual(out["lines"][3]["reason"], "rate_limited")
        self.assertEqual(len(out["unresolved"]), 4)
        self.assertEqual(out["priced_subtotal_eur"], "0.98")
        self.assertIsNone(out["estimate_eur"])
        self.assertTrue(out["partial"])

    def test_unknown_counts_stay_unknown(self):
        x = DETAIL.replace("Ver stock (19 unidades online)", "Em Stock")
        info = get_product(URL, transport=httpx.MockTransport(lambda req: page(x)), interval=0)
        self.assertTrue(info["partial"])
        self.assertIsNone(info["online"]["quantity"])
