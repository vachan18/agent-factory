"""Check that the security-code-review skill and its files fit together."""

from __future__ import annotations

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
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
