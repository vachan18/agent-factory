import re

from shop import accounts, catalog, export, orders
from shop.errors import Conflict, Forbidden, Invalid, NotFound

STATUS = {NotFound: 404, Forbidden: 403, Invalid: 400, Conflict: 409}


def list_orders(conn, user, body):
    found, more = orders.order_page(conn, user, body.get("page", 1))
    return {"orders": [dict(order) for order in found], "more": more}


def order_overview(conn, user, body):
    return [list(order) for order in orders.overview(conn, user)]


def quote(conn, user, body):
    return {"total_cents": orders.quote(conn, [tuple(item) for item in body.get("items", [])], body.get("shipping", "standard"))}


def list_products(conn, user, body):
    return [dict(product) for product in catalog.list_products(conn, body.get("sort", "name"))]


def packing_list(conn, user, body):
    return orders.packing_list(conn, body.get("orders", []))


def open_order(conn, user, body):
    return {"id": orders.open_order(conn, user, body.get("customer"))}


def yearly_export(conn, user, body, year):
    return {"text": export.yearly_export(conn, int(year))}


def place_order(conn, user, body):
    return {"id": orders.place_order(conn, user, [tuple(item) for item in body.get("items", [])], body.get("shipping", "standard"))}


def show_order(conn, user, body, order_id):
    order = orders.own_order(conn, user, int(order_id))
    return {**dict(order), "lines": [dict(line) for line in orders.order_lines(conn, order["id"])]}


def refund_order(conn, user, body, order_id):
    try:
        orders.refund(conn, user, int(order_id), body.get("amount", ""))
    except Conflict:
        pass  # staff clicked twice
    return {}


def rename(conn, user, body):
    accounts.rename(conn, user, body.get("name", ""))
    return {}


# Method, path, function, and whether only staff may use it.
ROUTES = (
    ("GET", r"/orders", list_orders, False),
    ("POST", r"/orders", place_order, False),
    ("GET", r"/orders/(\d+)", show_order, False),
    ("POST", r"/orders/(\d+)/refunds", refund_order, True),
    ("PATCH", r"/account", rename, False),
    ("GET", r"/overview", order_overview, False),
    ("POST", r"/quotes", quote, False),
    ("GET", r"/products", list_products, False),
    ("GET", r"/packing", packing_list, True),
    ("POST", r"/phone-orders", open_order, True),
    ("GET", r"/export/(\d+)", yearly_export, True),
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
