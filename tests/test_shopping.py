from dataclasses import replace
from decimal import Decimal
import unittest

from shopping import Product, SiteUnavailable, check_bom


A = "000-0001"
B = "000-0002"


def request(sku, quantity=1, **options):
    return {"sku": sku, "unit": "und", "quantity": quantity, **options}


def read(sku):
    return Product(
        sku=sku, url=f"https://mauser.pt/{sku}/example", name="Example part",
        observed_at="2026-01-01T10:00:00Z", stock_time_label="10:00", unit="und", step=1,
        tiers={1: Decimal("1.005"), 4: Decimal("0.90")}, online="Ver stock (4 unidades online)",
        stores={"North": "4 Unidades", "South": "1 Unidade" if sku == A else "0 Esgotado"},
    )


class ShoppingTests(unittest.TestCase):
    def test_complete_channels_and_stock_per_line(self):
        out = check_bom([request(A), request(B)], fetch_product=read)
        self.assertEqual(out["complete_channels"], ["online", "North"])
        self.assertEqual(out["coverage"]["South"], "incomplete")
        self.assertEqual(out["lines"][1]["stock"]["South"]["missing"], 1)
        self.assertEqual(out["estimate_eur"], "2.01")
        self.assertEqual(out["lines"][0]["stock_time_label"], "10:00")
        self.assertFalse(out["partial"])

    def test_merge_duplicates_then_step_then_tier_and_recheck(self):
        calls = []
        def reader(sku):
            calls.append(sku)
            return replace(read(sku), step=2, online="4 Unidades" if len(calls) == 1 else "3 Unidades")
        items = [request(A, 1), request(A, 2)]
        one = check_bom(items, fetch_product=reader, channel="online")
        two = check_bom(items, fetch_product=reader, channel="online")
        self.assertEqual(calls, [A, A])
        self.assertEqual(one["estimate_eur"], "3.60")
        self.assertEqual(one["lines"][0]["extra"], 1)
        self.assertEqual(one["coverage"], {"online": "complete"})
        self.assertEqual(two["coverage"], {"online": "incomplete"})

    def test_missing_location_is_unknown(self):
        def reader(sku):
            return read(A) if sku == A else replace(read(B), stores={"South": "4 Unidades"})
        out = check_bom([request(A), request(B)], fetch_product=reader, channel="store", store="North")
        self.assertEqual(out["coverage"], {"North": "unknown"})
        self.assertTrue(out["partial"])

    def test_whole_store_panel_missing(self):
        def reader(sku):
            return replace(read(sku), stores={})
        out = check_bom([request(A)], fetch_product=reader)
        self.assertTrue(out["partial"])
        self.assertEqual(out["complete_channels"], ["online"])
        online = check_bom([request(A)], fetch_product=reader, channel="online")
        self.assertFalse(online["partial"])

    def test_no_pooling_between_stores(self):
        def reader(sku):
            return replace(read(sku), online="Sem stock", stores={"North": "2 Unidades", "South": "2 Unidades"})
        out = check_bom([request(A, 4)], fetch_product=reader)
        self.assertEqual(out["complete_channels"], [])
        self.assertEqual(out["estimate_eur"], "3.60")

    def test_independent_stock_and_price(self):
        out = check_bom([request(A), request(B)], fetch_product=lambda sku:
                        read(sku) if sku == A else replace(read(sku), tiers=None))
        self.assertEqual(out["priced_subtotal_eur"], "1.01")
        self.assertIsNone(out["estimate_eur"])
        self.assertEqual(out["coverage"]["online"], "complete")
        self.assertTrue(out["partial"])

    def test_preserve_verified_rows_on_site_failure(self):
        def reader(sku):
            if sku == B:
                raise SiteUnavailable
            self.assertEqual(sku, A)
            return read(A)
        result = check_bom([request(A), request(B), request("000-0003")], fetch_product=reader)
        self.assertEqual([x.get("issue") for x in result["lines"]], [None, "site_unavailable", "unchecked"])
        self.assertEqual(result["coverage"]["online"], "unknown")
        self.assertIsNone(result["estimate_eur"])

    def test_never_substitute_refurbished_item(self):
        out = check_bom([request(A)], fetch_product=lambda sku: read(sku + "R1"))
        self.assertEqual(out["lines"][0]["issue"], "identity_mismatch")
        self.assertEqual(out["complete_channels"], [])

    def test_exact_url_avoids_search(self):
        calls = []
        def reader(arg):
            calls.append(arg)
            return read(A)
        check_bom([request(A, url=read(A).url)], fetch_product=reader)
        self.assertEqual(calls, [read(A).url])

    def test_bad_input_before_network(self):
        for items in ([request(A), request(A, unit="m")], [request(A, url=read(B).url)],
                      [request(A, url="https://mauser.pt.example/000-0001/example")],
                      [request(A, 10000), request(A)], [request(A, 0)]):
            with self.assertRaises(ValueError):
                check_bom(items, fetch_product=self.fail)

    def test_unknown_quantity_is_not_zero(self):
        for details in ({"online": "Ver stock"}, {"unit": "m"}, {"step": None}):
            out = check_bom([request(A)], fetch_product=lambda sku: replace(read(sku), **details))
            self.assertEqual(out["coverage"]["online"], "unknown")
            self.assertTrue(out["partial"])
