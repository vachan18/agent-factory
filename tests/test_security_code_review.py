"""Check that the security-code-review skill and its files fit together."""

from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import review_coverage  # noqa: E402
import security_scan  # noqa: E402
sys.path.pop(0)
SKILL = ROOT / ".agents" / "skills" / "security-code-review"
CHECKLISTS = {
    "access-and-tenants.md",
    "login-and-sessions.md",
    "input-and-files.md",
    "business-logic.md",
    "ai-and-agents.md",
    "supply-chain-and-cloud.md",
}


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


class SkillTests(unittest.TestCase):
    def test_the_skill_names_every_part_of_a_finding(self) -> None:
        parts = re.findall(r"^- \*\*(.+?):\*\*", read(SKILL / "SKILL.md"), re.MULTILINE)
        for part in ("Attacker", "Input", "Path", "Missing check", "Impact", "Fix"):
            with self.subTest(part=part):
                self.assertIn(part, parts)

    def test_the_second_check_is_linked_and_names_every_verdict(self) -> None:
        self.assertIn("](second-check.md)", read(SKILL / "SKILL.md"))
        text = read(SKILL / "second-check.md")
        for verdict in ("confirmed", "refuted", "unclear"):
            with self.subTest(verdict=verdict):
                self.assertIn(f"`{verdict}`", text)

    def test_every_checklist_is_linked_from_the_skill(self) -> None:
        linked = re.findall(r"\]\(checklists/([^)]+)\)", read(SKILL / "SKILL.md"))
        self.assertEqual(sorted(linked), sorted(CHECKLISTS))
        self.assertEqual({path.name for path in (SKILL / "checklists").glob("*")}, CHECKLISTS)

    def test_each_checklist_is_short_and_says_what_is_not_a_finding(self) -> None:
        for name in sorted(CHECKLISTS):
            with self.subTest(checklist=name):
                text = read(SKILL / "checklists" / name)
                self.assertIn("\n## Not a finding\n", text)
                questions = re.findall(r"^- .+\?", text.split("## Not a finding")[0], re.MULTILINE)
                self.assertTrue(10 <= len(questions) <= 20, f"{len(questions)} questions")
                self.assertLess(len(text.encode("utf-8")), 8_000)

    def test_the_scan_accepts_the_example_of_the_guide(self) -> None:
        self.assertIn("](recording.md)", read(SKILL / "SKILL.md"))
        blocks = re.findall(r"^```json\n(.+?)^```", read(SKILL / "recording.md"), re.MULTILINE | re.DOTALL)
        self.assertEqual(len(blocks), 1)
        example = json.loads(blocks[0])
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            for step in (step for finding in example["findings"] for step in finding["path"]):
                path = folder / "project" / step["file"]
                path.parent.mkdir(parents=True, exist_ok=True)
                lines = path.read_text(encoding="utf-8").split("\n") if path.is_file() else []
                lines += [""] * (step["line"] - len(lines))
                lines[step["line"] - 1] = step["code"]
                path.write_text("\n".join(lines), encoding="utf-8")
            (folder / "findings.json").write_text(blocks[0], encoding="utf-8")
            found, review, refused = security_scan.add_findings(folder / "findings.json", [], [], folder / "project")
        self.assertEqual((len(found), refused), (len(example["findings"]), []))
        self.assertTrue(found and review and review["read"])

    def test_the_guide_and_the_script_agree_on_what_was_read(self) -> None:
        self.assertIn("](recording.md#remember-what-was-read)", read(SKILL / "SKILL.md"))
        guide = read(SKILL / "recording.md")
        commands = re.findall(r"review_coverage\.py (\w+) <project>(?: --findings (\S+))?", guide)
        self.assertEqual(sorted(set(commands)), [("record", "security-report/findings.json"), ("status", "")])
        self.assertIn(f"`{review_coverage.RECORD}`", guide)
        example = re.findall(r"^```json\n(.+?)^```", guide, re.MULTILINE | re.DOTALL)[0]
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / "findings.json"
            path.write_text(example, encoding="utf-8")
            commit, parts, found = review_coverage.read_findings(path)
        self.assertEqual((commit, parts), (json.loads(example)["commit"], ["routes/", "orders.py", "auth.py"]))
        self.assertEqual(found, {"routes/orders.py", "orders.py"})


class ThreatModelTests(unittest.TestCase):
    def test_the_threat_model_covers_ordinary_apps(self) -> None:
        text = read(ROOT / "templates" / "security-threat-model.md")
        self.assertEqual(
            re.findall(r"^## (.+)$", text, re.MULTILINE),
            [
                "1. System and assets",
                "2. Trust boundaries and data flows",
                "3. Threat and abuse cases",
                "4. Required controls and evidence",
                "5. Privacy and data handling",
                "6. Security verification",
                "7. Incident and recovery plan",
                "8. Residual risk and approval",
            ],
        )
        for heading in ("Who can attack", "Rules that must hold", "Guidance for security reviews"):
            with self.subTest(heading=heading):
                self.assertIn(f"\n### {heading}\n", text)
        for row in ["INV-001"] + [f"THR-{number:03}" for number in range(1, 15)]:
            with self.subTest(row=row):
                self.assertIn(f"\n| {row} |", text)


if __name__ == "__main__":
    unittest.main()
