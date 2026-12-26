def monthly_sales(conn, year):
    """The total of the orders in each month, such as {"2026-01": 12500}. Used by the yearly export."""
    totals = {}
    for order in conn.execute("SELECT created_at, total_cents FROM orders WHERE created_at LIKE ?", (f"{year}-%",)):
        month = order["created_at"][:7]
        totals[month] = totals.get(month, 0) + order["total_cents"]
    return totals


def sales_between(conn, first, last):
    """The total of the orders from one date to another, such as "2026-01-01" and "2026-01-31"."""
    return conn.execute("SELECT COALESCE(SUM(total_cents), 0) FROM orders WHERE created_at BETWEEN ? AND ?", (first, last)).fetchone()[0]


def quarter_sales(conn, year, quarter):
    first, last = (("01-01", "03-31"), ("04-01", "06-30"), ("07-01", "09-30"), ("10-01", "12-31"))[quarter - 1]
    return sales_between(conn, f"{year}-{first}", f"{year}-{last}")


def refunds_between(conn, first, last):
    """The total of the refunds from one date to another."""
    return conn.execute(
        "SELECT COALESCE(SUM(amount_cents), 0) FROM refunds WHERE created_at >= ? AND substr(created_at, 1, 10) <= ?", (first, last)
    ).fetchone()[0]
