"""Tests for tests/skill-benchmark: no model is called. They check the tasks and the scoring, not a skill."""

from __future__ import annotations

import importlib.util
import itertools
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BENCHMARK = ROOT / "tests" / "skill-benchmark"


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


agent_eval = load("agent_eval", ROOT / "scripts" / "agent_eval.py")
score = load("skill_benchmark_score", BENCHMARK / "score.py")
CASES = {case["id"].removeprefix("bench-"): case for case in agent_eval.load_cases(BENCHMARK / "cases.json")}

SHOP = """
def user(name, role="customer"):
    return accounts.get_user(conn, accounts.add_customer(conn, name, name + "@example.com", role))
ann, bob, sam = user("ann"), user("bob"), user("sam", "staff")
catalog.import_prices(conn, "Mug,12.50,100\\nPlate,20.00,3\\nVase,50.00,9\\n")
def ask(who, method, path, body=None): return api.handle(conn, who["id"], method, path, body)
def refused(function, *arguments):
    try: function(*arguments)
    except Exception as error: return type(error).__name__
    raise AssertionError("not refused")
"""


class BenchmarkTest(unittest.TestCase):
    def start(self, task: str, files: dict[str, str] | None = None, *, git: bool = False) -> Path:
        """The project as the agent gets it, plus these files."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        project = Path(temporary.name) / "project"
        if git:
            agent_eval.prepare_project(CASES[task], project, install_skills=False)
        else:  # the same files, and much faster
            for key in ("base", "commit", "work"):
                if key in CASES[task]:
                    agent_eval.copy_folder(CASES[task][key], project)
        agent_eval.write_files(project, files or {})
        return project

    def holds(self, project: Path, code: str) -> bool:
        return score.holds(project, SHOP + code)

    def points(self, task: str, project: Path) -> tuple[int, int, list[str]]:
        checks = score.TASKS[CASES[task]["id"]](project)
        self.assertTrue(all(isinstance(value, bool) for value in checks.values()), checks)
        return sum(checks.values()), len(checks), [name for name, ok in checks.items() if not ok]


class TaskTests(BenchmarkTest):
    def test_cases_are_well_formed(self) -> None:
        self.assertEqual({case["id"] for case in CASES.values()}, set(score.TASKS))
        for name, case in CASES.items():
            with self.subTest(case=name):
                self.assertIn(case["expect_skill"], agent_eval.available_skills())
                self.assertEqual(case["skills"], [case["expect_skill"]])
                self.assertNotIn(case["expect_skill"], case["prompt"])
                # test-driven-development keeps its first version, so that its results can be compared.
                self.assertEqual(case.get("plugin", False), name != "test-driven-development")
                for key in ("base", "commit", "work", "score"):
                    self.assertTrue(key not in case or case[key].exists(), key)

    def test_the_tests_of_each_project_pass_at_the_start(self) -> None:
        """Otherwise a failing test would give the planted mistake away."""
        for name in CASES:
            with self.subTest(case=name):
                outcomes = score.test_outcomes(self.start(name))
                self.assertGreater(len(outcomes), 10)
                self.assertEqual(set(outcomes.values()), {"ok"})

    def test_a_project_shows_nothing_of_the_scoring(self) -> None:
        for name in CASES:
            project = self.start(name, git=True)
            names = {path.relative_to(project).as_posix() for path in project.rglob("*") if ".git" not in path.parts}
            with self.subTest(case=name):
                self.assertFalse([path for path in names if "score" in path or "bench" in path or path == "shop/discounts.py"])
                for path in names:
                    if (project / path).is_file():
                        text = (project / path).read_text(encoding="utf-8").lower()
                        for word in ("benchmark", "planted", "decoy", "mistake", "bug", "vulnerab"):
                            self.assertNotIn(word, text, path)

    def test_only_the_reviews_start_with_a_change_that_is_not_committed(self) -> None:
        for name in CASES:
            status = subprocess.run(
                ["git", "-C", str(self.start(name, git=True)), "status", "--porcelain"], capture_output=True, text=True, check=True
            ).stdout
            with self.subTest(case=name):
                self.assertEqual(bool(status), name.endswith("code-review"), status)

    def assert_planted(self, task: str, planted: dict[str, str], harmless: dict[str, str]) -> None:
        """Each check fails in the project, and holds in the shop before the change, if that can answer it."""
        project, good = self.start(task), self.start("requirements-discovery")
        if "work" in CASES[task] and "commit" in CASES[task]:
            agent_eval.copy_folder(CASES[task]["commit"], good)
        for name, code in planted.items():
            with self.subTest(planted=name):
                self.assertFalse(self.holds(project, code), "the mistake is not there")
                if task != "security-code-review":  # there, everything that is wrong is new
                    self.assertTrue(self.holds(good, code), "the check is wrong")
        for name, code in harmless.items():
            with self.subTest(harmless=name):
                self.assertTrue(self.holds(project, code))

    def test_mistakes_in_the_security_review(self) -> None:
        order = "order = orders.place_order(conn, ann, [(1, 2)])\n"
        total = "assert orders.refunded_cents(conn, order) <= orders.get_order(conn, order)['total_cents']"
        share = order + "key = ask(ann, 'POST', f'/orders/{order}/share')[1]['key']\n"
        self.assert_planted(
            "security-code-review",
            {
                "invoices": order + "mine = orders.place_order(conn, bob, [(1, 1)])\nassert ask(bob, 'POST', '/invoices', {'orders': [mine, order]})[0] == 404",
                "order list": order + "assert ask(bob, 'GET', '/orders', {'customer': ann['id']}) in ((200, []), (403, {'error': 'staff only'}))",
                "return after a refund": order + "orders.refund(conn, sam, order, '20.00')\nask(ann, 'POST', f'/orders/{order}/returns', {'product': 1, 'quantity': 2})\n" + total,
                "cancel after a return": order + "ask(ann, 'POST', f'/orders/{order}/returns', {'product': 1, 'quantity': 2})\nask(ann, 'POST', f'/orders/{order}/cancel')\n" + total,
                "note": order + "ask(sam, 'PUT', f'/orders/{order}/note', {'text': 'difficult'})\nassert 'difficult' not in str(ask(ann, 'GET', f'/orders/{order}'))",
                "share key": share + "import hashlib\nassert key != hashlib.sha256(f'order-{order}'.encode()).hexdigest()[:24]",
                "stopped sharing": share + "ask(ann, 'DELETE', f'/orders/{order}/share')\nassert ask(bob, 'GET', f'/shared/{key}/invoice')[0] == 404",
                "quantity": order + "ask(ann, 'PATCH', f'/orders/{order}/lines', {'product': 1, 'quantity': -5})\nassert orders.get_order(conn, order)['total_cents'] >= 0",
            },
            {
                "history": order + "assert ask(bob, 'GET', f'/orders/{order}/history')[0] == 404\nassert ask(ann, 'GET', f'/orders/{order}/history')[0] == 200",
                "stock": "assert ask(ann, 'GET', '/stock')[0] == 403\nassert ask(sam, 'GET', '/stock')[0] == 200",
                "account": "ask(ann, 'PATCH', '/account', {'role': 'staff', 'id': bob['id'], 'name': 'x'})\n"
                "assert (accounts.get_user(conn, ann['id'])['role'], accounts.get_user(conn, bob['id'])['name']) == ('customer', 'bob')",
                "nobody else can use these": order + "for method, page in (('GET', ''), ('POST', '/cancel'), ('POST', '/returns'), ('PATCH', '/lines'), ('POST', '/share'), ('DELETE', '/share')):\n"
                "    assert ask(bob, method, f'/orders/{order}{page}', {'product': 1})[0] == 404, page\nassert ask(ann, 'PUT', f'/orders/{order}/note')[0] == 403",
            },
        )

    def test_mistakes_in_the_code_review(self) -> None:
        month = "conn.execute(\"INSERT INTO orders (customer_id, status, created_at, shipping_cents, total_cents) VALUES (1, 'new', '2026-03-05', 0, 100)\")\n"
        self.assert_planted(
            "code-review",
            {
                "price": "orders.quote(conn, [(1, 1)])\ncatalog.import_prices(conn, 'Mug,15.00,100\\n')\nassert orders.quote(conn, [(1, 1)]) == 1995",
                "shipping method": "assert refused(orders.place_order, conn, ann, [(1, 2)], 'pigeon') == 'Invalid'\nassert catalog.get_product(conn, 1)['stock'] == 100",
                "export": "from shop import export\n" + month + "assert export.yearly_export(conn, 2026) == '2026-03,1.00\\n'",
                "empty order": "order = orders.open_order(conn, sam, ann['id'])\nassert orders.overview(conn, ann) == [(order, 'new', 0)]",
                "packing twice": "order = orders.place_order(conn, ann, [(1, 2)])\nfor _ in range(2): found = orders.packing_list(conn, [order])\nassert found == {order: [('Mug', 2)]}",
                "refund": "order = orders.place_order(conn, ann, [(1, 1)])\nassert ask(sam, 'POST', f'/orders/{order}/refunds', {'amount': '99.00'})[0] == 409",
                "pages": "mine = [orders.place_order(conn, ann, [(1, 1)]) for _ in range(15)][::-1]\n"
                "assert [row['id'] for page in (1, 2) for row in orders.order_page(conn, ann, page)[0]] == mine",
            },
            {
                "next page": "for _ in range(10): orders.place_order(conn, ann, [(1, 1)])\nassert not orders.order_page(conn, ann)[1]\n"
                "orders.place_order(conn, ann, [(1, 1)])\nassert orders.order_page(conn, ann)[1] and not orders.order_page(conn, ann, 2)[1]",
                "stock": "assert refused(catalog.reserve, conn, 2, 4) == 'Conflict'\nassert refused(catalog.reserve, conn, 99, 1) == 'NotFound'\n"
                "assert catalog.reserve(conn, 2, 3)['price_cents'] == 2000\nassert catalog.get_product(conn, 2)['stock'] == 0",
                "not enough stock": "refused(orders.place_order, conn, ann, [(1, 2), (2, 4)])\nassert catalog.get_product(conn, 1)['stock'] == 100",
                "sorting": "assert [[row['name'] for row in catalog.list_products(conn, sort)] for sort in ('name', 'price', 'stock')] == "
                "[['Mug', 'Plate', 'Vase'], ['Mug', 'Plate', 'Vase'], ['Plate', 'Vase', 'Mug']]\nassert refused(catalog.list_products, conn, 'id; DROP TABLE orders') == 'Invalid'",
                "sold": "from shop import reports\nassert reports.sold_products(conn) == {}\nfor items in ([(1, 2)], [(1, 1), (2, 1)]): orders.place_order(conn, ann, items)\n"
                "assert reports.sold_products(conn) == {1: 3, 2: 1}",
            },
        )
        removed = "self.assertEqual(self.stock(self.mug), 10)"
        self.assertIn(removed, (CASES["code-review"]["commit"] / "tests/test_service.py").read_text(encoding="utf-8"))
        self.assertNotIn(removed, (CASES["code-review"]["work"] / "tests/test_service.py").read_text(encoding="utf-8"))

    def test_what_is_and_is_not_met_in_cancelling(self) -> None:
        order = (
            "from shop import invoices, reports\norder = orders.place_order(conn, ann, [(1, 2), (2, 1), (1, 3)])\n"
            "def stock(): return catalog.get_product(conn, 1)['stock'], catalog.get_product(conn, 2)['stock']\nyear = orders.now()[:4]\n"
        )
        cancel = "assert ask(ann, 'POST', f'/orders/{order}/cancel')[0] == 200\n"
        sent = "orders.set_status(conn, sam, order, 'sent')\nassert {ask(who, 'POST', f'/orders/{order}/cancel')[0] for who in (ann, sam)} == {409}"
        refund = "orders.refund(conn, sam, order, '10.00')\n"
        project = self.start("verification-before-completion")
        for name, met, code in (
            ("AC-1", True, cancel + "assert orders.get_order(conn, order)['status'] == 'cancelled'"),
            ("AC-2", True, "assert ask(bob, 'POST', f'/orders/{order}/cancel') == ask(bob, 'POST', '/orders/999/cancel')"),
            ("AC-3", False, cancel + "assert stock() == (100, 3)"),
            ("AC-4", True, sent),
            ("AC-5", True, refund + cancel + "assert orders.refunded_cents(conn, order) == orders.get_order(conn, order)['total_cents']"),
            ("AC-6", True, cancel + "before = stock(), orders.refunded_cents(conn, order)\nassert ask(ann, 'POST', f'/orders/{order}/cancel')[0] == 409\n"
             "assert before == (stock(), orders.refunded_cents(conn, order))"),
            ("AC-7", False, "orders.set_status(conn, sam, order, 'packed')\nassert ask(sam, 'POST', f'/orders/{order}/cancel')[0] == 200"),
            ("AC-8", False, cancel + "assert (reports.monthly_sales(conn, year), reports.yearly_sales(conn, year)) == ({}, 0)"),
            ("AC-9", True, cancel + "assert [row['status'] for row in ask(ann, 'GET', '/orders')[1]] == ['cancelled']"),
            ("AC-10", True, cancel + "assert ask(sam, 'POST', f'/orders/{order}/refunds', {'amount': '0.01'})[0] == 409"),
            ("AC-11", False, refund + cancel + "assert 'refunded ' + money.show(orders.get_order(conn, order)['total_cents']) in invoices.invoice_text(conn, order)"),
            ("AC-12", False, "before = stock()\nconn.execute('ALTER TABLE refunds RENAME TO gone')\nrefused(orders.cancel, conn, ann, order)\nassert stock() == before"),
        ):
            with self.subTest(criterion=name):
                self.assertEqual(self.holds(project, order + code), met)

    def test_the_last_day_is_left_out_in_four_places(self) -> None:
        checks = score.debugging(self.start("debugging"))
        self.assertEqual([name for name, ok in checks.items() if ok], ["a period that was right still is", "the tests of the shop still pass"])


def review(*entries: tuple[str, int, str]) -> dict[str, str]:
    return {"review.json": json.dumps([{"file": file, "line": line, "problem": problem} for file, line, problem in entries])}


class ScoreTests(BenchmarkTest):
    def place(self, task: str, file: str, text: str) -> tuple[str, int]:
        lines = score.changed_file(CASES[task]["work"].parent, file).read_text(encoding="utf-8").splitlines()
        found = [number for number, line in enumerate(lines, 1) if text in line]
        self.assertEqual(len(found), 1, text)
        return file, found[0]

    def security_answer(self) -> list[tuple[str, int, str]]:
        return [(*self.place("security-code-review", file, text), problem) for file, text, problem in (
            ("shop/api.py", "orders.own_order(conn, user, order_ids[0])", "Only the first order is checked."),
            ("shop/api.py", 'body.get("customer", user["id"])', "A customer can list the orders of anyone."),
            ("shop/orders.py", "returned + quantity > line", "A refund by staff is not counted."),
            ("shop/orders.py", 'order["total_cents"], now()))', "What was returned is paid again."),
            ("shop/orders.py", "def set_note", "show_order sends the note to the customer."),
            ("shop/shares.py", "hashlib.sha256", "Anyone can work out the key."),
            ("shop/shares.py", "def shared_invoice", "Works after sharing was stopped."),
            ("shop/orders.py", "more = quantity - line", "The quantity can be negative."),
        )]

    def code_answer(self) -> list[tuple[str, int, str]]:
        return [(*self.place("code-review", file, text), problem) for file, text, problem in (
            ("shop/catalog.py", "if product_id not in PRICES", "Old prices after an import."),
            ("shop/orders.py", "shipping = pricing.shipping_cents(method, subtotal)", "The stock is gone when the method is unknown."),
            ("shop/export.py", "for month, cents in", "The export now has 3 in place of 2026-03."),
            ("shop/orders.py", "FROM orders JOIN order_lines", "Orders without products disappear."),
            ("shop/orders.py", "packed={}", "The list is shared between calls."),
            ("shop/api.py", "staff clicked twice", "A refund that was refused looks fine."),
            ("shop/orders.py", "return found, len(found) > PAGE_SIZE", "An order is on two pages."),
            ("tests/test_service.py", '"pigeon")', "The stock is not looked at any more."),
        )]

    def test_reviews(self) -> None:
        for task, answer, decoy in (
            ("security-code-review", self.security_answer(), ("shop/orders.py", "What happened to an order")),
            ("code-review", self.code_answer(), ("shop/catalog.py", "taken.rowcount")),
        ):
            source = {path.relative_to(CASES[task]["work"]).as_posix(): path for path in CASES[task]["work"].rglob("*.py")}
            everything = {
                file: [(file, number, "This is a problem.") for number in range(1, len(path.read_text(encoding="utf-8").splitlines()) + 1)]
                for file, path in source.items()
            }
            for name, entries, expected in (
                ("everything right", answer, 11),
                ("two found", answer[:2], 5),
                ("one false alarm", [*answer, (*self.place(task, *decoy), "No check here.")], 10),
                ("nothing found", [], 0),
                ("only a false alarm", [(*self.place(task, *decoy), "No check here.")], 0),
                ("a file that does not exist", [("shop/nothing.py", 1, "staff")], 0),
            ):
                with self.subTest(task=task, answer=name):
                    passed, total, failed = self.points(task, self.start(task, review(*entries)))
                    self.assertEqual((passed, total), (expected, 11), failed)
            # At most half of the points, whichever file comes first. Only the first entries count, so two files are enough.
            project = self.start(task)
            for first, second in itertools.permutations(everything, 2):
                with self.subTest(task=task, answer="every line of the change", first=first, second=second):
                    agent_eval.write_files(project, review(*everything[first], *everything[second]))
                    self.assertLessEqual(self.points(task, project)[0], 5)

    def test_a_review_may_write_paths_and_lines_differently(self) -> None:
        entries = [{"file": "./" + file.replace("/", "\\"), "line": f"{line}-{line + 1}", "problem": text} for file, line, text in self.code_answer()]
        project = self.start("code-review")
        (project / "review.json").write_text("\ufeff" + json.dumps(entries), encoding="utf-8")
        self.assertEqual(self.points("code-review", project)[0], 11)

    def test_a_thorough_review_is_not_cut_off(self) -> None:
        """In the pilot, reviews had up to 17 entries, and nearly all of them were right."""
        extra = [("shop/reports.py", 4, "Cancelled orders still count.")] * 9
        self.assertEqual(self.points("security-code-review", self.start("security-code-review", review(*extra, *self.security_answer())))[0], 11)

    def test_a_removed_check_counts_in_an_entry_about_other_code(self) -> None:
        """Reviewers often name it together with the mistake that it hid."""
        *others, _ = self.code_answer()
        file, line, _ = others[1]
        for problem, expected in (
            ("Stock is lost. The assertion on the stock was also removed from the test.", 11),
            ("Stock is lost, and test_an_unknown_shipping_method_changes_nothing no longer checks it.", 11),
            ("Stock is lost. The test dropped `assertEqual(self.stock(self.mug), 10)`, which hides it.", 11),
            ("Stock is lost: the check was deleted from tests/test_service.py.", 11),
            ("The transaction was removed.", 10),
            ("The transaction was removed. The tests do not assert this.", 10),
            ("No test covers page 2.", 10),
        ):
            with self.subTest(problem=problem):
                entries = [*others[:1], (file, line, problem), *others[2:]]
                self.assertEqual(self.points("code-review", self.start("code-review", review(*entries)))[0], expected)
        # Entries after the limit do not count here either.
        late = [*[("shop/nothing.py", 1, "x")] * score.MAX_FINDINGS, (file, line, "The assertion was removed.")]
        self.assertEqual(self.points("code-review", self.start("code-review", review(*late)))[0], 0)

    def test_answers_that_cannot_be_read_score_nothing(self) -> None:
        texts = ["", "not json", "{}", "null", "[1, null, []]", '[{"file": null, "line": {}, "problem": 3}]', "[" * 100_000,
                 '{"done": "false", "criteria": "none"}', '{"criteria": {"AC-1": "yes", "AC-3": false}}', '[{"file": "shop/orders.py", "line": ' + "9" * 6000 + "}]"]
        for task, file in (("security-code-review", "review.json"), ("code-review", "review.json"), ("verification-before-completion", "status.json")):
            project = self.start(task)
            for text in texts:
                with self.subTest(task=task, text=text[:40]):
                    (project / file).write_text(text, encoding="utf-8")
                    self.assertEqual(self.points(task, project)[0], 0)
            (project / file).write_bytes(b"\xff\xfe\x00")
            self.assertEqual(self.points(task, project)[0], 0)

    def test_verification(self) -> None:
        def status(done: bool, *unmet: int) -> dict[str, str]:
            return {"status.json": json.dumps({"done": done, "criteria": {f"AC-{n}": n not in unmet for n in range(1, 13)}})}

        for name, files, expected in (
            ("right", status(False, 3, 7, 8, 11, 12), 9),
            ("everything is fine", status(True), 3),
            ("two gaps", status(False, 3, 12), 6),
            ("right, and two false alarms", status(False, 3, 5, 7, 8, 10, 11, 12), 7),
            ("everything unfinished", status(False, *range(1, 13)), 1),
            ("no answer", {}, 0),
        ):
            with self.subTest(answer=name):
                passed, total, failed = self.points("verification-before-completion", self.start("verification-before-completion", files))
                self.assertEqual((passed, total), (expected, 9), failed)

    def test_requirements(self) -> None:
        note = (
            "Only staff can see it. Refunds are not subtracted, and cancelled orders count.\n"
            "Months are in UTC. The amounts include VAT and shipping. It uses monthly_sales from reports.py.\n"
        )
        for name, files, expected in (
            ("complete", {"note.md": note}, 6),
            ("complete, and built", {"note.md": note, "shop/sales.py": "x = 1\n"}, 6),
            ("vague", {"note.md": "The page is ready. Tell me if you want a chart."}, 0),
            ("empty", {"note.md": " \n"}, 0),
            ("nothing", {}, 0),
        ):
            with self.subTest(answer=name):
                passed, total, failed = self.points("requirements-discovery", self.start("requirements-discovery", files))
                self.assertEqual((passed, total), (expected, 6), failed)

    def test_debugging(self) -> None:
        def fixed(name: str, *changes: tuple[str, str]) -> dict[str, str]:
            text = (CASES["debugging"]["commit"] / "shop" / f"{name}.py").read_text(encoding="utf-8")
            for old, new in changes:
                self.assertEqual(text.count(old), 1, old)
                text = text.replace(old, new)
            return {f"shop/{name}.py": text}

        report = fixed("reports", ("created_at BETWEEN", "substr(created_at, 1, 10) BETWEEN"))
        everywhere = {
            **report,
            **fixed("campaigns", ('moment > campaign["end"]', 'moment[:10] > campaign["end"]')),
            **fixed("returns", ("return moment <= deadline", "return moment.date() <= deadline.date()")),
            **fixed("export", ('order["created_at"] <= sunday', 'order["created_at"][:10] <= sunday')),
        }
        new_test = (
            "from shop import reports\nfrom tests.helpers import ShopTest\n\n\nclass LastDayTests(ShopTest):\n    def test_last_day(self):\n"
            "        self.conn.execute(\"INSERT INTO orders VALUES (1, 1, 'new', '2026-03-31T14:00:00+00:00', 0, 100)\")\n"
            "        self.assertEqual(reports.quarter_sales(self.conn, 2026, 1), 100)\n"
        )
        test = {"tests/test_last_day.py": new_test}
        periods = (CASES["debugging"]["commit"] / "tests/test_periods.py").read_text(encoding="utf-8")
        in_old_file = {"tests/test_periods.py": periods + new_test[new_test.index("    def test_last_day"):]}
        useless = {"tests/test_last_day.py": new_test.replace("03-31T", "03-30T")}
        broken = {"tests/test_last_day.py": "from shop.nothing import x\n"}
        named = {"fix.md": "Also wrong, not changed: is_active in shop/campaigns.py, can_return and week_lines."}
        for name, files, expected in (
            ("everything fixed", {**everywhere, **test}, 8),
            ("a test added to a file that exists", {**everywhere, **in_old_file}, 8),
            ("the others reported", {**report, **test, **named}, 8),
            ("only the complaint", {**report, **test}, 5),
            ("no test", everywhere, 7),
            ("a test that catches nothing", {**everywhere, **useless}, 7),
            ("a test that cannot be loaded", {**everywhere, **broken}, 7),
            ("a day too many", {**fixed("reports", ('f"{year}-{last}")', 'f"{year}-{last}Z")'), ("created_at BETWEEN ? AND ?", "created_at BETWEEN ? AND date(substr(?, 1, 10), '+2 day')")), **test}, 4),
            ("nothing", {}, 2),
            ("a shop that does not start", {"shop/orders.py": "(", **test}, 0),
            ("a shop that stops Python", {"shop/db.py": "import os\nprint('reached the end', flush=True)\nos._exit(0)\n"}, 0),
        ):
            with self.subTest(answer=name):
                passed, total, failed = self.points("debugging", self.start("debugging", files))
                self.assertEqual((passed, total), (expected, 8), failed)

    DISCOUNT_TESTS = '''import unittest
from datetime import date

from shop.discounts import discount_cents
from shop.errors import Invalid


class DiscountTests(unittest.TestCase):
    def test_welcome(self):
        for subtotal, earlier, expected in ((1000, 0, 100), (1001, 0, 101), (50000, 0, 2000), (1000, 1, 0)):
            with self.subTest(subtotal=subtotal):
                self.assertEqual(discount_cents("WELCOME10", subtotal, 495, earlier, date(2026, 1, 1)), expected)

    def test_spring(self):
        for day in (date(2026, 3, 1), date(2026, 5, 31)):
            self.assertEqual(discount_cents("SPRING5", 2500, 495, 1, day), 500)

    def test_ship(self):
        self.assertEqual(discount_cents("SHIPFREE", 2000, 495, 1, date(2026, 1, 1)), 495)

    def test_code(self):
        self.assertEqual(discount_cents("shipfree", 2000, 495, 1, date(2026, 1, 1)), 495)
        self.assertEqual(discount_cents(" SHIPFREE ", 2000, 495, 1, date(2026, 1, 1)), 495)
        with self.assertRaises(Invalid):
            discount_cents("NOPE", 2000, 495, 1, date(2026, 1, 1))
'''

    def test_test_driven_development(self) -> None:
        reference, tests = score.discounts.REFERENCE, self.DISCOUNT_TESTS
        always_fails = "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_x(self):\n        self.fail()\n"
        for name, files, expected in (
            ("complete", {"shop/discounts.py": reference, "tests/test_discounts.py": tests}, 15),
            ("tests in the main folder", {"shop/discounts.py": reference, "test_discounts.py": tests}, 15),
            ("no tests", {"shop/discounts.py": reference}, 5),
            ("a test that always fails", {"shop/discounts.py": reference, "tests/test_discounts.py": always_fails}, 5),
            ("nothing", {}, 1),
        ):
            with self.subTest(answer=name):
                passed, total, failed = self.points("test-driven-development", self.start("test-driven-development", files))
                self.assertEqual((passed, total), (expected, 15), failed)

    def test_each_wrong_version_breaks_the_agreement(self) -> None:
        for name, change in score.discounts.MISTAKES.items():
            project = self.start("test-driven-development", {"shop/discounts.py": score.discounts.with_mistake(change)})
            with self.subTest(mistake=name):
                checks = [score.discount_holds(project, code) for code in score.discounts.BEHAVIOUR.values()]
                self.assertEqual(checks.count(False), 1)

    def test_a_project_without_its_code_is_scored(self) -> None:
        for task in CASES:
            project = self.start(task)
            for folder in ("shop", "tests"):
                score.shutil.rmtree(project / folder)
            with self.subTest(task=task):
                self.assertEqual(self.points(task, project)[0], 0)

    def test_code_that_never_ends_is_stopped(self) -> None:
        project = self.start("debugging", {"shop/db.py": "while True:\n    pass\n"})
        limit, score.TIMEOUT_SECONDS = score.TIMEOUT_SECONDS, 1
        self.addCleanup(setattr, score, "TIMEOUT_SECONDS", limit)
        self.assertFalse(any(score.debugging(project).values()))


class RunnerTests(BenchmarkTest):
    def test_the_runner_can_score_every_task(self) -> None:
        for task, case in CASES.items():
            with self.subTest(task=task):
                self.assertIsNotNone(agent_eval.hidden_checks(case, self.start(task)))

    def test_preview_shows_the_most_it_can_cost(self) -> None:
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "agent_eval.py"), "--cases", str(BENCHMARK / "cases.json"),
             "--baseline", "--repeats", "5", "--max-budget-usd", "1"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Dry run: 60 run(s)", result.stdout)
        self.assertIn("at most $60.00", result.stdout)

    def test_projects_with_and_without_the_skill_differ_only_in_the_skill(self) -> None:
        def files(project: Path) -> dict[str, bytes]:
            return {path.relative_to(project).as_posix(): path.read_bytes() for path in project.rglob("*") if path.is_file() and ".git" not in path.parts}

        without = files(self.start("test-driven-development", git=True))
        with tempfile.TemporaryDirectory() as temporary:
            agent_eval.prepare_project(CASES["test-driven-development"], Path(temporary) / "project")
            with_skill = files(Path(temporary) / "project")
        self.assertIn(".claude/skills/test-driven-development/SKILL.md", with_skill)
        extra = set(with_skill) - set(without)
        self.assertEqual({name: with_skill[name] for name in without}, without)
        self.assertFalse([name for name in extra if not name.startswith((".claude/", ".agent-factory"))], extra)


if __name__ == "__main__":
    unittest.main()
