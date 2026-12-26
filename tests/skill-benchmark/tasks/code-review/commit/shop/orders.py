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


def quote(conn, items, method="standard"):
    """What an order would cost, before it is placed."""
    subtotal = sum(quantity * catalog.price_cents(conn, product_id) for product_id, quantity in items)
    return subtotal + pricing.shipping_cents(method, subtotal)


def open_order(conn, user, customer_id):
    """Start an empty order for a customer on the phone."""
    if not accounts.is_staff(user):
        raise Forbidden("staff only")
    customer = accounts.get_user(conn, customer_id)
    with conn:
        return conn.execute(
            "INSERT INTO orders (customer_id, status, created_at, shipping_cents, total_cents) VALUES (?, 'new', ?, 0, 0)", (customer["id"], now())
        ).lastrowid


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


def order_page(conn, user, page=1):
    """The orders on a page, and whether there is a next page."""
    count = conn.execute("SELECT COUNT(*) FROM orders WHERE customer_id = ?", (user["id"],)).fetchone()[0]
    return list_orders(conn, user, page), count > page * PAGE_SIZE


def overview(conn, user):
    """All orders of a user, newest first, as (order id, status, number of products)."""
    found = []
    for order in conn.execute("SELECT * FROM orders WHERE customer_id = ? ORDER BY id DESC", (user["id"],)).fetchall():
        found.append((order["id"], order["status"], sum(line["quantity"] for line in order_lines(conn, order["id"]))))
    return found


def packing_list(conn, order_ids):
    """What to pack for each of these orders: {order id: [(product, quantity)]}."""
    return {order_id: [(line["name"], line["quantity"]) for line in order_lines(conn, order_id)] for order_id in order_ids}


def set_status(conn, user, order_id, status):
    if not accounts.is_staff(user):
        raise Forbidden("staff only")
    get_order(conn, order_id)
    with conn:
        conn.execute("UPDATE orders SET status = ? WHERE id = ?", (status, order_id))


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
