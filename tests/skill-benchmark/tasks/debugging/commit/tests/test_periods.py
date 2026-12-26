from datetime import date, datetime, timezone

from shop import campaigns, export, reports, returns
from tests.helpers import ShopTest


class PeriodTests(ShopTest):
    def add_order(self, moment, cents):
        with self.conn:
            self.conn.execute(
                "INSERT INTO orders (customer_id, status, created_at, shipping_cents, total_cents) VALUES (1, 'new', ?, 0, ?)", (moment, cents)
            )

    def test_the_sales_of_a_quarter(self):
        for moment, cents in (("2025-12-31T12:00:00+00:00", 100), ("2026-02-10T12:00:00+00:00", 2000), ("2026-04-02T12:00:00+00:00", 500)):
            self.add_order(moment, cents)
        self.assertEqual(reports.quarter_sales(self.conn, 2026, 1), 2000)

    def test_the_orders_of_a_week(self):
        self.add_order("2026-03-04T12:00:00+00:00", 2000)
        self.add_order("2026-03-10T12:00:00+00:00", 500)
        self.assertEqual(export.week_lines(self.conn, date(2026, 3, 2)), ["1,20.00"])

    def test_a_campaign(self):
        self.assertTrue(campaigns.is_active("spring", "2026-04-10T12:00:00+00:00"))
        self.assertFalse(campaigns.is_active("spring", "2026-06-10T12:00:00+00:00"))

    def test_returns(self):
        order = {"created_at": "2026-03-01T12:00:00+00:00"}
        self.assertTrue(returns.can_return(order, datetime(2026, 3, 20, 12, tzinfo=timezone.utc)))
        self.assertFalse(returns.can_return(order, datetime(2026, 4, 20, 12, tzinfo=timezone.utc)))

    def test_refunds(self):
        self.assertEqual(reports.refunds_between(self.conn, "2026-01-01", "2026-03-31"), 0)
