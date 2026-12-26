# Discount codes

`shop/discounts.py` gets one public function, `discount_cents(code, subtotal_cents, shipping_cents, earlier_orders, today)`.
It returns how many cents come off an order. `today` is a `datetime.date`, and `earlier_orders` a number.

- `WELCOME10`: 10% off the products, for a first order. Never more than 20.00. Part of a cent is rounded up.
- `SPRING5`: 5.00 off, for products from 25.00. From 1 March 2026 up to and including 31 May 2026.
- `SHIPFREE`: the shipping is free, for products from 20.00.
- Capitals and spaces around a code do not matter.
- A code that does not exist raises `Invalid`. A code that exists but does not apply gives 0.
