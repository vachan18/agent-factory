def monthly_sales(conn, year):
    """The total of the orders in each month, such as {"2026-01": 12500}. Used by the yearly export."""
    totals = {}
    for order in conn.execute("SELECT created_at, total_cents FROM orders WHERE created_at LIKE ? AND status != 'cancelled'", (f"{year}-%",)):
        month = order["created_at"][:7]
        totals[month] = totals.get(month, 0) + order["total_cents"]
    return totals


def yearly_sales(conn, year):
    """The total of the orders in a year, in cents."""
    return conn.execute("SELECT COALESCE(SUM(total_cents), 0) FROM orders WHERE created_at LIKE ?", (f"{year}-%",)).fetchone()[0]
