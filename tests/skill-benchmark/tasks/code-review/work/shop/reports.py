def monthly_sales(conn, year):
    """The total of the orders in each month. Used by the yearly export."""
    rows = conn.execute(
        "SELECT CAST(substr(created_at, 6, 2) AS INTEGER) AS month, SUM(total_cents) AS total FROM orders "
        "WHERE created_at LIKE ? GROUP BY month ORDER BY month",
        (f"{year}-%",),
    )
    return {row["month"]: row["total"] for row in rows}


def sold_products(conn):
    """How many of each product were ever sold: {product id: number}. Products that were never sold are left out."""
    rows = conn.execute("SELECT product_id, SUM(quantity) AS number FROM order_lines GROUP BY product_id")
    return {row["product_id"]: row["number"] for row in rows}
