from shop import api, orders
from tests.helpers import ShopTest


class SelfServiceTests(ShopTest):
    def setUp(self):
        super().setUp()
        self.order = orders.place_order(self.conn, self.ann, [(self.mug, 2)])

    def request(self, user, method, path, body=None):
        return api.handle(self.conn, user["id"], method, path, body)

    def test_history_and_invoices(self):
        self.assertEqual(self.request(self.ann, "GET", f"/orders/{self.order}/history")[1][0][1], "placed")
        self.assertIn("Total 29.95", self.request(self.ann, "POST", "/invoices", {"orders": [self.order]})[1]["text"])
        self.assertEqual(self.request(self.bob, "POST", "/invoices", {"orders": [self.order]})[0], 404)

    def test_the_list_of_orders(self):
        self.assertEqual([order["id"] for order in self.request(self.ann, "GET", "/orders")[1]], [self.order])
        self.assertEqual([order["id"] for order in self.request(self.staff, "GET", "/orders", {"customer": self.ann["id"]})[1]], [self.order])

    def test_an_order_can_be_changed(self):
        self.assertEqual(self.request(self.ann, "PATCH", f"/orders/{self.order}/lines", {"product": self.mug, "quantity": 3})[0], 200)
        self.assertEqual((self.stock(self.mug), orders.get_order(self.conn, self.order)["total_cents"]), (7, 4245))

    def test_an_order_can_be_cancelled(self):
        self.assertEqual(self.request(self.ann, "POST", f"/orders/{self.order}/cancel")[0], 200)
        self.assertEqual((self.stock(self.mug), orders.refunded_cents(self.conn, self.order)), (10, 2995))

    def test_products_can_be_returned(self):
        for expected in (200, 200, 400):
            status = self.request(self.ann, "POST", f"/orders/{self.order}/returns", {"product": self.mug, "quantity": 1})[0]
            self.assertEqual(status, expected)
        self.assertEqual(self.stock(self.mug), 10)

    def test_an_order_can_be_shared(self):
        key = self.request(self.ann, "POST", f"/orders/{self.order}/share")[1]["key"]
        self.assertEqual(self.request(self.bob, "GET", f"/shared/{key}")[1]["lines"], [["Mug", 2]])
        self.assertEqual(self.request(self.bob, "GET", f"/shared/{key}/invoice")[0], 200)
        self.request(self.ann, "DELETE", f"/orders/{self.order}/share")
        self.assertEqual(self.request(self.bob, "GET", f"/shared/{key}")[0], 404)

    def test_the_account_can_be_changed(self):
        self.assertEqual(self.request(self.ann, "PATCH", "/account", {"email": "new@example.com"})[0], 200)

    def test_staff(self):
        self.assertEqual(self.request(self.staff, "PUT", f"/orders/{self.order}/note", {"text": "Call first"})[0], 200)
        self.assertEqual(len(self.request(self.staff, "GET", "/stock")[1]), 2)
