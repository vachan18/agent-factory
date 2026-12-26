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


def rename(conn, user, name):
    if not name.strip():
        raise Invalid("a name is needed")
    with conn:
        conn.execute("UPDATE customers SET name = ? WHERE id = ?", (name.strip(), user["id"]))
