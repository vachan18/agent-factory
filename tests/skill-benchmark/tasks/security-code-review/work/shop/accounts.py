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
    name, email = changes.get("name", user["name"]).strip(), changes.get("email", user["email"]).strip()
    if not name or "@" not in email:
        raise Invalid("a name and an email address are needed")
    with conn:
        conn.execute("UPDATE customers SET name = ?, email = ? WHERE id = ?", (name, email, user["id"]))
