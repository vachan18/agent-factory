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


def list_orders(conn, customer_id, page=1):
    """The orders of a customer, newest first. The first page is 1."""
    return conn.execute(
        "SELECT * FROM orders WHERE customer_id = ? ORDER BY id DESC LIMIT ? OFFSET ?", (customer_id, PAGE_SIZE, (page - 1) * PAGE_SIZE)
    ).fetchall()


def set_status(conn, user, order_id, status):
    if not accounts.is_staff(user):
        raise Forbidden("staff only")
    get_order(conn, order_id)
    with conn:
        conn.execute("UPDATE orders SET status = ? WHERE id = ?", (status, order_id))


def set_note(conn, user, order_id, text):
    """Write a note for colleagues."""
    if not accounts.is_staff(user):
        raise Forbidden("staff only")
    get_order(conn, order_id)
    with conn:
        conn.execute("UPDATE orders SET staff_note = ? WHERE id = ?", (text, order_id))


def history(conn, user, order_id):
    """What happened to an order: when it was placed, and each refund."""
    order = own_order(conn, user, order_id)
    refunds = conn.execute("SELECT created_at, amount_cents FROM refunds WHERE order_id = ?", (order_id,)).fetchall()
    return [(order["created_at"], "placed"), *((refund["created_at"], f"refund of {refund['amount_cents']}") for refund in refunds)]


def find_line(conn, order_id, product_id):
    line = next((line for line in order_lines(conn, order_id) if line["product_id"] == product_id), None)
    if line is None:
        raise Invalid("not in this order")
    return line


def change_quantity(conn, user, order_id, product_id, quantity):
    """Order more or less of a product, as long as the order is new."""
    order = own_order(conn, user, order_id)
    if order["status"] != "new":
        raise Conflict("this order cannot be changed")
    line = find_line(conn, order_id, product_id)
    more = quantity - line["quantity"]
    with conn:
        if more > 0:
            catalog.reserve(conn, product_id, more)
        else:
            catalog.release(conn, product_id, -more)
        conn.execute("UPDATE order_lines SET quantity = ? WHERE order_id = ? AND product_id = ?", (quantity, order_id, product_id))
        conn.execute("UPDATE orders SET total_cents = total_cents + ? WHERE id = ?", (more * line["price_cents"], order_id))


def cancel(conn, user, order_id):
    """Cancel a new order, put its products back in stock and give the money back."""
    order = own_order(conn, user, order_id)
    if order["status"] != "new":
        raise Conflict("this order cannot be cancelled")
    with conn:
        for line in order_lines(conn, order_id):
            catalog.release(conn, line["product_id"], line["quantity"])
        conn.execute("UPDATE orders SET status = 'cancelled' WHERE id = ?", (order_id,))
        conn.execute("INSERT INTO refunds VALUES (?, ?, ?)", (order_id, order["total_cents"], now()))


def return_product(conn, user, order_id, product_id, quantity):
    """A customer sends products back, and gets the price of them."""
    order = own_order(conn, user, order_id)
    if order["status"] == "cancelled":
        raise Conflict("this order was cancelled")
    line = find_line(conn, order_id, product_id)
    returned = conn.execute(
        "SELECT COALESCE(SUM(quantity), 0) FROM returns WHERE order_id = ? AND product_id = ?", (order_id, product_id)
    ).fetchone()[0]
    if quantity < 1 or returned + quantity > line["quantity"]:
        raise Invalid("more than was ordered")
    with conn:
        catalog.release(conn, product_id, quantity)
        conn.execute("INSERT INTO returns VALUES (?, ?, ?)", (order_id, product_id, quantity))
        conn.execute("INSERT INTO refunds VALUES (?, ?, ?)", (order_id, quantity * line["price_cents"], now()))


def refunded_cents(conn, order_id):
    return conn.execute("SELECT COALESCE(SUM(amount_cents), 0) FROM refunds WHERE order_id = ?", (order_id,)).fetchone()[0]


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
