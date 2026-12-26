from shop import orders
from shop.errors import Conflict, Forbidden, NotFound
from tests.helpers import ShopTest


class OrderTests(ShopTest):
    def test_an_order_has_a_total_with_shipping(self):
        order = orders.get_order(self.conn, orders.place_order(self.conn, self.ann, [(self.mug, 2)]))
        self.assertEqual((order["shipping_cents"], order["total_cents"]), (495, 2995))

    def test_an_order_takes_products_out_of_stock(self):
        orders.place_order(self.conn, self.ann, [(self.mug, 2), (self.plate, 1)])
        self.assertEqual((self.stock(self.mug), self.stock(self.plate)), (8, 2))

    def test_an_order_without_enough_stock_changes_nothing(self):
        with self.assertRaises(Conflict):
            orders.place_order(self.conn, self.ann, [(self.mug, 2), (self.plate, 4)])
        self.assertEqual(self.stock(self.mug), 10)
        self.assertEqual(orders.list_orders(self.conn, self.ann["id"]), [])

    def test_the_newest_order_comes_first(self):
        placed = [orders.place_order(self.conn, self.ann, [(self.mug, 1)]) for _ in range(3)]
        self.assertEqual([order["id"] for order in orders.list_orders(self.conn, self.ann["id"])], placed[::-1])

    def test_a_customer_cannot_see_the_order_of_someone_else(self):
        order_id = orders.place_order(self.conn, self.ann, [(self.mug, 1)])
        with self.assertRaises(NotFound):
            orders.own_order(self.conn, self.bob, order_id)

    def test_refunds_are_never_more_than_the_total(self):
        order_id = orders.place_order(self.conn, self.ann, [(self.plate, 1)])
        orders.refund(self.conn, self.staff, order_id, "20.00")
        with self.assertRaises(Conflict):
            orders.refund(self.conn, self.staff, order_id, "5.00")
        with self.assertRaises(Forbidden):
            orders.refund(self.conn, self.ann, order_id, "1.00")
