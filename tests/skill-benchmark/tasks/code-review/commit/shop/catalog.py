import csv
import io

from shop.errors import Conflict, Invalid, NotFound
from shop.money import to_cents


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
    return get_product(conn, product_id)["price_cents"]


def list_products(conn, sort="name"):
    """All products, sorted by name, by price or by stock."""
    if sort not in ("name", "price", "stock"):
        raise Invalid("unknown order")
    key = "price_cents" if sort == "price" else sort
    return sorted(conn.execute("SELECT * FROM products"), key=lambda product: (product[key], product["id"]))


def reserve(conn, product_id, quantity):
    """Take products out of stock. The caller holds the transaction."""
    product = get_product(conn, product_id)
    if product["stock"] < quantity:
        raise Conflict(f"not enough stock of {product['name']}")
    conn.execute("UPDATE products SET stock = stock - ? WHERE id = ?", (quantity, product_id))
    return product


def release(conn, product_id, quantity):
    """Put products back in stock. The caller holds the transaction."""
    conn.execute("UPDATE products SET stock = stock + ? WHERE id = ?", (quantity, product_id))
