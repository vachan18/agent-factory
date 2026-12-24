"""The readers of the security scan, on shortened real output of each scanner for the project in planted.py."""

from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import planted  # noqa: E402
import security_findings as sf  # noqa: E402
del sys.path[:2]


def output(tool: str):
    return json.loads((ROOT / f"tests/fixtures/security/{tool.lower()}.json").read_text(encoding="utf-8"))


def finding(**values) -> sf.Finding:
    return sf.Finding(**{"tool": "Semgrep", "rule": "r", "kind": sf.SAST, "title": "t", "severity": "high", "file": "a.py", "line": 1, "end": 1, "cwe": ["CWE-78"], **values})


class ReaderTests(unittest.TestCase):
    def one(self, tool: str, **wanted) -> sf.Finding:
        found = [item for item in sf.read(tool, output(tool), "") if all(getattr(item, name) == value for name, value in wanted.items())]
        self.assertEqual(len(found), 1, found)
        return found[0]

    def test_semgrep(self) -> None:
        self.assertEqual(len(sf.read("Semgrep", output("Semgrep"), "")), 10)
        item = self.one("Semgrep", rule="python.flask.security.injection.subprocess-injection.subprocess-injection")
        self.assertEqual((item.file, item.line, item.end, item.kind, item.severity, item.confidence), ("app.py", 13, 13, sf.SAST, "high", "high"))
        self.assertEqual((item.cwe, item.owasp), (["CWE-78"], ["A03:2021 - Injection", "A05:2025 - Injection"]))
        self.assertTrue(item.title)
        self.assertTrue(item.link.startswith("https://semgrep.dev/r/python.flask"))

    def test_a_long_message_becomes_a_title_and_a_fix(self) -> None:
        item = self.one("Semgrep", rule="ai.ai-best-practices.claude-settings-bypass-permissions.claude-settings-bypass-permissions.claude-settings-bypass-permissions-generic")
        self.assertEqual(item.title, "Dangerous permission bypass detected in Claude Code or Cursor settings.")
        self.assertIn("Remove these settings", item.fix)

    def test_semgrep_rules_about_agents_are_ai_security(self) -> None:
        items = [item for item in sf.read("Semgrep", output("Semgrep"), "") if item.kind == sf.AI]
        self.assertEqual([(item.file, item.line, item.cwe) for item in items], [(".claude/settings.json", 3, ["CWE-862"]), (".claude/settings.json", 5, ["CWE-862"])])

    def test_semgrep_rules_about_infrastructure_are_iac(self) -> None:
        self.assertEqual(self.one("Semgrep", file="Dockerfile").kind, sf.IAC)

    def test_semgrep_severity(self) -> None:
        for given, confidence, wanted in (
            ("ERROR", "HIGH", "high"), ("ERROR", "MEDIUM", "high"), ("ERROR", "LOW", "medium"), ("WARNING", "HIGH", "medium"), ("INFO", "HIGH", "low"),
            ("CRITICAL", "HIGH", "critical"), ("HIGH", "HIGH", "high"), ("MEDIUM", "HIGH", "medium"), ("LOW", "HIGH", "low"),
        ):  # fmt: skip
            data = output("Semgrep")
            data["results"] = data["results"][:1]
            data["results"][0]["extra"]["severity"] = given
            data["results"][0]["extra"]["metadata"]["confidence"] = confidence
            self.assertEqual(sf.read("Semgrep", data, "")[0].severity, wanted, (given, confidence))

    def test_semgrep_rules_that_are_not_about_security_are_left_out(self) -> None:
        data = output("Semgrep")
        data["results"][0]["extra"]["metadata"]["category"] = "correctness"
        self.assertEqual(len(sf.read("Semgrep", data, "")), 9)

    def test_bandit(self) -> None:
        self.assertEqual([(item.rule, item.severity) for item in sf.read("Bandit", output("Bandit"), "")], [("B404", "low"), ("B602", "high"), ("B608", "medium"), ("B324", "high"), ("B105", "low")])
        item = self.one("Bandit", rule="B602")
        self.assertEqual((item.file, item.line, item.cwe, item.owasp, item.confidence), ("app.py", 13, ["CWE-78"], ["A03:2021 - Injection"], "high"))

    def test_gitleaks_is_always_critical(self) -> None:
        item = self.one("Gitleaks", rule="github-pat")
        self.assertEqual((item.file, item.line, item.kind, item.severity, item.cwe), ("settings.py", 1, sf.SECRETS, "critical", ["CWE-798"]))
        self.assertIn("A07:2021", item.owasp[0])

    def test_trivy_vulnerability(self) -> None:
        item = self.one("Trivy", cve="CVE-2021-35042")
        self.assertEqual((item.kind, item.severity, item.file, item.line, item.cwe), (sf.SCA, "critical", "requirements.txt", 0, ["CWE-89"]))
        self.assertEqual((item.package, item.installed, item.fixed), ("django", "3.2.0", "3.2.5, 3.1.13"))
        self.assertIn("3.2.5", item.fix)
        self.assertIn("A06:2021", item.owasp[0])

    def test_the_cvss_score_is_the_one_behind_the_severity(self) -> None:
        self.assertEqual(
            self.one("Trivy", cve="CVE-2021-35042").cvss,
            {"score": 9.3, "version": "4.0", "vector": "CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N", "source": "ghsa"},
        )

    def test_which_cvss_score_is_used(self) -> None:
        v2, v3 = {"V2Score": 7.5, "V2Vector": "AV:N/AC:L"}, {"V3Score": 9.8, "V3Vector": "CVSS:3.1/AV:N"}
        old, v4 = {"V3Score": 5, "V3Vector": "CVSS:3.0/AV:N"}, {"V40Score": 9.3, "V40Vector": "CVSS:4.0/AV:N"}
        cases = (
            ("nvd", {"nvd": {**v2, **v3, **v4}}, (9.3, "4.0", "nvd")), ("nvd", {"nvd": {**v2, **v3}}, (9.8, "3.1", "nvd")), ("nvd", {"nvd": old}, (5, "3.0", "nvd")),
            ("nvd", {"nvd": v2}, (7.5, "2.0", "nvd")), ("ghsa", {"ghsa": old, "nvd": v3}, (5, "3.0", "ghsa")), ("ghsa", {"ghsa": {}, "nvd": v3, "bitnami": old}, (9.8, "3.1", "nvd")),
            ("", {"redhat": v3, "ghsa": old}, (5, "3.0", "ghsa")), ("", {"redhat": v3, "bitnami": old}, (5, "3.0", "bitnami")), ("nvd", {"nvd": {"V3Score": 4.2}}, (4.2, "3", "nvd")),
        )  # fmt: skip
        for source, given, wanted in cases:
            with self.subTest(source=source, given=given):
                found = sf.cvss_of({"SeveritySource": source, "CVSS": given})
                self.assertEqual((found["score"], found["version"], found["source"]), wanted)

    def test_no_cvss_score_is_not_a_guess(self) -> None:
        for item in ({}, {"CVSS": None}, {"CVSS": {}}, {"CVSS": {"nvd": {}}}, {"CVSS": {"nvd": {"V3Vector": "CVSS:3.1/AV:N"}}}):
            self.assertEqual(sf.cvss_of(item), {}, item)
        self.assertEqual(self.one("Bandit", rule="B602").cvss, {})

    def test_a_cvss_score_that_is_not_one_is_an_error(self) -> None:
        for score in ("9.8", 11, -1, True, [9]):
            data = output("Trivy")
            data["Results"][0]["Vulnerabilities"][0]["CVSS"] = {"ghsa": {"V3Score": score}}
            with self.subTest(score), self.assertRaises(sf.Unreadable):
                sf.read("Trivy", data, "")

    def test_trivy_vulnerability_without_a_fix(self) -> None:
        data = output("Trivy")
        vulnerability = data["Results"][0]["Vulnerabilities"][0]
        for name in ("FixedVersion", "CweIDs", "Title"):
            del vulnerability[name]
        item = sf.read("Trivy", data, "")[0]
        self.assertEqual((item.fixed, item.cwe), ("", []))
        self.assertIn("No fixed version", item.fix)
        self.assertIn("django", item.title)

    def test_trivy_misconfiguration(self) -> None:
        item = self.one("Trivy", rule="AWS-0107")
        self.assertEqual((item.kind, item.severity, item.file, item.line), (sf.IAC, "high", "main.tf", 10))
        self.assertEqual(item.fix, "Set a more restrictive CIDR range")
        self.assertEqual(self.one("Trivy", rule="DS-0002").line, 0)

    def test_trivy_severity_that_nobody_knows_yet_is_medium(self) -> None:
        data = output("Trivy")
        data["Results"][0]["Vulnerabilities"][0]["Severity"] = "UNKNOWN"
        self.assertEqual(sf.read("Trivy", data, "")[0].severity, "medium")

    def test_checks_that_passed_are_not_findings(self) -> None:
        data = output("Trivy")
        data["Results"][3]["Misconfigurations"][0]["Status"] = "PASS"
        self.assertFalse([item for item in sf.read("Trivy", data, "") if item.rule == "AWS-0107"])

    def test_nothing_found(self) -> None:
        empty = {"Semgrep": {"results": [], "errors": [], "paths": {"scanned": []}}, "Bandit": {"results": [], "errors": []}, "Gitleaks": [], "Trivy": {"SchemaVersion": 2}}
        for tool, data in empty.items():
            self.assertEqual(sf.read(tool, data, ""), [], tool)

    def test_unknown_output_is_an_error(self) -> None:
        broken = {
            "Semgrep": ({}, [], None, {"results": None}, {"results": [{}]}, {"results": ["x"]}), "Bandit": ({}, [], {"results": [{"test_id": "B1"}]}),
            "Gitleaks": ({}, None, [{}], [None]), "Trivy": ({}, [], {"SchemaVersion": 3, "Results": []}, {"SchemaVersion": 2, "Results": [{}]}, {"SchemaVersion": 2, "Results": {"a": 1}}),
        }  # fmt: skip
        for tool, cases in broken.items():
            for data in cases:
                with self.subTest(tool=tool, data=data), self.assertRaises(sf.Unreadable):
                    sf.read(tool, data, "")

    def test_unknown_severity_is_an_error(self) -> None:
        for tool, change in (
            ("Semgrep", lambda data: data["results"][0]["extra"].update(severity="NEW")), ("Bandit", lambda data: data["results"][0].update(issue_severity="NEW")),
            ("Trivy", lambda data: data["Results"][0]["Vulnerabilities"][0].update(Severity="NEW")),
        ):  # fmt: skip
            data = copy.deepcopy(output(tool))
            change(data)
            with self.subTest(tool=tool), self.assertRaises(sf.Unreadable):
                sf.read(tool, data, "")

    def test_files_are_named_from_the_project_folder(self) -> None:
        for folder, name in (("C:/Temp/x/head", "C:\\Temp\\x\\head\\src\\a.py"), ("C:\\Temp\\x\\head", "C:/Temp/x/head\\src/a.py"), ("/tmp/x/head", "/tmp/x/head/src/a.py"), ("/tmp/x/head", "./src/a.py")):
            data = [{**output("Gitleaks")[0], "File": name}]
            self.assertEqual(sf.read("Gitleaks", data, folder)[0].file, "src/a.py", name)

    def test_a_file_outside_the_project_is_an_error(self) -> None:
        for name in ("/etc/passwd", "../a.py", "C:/Users/x"):
            with self.subTest(name), self.assertRaises(sf.Unreadable):
                sf.read("Gitleaks", [{**output("Gitleaks")[0], "File": name}], "/tmp/x/head")


class IdentityTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def ids(self, text: str, *findings: sf.Finding, name: str = "a.py") -> list[str]:
        (self.folder / name).write_text(text, encoding="utf-8")
        for item in findings:
            item.file = name
        sf.identify(list(findings), self.folder)
        return [item.id for item in findings]

    def test_a_moved_line_keeps_its_id(self) -> None:
        before = self.ids("run(x)\n", finding())
        self.assertEqual(self.ids("import os\n\n\n    run(x)\r\n", finding(line=4, end=4)), before)

    def test_other_code_another_rule_or_another_file_gives_another_id(self) -> None:
        before = self.ids("run(x)\n", finding())
        self.assertNotEqual(self.ids("run(y)\n", finding()), before)
        self.assertNotEqual(self.ids("run(x)\n", finding(rule="other")), before)
        self.assertNotEqual(self.ids("run(x)\n", finding(), name="b.py"), before)

    def test_every_line_of_a_finding_counts(self) -> None:
        self.assertNotEqual(self.ids("run(\n x)\n", finding(end=2)), self.ids("run(\n y)\n", finding(end=2)))

    def test_a_second_copy_of_the_same_code_has_its_own_id(self) -> None:
        one = self.ids("run(x)\n", finding())
        two = self.ids("run(x)\nrun(x)\n", finding(line=2, end=2), finding())
        self.assertEqual(two[1], one[0])
        self.assertNotEqual(two[0], two[1])

    def test_a_dependency_is_known_by_package_and_cve_not_by_version(self) -> None:
        def item(**values) -> sf.Finding:
            return finding(kind=sf.SCA, line=0, end=0, cve="CVE-1", package="django", **values)

        self.assertEqual(self.ids("a\n", item(installed="1")), self.ids("b\n", item(installed="2")))

    def test_the_code_is_read_from_the_file(self) -> None:
        item = finding(line=2, end=3)
        self.ids("a\n  b\n  c\nd\n", item)
        self.assertEqual((item.code, item.place), ("  b\n  c", "found"))

    def test_only_line_ends_count_as_lines(self) -> None:
        """Python also ends a line at a form feed, and the scanners do not. The report would show other code."""
        item = finding(line=2, end=2)
        self.ids("a\x0cb\u2028c\nrun(x)\n", item)
        self.assertEqual(item.code, "run(x)")

    def test_a_place_that_does_not_exist_is_marked(self) -> None:
        for item in (finding(line=9, end=9), finding(line=0, end=0)):
            self.ids("a\n", item)
        self.assertEqual(item.place, "found")
        missing = finding(line=9, end=9)
        self.ids("a\n", missing)
        self.assertEqual(missing.place, "missing")
        gone = finding(file="gone.py")
        sf.identify([gone], self.folder)
        self.assertEqual(gone.place, "missing")


class MergeTests(unittest.TestCase):
    def test_the_same_problem_from_two_tools_is_one(self) -> None:
        merged = sf.merge([finding(tool="Bandit", rule="B602"), finding(rule="a"), finding(rule="b", severity="critical")])
        self.assertEqual(len(merged), 1)
        self.assertEqual((merged[0].severity, merged[0].tools), ("critical", ["Bandit", "Semgrep"]))
        self.assertEqual(merged[0].validation, "Agreed by 2 tools")

    def test_two_rules_of_one_tool_do_not_count_as_agreement(self) -> None:
        self.assertEqual([item.validation for item in sf.merge([finding(rule="a"), finding(rule="b")])], ["Reported by 1 tool"])

    def test_two_problems_on_one_line_stay_two(self) -> None:
        self.assertEqual(len(sf.merge([finding(cwe=["CWE-78"]), finding(rule="b", cwe=["CWE-89"])])), 2)

    def test_findings_without_a_cwe_stay_apart(self) -> None:
        self.assertEqual(len(sf.merge([finding(cwe=[]), finding(rule="b", cwe=[])])), 2)

    def test_a_long_finding_and_one_inside_it_are_one(self) -> None:
        self.assertEqual(len(sf.merge([finding(line=3, end=6), finding(tool="Bandit", line=5, end=5)])), 1)

    def test_the_same_rule_on_two_lines_stays_two(self) -> None:
        merged = sf.merge([finding(rule="long", line=1, end=9), finding(tool="Bandit", line=2, end=2), finding(tool="Bandit", line=4, end=4)])
        self.assertEqual(len(merged), 2)

    def test_other_files_stay_apart(self) -> None:
        self.assertEqual(len(sf.merge([finding(), finding(tool="Bandit", file="b.py")])), 2)

    def test_a_cve_is_one_per_package_and_file(self) -> None:
        def item(package: str, cve: str, version: str = "1") -> sf.Finding:
            return finding(tool="Trivy", kind=sf.SCA, line=0, end=0, package=package, cve=cve, rule=cve, installed=version)

        merged = sf.merge([item("a", "CVE-1"), item("a", "CVE-1", "2"), item("a", "CVE-2"), item("b", "CVE-1")])
        self.assertEqual(len(merged), 3)
        self.assertEqual({entry.validation for entry in merged}, {"Known vulnerability"})

    def test_the_planted_project(self) -> None:
        """All real output together: what a person sees for the planted problems."""
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            planted.plant(folder)
            findings = [item for tool in sf.READERS for item in sf.read(tool, output(tool), "")]
            sf.identify(findings, folder)
            merged = sf.merge(findings)
        shell = [item for item in merged if (item.first.file, item.first.line) == ("app.py", 13)]
        self.assertEqual([(item.tools, item.severity) for item in shell], [(["Bandit", "Semgrep"], "high")])
        secret = [item for item in merged if item.first.file == "settings.py"]
        self.assertEqual([(item.tools, item.severity, item.first.kind) for item in secret], [(["Bandit", "Gitleaks"], "critical", sf.SECRETS)])
        root = [item for item in merged if item.first.file == "Dockerfile" and "CWE-250" in item.cwe]
        self.assertEqual([item.tools for item in root], [["Semgrep", "Trivy"]])
        weak = [item for item in merged if (item.first.file, item.first.line) == ("app.py", 24)]
        self.assertEqual([(item.tools, item.severity) for item in weak], [(["Bandit", "Semgrep"], "high")])
        self.assertEqual({item.place for item in findings}, {"found"})
        self.assertEqual(merged[0].severity, "critical")
        self.assertEqual([item.first.rule for item in merged if not item.fix], [], "every problem needs a fix")
        self.assertIn("without a shell", shell[0].fix)


class SecretTests(unittest.TestCase):
    """No secret may reach the report: not in the code, not in what a scanner says about it."""

    def test_the_code_of_a_secret_is_not_kept(self) -> None:
        weak = "hunter" + "-2-weak"  # nothing would recognize this one by its form
        with tempfile.TemporaryDirectory() as name:
            Path(name, "a.py").write_text(f'x = 1\npassword = "{weak}"\n', encoding="utf-8")
            findings = [
                finding(tool="Bandit", rule="B105", title=f"Possible hardcoded password: '{weak}'", cwe=["CWE-259"], line=2, end=2),
                finding(rule="a.b.other", title=f"Weak value {weak}", cwe=["CWE-1"], line=1, end=2, fix=f"use {weak}"),
            ]
            sf.identify(findings, Path(name))
        for item in findings:
            self.assertNotIn(weak, repr(item))
            self.assertTrue(item.title)

    def test_a_token_in_other_code_is_redacted(self) -> None:
        with tempfile.TemporaryDirectory() as name:
            Path(name, "a.py").write_text(f'run("{planted.token()}")\n', encoding="utf-8")
            item = finding(title=f"Found {planted.token()}")
            sf.identify([item], Path(name))
        self.assertNotIn(planted.token(), repr(item))
        self.assertIn("REDACTED", item.code)


if __name__ == "__main__":
    unittest.main()
