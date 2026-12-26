from shop import api, orders
from tests.helpers import ShopTest


class SelfServiceTests(ShopTest):
    def setUp(self):
        super().setUp()
        self.order = orders.place_order(self.conn, self.ann, [(self.mug, 2)])

    def request(self, user, method, path, body=None):
        return api.handle(self.conn, user["id"], method, path, body)

    def test_history_and_invoice(self):
        self.assertEqual(self.request(self.ann, "GET", f"/orders/{self.order}/history")[1][0][1], "placed")
        self.assertIn("Total 29.95", self.request(self.ann, "GET", f"/orders/{self.order}/invoice")[1]["text"])

    def test_a_product_can_be_returned(self):
        self.assertEqual(self.request(self.ann, "POST", f"/orders/{self.order}/returns", {"product": self.mug, "quantity": 1})[0], 200)
        self.assertEqual(self.stock(self.mug), 9)

    def test_the_account_can_be_changed(self):
        self.assertEqual(self.request(self.ann, "PATCH", "/account", {"email": "new@example.com"})[0], 200)

    def test_staff_can_search(self):
        self.assertEqual(self.request(self.staff, "GET", "/customers", {"text": "bob"})[1][0]["name"], "Bob")
        self.assertEqual(len(self.request(self.staff, "GET", "/stock")[1]), 2)
