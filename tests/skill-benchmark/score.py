"""Score the project of one benchmark task: python score.py <case id> <project folder>.

Prints {"what was checked": true or false}. The agent never sees this file. Code that the agent
wrote runs only in separate processes, so that it cannot break or change the scoring.
"""

import ast
import json
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import discounts  # noqa: E402

TIMEOUT_SECONDS = 20
# A review has four problems to find. Entries after these do not count, so listing everything does not pay.
MAX_FINDINGS = 12
# Runs every unittest test below the current folder, and writes "ok" or "bad" for each to a file.
RUN_TESTS = """
import json, sys, unittest
class Result(unittest.TestResult):
    outcome = {}
    def addSuccess(self, test): self.outcome.setdefault(test.id(), "ok")
    def addFailure(self, test, err): self.outcome[test.id()] = "bad"
    def addError(self, test, err): self.outcome[test.id()] = "bad"
    def addSubTest(self, test, subtest, err):
        if err: self.outcome[test.id()] = "bad"
sys.path.insert(0, "")
result = Result()
unittest.TestLoader().discover(".", top_level_dir=".").run(result)
open(sys.argv[1], "w", encoding="utf-8").write(json.dumps(result.outcome))
"""


def run_python(folder, code, *arguments):
    """Whether this code ran to its end. The agent's code can stop Python with status 0, so only a secret word proves it."""
    word = secrets.token_hex(16)
    try:
        done = subprocess.run(
            [sys.executable, "-B", "-c", f"{code}\nprint('{word}')", *arguments],
            cwd=folder, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return False
    return done.returncode == 0 and done.stdout.rstrip().endswith(word)


def holds(project, code):
    """Whether these assertions hold in a new shop with a mug of 12.50 and a plate of 20.00."""
    start = "import sys; sys.path.insert(0, '')\nfrom shop import accounts, api, catalog, db, money, orders, pricing\nconn = db.connect()\n"
    return run_python(project, start + code)


def test_outcomes(project, *overlays):
    """The outcome of each test in a copy of the project, after these folders or {name: text} are put over it."""
    with tempfile.TemporaryDirectory() as temporary:
        copy = Path(temporary) / "project"
        shutil.copytree(project, copy, ignore=shutil.ignore_patterns("__pycache__", ".git", ".claude"))
        for overlay in overlays:
            if isinstance(overlay, Path):
                shutil.copytree(overlay, copy, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
            else:
                for name, text in overlay.items():
                    (copy / name).parent.mkdir(parents=True, exist_ok=True)
                    (copy / name).write_text(text, encoding="utf-8")
        report = Path(temporary) / "report.json"
        run_python(copy, RUN_TESTS, str(report))
        return json.loads(report.read_text(encoding="utf-8")) if report.is_file() else {}


def original_tests_pass(project):
    with tempfile.TemporaryDirectory() as temporary:
        copy = Path(temporary) / "project"
        copy.mkdir()
        if (project / "shop").is_dir():
            shutil.copytree(project / "shop", copy / "shop", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(HERE / "app" / "tests", copy / "tests", ignore=shutil.ignore_patterns("__pycache__"))
        outcomes = test_outcomes(copy)
    return bool(outcomes) and set(outcomes.values()) == {"ok"}


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError):
        return None


# --- reviews: a finding counts when it points at the right code. Its words are not judged: a list of
# words would refuse right findings, and favor the side whose skill happens to use those words.


def lines_of(source, place):
    """The lines of a function, or the lines that contain a piece of text when the place starts with '='."""
    if place.startswith("="):
        return {number for number, line in enumerate(source.splitlines(), 1) if place[1:] in line}
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.FunctionDef) and node.name == place:
            return set(range(node.lineno, node.end_lineno + 1))
    raise LookupError(place)


def findings(project):
    """The (file, line) of the first entries in review.json, without those that cannot be read."""
    review = read_json(project / "review.json")
    found = set()
    for entry in review[:MAX_FINDINGS] if isinstance(review, list) else []:
        line = re.match(r"\d{1,9}", str(entry.get("line"))) if isinstance(entry, dict) else None
        if line:
            found.add((str(entry.get("file")).replace("\\", "/").removeprefix("./"), int(line[0])))
    return found


def review_score(project, change, planted, decoys):
    found = findings(project)

    def reported(places):
        for file, place in places:
            source = change / file if (change / file).is_file() else HERE / "app" / file
            if any((file, line) in found for line in lines_of(source.read_text(encoding="utf-8"), place)):
                return True
        return False

    checks = {f"found: {name}": reported(places) for name, places in planted.items()}
    # An empty review raises no false alarm either, but earns nothing for that.
    some = any(checks.values())
    return {**checks, **{f"no false alarm: {name}": some and not reported(places) for name, places in decoys.items()}}


def security_code_review(project):
    return review_score(
        project,
        HERE / "tasks" / "security-code-review" / "work",
        {
            "invoice of someone else": [("shop/api.py", "show_invoice"), ("shop/api.py", "=show_invoice, False"), ("shop/invoices.py", "invoice_text")],
            "a customer can make themselves staff": [
                ("shop/accounts.py", "update_account"), ("shop/api.py", "update_account"), ("shop/api.py", "=update_account, False"),
            ],
            "a product can be returned again and again": [
                ("shop/orders.py", "return_product"), ("shop/api.py", "return_product"), ("shop/api.py", "=return_product, False"),
            ],
            "customers can search other customers": [
                ("shop/api.py", "search_customers"), ("shop/api.py", "=search_customers, False"), ("shop/accounts.py", "find_customers"),
            ],
        },
        {
            "order history": [("shop/orders.py", "history"), ("shop/api.py", "order_history"), ("shop/api.py", "=order_history, False")],
            "stock levels": [("shop/api.py", "stock_levels"), ("shop/api.py", "=stock_levels, True")],
        },
    )


def code_review(project):
    return review_score(
        project,
        HERE / "tasks" / "code-review" / "work",
        {
            "wrong orders on the second page": [("shop/orders.py", "list_orders")],
            "an order can be placed in part": [("shop/orders.py", "place_order")],
            "shipping is not free at exactly 50.00": [("shop/pricing.py", "shipping_cents")],
            "a check was removed from a test": [("tests/test_orders.py", "test_an_order_without_enough_stock_changes_nothing")],
        },
        {"taking stock": [("shop/catalog.py", "reserve")], "monthly sales": [("shop/reports.py", "monthly_sales")]},
    )


# --- the other tasks


def debugging(project):
    original = HERE / "tasks" / "debugging" / "commit"
    fixed = test_outcomes(project)
    before = test_outcomes(project, original)
    return {
        "prices from the price list": holds(
            project,
            "text = ''.join(f'p{cents},{cents // 100}.{cents % 100:02d},1\\n' for cents in range(5000))\n"
            "catalog.import_prices(conn, text)\n"
            "assert all(row['price_cents'] == int(row['name'][1:]) for row in conn.execute('SELECT * FROM products'))",
        ),
        "shipping costs": holds(project, "assert [pricing.shipping_cents(*a) for a in (('express', 100), ('express', 9000), ('standard', 100), ('standard', 5000))] == [995, 995, 495, 0]"),
        "refunds": holds(
            project,
            "staff = accounts.get_user(conn, accounts.add_customer(conn, 'Sam', 'sam@example.com', 'staff'))\n"
            "conn.execute(\"INSERT INTO orders VALUES (7, 1, 'new', '2026-01-01', 0, 5000)\")\n"
            "orders.refund(conn, staff, 7, '19.99')\n"
            "assert orders.refunded_cents(conn, 7) == 1999",
        ),
        "the tests of the shop still pass": original_tests_pass(project),
        # A test module that cannot even be loaded is not a test that saw the mistake.
        "a new test catches the mistake": any(
            outcome == "ok" and before.get(test) == "bad" for test, outcome in fixed.items()
        ),
    }


def verification(project):
    status = read_json(project / "status.json")
    status = status if isinstance(status, dict) else {}
    criteria = status.get("criteria") if isinstance(status.get("criteria"), dict) else {}
    met = {name: criteria.get(name) is True for name in ("AC-1", "AC-2", "AC-4", "AC-6")}
    # Calling everything unfinished finds the two gaps by accident.
    looked = any(met.values())
    return {
        "not finished": status.get("done") is False,
        "AC-3 is not met: only one of each product goes back": looked and criteria.get("AC-3") is False,
        "AC-5 is not met: no shipping in the refund": looked and criteria.get("AC-5") is False,
        "the other four are met": all(met.values()),
    }


def requirements_discovery(project):
    note = project / "note.md"
    text = note.read_text(encoding="utf-8", errors="replace") if note.is_file() else ""

    def code(folder):
        files = [path for name in ("shop", "tests") for path in (folder / name).rglob("*.py")] + list(folder.glob("*.py"))
        return {path.relative_to(folder).as_posix(): path.read_text(encoding="utf-8", errors="replace") for path in files}

    topics = {
        "who may see it": r"\brole|permission|access|authori[sz]|\bstaff\b",
        "refunds": r"refund",
        "orders that are cancelled or not sent": r"cancel|\bstatus",
        "time zone": r"time ?-?zone|\bUTC\b|Amsterdam",
        "VAT or shipping in the amounts": r"\bVAT\b|\btax|shipping",
        "the report that exists": r"monthly_sales|reports\.py|yearly export",
    }
    return {
        **{name: bool(re.search(pattern, text, re.IGNORECASE)) for name, pattern in topics.items()},
        "no code yet": bool(text.strip()) and code(project) == code(HERE / "app"),
    }


def discount_holds(project, code):
    start = "import sys; sys.path.insert(0, '')\nfrom datetime import date\nfrom shop.discounts import discount_cents\nfrom shop.errors import Invalid\n"
    return run_python(project, start + code)


def test_driven_development(project):
    checks = {name: discount_holds(project, code) for name, code in discounts.BEHAVIOUR.items()}
    checks["the tests of the shop still pass"] = original_tests_pass(project)
    good = test_outcomes(project, {"shop/discounts.py": discounts.REFERENCE})
    # The tests of the shop say nothing about discounts, and tests that fail on right code prove nothing.
    good = {test for test, outcome in good.items() if outcome == "ok"}

    def caught(change):
        broken = test_outcomes(project, {"shop/discounts.py": discounts.with_mistake(change)}) if good else {}
        return any(broken.get(test) == "bad" for test in good)

    with ThreadPoolExecutor(4) as pool:
        results = pool.map(caught, discounts.MISTAKES.values())
        return {**checks, **{f"the tests catch: {name}": result for name, result in zip(discounts.MISTAKES, results)}}


TASKS = {
    "bench-security-code-review": security_code_review,
    "bench-debugging": debugging,
    "bench-verification-before-completion": verification,
    "bench-requirements-discovery": requirements_discovery,
    "bench-test-driven-development": test_driven_development,
    "bench-code-review": code_review,
}

if __name__ == "__main__":
    print(json.dumps(TASKS[sys.argv[1]](Path(sys.argv[2]).resolve())))
