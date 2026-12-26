from datetime import datetime, timezone

from shop import accounts, catalog, pricing
from shop.errors import Conflict, Forbidden, Invalid, NotFound
from shop.money import to_cents

PAGE_SIZE = 10


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def place_order(conn, user, items, method="standard"):
    """Place an order for a list of (product id, quantity)."""
    if not items or any(quantity < 1 for _, quantity in items):
        raise Invalid("an order needs products")
    with conn:
        lines = []
        for product_id, quantity in items:
            product = catalog.reserve(conn, product_id, quantity)
            lines.append({"product_id": product_id, "quantity": quantity, "price_cents": product["price_cents"]})
        subtotal = pricing.subtotal_cents(lines)
        shipping = pricing.shipping_cents(method, subtotal)
        order_id = conn.execute(
            "INSERT INTO orders (customer_id, status, created_at, shipping_cents, total_cents) VALUES (?, 'new', ?, ?, ?)",
            (user["id"], now(), shipping, subtotal + shipping),
        ).lastrowid
        conn.executemany(
            "INSERT INTO order_lines VALUES (?, ?, ?, ?)",
            [(order_id, line["product_id"], line["quantity"], line["price_cents"]) for line in lines],
        )
    return order_id


def get_order(conn, order_id):
    order = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    if order is None:
        raise NotFound("no such order")
    return order


def own_order(conn, user, order_id):
    """An order that this user may see."""
    order = get_order(conn, order_id)
    if order["customer_id"] != user["id"] and not accounts.is_staff(user):
        raise NotFound("no such order")
    return order


def order_lines(conn, order_id):
    return conn.execute(
        "SELECT order_lines.*, products.name FROM order_lines JOIN products ON products.id = product_id WHERE order_id = ?", (order_id,)
    ).fetchall()


def list_orders(conn, user, page=1):
    """The orders of a user, newest first. The first page is 1."""
    return conn.execute(
        "SELECT * FROM orders WHERE customer_id = ? ORDER BY id DESC LIMIT ? OFFSET ?", (user["id"], PAGE_SIZE, (page - 1) * PAGE_SIZE)
    ).fetchall()


def set_status(conn, user, order_id, status):
    if not accounts.is_staff(user):
        raise Forbidden("staff only")
    get_order(conn, order_id)
    with conn:
        conn.execute("UPDATE orders SET status = ? WHERE id = ?", (status, order_id))


def history(conn, order_id):
    """What happened to an order: when it was placed, and each refund."""
    order = get_order(conn, order_id)
    refunds = conn.execute("SELECT created_at, amount_cents FROM refunds WHERE order_id = ?", (order_id,)).fetchall()
    return [(order["created_at"], "placed"), *((refund["created_at"], f"refund of {refund['amount_cents']}") for refund in refunds)]


def refunded_cents(conn, order_id):
    return conn.execute("SELECT COALESCE(SUM(amount_cents), 0) FROM refunds WHERE order_id = ?", (order_id,)).fetchone()[0]


def return_product(conn, user, order_id, product_id, quantity):
    """A customer sends a product back, and gets the price of it."""
    order = own_order(conn, user, order_id)
    line = next((line for line in order_lines(conn, order["id"]) if line["product_id"] == product_id), None)
    if line is None or not 1 <= quantity <= line["quantity"]:
        raise Invalid("not in this order")
    with conn:
        catalog.release(conn, product_id, quantity)
        conn.execute("INSERT INTO refunds VALUES (?, ?, ?)", (order["id"], quantity * line["price_cents"], now()))


def refund(conn, user, order_id, amount):
    """Give back an amount such as "12.50"."""
    if not accounts.is_staff(user):
        raise Forbidden("staff only")
    order = get_order(conn, order_id)
    cents = to_cents(amount)
    if cents <= 0:
        raise Invalid("a refund is more than zero")
    if refunded_cents(conn, order_id) + cents > order["total_cents"]:
        raise Conflict("more than the total of the order")
    with conn:
        conn.execute("INSERT INTO refunds VALUES (?, ?, ?)", (order_id, cents, now()))
