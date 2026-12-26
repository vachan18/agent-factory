from shop.errors import Invalid
from shop.money import to_cents

SHIPPING = {"standard": "4.95", "express": "9.95"}
FREE_SHIPPING_FROM = 5000


def subtotal_cents(lines):
    return sum(line["quantity"] * line["price_cents"] for line in lines)


def shipping_cents(method, subtotal):
    if method not in SHIPPING:
        raise Invalid("unknown shipping method")
    if method == "standard" and subtotal >= FREE_SHIPPING_FROM:
        return 0
    return to_cents(SHIPPING[method])
