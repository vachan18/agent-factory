"""The example in security/agent-security/, and the workflow of this repository that runs the test."""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "security" / "agent-security"
WORKFLOWS = (EXAMPLES / "agent-security.yml", ROOT / ".github" / "workflows" / "agent-security.yml")
sys.path.insert(0, str(ROOT / "scripts"))
import agent_attacks  # noqa: E402

sys.path.pop(0)


class ExampleTests(unittest.TestCase):
    def test_the_readme_describes_every_threat_and_finding(self) -> None:
        readme = (EXAMPLES / "README.md").read_text(encoding="utf-8")
        for name in agent_attacks.CATEGORIES:
            self.assertIn(f"\n| {name} |", readme)
        kinds = set(re.findall(r'(?:add\(|yield )"([a-z-]+)"', (ROOT / "scripts/agent_files.py").read_text(encoding="utf-8")))
        self.assertGreater(len(kinds), 10)
        self.assertEqual(kinds, set(re.findall(r"^\| `([a-z-]+)` \|", readme, re.MULTILINE)))

    def test_the_workflows_are_pinned_read_only_and_without_secrets(self) -> None:
        for path in WORKFLOWS:
            with self.subTest(workflow=path):
                text = path.read_text(encoding="utf-8")
                actions = re.findall(r"uses: (\S+)", text)
                self.assertTrue(actions)
                for action in actions:
                    self.assertRegex(action, r"^actions/[\w-]+@[0-9a-f]{40}$")
                self.assertEqual(re.findall(r"^permissions:\n((?:  .+\n)+)", text, re.MULTILINE), ["  contents: read\n"])
                self.assertEqual(text.count("persist-credentials: false"), text.count("actions/checkout@"))
                self.assertRegex(text, r"@anthropic-ai/claude-code@\d+\.\d+\.\d+\n")
                for unwanted in ("pull_request_target", "secrets.", "${{", "ANTHROPIC_API_KEY"):
                    self.assertNotIn(unwanted, text)

    def test_the_example_names_no_version_by_itself(self) -> None:
        self.assertIn("ref: REPLACE-WITH-A-COMMIT-SHA", WORKFLOWS[0].read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
