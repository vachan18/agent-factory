from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from shop.errors import Invalid


def to_cents(text):
    """The cents of an amount such as "12.50"."""
    try:
        return int((Decimal(text) * 100).quantize(Decimal(1), ROUND_HALF_UP))
    except (InvalidOperation, ValueError):
        raise Invalid(f"not an amount: {text}") from None


def show(cents):
    return f"{cents // 100}.{cents % 100:02d}"
