from datetime import timedelta

from shop.money import show


def week_lines(conn, monday):
    """The orders of a week for the bookkeeper, from this Monday to the Sunday after it."""
    sunday = monday + timedelta(days=6)
    lines = []
    for order in conn.execute("SELECT * FROM orders ORDER BY id"):
        if monday.isoformat() <= order["created_at"] <= sunday.isoformat():
            lines.append(f"{order['id']},{show(order['total_cents'])}")
    return lines
