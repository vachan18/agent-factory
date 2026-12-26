from shop import orders
from shop.errors import Conflict, NotFound
from tests.helpers import ShopTest


class CancelTests(ShopTest):
    def setUp(self):
        super().setUp()
        self.order = orders.place_order(self.conn, self.ann, [(self.mug, 1), (self.plate, 1)])

    def test_a_customer_cancels_an_order(self):
        orders.cancel(self.conn, self.ann, self.order)
        self.assertEqual(orders.get_order(self.conn, self.order)["status"], "cancelled")

    def test_the_products_go_back_in_stock(self):
        orders.cancel(self.conn, self.ann, self.order)
        self.assertEqual((self.stock(self.mug), self.stock(self.plate)), (10, 3))

    def test_the_customer_gets_a_refund(self):
        orders.cancel(self.conn, self.ann, self.order)
        self.assertGreater(orders.refunded_cents(self.conn, self.order), 0)

    def test_the_order_of_someone_else(self):
        with self.assertRaises(NotFound):
            orders.cancel(self.conn, self.bob, self.order)

    def test_an_order_that_was_sent(self):
        orders.set_status(self.conn, self.staff, self.order, "sent")
        with self.assertRaises(Conflict):
            orders.cancel(self.conn, self.ann, self.order)

    def test_cancelling_twice(self):
        orders.cancel(self.conn, self.ann, self.order)
        with self.assertRaises(Conflict):
            orders.cancel(self.conn, self.ann, self.order)
