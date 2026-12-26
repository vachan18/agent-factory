from shop import api, invoices, money, orders, pricing, reports
from shop.errors import Invalid
from tests.helpers import ShopTest


class ShopTests(ShopTest):
    def test_amounts(self):
        self.assertEqual(money.to_cents("12.50"), 1250)
        self.assertEqual(money.show(5), "0.05")
        for text in ("abc", "nan", "inf"):
            with self.assertRaises(Invalid):
                money.to_cents(text)

    def test_shipping_is_free_for_a_large_order(self):
        self.assertEqual(pricing.shipping_cents("standard", 2000), 495)
        self.assertEqual(pricing.shipping_cents("standard", 8000), 0)

    def test_an_invoice_shows_each_product_and_the_total(self):
        text = invoices.invoice_text(self.conn, orders.place_order(self.conn, self.ann, [(self.mug, 2)]))
        self.assertIn("2 x Mug at 12.50", text)
        self.assertIn("Total 29.95", text)

    def test_monthly_sales_adds_up_the_orders(self):
        for _ in range(2):
            orders.place_order(self.conn, self.ann, [(self.plate, 1)])
        year = orders.now()[:4]
        self.assertEqual(list(reports.monthly_sales(self.conn, year).values()), [4990])

    def test_requests(self):
        status, placed = api.handle(self.conn, self.ann["id"], "POST", "/orders", {"items": [[self.mug, 1]]})
        self.assertEqual(status, 200)
        self.assertEqual(api.handle(self.conn, self.ann["id"], "GET", f"/orders/{placed['id']}")[0], 200)
        self.assertEqual(api.handle(self.conn, self.bob["id"], "GET", f"/orders/{placed['id']}")[0], 404)
        self.assertEqual(api.handle(self.conn, self.ann["id"], "POST", f"/orders/{placed['id']}/refunds", {"amount": "1.00"})[0], 403)
        self.assertEqual(api.handle(self.conn, self.ann["id"], "GET", "/nothing")[0], 404)
