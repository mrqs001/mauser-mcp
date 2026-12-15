from decimal import Decimal
import json
from pathlib import Path
import unittest

from jsonschema import Draft202012Validator

from rules import coverage, price_eur, quote_line, stock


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
        line = quote_line(19, 10, {1: Decimal("0.098"), 20: Decimal("0.085")})
        self.assertEqual(line, {"requested": 19, "order_quantity": 20, "extra": 1,
                                "tier_from": 20, "unit_price_eur": "0.085",
                                "line_eur": "1.700"})
        self.assertEqual(coverage(line["order_quantity"], stock("19 Unidades")), "short")

    def test_stock_unknown_is_not_confirmation(self):
        for label in ("Em Stock", "Ver stock"):
            self.assertEqual(coverage(1, stock(label)), "unknown")
        self.assertEqual(coverage(5, stock("Por Encomenda")),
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

    def test_live_search_only(self):
        self.assertTrue(self.valid("search_products", query="M5Stack Dial"))
        self.assertTrue(self.valid("search_products", query="M5Stack Dial", filters={"in_stock": True}))
        self.assertFalse(self.valid("search_products", query="M5Stack", mode="index"))
        self.assertTrue(self.valid("search_products", query="M5Stack", filters={"brands": ["example"]}))
        self.assertTrue(self.valid("browse_category", path="/desenvolvimento-e-maker", page=2))
        self.assertFalse(self.valid("browse_category", path="//example.com"))
        self.assertTrue(self.valid("list_categories"))
        self.assertTrue(self.valid("mauser_status"))

    def test_product_and_bom(self):
        self.assertTrue(self.valid("get_product", sku_or_url="000-0001R1"))
        self.assertFalse(self.valid("get_product", sku_or_url="https://mauser.pt.example/000-0001/a"))
        lines = [{"sku": "000-0001", "quantity": 1, "unit": "und"}]
        self.assertTrue(self.valid("check_bom", lines=lines))
        self.assertTrue(self.valid("check_bom", channel="all", lines=lines))
        self.assertFalse(self.valid("check_bom", store="Lisboa", lines=lines))
        self.assertTrue(self.valid("check_bom", channel="online", lines=lines))
        self.assertTrue(self.valid("check_bom", channel="store", store="Lisboa", lines=lines))
        self.assertFalse(self.valid("check_bom", channel="store", lines=lines))
        self.assertFalse(self.valid("check_bom", channel="online", store="Lisboa", lines=lines))
        self.assertFalse(self.valid("check_bom", channel="online", lines=lines * 13))
        self.assertFalse(self.valid("check_bom", channel="online", lines=[dict(lines[0], quantity=0)]))


if __name__ == "__main__":
    unittest.main()
