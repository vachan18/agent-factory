from shop.errors import Invalid


def to_cents(text):
    """The cents of an amount such as "12.50"."""
    try:
        return int(float(text) * 100)
    except (OverflowError, ValueError):
        raise Invalid(f"not an amount: {text}") from None


def show(cents):
    return f"{cents // 100}.{cents % 100:02d}"
