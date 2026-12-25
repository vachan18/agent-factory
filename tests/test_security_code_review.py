"""Check that the security-code-review skill and its files fit together."""

from __future__ import annotations

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".agents" / "skills" / "security-code-review"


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


if __name__ == "__main__":
    unittest.main()
