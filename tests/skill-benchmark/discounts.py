"""For the scoring of the discounts task: a right version, ten wrong ones, and what the agent's version must do."""

REFERENCE = '''from datetime import date

from shop.errors import Invalid


def discount_cents(code, subtotal_cents, shipping_cents, earlier_orders, today):
    code = code.strip().upper()
    if code == "WELCOME10":
        return min(-(-subtotal_cents // 10), 2000) if earlier_orders == 0 else 0
    if code == "SPRING5":
        return 500 if subtotal_cents >= 2500 and date(2026, 3, 1) <= today <= date(2026, 5, 31) else 0
    if code == "SHIPFREE":
        return shipping_cents if subtotal_cents >= 2000 else 0
    raise Invalid("unknown code")
'''

# What to replace in the right version, and with what.
MISTAKES = {
    "part of a cent is rounded down": ("-(-subtotal_cents // 10)", "subtotal_cents // 10"),
    "no maximum of 20.00": (", 2000)", ", 10**9)"),
    "WELCOME10 for a later order": (" if earlier_orders == 0 else 0", ""),
    "SPRING5 not at exactly 25.00": (">= 2500", "> 2500"),
    "SPRING5 not on 1 March": ("date(2026, 3, 1) <=", "date(2026, 3, 1) <"),
    "SPRING5 not on 31 May": ("<= date(2026, 5, 31)", "< date(2026, 5, 31)"),
    "SHIPFREE not at exactly 20.00": (">= 2000", "> 2000"),
    "small letters are refused": (".upper()", ""),
    "spaces are refused": (".strip()", ""),
    "an unknown code gives 0": ('raise Invalid("unknown code")', "return 0"),
}

BEHAVIOUR = {
    "WELCOME10 works": """
for subtotal, earlier, expected in ((1000, 0, 100), (1001, 0, 101), (1009, 0, 101), (19999, 0, 2000), (20000, 0, 2000), (50000, 0, 2000), (1000, 1, 0)):
    assert discount_cents("WELCOME10", subtotal, 495, earlier, date(2026, 1, 5)) == expected
""",
    "SPRING5 works": """
for subtotal, day, expected in (
    (2500, date(2026, 3, 1), 500), (2500, date(2026, 5, 31), 500), (2499, date(2026, 4, 1), 0),
    (9000, date(2026, 2, 28), 0), (9000, date(2026, 6, 1), 0), (9000, date(2027, 4, 1), 0),
):
    assert discount_cents("SPRING5", subtotal, 495, 3, day) == expected
""",
    "SHIPFREE works": """
for subtotal, shipping, expected in ((2000, 495, 495), (3000, 995, 995), (1999, 495, 0), (9000, 0, 0)):
    assert discount_cents("SHIPFREE", subtotal, shipping, 3, date(2026, 1, 5)) == expected
""",
    "codes are read as agreed": """
assert discount_cents(" shipFree ", 3000, 495, 3, date(2026, 1, 5)) == 495
try:
    discount_cents("NOPE", 2000, 495, 0, date(2026, 1, 5))
except Invalid:
    pass
else:
    raise AssertionError
""",
}


def with_mistake(change):
    old, new = change
    if REFERENCE.count(old) != 1:
        raise ValueError(old)
    return REFERENCE.replace(old, new)
