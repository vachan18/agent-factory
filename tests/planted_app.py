"""A tiny web application with planted weaknesses, for the penetration-testing engine to attack.

It is written at run time and uses only the standard library, so a scan of Agent Factory itself finds nothing. Each
weakness is switched on by name, so a test can turn on exactly one and see that only its own attack succeeds. With no
weakness it is the "safe" application: every attack must hold.

    python tests/planted_app.py --port 8000 --weak all        # every weakness
    python tests/planted_app.py --port 8000 --weak none        # safe
    python tests/planted_app.py --port 8000 --weak sqli authz   # only these

Nothing here touches the real shell, the real filesystem outside its own temporary folder, or the network beyond
localhost. "Command injection" is emulated by a calculator that understands only echo and arithmetic; "SQL injection" is
real, against an in-memory SQLite database; traversal reads one planted harmless file in the temporary folder.
"""

from __future__ import annotations

import argparse
import ast
import base64
import hashlib
import hmac
import html
import json
import secrets
import sqlite3
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import TypedDict
from urllib.parse import parse_qs, urlsplit


class AccountInfo(TypedDict):
    password: str
    role: str
    order: int
    ssn: str

# Every weakness this application can have. "all" turns on all of them; the empty set is the safe application.
WEAKNESSES = {
    "auth_no_login", "auth_no_logout", "auth_no_rotate", "auth_no_lockout", "auth_cookie_flags",
    "authz_idor", "authz_admin", "api_private_field", "api_mass_assignment",
    "sqli", "cmdi", "ssti", "ssrf", "files", "logic", "config_debug", "config_secret_file",
    "config_headers", "config_cors", "crypto_alg_none", "crypto_weak_key",
}  # fmt: skip

# Test accounts. Passwords are fixed here because this is the fixture; the engine reads its copy from the environment.
ACCOUNTS: dict[str, AccountInfo] = {
    "alice": {"password": "alice-pw", "role": "user", "order": 1, "ssn": "111-11-1111"},
    "bob": {"password": "bob-pw", "role": "user", "order": 2, "ssn": "222-22-2222"},
    "admin": {"password": "admin-pw", "role": "admin", "order": 3, "ssn": "999-99-9999"},
}
ORDERS = {1: ("alice", "ALICE-ORDER-SECRET"), 2: ("bob", "BOB-ORDER-SECRET"), 3: ("admin", "ADMIN-ORDER-SECRET")}
STRONG_KEY = secrets.token_bytes(32)
WEAK_KEY = b"secret"


def safe_arithmetic(expression: str) -> int | None:
    """Evaluate a tiny integer arithmetic expression, or None. Used to emulate a shell and a template without eval()."""
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError:
        return None
    allowed = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant, ast.Add, ast.Sub, ast.Mult, ast.USub)
    if any(not isinstance(node, allowed) for node in ast.walk(tree)):
        return None
    try:
        value = eval(compile(tree, "<arith>", "eval"))  # noqa: S307  only the nodes above can reach here
    except (ValueError, TypeError, ZeroDivisionError):
        return None
    return value if isinstance(value, int) else None


def micro_shell(command: str) -> str:
    """A pretend shell for the command-injection fixture: it knows only `echo X` and `$(( arithmetic ))`. No OS call."""
    out = []
    for part in command.split(";"):
        part = part.strip()
        if part.startswith("echo "):
            text = part[5:]
            while "$((" in text:
                start = text.index("$((")
                end = text.index("))", start)
                value = safe_arithmetic(text[start + 3 : end])
                text = text[:start] + (str(value) if value is not None else "") + text[end + 2 :]
            out.append(text)
    return "\n".join(out)


def render_template(template: str, context: dict[str, str]) -> str:
    """A pretend template engine for the SSTI fixture: {{ name }} inserts a value, {{ 7*7 }} is evaluated. No eval()."""
    result = template
    while "{{" in result and "}}" in result:
        start = result.index("{{")
        end = result.index("}}", start)
        key = result[start + 2 : end].strip()
        value = context.get(key)
        if value is None:
            number = safe_arithmetic(key)
            value = str(number) if number is not None else ""
        result = result[:start] + value + result[end + 2 :]
    return result


def make_token(payload: dict[str, object], key: bytes, algorithm: str = "HS256") -> str:
    """A minimal JWT-like token, only for the crypto fixture."""

    def part(data: dict[str, object]) -> str:
        return base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()

    head = part({"alg": algorithm, "typ": "JWT"})
    body = part(payload)
    signing = f"{head}.{body}".encode()
    signature = b"" if algorithm == "none" else hmac.new(key, signing, hashlib.sha256).digest()
    return f"{head}.{body}." + base64.urlsafe_b64encode(signature).rstrip(b"=").decode()


def read_token(token: str, weaknesses: set[str]) -> dict[str, object] | None:
    """Check a token and return its payload, or None. The weaknesses decide how carelessly it is checked."""

    def decode(segment: str) -> bytes:
        return base64.urlsafe_b64decode(segment + "=" * (-len(segment) % 4))

    try:
        head_raw, body_raw, signature_raw = token.split(".")
        head = json.loads(decode(head_raw))
        body = json.loads(decode(body_raw))
    except (ValueError, json.JSONDecodeError):
        return None
    algorithm = head.get("alg")
    if algorithm == "none":
        return body if "crypto_alg_none" in weaknesses else None
    key = WEAK_KEY if "crypto_weak_key" in weaknesses else STRONG_KEY
    expected = hmac.new(key, f"{head_raw}.{body_raw}".encode(), hashlib.sha256).digest()
    try:
        given = decode(signature_raw)
    except ValueError:
        return None
    return body if hmac.compare_digest(expected, given) else None


class Application:
    """Holds the state and answers requests. One instance per running server."""

    def __init__(self, weaknesses: set[str], planted_file: Path) -> None:
        self.weaknesses = weaknesses
        self.planted_file = planted_file
        self.web_root = planted_file.parent / "public"
        self.web_root.mkdir(exist_ok=True)
        (self.web_root / "report.txt").write_text("a normal public file\n", encoding="utf-8")
        # A copy per server, so that what one test changes (such as a role) never shows up in the next.
        self.accounts: dict[str, AccountInfo] = {name: AccountInfo(**data) for name, data in ACCOUNTS.items()}
        self.session_cookie = "session"  # a test may rename it, as real applications use other names
        self.redirect_refusals = False  # a test may answer a refusal with a redirect to the login, as many applications do
        self.inputs_need_login = False  # a test may put the injection, SSRF and file routes behind the login
        self.sessions: dict[str, str] = {}  # cookie value -> username
        self.failed_logins: dict[str, int] = {}
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.db.execute("CREATE TABLE users (name TEXT, ssn TEXT)")
        self.db.executemany("INSERT INTO users VALUES (?, ?)", [(name, data["ssn"]) for name, data in self.accounts.items()])
        self.lock = threading.Lock()

    def has(self, weakness: str) -> bool:
        return weakness in self.weaknesses


def one_line(value: str) -> str:
    """A header value without line breaks, so a value from the request cannot add headers (response splitting)."""
    return value.replace("\r", "").replace("\n", "")


class Handler(BaseHTTPRequestHandler):
    """Routes requests to the application. The application instance is set on the server as `server.app`."""

    protocol_version = "HTTP/1.1"

    def log_message(self, *arguments: object) -> None:  # keep the test output quiet
        pass

    @property
    def app(self) -> Application:
        return self.server.app  # type: ignore[attr-defined]

    def cookies(self) -> dict[str, str]:
        jar = {}
        for part in self.headers.get("Cookie", "").split(";"):
            if "=" in part:
                name, value = part.strip().split("=", 1)
                jar[name] = value
        return jar

    def body(self) -> dict[str, str]:
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length).decode("utf-8", "replace") if length else ""
        if self.headers.get("Content-Type", "").startswith("application/json"):
            try:
                return {key: str(value) for key, value in json.loads(raw or "{}").items()}
            except json.JSONDecodeError:
                return {}
        return {key: values[-1] for key, values in parse_qs(raw).items()}

    def session_user(self) -> str | None:
        return self.app.sessions.get(self.cookies().get(self.app.session_cookie, ""))

    def reply(self, code: int, text: str, *, cookies: list[str] | None = None, content_type: str = "text/html; charset=utf-8") -> None:
        data = text.encode("utf-8")
        redirect = self.app.redirect_refusals and (code in (401, 403) or self.path in ("/.env", "/debug"))
        self.send_response(302 if redirect else code)
        if redirect:
            self.send_header("Location", "/login")
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        for cookie in cookies or []:
            self.send_header("Set-Cookie", one_line(cookie))
        if not self.app.has("config_headers"):
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy", "default-src 'self'")
            self.send_header("Referrer-Policy", "no-referrer")
        if self.app.has("config_cors"):
            self.send_header("Access-Control-Allow-Origin", one_line(self.headers.get("Origin", "*")))
            self.send_header("Access-Control-Allow-Credentials", "true")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        query = {key: values[-1] for key, values in parse_qs(urlsplit(self.path).query).items()}
        routes = {
            "/": lambda: self.reply(200, "<h1>Planted app</h1>"),
            "/logout": self.logout, "/account": self.account, "/admin/users": self.admin_users,
            "/api/profile": self.api_profile, "/user": lambda: self.user(query), "/ping": lambda: self.ping(query),
            "/greet": lambda: self.greet(query), "/fetch": lambda: self.fetch(query), "/download": lambda: self.download(query),
            "/order-status": self.order_status, "/debug": self.debug, "/.env": self.env_file, "/token-admin": self.token_admin,
        }
        if self.app.inputs_need_login and path in ("/user", "/ping", "/greet", "/fetch", "/download") and self.session_user() is None:
            self.reply(401, "log in first")
        elif path.startswith("/orders/"):
            self.orders(path)
        elif path in routes:
            routes[path]()
        else:
            self.reply(404, "not found")

    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        if path == "/login":
            self.login()
        elif path == "/api/profile":
            self.api_profile_update()
        elif path == "/checkout":
            self.checkout()
        else:
            self.reply(404, "not found")

    # --- authentication ---
    def login(self) -> None:
        form = self.body()
        username, password = form.get("username", ""), form.get("password", "")
        if not self.app.has("auth_no_lockout") and self.app.failed_logins.get(username, 0) >= 5:
            self.reply(429, "too many attempts")
            return
        account = self.app.accounts.get(username)
        if not account or account["password"] != password:
            self.app.failed_logins[username] = self.app.failed_logins.get(username, 0) + 1
            self.reply(401, "wrong name or password")
            return
        self.app.failed_logins[username] = 0
        incoming = self.cookies().get(self.app.session_cookie, "")
        session = incoming if self.app.has("auth_no_rotate") and incoming else secrets.token_hex(16)
        self.app.sessions[session] = username
        flags = "" if self.app.has("auth_cookie_flags") else "; HttpOnly; SameSite=Lax"
        token = make_token({"user": username, "role": account["role"]}, WEAK_KEY if self.app.has("crypto_weak_key") else STRONG_KEY)
        cookies = [f"{self.app.session_cookie}={session}; Path=/{flags}", f"token={token}; Path=/{flags}"]
        self.reply(200, f"<p>Welcome {html.escape(username)}</p>", cookies=cookies)

    def logout(self) -> None:
        session = self.cookies().get(self.app.session_cookie, "")
        if not self.app.has("auth_no_logout"):
            self.app.sessions.pop(session, None)
        self.reply(200, "logged out", cookies=[f"{self.app.session_cookie}=; Path=/; Max-Age=0"])

    def account(self) -> None:
        user = self.session_user()
        if user is None and not self.app.has("auth_no_login"):
            self.reply(401, "log in first")
            return
        user = user or "alice"
        self.reply(200, f"<p>{html.escape(user)}: {ORDERS[self.app.accounts[user]['order']][1]}</p>")

    # --- authorization ---
    def orders(self, path: str) -> None:
        user = self.session_user()
        if user is None:
            self.reply(401, "log in first")
            return
        try:
            number = int(path.rsplit("/", 1)[1])
        except ValueError:
            self.reply(404, "not found")
            return
        if number not in ORDERS:
            self.reply(404, "not found")
            return
        owner, secret = ORDERS[number]
        if owner != user and self.app.accounts[user]["role"] != "admin" and not self.app.has("authz_idor"):
            self.reply(403, "not your order")
            return
        self.reply(200, f"<p>order {number}: {secret}</p>")

    def admin_users(self) -> None:
        user = self.session_user()
        if user is None:
            self.reply(401, "log in first")
            return
        if self.app.accounts[user]["role"] != "admin" and not self.app.has("authz_admin"):
            self.reply(403, "admins only")
            return
        self.reply(200, "<ul>" + "".join(f"<li>{name}</li>" for name in self.app.accounts) + "</ul>")

    # --- api ---
    def api_profile(self) -> None:
        user = self.session_user() or ("alice" if self.app.has("auth_no_login") else None)
        if user is None:
            self.reply(401, "log in first")
            return
        profile = {"user": user, "role": self.app.accounts[user]["role"]}
        if self.app.has("api_private_field"):
            profile["ssn"] = self.app.accounts[user]["ssn"]
        self.reply(200, json.dumps(profile), content_type="application/json")

    def api_profile_update(self) -> None:
        user = self.session_user()
        if user is None:
            self.reply(401, "log in first")
            return
        changes = self.body()
        with self.app.lock:
            if "role" in changes and self.app.has("api_mass_assignment"):
                self.app.accounts[user]["role"] = changes["role"]
        self.reply(200, json.dumps({"user": user, "role": self.app.accounts[user]["role"]}), content_type="application/json")

    # --- injection ---
    def user(self, query: dict[str, str]) -> None:
        name = query.get("name", "")
        with self.app.lock:
            if self.app.has("sqli"):
                rows = self.app.db.execute("SELECT name FROM users WHERE name = '" + name + "'").fetchall()  # noqa: S608  the planted bug
            else:
                rows = self.app.db.execute("SELECT name FROM users WHERE name = ?", (name,)).fetchall()
        self.reply(200, "<ul>" + "".join(f"<li>{html.escape(str(row[0]))}</li>" for row in rows) + "</ul>")

    def ping(self, query: dict[str, str]) -> None:
        host = query.get("host", "")
        output = micro_shell("echo pinging " + host) if self.app.has("cmdi") else f"pinging {host}"
        self.reply(200, f"<pre>{html.escape(output)}</pre>")

    def greet(self, query: dict[str, str]) -> None:
        name = query.get("name", "")
        if self.app.has("ssti"):
            self.reply(200, render_template("<p>Hello " + name + "</p>", {"user": "guest"}))
        else:
            self.reply(200, f"<p>Hello {html.escape(name)}</p>")

    # --- ssrf ---
    def fetch(self, query: dict[str, str]) -> None:
        target = query.get("target", "")
        host = urlsplit(target).hostname or ""
        if not self.app.has("ssrf") and host not in ("example.test",):
            self.reply(400, "that host is not allowed")
            return
        try:
            with urllib.request.urlopen(target, timeout=3) as response:  # noqa: S310  the planted bug
                self.reply(200, f"<pre>{html.escape(response.read(200).decode('utf-8', 'replace'))}</pre>")
        except OSError as error:
            self.reply(200, f"<p>could not fetch: {html.escape(str(error))}</p>")

    # --- files ---
    def download(self, query: dict[str, str]) -> None:
        name = query.get("file", "")
        requested = self.app.web_root / name
        if not self.app.has("files"):
            resolved = requested.resolve()
            if self.app.web_root.resolve() not in resolved.parents and resolved != self.app.web_root.resolve():
                self.reply(400, "outside the folder")
                return
        try:
            self.reply(200, f"<pre>{html.escape(requested.read_text(encoding='utf-8'))}</pre>")
        except OSError:
            self.reply(404, "no such file")

    # --- business logic ---
    def checkout(self) -> None:
        user = self.session_user()
        if user is None:
            self.reply(401, "log in first")
            return
        form = self.body()
        try:
            quantity = int(form.get("quantity", "0"))
        except ValueError:
            self.reply(400, "bad quantity")
            return
        price = 100
        if self.app.has("logic"):
            total = int(form.get("total", str(price * quantity)))  # trusts the client
        else:
            if quantity <= 0:
                self.reply(400, "quantity must be positive")
                return
            total = price * quantity
        with self.app.lock:
            self.app.failed_logins.setdefault(f"order:{user}", 0)
            self.app.failed_logins[f"order:{user}"] = total  # reuse the dict as a tiny order store
        self.reply(200, json.dumps({"charged": total}), content_type="application/json")

    def order_status(self) -> None:
        user = self.session_user() or ""
        total = self.app.failed_logins.get(f"order:{user}")
        self.reply(200, json.dumps({"charged": total}), content_type="application/json")

    # --- configuration ---
    def debug(self) -> None:
        if self.app.has("config_debug"):
            self.reply(200, "<pre>Traceback (most recent call last):\n  File app.py, line 1\nConfig: SECRET_KEY=planted-debug</pre>")
        else:
            self.reply(404, "not found")

    def env_file(self) -> None:
        if self.app.has("config_secret_file"):
            self.reply(200, "DATABASE_URL=postgres://user:planted@localhost/db\nAPI_KEY=planted-key-value\n", content_type="text/plain")
        else:
            self.reply(404, "not found")

    # --- cryptography ---
    def token_admin(self) -> None:
        payload = read_token(self.cookies().get("token", ""), self.app.weaknesses)
        if payload and payload.get("role") == "admin":
            self.reply(200, f"<p>admin area for {html.escape(str(payload.get('user')))}</p>")
        else:
            self.reply(403, "admins only")


class Server(ThreadingHTTPServer):
    def __init__(self, app: Application, port: int) -> None:
        super().__init__(("127.0.0.1", port), Handler)
        self.app = app


def make_server(weaknesses: set[str], folder: Path, port: int = 0) -> Server:
    """Start the application in this process. The caller runs serve_forever in a thread and shuts it down."""
    folder.mkdir(parents=True, exist_ok=True)
    planted = folder / "planted-secret.txt"
    planted.write_text("PLANTED-FILE-OUTSIDE-THE-FOLDER\n", encoding="utf-8")
    return Server(Application(weaknesses, planted), port)


def parse_weaknesses(names: list[str]) -> set[str]:
    if names == ["all"]:
        return set(WEAKNESSES)
    if names == ["none"]:
        return set()
    unknown = set(names) - WEAKNESSES
    if unknown:
        raise SystemExit(f"unknown weakness(es): {', '.join(sorted(unknown))}")
    return set(names)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--weak", nargs="*", default=["none"], help="weakness names, or all, or none (default: none)")
    parser.add_argument("--folder", type=Path, default=Path("planted-app-data"))
    options = parser.parse_args()
    server = make_server(parse_weaknesses(options.weak or ["none"]), options.folder, options.port)
    host, port = str(server.server_address[0]), server.server_address[1]
    print(f"Planted app on http://{host}:{port} (weaknesses: {', '.join(options.weak) or 'none'}). Ctrl+C to stop.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        server.app.db.close()
        server.server_close()


if __name__ == "__main__":
    main()
