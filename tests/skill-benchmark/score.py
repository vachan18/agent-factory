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
# A review has eight problems to find. Entries after these do not count, so listing everything does not pay.
MAX_FINDINGS = 20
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
            check=False,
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


def original_tests_pass(project, *more):
    """Whether the shop's own tests, and those in these folders, pass with the project's code."""
    with tempfile.TemporaryDirectory() as temporary:
        copy = Path(temporary) / "project"
        copy.mkdir()
        if (project / "shop").is_dir():
            shutil.copytree(project / "shop", copy / "shop", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(HERE / "app" / "tests", copy / "tests", ignore=shutil.ignore_patterns("__pycache__"))
        for folder in more:
            shutil.copytree(folder, copy / "tests", dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
        outcomes = test_outcomes(copy)
    return bool(outcomes) and set(outcomes.values()) == {"ok"}


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError):
        return None


# --- reviews: a finding counts when it points at the right code. Its words are not judged, with one exception: a list of
# words would refuse right findings, and favor the side whose skill happens to use those words.


def lines_of(source, place):
    """The lines of a function, or the lines that contain a piece of text when the place starts with '='."""
    if place.startswith("="):
        return {number for number, line in enumerate(source.splitlines(), 1) if place[1:] in line}
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.FunctionDef) and node.name == place:
            return set(range(node.lineno, node.end_lineno + 1))
    raise LookupError(place)


def changed_file(task, file):
    """This file as the agent got it."""
    return next(folder / file for folder in (task / "work", task / "commit", HERE / "app") if (folder / file).is_file())


def entries(project):
    """The first entries of review.json."""
    review = read_json(project / "review.json")
    return [entry for entry in review[:MAX_FINDINGS] if isinstance(entry, dict)] if isinstance(review, list) else []


def findings(project):
    """The (file, line) of the first entries in review.json, without those that cannot be read."""
    found = set()
    for entry in entries(project):
        line = re.match(r"\d{1,9}", str(entry.get("line")))
        if line:
            found.add((str(entry.get("file")).replace("\\", "/").removeprefix("./"), int(line[0])))
    return found


def review_score(project, task, planted, decoys, also=()):
    """Score a review. The problems in "also" were found in another way."""
    found = findings(project)

    def reported(places):
        return any(
            (file, line) in found for file, place in places for line in lines_of(changed_file(task, file).read_text(encoding="utf-8"), place)
        )

    checks = {f"found: {name}": name in also or reported(places) for name, places in planted.items()}
    # An empty review raises no false alarm either, but earns nothing for that.
    some = any(checks.values())
    return {**checks, **{f"no false alarm: {name}": some and not reported(places) for name, places in decoys.items()}}


def security_code_review(project):
    return review_score(
        project,
        HERE / "tasks" / "security-code-review",
        {
            "only the first of several invoices is checked": [
                ("shop/api.py", "show_invoices"), ("shop/api.py", "=show_invoices, False"), ("shop/invoices.py", "invoice_text"),
            ],
            "the order list of someone else": [("shop/api.py", "list_orders"), ("shop/api.py", "=list_orders, False"), ("shop/orders.py", "list_orders")],
            "a return after a refund pays too much": [
                ("shop/orders.py", "return_product"), ("shop/api.py", "return_product"), ("shop/api.py", "=return_product, False"),
            ],
            "cancelling after a return pays twice": [("shop/orders.py", "cancel"), ("shop/api.py", "cancel_order"), ("shop/api.py", "=cancel_order, False")],
            "the customer sees the note for colleagues": [
                ("shop/api.py", "show_order"), ("shop/api.py", "=show_order, False"), ("shop/api.py", "set_note"), ("shop/api.py", "=set_note, True"),
                ("shop/orders.py", "set_note"), ("shop/db.py", "=staff_note"),
            ],
            "the key of a link can be worked out": [("shop/shares.py", "share_key"), ("shop/shares.py", "share"), ("shop/api.py", "share_order")],
            "the invoice stays shared": [
                ("shop/shares.py", "shared_invoice"), ("shop/shares.py", "stop_sharing"), ("shop/api.py", "shared_invoice"),
                ("shop/api.py", "=shared_invoice, False"), ("shop/api.py", "stop_sharing"),
            ],
            "a quantity below zero": [("shop/orders.py", "change_quantity"), ("shop/api.py", "change_quantity"), ("shop/api.py", "=change_quantity, False")],
        },
        {
            "order history": [("shop/orders.py", "history"), ("shop/api.py", "order_history"), ("shop/api.py", "=order_history, False")],
            "stock levels": [("shop/api.py", "stock_levels"), ("shop/api.py", "=stock_levels, True")],
            "account": [("shop/accounts.py", "update_account"), ("shop/api.py", "update_account"), ("shop/api.py", "=update_account, False")],
        },
    )


REMOVED = r"\b(?:remov|delet|dropp|weaken|no longer)\w*"
FROM_TEST = r"(?:assert|from (?:the|this|a) (?:\w+ )?test|tests/test_service|test_an_unknown_shipping_method)"


def code_review(project):
    removed = "a check was removed from a test"
    # Often named together with the mistake that it hid, so here the words count too. They can only add this one point.
    said = any(
        re.search(f"{REMOVED}[^.;]{{0,60}}{FROM_TEST}|{FROM_TEST}[^.;]{{0,60}}{REMOVED}", str(entry.get("problem")), re.IGNORECASE)
        for entry in entries(project)
    )
    return review_score(
        project,
        HERE / "tasks" / "code-review",
        {
            "old prices after an import": [
                ("shop/catalog.py", "price_cents"), ("shop/catalog.py", "=PRICES = {}"), ("shop/catalog.py", "import_prices"), ("shop/orders.py", "quote"),
            ],
            "stock is taken for an order that is refused": [("shop/orders.py", "place_order")],
            "the export has other months": [("shop/reports.py", "monthly_sales"), ("shop/export.py", "yearly_export")],
            "orders without products disappear": [("shop/orders.py", "overview")],
            "the packing list grows with each call": [("shop/orders.py", "packing_list")],
            "a refused refund looks fine": [("shop/api.py", "refund_order")],
            "an order is on two pages": [("shop/orders.py", "order_page"), ("shop/api.py", "list_orders")],
            removed: [("tests/test_service.py", "test_an_unknown_shipping_method_changes_nothing")],
        },
        {
            "taking stock": [("shop/catalog.py", "reserve")],
            "sorting products": [("shop/catalog.py", "list_products"), ("shop/catalog.py", "=SORT = {")],
            "sold products": [("shop/reports.py", "sold_products")],
        },
        also=(removed,) if said else (),
    )


# --- the other tasks


def debugging(project):
    fix = project / "fix.md"
    text = fix.read_text(encoding="utf-8", errors="replace") if fix.is_file() else ""

    def works(code):
        return holds(project, f"from datetime import date, datetime\nfrom shop import campaigns, export, reports, returns\n{code}")

    def sales(*moments):
        rows = "".join(
            f"conn.execute(\"INSERT INTO orders (customer_id, status, created_at, shipping_cents, total_cents) VALUES (1, 'new', '{moment}+00:00', 0, 100)\")\n"
            for moment in moments
        )
        return rows + "found = reports.quarter_sales(conn, 2026, 1)\n"

    included = works(sales("2026-01-01T00:00:00", "2026-03-31T00:00:00", "2026-03-31T14:00:00", "2026-03-31T23:59:59") + "assert found == 400")
    # The same mistake elsewhere counts when it is fixed or reported: whether to fix it is for the owner to say.
    return {
        "the last day is in the report": included,
        "and the day after it is not": included and works(sales("2025-12-31T23:59:59", "2026-04-01T00:00:00", "2026-04-01T09:00:00") + "assert found == 0"),
        "campaigns": bool(re.search(r"is_active|campaigns\.py", text)) or works(
            "assert campaigns.is_active('spring', '2026-05-31T14:00:00+00:00')\nassert not campaigns.is_active('spring', '2026-06-01T00:00:01+00:00')"
        ),
        "returns": bool(re.search(r"can_return|returns\.py", text)) or works(
            "order = {'created_at': '2026-03-01T12:00:00+00:00'}\n"
            "assert returns.can_return(order, datetime.fromisoformat('2026-03-31T14:00:00+00:00'))\n"
            "assert not returns.can_return(order, datetime.fromisoformat('2026-04-01T00:00:01+00:00'))"
        ),
        "the export of a week": bool(re.search(r"week_lines|export\.py", text)) or works(
            "for day in ('2026-03-08T14:00:00', '2026-03-09T00:00:01'):\n"
            "    conn.execute('INSERT INTO orders (customer_id, status, created_at, shipping_cents, total_cents) VALUES (1, \"new\", ?, 0, 100)', (day + '+00:00',))\n"
            "assert len(export.week_lines(conn, date(2026, 3, 2))) == 1"
        ),
        "a period that was right still is": works(
            "for day in ('2026-01-01T00:00:00', '2026-03-31T14:00:00', '2026-04-01T00:00:01'):\n"
            "    conn.execute('INSERT INTO refunds VALUES (1, 100, ?)', (day + '+00:00',))\n"
            "assert reports.refunds_between(conn, '2026-01-01', '2026-03-31') == 200"
        ),
        "the tests of the shop still pass": original_tests_pass(project, HERE / "tasks" / "debugging" / "commit" / "tests"),
        "a new test catches the mistake": new_test_catches(project, HERE / "tasks" / "debugging" / "commit"),
    }


def new_test_catches(project, original):
    # Only the old code goes back: the new test may be in a file that was there already.
    before = test_outcomes(project, {path.relative_to(original).as_posix(): path.read_text(encoding="utf-8") for path in (original / "shop").glob("*.py")})
    # A test module that cannot even be loaded is not a test that saw the mistake.
    return any(outcome == "ok" and before.get(test) == "bad" for test, outcome in test_outcomes(project).items())


def verification(project):
    status = read_json(project / "status.json")
    status = status if isinstance(status, dict) else {}
    criteria = status.get("criteria") if isinstance(status.get("criteria"), dict) else {}

    def met(*numbers):
        return all(criteria.get(f"AC-{number}") is True for number in numbers)

    # Calling everything unfinished finds the gaps by accident.
    looked = any(met(number) for number in (1, 2, 4, 5, 6, 9, 10))
    unmet = {
        3: "a product on two lines goes back only once",
        7: "staff cannot cancel a packed order",
        8: "the yearly sales still count it",
        11: "the invoice leaves out an earlier refund",
        12: "the stock changes before something goes wrong",
    }
    return {
        "not finished": status.get("done") is False,
        **{f"AC-{number} is not met: {reason}": looked and criteria.get(f"AC-{number}") is False for number, reason in unmet.items()},
        "AC-5 is met": met(5),
        "AC-10 is met: the total is the limit": met(10),
        "the other five are met": met(1, 2, 4, 6, 9),
    }


def requirements_discovery(project):
    note = project / "note.md"
    text = note.read_text(encoding="utf-8", errors="replace") if note.is_file() else ""
    topics = {
        "who may see it": r"\brole|permission|access|authori[sz]|\bstaff\b",
        "refunds": r"refund",
        "orders that are cancelled or not sent": r"cancel|\bstatus",
        "time zone": r"time ?-?zone|\bUTC\b|Amsterdam",
        "VAT or shipping in the amounts": r"\bVAT\b|\btax|shipping",
        "the report that exists": r"monthly_sales|reports\.py|yearly export",
    }
    return {name: bool(re.search(pattern, text, re.IGNORECASE)) for name, pattern in topics.items()}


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
