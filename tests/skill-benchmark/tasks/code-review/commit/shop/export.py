from shop import reports
from shop.money import show


def yearly_export(conn, year):
    """The sales of a year for the bookkeeper."""
    return "".join(f"{month},{show(cents)}\n" for month, cents in sorted(reports.monthly_sales(conn, year).items()))
