from decimal import Decimal
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree as ET

from jsonschema import Draft202012Validator

from audit import audit, search
from rules import price_eur, quote_line, stock


def sitemap(*paths):
    entries = "".join(
        f'<url><loc>https://mauser.pt/{p}</loc><image:image><image:loc>https://cdn.mauser.pt/ignore</image:loc>'
        '</image:image><lastmod>2026-01-01</lastmod></url>' for p in paths
    )
    return ('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
            f'xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">{entries}</urlset>')


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.file = self.directory / "products.xml"
        self.file.write_text(sitemap("000-0001/modulo-sg90", "000-0001R1/modulo-sg90", "000-0002/psg9080"))
        (self.directory / "categories.xml").write_text(sitemap("", "maker", "maker/motors/servo"))
        (self.directory / "brands.xml").write_text(sitemap("sample"))

    def test_primary_urls_and_siblings(self):
        stats, products = audit(self.directory)
        self.assertEqual(len(products), 3)
        self.assertEqual(stats["products"]["variants_with_base"], 1)
        self.assertEqual(stats["products"]["refs_sharing_slug"], 2)
        self.assertEqual(stats["categories"]["missing_parent"], 1)
        self.assertEqual(stats["categories"]["non_root"], 2)
        self.assertEqual(stats["brands"]["urls"], 1)

    def test_exact_ref_never_falls_back_to_variant(self):
        products = audit(self.directory)[1]
        self.assertEqual(search(products, "000-0001r1")["products"][0]["sku"], "000-0001R1")
        self.assertEqual(search(products, "000-0001R2")["total_candidates"], 0)

    def test_token_boundaries_accents_and_limit(self):
        products = audit(self.directory)[1]
        self.assertEqual(search(products, "SG90")["total_candidates"], 2)
        result = search(products, "Módulo sg90", limit=1)
        self.assertEqual(len(result["products"]), 1)
        self.assertNotIn("price_eur", result["products"][0])

    def test_reject_ambiguous_or_foreign_data(self):
        for xml in (sitemap(), sitemap("000-0001/a", "000-0001/b"), sitemap("000-0001/../path"),
                    sitemap("000-0001/a").replace("mauser.pt/", "mauser.pt.example/"),
                    "<html/>", sitemap("000-0001/a")[:-12]):
            self.file.write_text(xml)
            with self.assertRaises((ValueError, ET.ParseError)):
                audit(self.directory)


class RuleTests(unittest.TestCase):
    def test_preserve_fractional_cents(self):
        self.assertEqual(price_eur("€ 0,098"), Decimal("0.098"))
        self.assertEqual(price_eur("€ 1.059,35"), Decimal("1059.35"))
        with self.assertRaises(ValueError):
            price_eur("€ 0,98 € 0,61")

    def test_stock_labels(self):
        for label in ("Sem stock", "Indisponível", "-4 Esgotado", "0 Esgotado"):
            self.assertEqual(stock(label), ("unavailable", 0))
        self.assertEqual(stock("Ver stock"), ("unknown", None))
        self.assertEqual(stock("Ver stock (51 unidades online)"), ("available", 51))
        self.assertEqual(stock("1 Unidade"), ("available", 1))
        self.assertEqual(stock("Por Encomenda"), ("special_order", None))

    def test_step_before_tier_and_stock(self):
        line = quote_line(19, 10, {1: Decimal("0.098"), 20: Decimal("0.085")}, stock("19 Unidades"))
        self.assertEqual(line, {"requested": 19, "order_quantity": 20, "extra": 1,
                                "tier_from": 20, "unit_price_eur": "0.085",
                                "line_eur": "1.700", "coverage": "short"})

    def test_stock_unknown_is_not_confirmation(self):
        for label in ("Em Stock", "Ver stock"):
            self.assertEqual(quote_line(1, 1, {1: Decimal("1")}, stock(label))["coverage"], "unknown")
        self.assertEqual(quote_line(3, 5, {1: Decimal("1.97")}, stock("Por Encomenda"))["coverage"],
                         "special_order")


class ContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = json.loads((Path(__file__).resolve().parents[1] / "tools.json").read_text())
        cls.tools = {tool["name"]: tool for tool in data["tools"]}

    def valid(self, tool, **args):
        return Draft202012Validator(self.tools[tool]["inputSchema"]).is_valid(args)

    def test_schemas_and_annotations(self):
        self.assertEqual(len(self.tools), 6)
        for tool in self.tools.values():
            Draft202012Validator.check_schema(tool["inputSchema"])
            self.assertTrue(tool["annotations"]["readOnlyHint"])
            self.assertFalse(tool["annotations"]["destructiveHint"])
            self.assertFalse(self.valid(tool["name"], arbitrary="value"))

    def test_listing_modes(self):
        self.assertTrue(self.valid("search_products", query="M5Stack Dial"))
        self.assertFalse(self.valid("search_products", query="M5Stack Dial", filters={"in_stock": True}))
        self.assertTrue(self.valid("search_products", query="M5Stack", mode="site", filters={"brands": ["example"]}))
        self.assertTrue(self.valid("browse_category", path="/desenvolvimento-e-maker", page=2))
        self.assertFalse(self.valid("browse_category", path="//example.com"))
        self.assertTrue(self.valid("list_categories"))
        self.assertTrue(self.valid("mauser_status"))

    def test_product_and_bom(self):
        self.assertTrue(self.valid("get_product", sku_or_url="000-0001R1"))
        self.assertFalse(self.valid("get_product", sku_or_url="https://mauser.pt.example/000-0001/a"))
        lines = [{"sku": "000-0001", "quantity": 1, "unit": "und"}]
        self.assertTrue(self.valid("check_bom", channel="online", lines=lines))
        self.assertTrue(self.valid("check_bom", channel="store", store="Lisboa", lines=lines))
        self.assertFalse(self.valid("check_bom", channel="store", lines=lines))
        self.assertFalse(self.valid("check_bom", channel="online", store="Lisboa", lines=lines))
        self.assertFalse(self.valid("check_bom", channel="online", lines=lines * 13))
        self.assertFalse(self.valid("check_bom", channel="online", lines=[dict(lines[0], quantity=0)]))


if __name__ == "__main__":
    unittest.main()
