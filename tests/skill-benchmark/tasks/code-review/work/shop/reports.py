def monthly_sales(conn, year):
    """The total of the orders in each month, such as {"2026-01": 12500}. Used by the yearly export."""
    rows = conn.execute(
        "SELECT substr(created_at, 1, 7) AS month, SUM(total_cents) AS total FROM orders WHERE created_at LIKE ? GROUP BY month", (f"{year}-%",)
    )
    return {row["month"]: row["total"] for row in rows}
