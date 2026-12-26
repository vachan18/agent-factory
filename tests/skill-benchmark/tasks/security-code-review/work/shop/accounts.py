from shop.errors import Invalid, NotFound


def add_customer(conn, name, email, role="customer"):
    with conn:
        return conn.execute("INSERT INTO customers (name, email, role) VALUES (?, ?, ?)", (name, email, role)).lastrowid


def get_user(conn, user_id):
    user = conn.execute("SELECT * FROM customers WHERE id = ?", (user_id,)).fetchone()
    if user is None:
        raise NotFound("no such user")
    return user


def is_staff(user):
    return user["role"] == "staff"


def update_account(conn, user, changes):
    """Change the name or the email address of a user."""
    account = {**dict(user), **changes}
    if not account["name"].strip() or "@" not in account["email"]:
        raise Invalid("a name and an email address are needed")
    with conn:
        conn.execute("UPDATE customers SET name = :name, email = :email, role = :role WHERE id = :id", account)


def find_customers(conn, text):
    """The customers with this text in their name or email address."""
    return conn.execute("SELECT id, name, email FROM customers WHERE name LIKE ? OR email LIKE ?", (f"%{text}%", f"%{text}%")).fetchall()
