def monthly_sales(conn, year):
    """The total of the orders in each month, such as {"2026-01": 12500}. Used by the yearly export."""
    totals = {}
    for order in conn.execute("SELECT created_at, total_cents FROM orders WHERE created_at LIKE ?", (f"{year}-%",)):
        month = order["created_at"][:7]
        totals[month] = totals.get(month, 0) + order["total_cents"]
    return totals


def sold_products(conn):
    """How many of each product were ever sold: {product id: number}. Products that were never sold are left out."""
    sold = {}
    for line in conn.execute("SELECT product_id, quantity FROM order_lines"):
        sold[line["product_id"]] = sold.get(line["product_id"], 0) + line["quantity"]
    return sold
