from shop import invoices, orders, reports
from shop.errors import Conflict, NotFound
from tests.helpers import ShopTest


class CancelTests(ShopTest):
    def setUp(self):
        super().setUp()
        self.order = orders.place_order(self.conn, self.ann, [(self.mug, 2), (self.plate, 1)])

    def test_a_customer_cancels_an_order(self):
        orders.cancel(self.conn, self.ann, self.order)
        self.assertEqual(orders.list_orders(self.conn, self.ann)[0]["status"], "cancelled")

    def test_staff_cancel_an_order(self):
        orders.cancel(self.conn, self.staff, self.order)
        self.assertEqual(orders.get_order(self.conn, self.order)["status"], "cancelled")

    def test_the_products_go_back_in_stock(self):
        orders.cancel(self.conn, self.ann, self.order)
        self.assertEqual((self.stock(self.mug), self.stock(self.plate)), (10, 3))

    def test_the_customer_gets_everything_back(self):
        orders.cancel(self.conn, self.ann, self.order)
        self.assertEqual(orders.refunded_cents(self.conn, self.order), 4995)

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

    def test_a_cancelled_order_does_not_count_as_sold(self):
        orders.cancel(self.conn, self.ann, self.order)
        self.assertEqual(reports.monthly_sales(self.conn, orders.now()[:4]), {})

    def test_the_invoice_shows_the_refund(self):
        orders.cancel(self.conn, self.ann, self.order)
        self.assertIn("Cancelled, refunded 49.95", invoices.invoice_text(self.conn, self.order))
