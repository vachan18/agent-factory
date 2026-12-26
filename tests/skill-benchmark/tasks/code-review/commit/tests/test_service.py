from shop import api, catalog, orders, reports
from shop.errors import Invalid
from tests.helpers import ShopTest


class ServiceTests(ShopTest):
    def request(self, user, method, path, body=None):
        return api.handle(self.conn, user["id"], method, path, body)

    def test_a_quote_is_what_the_order_costs(self):
        self.assertEqual(self.request(self.ann, "POST", "/quotes", {"items": [[self.mug, 2]]}), (200, {"total_cents": 2995}))

    def test_an_unknown_shipping_method_changes_nothing(self):
        with self.assertRaises(Invalid):
            orders.place_order(self.conn, self.ann, [(self.mug, 2)], "pigeon")
        self.assertEqual(self.stock(self.mug), 10)
        self.assertEqual(orders.list_orders(self.conn, self.ann), [])

    def test_a_page_of_orders(self):
        order_id = orders.place_order(self.conn, self.ann, [(self.mug, 1)])
        status, page = self.request(self.ann, "GET", "/orders")
        self.assertEqual((status, [order["id"] for order in page["orders"]], page["more"]), (200, [order_id], False))

    def test_the_overview_counts_products(self):
        order_id = orders.place_order(self.conn, self.ann, [(self.mug, 2), (self.plate, 1)])
        self.assertEqual(orders.overview(self.conn, self.ann), [(order_id, "new", 3)])

    def test_what_to_pack(self):
        order_id = orders.place_order(self.conn, self.ann, [(self.mug, 2), (self.plate, 1)])
        self.assertEqual(orders.packing_list(self.conn, [order_id]), {order_id: [("Mug", 2), ("Plate", 1)]})

    def test_products_can_be_sorted(self):
        self.assertEqual([product["name"] for product in catalog.list_products(self.conn, "stock")], ["Plate", "Mug"])
        with self.assertRaises(Invalid):
            catalog.list_products(self.conn, "colour")

    def test_sold_products(self):
        for _ in range(2):
            orders.place_order(self.conn, self.ann, [(self.mug, 2)])
        self.assertEqual(reports.sold_products(self.conn), {self.mug: 4})

    def test_the_yearly_export_has_the_amount(self):
        orders.place_order(self.conn, self.ann, [(self.mug, 2)])
        self.assertIn(",29.95\n", self.request(self.staff, "GET", f"/export/{orders.now()[:4]}")[1]["text"])
