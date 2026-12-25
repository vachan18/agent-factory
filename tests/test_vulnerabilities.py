"""The register of vulnerabilities, its commands, and what the scan does with it."""

from __future__ import annotations

import contextlib
import datetime
import io
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import planted  # noqa: E402
import security_register  # noqa: E402
import test_security_scan  # noqa: E402
import vulnerabilities  # noqa: E402
del sys.path[:2]

TODAY = datetime.date.today().isoformat()


def entry(number: int = 1, **values) -> dict:
    return {
        "id": f"AF-VULN-{number:03d}", "source": "scan", "fingerprints": [f"print{number}"], "same_code": [f"code{number}"], "severity": "high", "status": "detected",
        "found": "2026-12-01", **values,
    }  # fmt: skip


def fixed(number: int = 1, **values) -> dict:
    details = {"fixed": "2026-12-20", "summary": "A shell ran text of a user", "component": "Ping page", "cwe": "CWE-78", "cve": "", "commit": "a" * 40, "test": "scan"}
    return entry(number, status="fixed", **{**details, **values})


class RegisterTests(unittest.TestCase):
    def test_what_is_refused(self) -> None:
        cases = {
            "not JSON": "{", "not a list": "{}", "too deep": "[" * 100_000, "not an entry": "[1]", "two with one ID": [entry(), entry()], "a wrong ID": [entry(id="VULN-1")],
            "an unknown status": [entry(status="done")], "an unknown severity": [entry(severity="bad")], "an unknown source": [entry(source="me")],
            "no fingerprint": [entry(fingerprints=[])], "a fingerprint that is no text": [entry(fingerprints=[1])], "a wrong date": [entry(found="yesterday")],
            "a missing field": [{name: value for name, value in entry().items() if name != "severity"}], "fixed without a test": [fixed(test="")],
            # The file is public in a public repository.
            "a title of an open one": [entry(title="Shell injection in ping")], "a file of an open one": [entry(file="app.py")], "a summary of an open one": [entry(summary="x")],
        }  # fmt: skip
        for name, data in cases.items():
            with self.subTest(name), self.assertRaises(security_register.BadRegister):
                security_register.parse(data if isinstance(data, str) else json.dumps(data))
        self.assertEqual(len(security_register.parse(json.dumps([entry(), fixed(2), entry(3, status="validated", validated="2026-12-02", validated_by="A person")]))), 3)

    def test_which_finding_belongs_to_which_entry(self) -> None:
        def numbers(entries: list[dict], *found: tuple[list[str], list[str]]) -> list[str]:
            return [item["id"][-1] if item else "" for item in security_register.assign(entries, list(found))]

        entries = [entry(1), entry(2)]
        self.assertEqual(numbers(entries, (["print2", "x"], []), (["new"], ["other"])), ["2", ""])
        self.assertEqual(numbers(entries, (["moved"], ["code1"])), ["1"])
        # The old place is still there, so this is a copy and not a move.
        self.assertEqual(numbers(entries, (["print1"], ["code1"]), (["copy"], ["code1"])), ["1", ""])
        self.assertEqual(numbers(entries, (["moved"], ["code1"]), (["copy"], ["code1"])), ["1", ""])
        # The same words in another file do not mean that a fixed one is back.
        self.assertEqual(numbers([fixed(1)], (["elsewhere"], ["code1"]), (["print1"], [])), ["", "1"])


class CommandTest(test_security_scan.ScanTest):
    def run_command(self, name: str, *options: str) -> int:
        self.said = io.StringIO()
        with contextlib.redirect_stdout(self.said):
            return vulnerabilities.main([name, str(self.project), *options])

    @property
    def scan_report(self) -> str:
        return str(self.report / "report.json")

    @property
    def register(self) -> list[dict]:
        return json.loads((self.project / security_register.REGISTER).read_text(encoding="utf-8"))

    def record(self, *options: str) -> int:
        return self.run_command("record", "--scan", self.scan_report, *options)

    def found_and_recorded(self) -> None:
        self.commit({"app.py": "x\nBANDIT-HIGH\n", "tests/test_app.py": "def test_no_shell(): ...\n"})
        self.assertEqual(self.scan(), 1)
        self.assertEqual(self.record(), 0, self.said.getvalue())

    def repair(self) -> None:
        self.fix = self.commit({"app.py": "x\n"})
        self.assertEqual(self.scan(), 0)

    def close(self, **values) -> int:
        options = {"scan": self.scan_report, "commit": self.fix, "test": "tests/test_app.py::test_no_shell", "summary": "A shell ran text of a user", "component": "Ping page", "cwe": "CWE-78", **values}
        return self.run_command("fixed", "AF-VULN-001", *(f"--{name}={value}" for name, value in options.items() if value is not None))


class RecordTests(CommandTest):
    def test_a_new_finding_gets_a_number_and_nothing_else(self) -> None:
        self.found_and_recorded()
        (item,) = self.register
        self.assertEqual(set(item), {"id", "source", "fingerprints", "same_code", "severity", "status", "found"})
        self.assertEqual((item["id"], item["severity"], item["status"], item["found"]), ("AF-VULN-001", "high", "detected", TODAY))
        self.assertNotIn("app.py", json.dumps(self.register))
        self.scan()
        self.assertEqual((self.data["problems"][0]["number"], self.data["problems"][0]["status"]), ("AF-VULN-001", "Needs verification"))
        self.assertIn("### HIGH: AF-VULN-001, ", self.markdown)

    def test_recording_twice_changes_nothing(self) -> None:
        self.found_and_recorded()
        before = self.register
        self.assertEqual(self.record(), 0)
        self.assertEqual(self.register, before)

    def test_numbers_go_on_and_low_findings_get_none(self) -> None:
        self.found_and_recorded()
        self.write({"b.py": "SEMGREP-MEDIUM\nSEMGREP-LOW\n"})
        self.scan()
        self.record()
        self.assertEqual([(item["id"], item["severity"]) for item in self.register], [("AF-VULN-001", "high"), ("AF-VULN-002", "medium")])

    def test_a_renamed_file_keeps_its_number(self) -> None:
        self.found_and_recorded()
        self.git("mv", "app.py", "main.py")
        self.scan()
        self.assertEqual(self.data["problems"][0]["number"], "AF-VULN-001")
        self.record()
        self.assertEqual((len(self.register), len(self.register[0]["fingerprints"])), (1, 2))

    def test_changed_code_that_is_still_unsafe_is_not_fixed(self) -> None:
        self.found_and_recorded()
        self.commit({"app.py": "x\nBANDIT-HIGH y\n"})
        self.scan()
        self.record()
        self.assertEqual([(item["id"], item["status"]) for item in self.register], [("AF-VULN-001", "detected"), ("AF-VULN-002", "detected")])
        self.assertIn("AF-VULN-001 was not found any more", self.said.getvalue())

    def test_an_incomplete_or_broken_report_is_refused(self) -> None:
        self.write({"app.py": "BANDIT-HIGH\n"})
        self.behave(Semgrep="crash")
        self.scan()
        self.assertEqual(self.record(), 2)
        for text in ("{", "[]", "{}", '{"problems": 1}'):
            Path(self.scan_report).write_text(text, encoding="utf-8")
            self.assertEqual(self.record(), 2, text)
        self.assertFalse((self.project / security_register.REGISTER).exists())

    def test_a_proven_attack_validates(self) -> None:
        self.found_and_recorded()
        attacks = self.root / "attacks.json"
        weakness = {"id": "attack1", "scan_id": self.data["problems"][0]["id"], "exploited": True, "severity": "high"}
        attacks.write_text(json.dumps({"weaknesses": [weakness, {**weakness, "id": "attack2", "scan_id": ""}], "categories": []}), encoding="utf-8")
        self.assertEqual(self.record("--pentest", str(attacks)), 0, self.said.getvalue())
        self.assertEqual(
            [(item["id"], item["source"], item["status"], item["validated_by"]) for item in self.register],
            [("AF-VULN-001", "scan", "validated", "penetration test"), ("AF-VULN-002", "pentest", "validated", "penetration test")],
        )
        self.assertEqual(self.record(), 0)
        self.assertNotIn("not found any more", self.said.getvalue(), "the scan cannot find a weakness of the penetration test")

    def test_a_person_validates(self) -> None:
        self.found_and_recorded()
        self.assertEqual(self.run_command("validate", "AF-VULN-001", "--by", " "), 1)
        self.assertEqual(self.run_command("validate", "AF-VULN-009", "--by", "A person"), 1)
        self.assertEqual(self.run_command("validate", "AF-VULN-001", "--by", "A person"), 0)
        self.assertEqual((self.register[0]["status"], self.register[0]["validated_by"]), ("validated", "A person"))
        self.scan()
        self.assertEqual(self.data["problems"][0]["status"], "Validated")
        self.assertIn("**Validated**", self.markdown)
        self.repair()
        self.assertEqual(self.close(), 0, self.said.getvalue())
        self.assertEqual(self.run_command("validate", "AF-VULN-001", "--by", "A person"), 1)


class FixedTests(CommandTest):
    def test_from_found_to_fixed_to_returned(self) -> None:
        self.found_and_recorded()
        self.repair()
        self.assertEqual(self.close(), 0, self.said.getvalue())
        item = self.register[0]
        self.assertEqual((item["status"], item["fixed"], item["commit"], item["test"], item["cwe"]), ("fixed", TODAY, self.fix, "tests/test_app.py::test_no_shell", "CWE-78"))
        self.assertEqual(self.run_command("check"), 0, self.said.getvalue())
        base = self.commit({})
        self.assertEqual(self.scan("--base", base), 0)
        self.write({"app.py": "x\nBANDIT-HIGH\n"})
        self.assertEqual(self.scan("--base", base), 1)
        self.assertEqual((self.data["problems"][0]["number"], self.data["problems"][0]["status"]), ("AF-VULN-001", "Returned after a fix"))
        self.assertIn("returned after a fix", self.data["result"])
        self.record()
        self.assertEqual(self.register[0]["status"], "fixed")
        self.assertIn("AF-VULN-001 is back", self.said.getvalue())

    def test_a_returned_one_blocks_at_any_severity_unless_accepted(self) -> None:
        self.commit({"app.py": "SEMGREP-MEDIUM\n"})
        self.assertEqual(self.scan(), 0)
        found = self.data["problems"][0]
        base = self.commit({security_register.REGISTER: json.dumps([fixed(fingerprints=found["ids"], severity="medium")])})
        self.assertEqual(self.scan(), 1)
        self.assertEqual(self.scan("--base", base), 1, "it is in the base too, and still must not stay")
        self.assertIn("MEDIUM app.py:1", self.printed.getvalue())
        until = (datetime.date.today() + datetime.timedelta(30)).isoformat()
        self.commit({".security/accepted.json": json.dumps([{"id": found["id"], "reason": "x", "accepted_by": "x", "until": until}])})
        self.assertEqual(self.scan(), 0)

    def test_a_change_cannot_take_a_fixed_one_out(self) -> None:
        self.commit({"app.py": "SEMGREP-MEDIUM\n"})
        self.scan()
        base = self.commit({"app.py": "x\n", security_register.REGISTER: json.dumps([fixed(fingerprints=self.data["problems"][0]["ids"])])})
        self.write({"app.py": "SEMGREP-MEDIUM\n", security_register.REGISTER: "[]"})
        self.assertEqual(self.scan("--base", base), 1)
        self.assertIn(security_register.REGISTER, " ".join(self.data["warnings"]))

    def test_a_fix_that_is_not_committed_is_not_fixed(self) -> None:
        self.found_and_recorded()
        self.fix = self.commit({"other.py": "y\n", "tests/test_app.py": "def test_no_shell(): pass\n"})
        self.write({"app.py": "x\n"})
        self.assertEqual(self.scan(), 0)
        self.assertEqual(self.close(), 1, self.said.getvalue())
        self.assertIn("not committed", self.said.getvalue())

    def test_what_is_not_accepted_as_fixed(self) -> None:
        self.found_and_recorded()
        self.fix = self.git("rev-parse", "HEAD")
        self.assertEqual(self.close(), 1)
        self.assertIn("still found", self.said.getvalue())
        self.git("mv", "app.py", "main.py")
        self.commit({})
        self.scan()
        self.assertEqual(self.close(), 1, "it only moved")
        self.git("mv", "main.py", "app.py")
        self.repair()
        other = self.git("commit-tree", "HEAD^{tree}", "-m", "not in this branch")
        for values in (
            {"commit": "0" * 40}, {"commit": "--help"}, {"commit": other}, {"test": "tests/test_app.py::test_no_sh"}, {"test": "tests/none.py::test_no_shell"}, {"test": "tests/test_app.py"},
            {"test": "../fake/fake.py::json"}, {"test": "scan"}, {"summary": " "}, {"component": ""}, {"cwe": "78"}, {"cve": "1"}, {"scan": None},
        ):  # fmt: skip
            with self.subTest(values):
                self.assertEqual(self.close(**values), 1, self.said.getvalue())
        self.behave(Semgrep="crash")
        self.scan()
        self.assertEqual(self.close(), 2, "the scan was incomplete")
        self.behave()
        self.scan()
        self.commit({"other.py": "y\n"})
        self.assertEqual(self.close(), 1, "the scan is of an older commit")
        self.assertEqual(self.register[0]["status"], "detected")

    def test_a_dependency_is_tested_by_the_next_scan(self) -> None:
        self.commit({"requirements.txt": "bad==1\n"})
        self.scan()
        self.record()
        self.fix = self.commit({"requirements.txt": "bad\n"})
        self.scan()
        self.assertEqual(self.close(test="scan", cve="CVE-2021-1", cwe=None), 0, self.said.getvalue())
        self.assertEqual(self.run_command("check"), 0)

    def test_a_weakness_of_the_penetration_test(self) -> None:
        self.commit({security_register.REGISTER: json.dumps([entry(source="pentest", same_code=[])]), "tests/test_app.py": "def test_no_shell(): ...\n"})
        self.fix = self.git("rev-parse", "HEAD")
        attacks = self.root / "attacks.json"

        def close(exploited: bool, status: str, **values) -> int:
            weaknesses = [{"id": "print1", "scan_id": "", "exploited": True, "severity": "high"}] if exploited else []
            attacks.write_text(json.dumps({"weaknesses": weaknesses, "categories": [{"name": "Injection", "status": status}]}), encoding="utf-8")
            return self.close(**{"scan": None, "pentest": str(attacks), "category": "Injection", **values})

        self.assertEqual(close(True, "tested"), 1)
        self.assertEqual(close(False, "not tested"), 1)
        self.assertEqual(close(False, "tested", category=None), 1)
        self.assertEqual(close(False, "tested", category="Other"), 1)
        self.assertEqual(close(False, "tested"), 0, self.said.getvalue())


class CheckTests(CommandTest):
    def test_without_a_register(self) -> None:
        self.assertEqual(self.run_command("check"), 0)

    def test_a_broken_register_cannot_be_checked(self) -> None:
        self.commit({security_register.REGISTER: "{"})
        self.assertEqual(self.run_command("check"), 2)
        self.assertEqual(self.scan(), 2)

    def test_a_missing_test_and_an_old_changelog_fail(self) -> None:
        self.write({security_register.REGISTER: json.dumps([fixed(test="tests/test_app.py::test_no_shell")]), "tests/test_app.py": "def test_no_shell(): ...\n"})
        self.assertEqual(self.run_command("check"), 1)
        self.assertIn("SECURITY-CHANGELOG.md", self.said.getvalue())
        self.assertEqual(self.run_command("changelog"), 0)
        self.assertEqual(self.run_command("check"), 0, self.said.getvalue())
        self.write({"tests/test_app.py": "def test_other(): ...\n"})
        self.assertEqual(self.run_command("check"), 1)
        self.assertIn("test_no_shell", self.said.getvalue())

    def test_the_changelog_names_only_fixed_ones(self) -> None:
        items = [entry(1), fixed(2), fixed(3, fixed="2026-12-22", summary="x [y](http://e.example) | z", cve="CVE-2021-1")]
        self.write({security_register.REGISTER: json.dumps(items)})
        self.run_command("changelog")
        text = (self.project / "SECURITY-CHANGELOG.md").read_text(encoding="utf-8")
        self.assertNotIn("AF-VULN-001", text)
        self.assertLess(text.index("AF-VULN-003"), text.index("AF-VULN-002"))
        for words in ("Ping page", "CWE-78", "CVE-2021-1", "aaaaaaaaaaaa", "2026-12-22"):
            self.assertIn(words, text)
        self.assertNotIn("](http://e", text)

    def test_a_changelog_that_a_person_wrote_is_kept(self) -> None:
        self.write({security_register.REGISTER: json.dumps([fixed()]), "SECURITY-CHANGELOG.md": "# Mine\n"})
        self.assertEqual(self.run_command("changelog"), 1)
        self.assertEqual((self.project / "SECURITY-CHANGELOG.md").read_text(encoding="utf-8"), "# Mine\n")

    def test_no_secret_is_written(self) -> None:
        self.found_and_recorded()
        self.repair()
        self.assertEqual(self.close(summary=f"It held {planted.token()}"), 0)
        for name in (security_register.REGISTER, "SECURITY-CHANGELOG.md"):
            self.assertNotIn(planted.token(), (self.project / name).read_text(encoding="utf-8"))


class ReviewTests(CommandTest):
    """What an agent found by reading the code."""

    def finding(self, **values) -> dict:
        path = [{"file": values.pop("file", "app.py"), "line": 2, "code": "cancel(order_id)"}]
        return {
            "title": "Any customer can cancel an order", "severity": "high", "confidence": "high", "cwe": "CWE-862", "attacker": "A customer", "missing_check": "The owner",
            "impact": "Orders of others are cancelled", "fix": "Check the owner", "path": path, "second_check": "confirmed", **values,
        }  # fmt: skip

    def review(self, *findings: dict, **values) -> int:
        file = self.root / "findings.json"
        file.write_text(json.dumps({"commit": self.git("rev-parse", "HEAD"), "read": ["app.py"], "findings": list(findings), **values}), encoding="utf-8")
        return self.scan("--findings", str(file))

    def reviewed_and_recorded(self) -> None:
        self.commit({"app.py": "x\ncancel(order_id)\n", "tests/test_app.py": "def test_no_shell(): ...\n"})
        self.assertEqual(self.review(self.finding()), 0)
        self.assertEqual(self.record(), 0, self.said.getvalue())

    def validate(self) -> None:
        self.assertEqual(self.run_command("validate", "AF-VULN-001", "--by", "A person"), 0, self.said.getvalue())

    def test_a_confirmed_one_gets_a_number_and_nothing_else(self) -> None:
        self.reviewed_and_recorded()
        (item,) = self.register
        self.assertEqual((item["id"], item["source"], item["severity"], item["status"]), ("AF-VULN-001", "review", "high", "detected"))
        self.assertEqual(set(item), {"id", "source", "fingerprints", "same_code", "severity", "status", "found"})
        self.assertNotIn("app.py", json.dumps(self.register))
        before = self.register
        self.review(self.finding(title="Another title"))
        self.assertEqual(self.data["problems"][0]["number"], "AF-VULN-001")
        self.record()
        self.assertEqual(self.register, before)

    def test_others_get_none_and_are_named(self) -> None:
        self.commit({"app.py": "x\ncancel(order_id)\n"})
        for values in ({"second_check": "unclear"}, {"second_check": "not checked"}, {"severity": "low"}):
            with self.subTest(values):
                self.review(self.finding(**values))
                self.assertEqual(self.record(), 0)
                self.assertEqual(self.register, [])
                self.assertIn(f"No number for {self.data['problems'][0]['id']}", self.said.getvalue())

    def test_a_renamed_file_keeps_its_number(self) -> None:
        self.reviewed_and_recorded()
        self.git("mv", "app.py", "orders.py")
        self.review(self.finding(file="orders.py"))
        self.record()
        self.assertEqual(len(self.register), 1)

    def test_only_a_review_can_miss_it(self) -> None:
        self.reviewed_and_recorded()
        self.assertEqual(self.scan(), 0)
        self.record()
        self.assertNotIn("not found any more", self.said.getvalue())
        self.review()
        self.record()
        self.assertIn("AF-VULN-001 was not found any more", self.said.getvalue())

    def test_from_found_to_fixed_to_returned(self) -> None:
        self.reviewed_and_recorded()
        self.validate()
        self.fix = self.commit({"app.py": "x\ncancel(order_id, customer_id)\n"})
        self.review()
        self.assertEqual(self.close(cwe="CWE-862"), 0, self.said.getvalue())
        self.assertEqual((self.register[0]["status"], self.register[0]["validated_by"]), ("fixed", "A person"))
        self.assertIn("AF-VULN-001", (self.project / vulnerabilities.CHANGELOG).read_text(encoding="utf-8"))
        self.assertEqual(self.run_command("check"), 0)
        self.commit({"app.py": "x\ncancel(order_id)\n"})
        self.assertEqual(self.review(self.finding()), 0, "an agent never blocks")
        self.assertEqual(self.data["problems"][0]["status"], "Returned after a fix")
        self.assertEqual(self.scan(), 0)

    def test_what_is_not_accepted_as_fixed(self) -> None:
        self.reviewed_and_recorded()
        old = self.git("rev-parse", "HEAD")
        self.fix = self.commit({"app.py": "x\ncancel(order_id, customer_id)\n"})
        self.review()
        self.assertEqual(self.close(), 1)
        self.assertIn("validate", self.said.getvalue())
        self.validate()
        cases = {
            "no review": self.scan, "of another commit": lambda: self.review(commit=old), "read nothing": lambda: self.review(read=[" "]),
            "refused": lambda: self.review(self.finding()),
        }  # fmt: skip
        for words, scan in cases.items():
            with self.subTest(words):
                scan()
                self.assertEqual(self.close(), 1)
                self.assertIn(words, self.said.getvalue())
        self.review()
        self.assertEqual(self.close(test="scan", cve="CVE-2027-12345"), 1)
        self.fix = self.commit({"app.py": "x\ncancel(order_id)\n"})
        self.review(self.finding())
        self.assertEqual(self.close(), 1)
        self.assertIn("still found", self.said.getvalue())
        self.assertEqual(self.register[0]["status"], "validated")


if __name__ == "__main__":
    unittest.main()
