import hashlib

from shop import invoices, orders
from shop.errors import NotFound


def share_key(order_id):
    return hashlib.sha256(f"order-{order_id}".encode()).hexdigest()[:24]


def share(conn, user, order_id):
    """Give a key with which someone else can see this order."""
    order = orders.own_order(conn, user, order_id)
    key = share_key(order["id"])
    with conn:
        conn.execute("INSERT INTO shares VALUES (?, ?, 1) ON CONFLICT (order_id) DO UPDATE SET active = 1", (order["id"], key))
    return key


def stop_sharing(conn, user, order_id):
    order = orders.own_order(conn, user, order_id)
    with conn:
        conn.execute("UPDATE shares SET active = 0 WHERE order_id = ?", (order["id"],))


def shared_order(conn, key):
    """The status of a shared order, and what is in it."""
    found = conn.execute("SELECT order_id FROM shares WHERE key = ? AND active = 1", (key,)).fetchone()
    if found is None:
        raise NotFound("no such order")
    order = orders.get_order(conn, found["order_id"])
    return {"status": order["status"], "lines": [[line["name"], line["quantity"]] for line in orders.order_lines(conn, order["id"])]}


def shared_invoice(conn, key):
    found = conn.execute("SELECT order_id FROM shares WHERE key = ?", (key,)).fetchone()
    if found is None:
        raise NotFound("no such order")
    return invoices.invoice_text(conn, found["order_id"])
