import unittest

from shop import accounts, catalog, db


class ShopTest(unittest.TestCase):
    """A shop with two customers, one member of staff and two products."""

    def setUp(self):
        self.conn = db.connect()
        self.addCleanup(self.conn.close)
        self.ann, self.bob, self.staff = (
            accounts.get_user(self.conn, accounts.add_customer(self.conn, name, f"{name.lower()}@example.com", role))
            for name, role in (("Ann", "customer"), ("Bob", "customer"), ("Sam", "staff"))
        )
        catalog.import_prices(self.conn, "Mug,12.50,10\nPlate,20.00,3\n")
        self.mug, self.plate = 1, 2

    def stock(self, product_id):
        return catalog.get_product(self.conn, product_id)["stock"]
