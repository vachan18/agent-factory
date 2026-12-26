from shop import accounts, orders
from shop.money import show


def invoice_text(conn, order_id):
    order = orders.get_order(conn, order_id)
    customer = accounts.get_user(conn, order["customer_id"])
    lines = [f"Invoice for order {order_id}", f"{customer['name']} <{customer['email']}>", ""]
    for line in orders.order_lines(conn, order_id):
        lines.append(f"{line['quantity']} x {line['name']} at {show(line['price_cents'])}")
    lines += ["", f"Shipping {show(order['shipping_cents'])}", f"Total {show(order['total_cents'])}"]
    if order["status"] == "cancelled":
        refund = conn.execute("SELECT amount_cents FROM refunds WHERE order_id = ? ORDER BY rowid DESC LIMIT 1", (order_id,)).fetchone()
        lines.append(f"Cancelled, refunded {show(refund['amount_cents'])}")
    return "\n".join(lines)
