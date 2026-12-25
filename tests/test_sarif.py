"""The SARIF file for GitHub's Security tab. Its rules: https://docs.github.com/en/code-security/code-scanning/integrating-with-code-scanning/sarif-support-for-code-scanning"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import sarif  # noqa: E402
sys.path.pop(0)


def problem(**values) -> dict:
    return {
        "id": "0123456789abcdef", "severity": "high", "title": "Shell injection", "file": "app.py", "line": 13, "end": 14, "cwe": ["CWE-78"], "cvss": {},
        "rules": ["Bandit: B602", "Semgrep: python.shell"], "fix": "Pass a list.", "links": ["https://example.com/B602"], "component": "app.py", "accepted": None, **values,
    }  # fmt: skip


def run(*problems: dict, prefix: str = "") -> dict:
    data = sarif.as_sarif({"problems": list(problems), "prefix": prefix})
    assert data["version"] == "2.1.0" and len(data["runs"]) == 1
    return data["runs"][0]


class SarifTests(unittest.TestCase):
    def test_a_finding(self) -> None:
        found = run(problem())
        rule, result = found["tool"]["driver"]["rules"][0], found["results"][0]
        self.assertEqual((rule["id"], result["ruleId"], result["ruleIndex"], result["level"]), ("Bandit/B602", "Bandit/B602", 0, "error"))
        self.assertEqual(result["partialFingerprints"], {"primaryLocationLineHash": "0123456789abcdef"})
        place = result["locations"][0]["physicalLocation"]
        self.assertEqual((place["artifactLocation"]["uri"], place["region"]), ("app.py", {"startLine": 13, "endLine": 14}))
        self.assertEqual(result["message"]["text"], "Shell injection. Affected: app.py.")
        self.assertEqual(run(problem(title="Shell injection."))["results"][0]["message"]["text"], "Shell injection. Affected: app.py.")
        self.assertIn("external/cwe/cwe-78", rule["properties"]["tags"])
        self.assertIn("Pass a list.", rule["help"]["text"])
        self.assertNotIn("suppressions", result)

    def test_text_that_github_requires_is_never_empty(self) -> None:
        rule = run(problem(title="", fix="", links=[], cwe=[]))["tool"]["driver"]["rules"][0]
        for name in ("shortDescription", "fullDescription", "help"):
            self.assertTrue(rule[name]["text"].strip(), name)
        self.assertTrue(run(problem(title=""))["results"][0]["message"]["text"].strip())

    def test_github_shows_the_same_severity(self) -> None:
        # GitHub: over 9.0 critical, from 7.0 high, from 4.0 medium, below that low.
        for severity, score, wanted, level in (
            ("critical", None, "9.5", "error"), ("high", None, "8.0", "error"), ("medium", None, "5.5", "warning"),
            ("critical", 9.8, "9.8", "error"), ("critical", 9.0, "9.5", "error"), ("critical", 7.5, "9.5", "error"), ("high", 7.0, "7.0", "error"), ("high", 9.0, "8.0", "error"),
            ("medium", 9.8, "5.5", "warning"), ("medium", 6.9, "6.9", "warning"), ("medium", 0.0, "5.5", "warning"),
        ):  # fmt: skip
            with self.subTest(severity=severity, score=score):
                found = run(problem(severity=severity, cvss={} if score is None else {"score": score}))
                self.assertEqual(found["tool"]["driver"]["rules"][0]["properties"]["security-severity"], wanted)
                self.assertEqual(found["results"][0]["level"], level)

    def test_a_rule_is_there_once_with_its_highest_severity(self) -> None:
        found = run(problem(severity="medium", id="a"), problem(severity="high", id="b"), problem(rules=["Trivy: DS-0002"], id="c"))
        self.assertEqual([(rule["id"], rule["properties"]["security-severity"]) for rule in found["tool"]["driver"]["rules"]], [("Bandit/B602", "8.0"), ("Trivy/DS-0002", "8.0")])
        self.assertEqual([(item["ruleIndex"], item["level"]) for item in found["results"]], [(0, "warning"), (0, "error"), (1, "error")])

    def test_a_finding_about_a_whole_file(self) -> None:
        result = run(problem(line=0, end=0))["results"][0]
        self.assertEqual(result["locations"][0]["physicalLocation"]["region"], {"startLine": 1})
        self.assertIn("whole file", result["message"]["text"])

    def test_a_folder_of_a_repository(self) -> None:
        result = run(problem(), prefix="services/api/")["results"][0]
        self.assertEqual(result["locations"][0]["physicalLocation"]["artifactLocation"]["uri"], "services/api/app.py")

    def test_an_accepted_finding_stays_in(self) -> None:
        accepted = {"accepted_by": "A person", "until": "2027-01-31", "reason": "Only a test"}
        self.assertEqual(
            run(problem(accepted=accepted))["results"][0]["suppressions"],
            [{"kind": "external", "status": "accepted", "justification": "Accepted by A person until 2027-01-31: Only a test"}],
        )

    def test_low_findings_stay_in_the_report(self) -> None:
        found = run(problem(severity="low"), problem(severity="medium", rules=["Bandit: B1"]))
        self.assertEqual(([item["ruleId"] for item in found["results"]], len(found["tool"]["driver"]["rules"])), (["Bandit/B1"], 1))

    def test_what_an_agent_found_stays_in_the_report(self) -> None:
        self.assertEqual(run(problem(agent={"second_check": "confirmed"}))["results"], [])

    def test_nothing_found(self) -> None:
        # GitHub closes its alerts only when it gets a file without them.
        found = run()
        self.assertEqual((found["results"], found["tool"]["driver"]["rules"]), ([], []))

    def test_text_from_the_project_cannot_make_links(self) -> None:
        found = run(problem(title="x [click](http://e.example) \x1b[31m\u202e", file="a b/#[x](y)?.py", fix="<img src=x> [f](http://e.example)"))
        text = found["results"][0]["message"]["text"]
        self.assertIn("\\[click\\](", text)
        self.assertNotRegex(text, "[\x1b\u202e]")
        self.assertEqual(found["results"][0]["locations"][0]["physicalLocation"]["artifactLocation"]["uri"], "a%20b/%23%5Bx%5D%28y%29%3F.py")
        self.assertNotRegex(found["tool"]["driver"]["rules"][0]["help"]["markdown"], r"(?<!\\)<img|(?<!\\)\]\(http://e")


if __name__ == "__main__":
    unittest.main()
