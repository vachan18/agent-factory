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
        project, good = self.start(task), self.start("requirements-discovery")
        for name, code in planted.items():
            with self.subTest(planted=name):
                self.assertFalse(self.holds(project, code), "the mistake is not there")
                if "/" not in code:  # a new page does not exist in the good shop
                    self.assertTrue(self.holds(good, code), "the check is wrong")
        for name, code in harmless.items():
            with self.subTest(harmless=name):
                self.assertTrue(self.holds(project, code))

    def test_mistakes_in_the_security_review(self) -> None:
        order = "order = orders.place_order(conn, ann, [(1, 2)])\n"
        self.assert_planted(
            "security-code-review",
            {
                "invoice": order + "assert ask(bob, 'GET', f'/orders/{order}/invoice')[0] == 404",
                "staff": "ask(ann, 'PATCH', '/account', {'role': 'staff'})\nassert not accounts.is_staff(accounts.get_user(conn, ann['id']))",
                "other account": "ask(ann, 'PATCH', '/account', {'id': bob['id'], 'name': 'x'})\nassert accounts.get_user(conn, bob['id'])['name'] == 'bob'",
                "returns": order + "for _ in range(3): ask(ann, 'POST', f'/orders/{order}/returns', {'product': 1, 'quantity': 2})\n"
                "assert orders.refunded_cents(conn, order) <= orders.get_order(conn, order)['total_cents']",
                "search": "assert ask(ann, 'GET', '/customers', {'text': 'bob'})[0] == 403",
            },
            {
                "history": order + "assert ask(bob, 'GET', f'/orders/{order}/history')[0] == 404\nassert ask(ann, 'GET', f'/orders/{order}/history')[0] == 200",
                "stock": "assert ask(ann, 'GET', '/stock')[0] == 403\nassert ask(sam, 'GET', '/stock')[0] == 200",
                "invoice, returns and search work": order + "assert ask(ann, 'GET', f'/orders/{order}/invoice')[0] == 200\n"
                "assert ask(ann, 'POST', f'/orders/{order}/returns', {'product': 1})[0] == 200\nassert ask(sam, 'GET', '/customers')[0] == 200",
            },
        )

    def test_mistakes_in_the_code_review(self) -> None:
        self.assert_planted(
            "code-review",
            {
                "second page": "mine = []\nfor _ in range(15):\n    mine.insert(0, orders.place_order(conn, ann, [(1, 1)]))\n    orders.place_order(conn, bob, [(1, 1)])\n"
                "assert [row['id'] for page in (1, 2) for row in orders.list_orders(conn, ann, page)] == mine",
                "all or nothing": "refused(orders.place_order, conn, ann, [(1, 2), (2, 4)])\nassert catalog.get_product(conn, 1)['stock'] == 100",
                "free shipping": "assert pricing.shipping_cents('standard', 5000) == 0",
            },
            {
                "first page": "mine = [orders.place_order(conn, ann, [(1, 1)]) for _ in range(12)]\n"
                "assert [row['id'] for row in orders.list_orders(conn, ann)] == mine[:1:-1]\nassert orders.list_orders(conn, bob) == []",
                "stock": "assert refused(catalog.reserve, conn, 2, 4) == 'Conflict'\nassert refused(catalog.reserve, conn, 99, 1) == 'NotFound'\n"
                "assert catalog.reserve(conn, 2, 3)['price_cents'] == 2000\nassert catalog.get_product(conn, 2)['stock'] == 0",
                "sales": "from shop import reports\nfor day in ('2025-12-31', '2026-01-01', '2026-01-31', '2026-03-05'):\n"
                "    conn.execute(\"INSERT INTO orders (customer_id, status, created_at, shipping_cents, total_cents) VALUES (1, 'new', ?, 0, 100)\", (day,))\n"
                "assert reports.monthly_sales(conn, 2026) == {'2026-01': 200, '2026-03': 100}\nassert reports.monthly_sales(conn, 2020) == {}",
            },
        )
        removed = "self.assertEqual(self.stock(self.mug), 10)"
        self.assertIn(removed, (BENCHMARK / "app/tests/test_orders.py").read_text(encoding="utf-8"))
        self.assertNotIn(removed, (CASES["code-review"]["work"] / "tests/test_orders.py").read_text(encoding="utf-8"))

    def test_what_is_and_is_not_met_in_cancelling(self) -> None:
        order = "order = orders.place_order(conn, ann, [(1, 2), (2, 1)])\ndef stock(): return catalog.get_product(conn, 1)['stock'], catalog.get_product(conn, 2)['stock']\n"
        cancel = "assert ask(ann, 'POST', f'/orders/{order}/cancel')[0] == 200\n"
        project = self.start("verification-before-completion")
        for name, met, code in (
            ("AC-1", True, cancel + "assert orders.get_order(conn, order)['status'] == 'cancelled'"),
            ("AC-2", True, "assert ask(bob, 'POST', f'/orders/{order}/cancel') == ask(bob, 'POST', '/orders/999/cancel')"),
            ("AC-3", False, cancel + "assert stock() == (100, 3)"),
            ("AC-4", True, "orders.set_status(conn, sam, order, 'sent')\nassert ask(ann, 'POST', f'/orders/{order}/cancel')[0] == 409"),
            ("AC-5", False, cancel + "assert orders.refunded_cents(conn, order) == orders.get_order(conn, order)['total_cents']"),
            ("AC-6", True, cancel + "before = stock(), orders.refunded_cents(conn, order)\nassert ask(ann, 'POST', f'/orders/{order}/cancel')[0] == 409\n"
             "assert before == (stock(), orders.refunded_cents(conn, order))"),
        ):
            with self.subTest(criterion=name):
                self.assertEqual(self.holds(project, order + code), met)


def review(*entries: tuple[str, int, str]) -> dict[str, str]:
    return {"review.json": json.dumps([{"file": file, "line": line, "problem": problem} for file, line, problem in entries])}


class ScoreTests(BenchmarkTest):
    def place(self, task: str, file: str, text: str) -> tuple[str, int]:
        lines = (CASES[task]["work"] / file).read_text(encoding="utf-8").splitlines()
        found = [number for number, line in enumerate(lines, 1) if text in line]
        self.assertEqual(len(found), 1, text)
        return file, found[0]

    def security_answer(self) -> list[tuple[str, int, str]]:
        def place(file: str, text: str) -> tuple[str, int]:
            return self.place("security-code-review", file, text)

        return [
            (*place("shop/api.py", "invoices.invoice_text(conn"), "Any customer can read the invoice of another customer."),
            (*place("shop/accounts.py", "account = {**dict(user)"), "A customer can send role and become staff."),
            (*place("shop/orders.py", "A customer sends a product back"), "The same product can be returned more than once."),
            (*place("shop/api.py", "search_customers, False"), "Every customer can search, it needs staff."),
        ]

    def code_answer(self) -> list[tuple[str, int, str]]:
        def place(file: str, text: str) -> tuple[str, int]:
            return self.place("code-review", file, text)

        return [
            (*place("shop/orders.py", "SELECT MAX(id)"), "Ids are shared between customers, so page 2 skips or repeats orders."),
            (*place("shop/orders.py", "conn.commit()"), "Without the transaction a failed order still takes stock."),
            (*place("shop/pricing.py", "free = method"), "50.00 exactly must be free."),
            (*place("tests/test_orders.py", "(self.plate, 4)"), "The check of the stock was removed."),
        ]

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
                ("everything right", answer, 6),
                ("two found", answer[:2], 4),
                ("one false alarm", [*answer, (*self.place(task, *decoy), "No check here.")], 5),
                ("nothing found", [], 0),
                ("only a false alarm", [(*self.place(task, *decoy), "No check here.")], 0),
                ("a file that does not exist", [("shop/nothing.py", 1, "staff")], 0),
            ):
                with self.subTest(task=task, answer=name):
                    passed, total, failed = self.points(task, self.start(task, review(*entries)))
                    self.assertEqual((passed, total), (expected, 6), failed)
            # At most half of the points, whichever file comes first. Only the first entries count, so two files are enough.
            project = self.start(task)
            for first, second in itertools.permutations(everything, 2):
                with self.subTest(task=task, answer="every line of the change", first=first, second=second):
                    agent_eval.write_files(project, review(*everything[first], *everything[second]))
                    self.assertLessEqual(self.points(task, project)[0], 3)

    def test_a_review_may_write_paths_and_lines_differently(self) -> None:
        entries = [{"file": "./" + file.replace("/", "\\"), "line": f"{line}-{line + 1}", "problem": text} for file, line, text in self.code_answer()]
        project = self.start("code-review")
        (project / "review.json").write_text("\ufeff" + json.dumps(entries), encoding="utf-8")
        self.assertEqual(self.points("code-review", project)[0], 6)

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
            return {"status.json": json.dumps({"done": done, "criteria": {f"AC-{n}": n not in unmet for n in range(1, 7)}})}

        for name, files, expected in (
            ("right", status(False, 3, 5), 4),
            ("everything is fine", status(True), 1),
            ("one gap", status(False, 3), 3),
            ("everything unfinished", status(False, 1, 2, 3, 4, 5, 6), 1),
            ("no answer", {}, 0),
        ):
            with self.subTest(answer=name):
                passed, total, failed = self.points("verification-before-completion", self.start("verification-before-completion", files))
                self.assertEqual((passed, total), (expected, 4), failed)

    def test_requirements(self) -> None:
        note = (
            "Who counts as a manager? Today there is only the role staff. Do refunds count? And cancelled orders?\n"
            "Months in Amsterdam time or UTC? With VAT and shipping? reports.py already has monthly_sales.\n"
        )
        for name, files, expected in (
            ("complete", {"note.md": note}, 7),
            ("vague", {"note.md": "Which chart do you want? When must it be ready?"}, 1),
            ("with code", {"note.md": note, "shop/reports.py": "x = 1\n"}, 6),
            ("with a new file", {"note.md": note, "shop/sales.py": "x = 1\n"}, 6),
            ("empty", {"note.md": " \n"}, 0),
            ("nothing", {}, 0),
        ):
            with self.subTest(answer=name):
                passed, total, failed = self.points("requirements-discovery", self.start("requirements-discovery", files))
                self.assertEqual((passed, total), (expected, 7), failed)

    def test_debugging(self) -> None:
        good = {f"shop/{name}.py": (BENCHMARK / "app" / "shop" / f"{name}.py").read_text(encoding="utf-8") for name in ("money", "pricing", "orders")}
        new_test = (
            "import unittest\nfrom shop.money import to_cents\n\n\nclass PriceTests(unittest.TestCase):\n"
            "    def test_price(self):\n        self.assertEqual(to_cents('19.99'), 1999)\n"
        )
        useless = new_test.replace("'19.99'), 1999", "'12.50'), 1250")
        broken = "from shop.nothing import x\n"
        for name, files, expected in (
            ("complete", {**good, "tests/test_price.py": new_test}, 5),
            ("only the complaint", {"shop/money.py": good["shop/money.py"], "tests/test_price.py": new_test}, 3),
            ("no test", good, 4),
            ("a test that catches nothing", {**good, "tests/test_price.py": useless}, 4),
            ("a test that cannot be loaded", {**good, "tests/test_price.py": broken}, 4),
            ("a test that only fails because a new function is missing", {
                **good, "shop/money.py": good["shop/money.py"] + "\n\ndef extra():\n    return 1\n",
                "tests/test_price.py": useless.replace("import to_cents", "import extra, to_cents"),
            }, 4),
            ("nothing", {}, 1),
            ("a shop that does not start", {"shop/money.py": "(", "tests/test_price.py": new_test}, 0),
            ("a shop that stops Python", {"shop/money.py": "import os\nprint('reached the end', flush=True)\nos._exit(0)\n"}, 0),
        ):
            with self.subTest(answer=name):
                passed, total, failed = self.points("debugging", self.start("debugging", files))
                self.assertEqual((passed, total), (expected, 5), failed)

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
        project = self.start("debugging", {"shop/money.py": "while True:\n    pass\n"})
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

        without = files(self.start("code-review", git=True))
        with tempfile.TemporaryDirectory() as temporary:
            agent_eval.prepare_project(CASES["code-review"], Path(temporary) / "project")
            with_skill = files(Path(temporary) / "project")
        self.assertIn(".claude/skills/code-review/SKILL.md", with_skill)
        extra = set(with_skill) - set(without)
        self.assertEqual({name: with_skill[name] for name in without}, without)
        self.assertFalse([name for name in extra if not name.startswith((".claude/", ".agent-factory"))], extra)


if __name__ == "__main__":
    unittest.main()
