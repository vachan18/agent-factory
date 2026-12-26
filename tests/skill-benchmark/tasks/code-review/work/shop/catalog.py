import csv
import io

from shop.errors import Conflict, Invalid, NotFound
from shop.money import to_cents

PRICES = {}
SORT = {"name": "name", "price": "price_cents", "stock": "stock"}


def import_prices(conn, text):
    """Add or update products from a price list: name,price,stock on each line."""
    with conn:
        for name, price, stock in csv.reader(io.StringIO(text)):
            conn.execute(
                "INSERT INTO products (name, price_cents, stock) VALUES (?, ?, ?) "
                "ON CONFLICT (name) DO UPDATE SET price_cents = excluded.price_cents, stock = excluded.stock",
                (name, to_cents(price), int(stock)),
            )


def get_product(conn, product_id):
    product = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    if product is None:
        raise NotFound("no such product")
    return product


def price_cents(conn, product_id):
    if product_id not in PRICES:
        PRICES[product_id] = get_product(conn, product_id)["price_cents"]
    return PRICES[product_id]


def list_products(conn, sort="name"):
    """All products, sorted by name, by price or by stock."""
    if sort not in SORT:
        raise Invalid("unknown order")
    return conn.execute(f"SELECT * FROM products ORDER BY {SORT[sort]}, id").fetchall()


def reserve(conn, product_id, quantity):
    """Take products out of stock. The caller holds the transaction."""
    taken = conn.execute("UPDATE products SET stock = stock - ? WHERE id = ? AND stock >= ?", (quantity, product_id, quantity))
    product = get_product(conn, product_id)
    if taken.rowcount == 0:
        raise Conflict(f"not enough stock of {product['name']}")
    return product


def release(conn, product_id, quantity):
    """Put products back in stock. The caller holds the transaction."""
    conn.execute("UPDATE products SET stock = stock + ? WHERE id = ?", (quantity, product_id))
