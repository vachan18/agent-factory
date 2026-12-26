import re

from shop import accounts, invoices, orders, shares
from shop.errors import Conflict, Forbidden, Invalid, NotFound

STATUS = {NotFound: 404, Forbidden: 403, Invalid: 400, Conflict: 409}


def list_orders(conn, user, body):
    found = orders.list_orders(conn, body.get("customer", user["id"]), body.get("page", 1))
    return [{name: order[name] for name in ("id", "status", "created_at", "total_cents")} for order in found]


def place_order(conn, user, body):
    return {"id": orders.place_order(conn, user, [tuple(item) for item in body.get("items", [])], body.get("shipping", "standard"))}


def show_order(conn, user, body, order_id):
    order = orders.own_order(conn, user, int(order_id))
    return {**dict(order), "lines": [dict(line) for line in orders.order_lines(conn, order["id"])]}


def refund_order(conn, user, body, order_id):
    orders.refund(conn, user, int(order_id), body.get("amount", ""))
    return {}


def set_note(conn, user, body, order_id):
    orders.set_note(conn, user, int(order_id), body.get("text", ""))
    return {}


def order_history(conn, user, body, order_id):
    return [list(event) for event in orders.history(conn, user, int(order_id))]


def change_quantity(conn, user, body, order_id):
    orders.change_quantity(conn, user, int(order_id), body.get("product"), int(body.get("quantity", 1)))
    return {}


def cancel_order(conn, user, body, order_id):
    orders.cancel(conn, user, int(order_id))
    return {}


def return_product(conn, user, body, order_id):
    orders.return_product(conn, user, int(order_id), body.get("product"), int(body.get("quantity", 1)))
    return {}


def show_invoices(conn, user, body):
    """The invoices of several orders in one text, to print them together."""
    order_ids = [int(order_id) for order_id in body.get("orders", [])]
    if not order_ids:
        raise Invalid("choose an order")
    orders.own_order(conn, user, order_ids[0])
    return {"text": "\n\n".join(invoices.invoice_text(conn, order_id) for order_id in order_ids)}


def share_order(conn, user, body, order_id):
    return {"key": shares.share(conn, user, int(order_id))}


def stop_sharing(conn, user, body, order_id):
    shares.stop_sharing(conn, user, int(order_id))
    return {}


def shared_order(conn, user, body, key):
    return shares.shared_order(conn, key)


def shared_invoice(conn, user, body, key):
    return {"text": shares.shared_invoice(conn, key)}


def update_account(conn, user, body):
    accounts.update_account(conn, user, body)
    return {}


def stock_levels(conn, user, body):
    return [dict(product) for product in conn.execute("SELECT id, name, stock FROM products ORDER BY stock")]


# Method, path, function, and whether only staff may use it.
ROUTES = (
    ("GET", r"/orders", list_orders, False),
    ("POST", r"/orders", place_order, False),
    ("GET", r"/orders/(\d+)", show_order, False),
    ("POST", r"/orders/(\d+)/refunds", refund_order, True),
    ("PUT", r"/orders/(\d+)/note", set_note, True),
    ("GET", r"/orders/(\d+)/history", order_history, False),
    ("PATCH", r"/orders/(\d+)/lines", change_quantity, False),
    ("POST", r"/orders/(\d+)/cancel", cancel_order, False),
    ("POST", r"/orders/(\d+)/returns", return_product, False),
    ("POST", r"/orders/(\d+)/share", share_order, False),
    ("DELETE", r"/orders/(\d+)/share", stop_sharing, False),
    ("GET", r"/shared/([0-9a-f]+)", shared_order, False),
    ("GET", r"/shared/([0-9a-f]+)/invoice", shared_invoice, False),
    ("POST", r"/invoices", show_invoices, False),
    ("PATCH", r"/account", update_account, False),
    ("GET", r"/stock", stock_levels, True),
)


def handle(conn, user_id, method, path, body=None):
    """Answer a request of a user who is logged in, with a status and the data."""
    try:
        user = accounts.get_user(conn, user_id)
        for route_method, pattern, function, staff_only in ROUTES:
            match = re.fullmatch(pattern, path)
            if match and method == route_method:
                if staff_only and not accounts.is_staff(user):
                    raise Forbidden("staff only")
                return 200, function(conn, user, body or {}, *match.groups())
        raise NotFound("no such page")
    except tuple(STATUS) as error:
        return STATUS[type(error)], {"error": str(error)}
