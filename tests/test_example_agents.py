from __future__ import annotations

import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
AGENTS = ROOT / "examples" / "agents"


def frontmatter(path: Path) -> dict[str, str]:
    """Top-level frontmatter fields as raw strings; list items are not parsed."""
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        raise AssertionError(f"{path.name}: missing frontmatter delimiters")
    fields = {}
    for line in lines[1 : lines.index("---", 1)]:
        match = re.match(r"^([A-Za-z][A-Za-z0-9]*):\s*(.*?)\s*$", line)
        if match:
            fields[match.group(1)] = match.group(2)
    return fields


class ExampleAgentTests(unittest.TestCase):
    def agent_files(self) -> list[Path]:
        files = sorted(path for path in AGENTS.glob("*.md") if path.name != "README.md")
        self.assertTrue(files, "examples/agents/ has no agent files")
        return files

    def test_frontmatter_is_complete_and_limited(self) -> None:
        for path in self.agent_files():
            with self.subTest(agent=path.name):
                fields = frontmatter(path)
                self.assertEqual(fields.get("name"), path.stem)
                description = fields.get("description", "")
                self.assertTrue(description.strip("\"'"), "description is empty")
                if ": " in description:
                    self.assertIn(description[:1], "\"'", "description with ': ' must be quoted")
                tools = [tool.strip() for tool in fields.get("tools", "").split(",") if tool.strip()]
                self.assertTrue(tools, "tools must be an explicit comma-separated list")
                self.assertNotIn("Agent", tools)
                self.assertNotIn("TODO", path.read_text(encoding="utf-8"))

    def test_preloaded_skills_are_found_in_a_project_and_in_the_plugin(self) -> None:
        # Claude Code skips a name it cannot find without an error, and plugin skills have a prefix.
        for path in self.agent_files():
            text = path.read_text(encoding="utf-8").split("\n---", 1)[0]
            names = re.findall(r"^  - (\S+)$", text, flags=re.MULTILINE)
            bare = [name for name in names if ":" not in name]
            with self.subTest(agent=path.name):
                self.assertEqual(sorted(names), sorted([*bare, *(f"agent-factory:{name}" for name in bare)]))
                for name in bare:
                    self.assertTrue((ROOT / ".agents" / "skills" / name / "SKILL.md").is_file())

    def test_readme_lists_every_agent(self) -> None:
        readme = (AGENTS / "README.md").read_text(encoding="utf-8")
        listed = set(re.findall(r"^\| \[`([^`]+)`\]\(([^)]+)\)", readme, flags=re.MULTILINE))
        self.assertEqual(listed, {(path.stem, path.name) for path in self.agent_files()})

    def test_readme_settings_keep_the_tested_limits(self) -> None:
        # Each of these closed a gap in a live test; see docs/COMPATIBILITY-TESTS.md.
        readme = (AGENTS / "README.md").read_text(encoding="utf-8")
        block = re.search(r"```json\n(.*?)```", readme, flags=re.DOTALL)
        assert block is not None
        settings = json.loads(block.group(1))
        self.assertEqual(
            settings["sandbox"],
            {"enabled": True, "failIfUnavailable": True, "allowUnsandboxedCommands": False},
        )
        self.assertEqual(settings["permissions"]["disableBypassPermissionsMode"], "disable")
        self.assertIn("Bash(git push *)", settings["permissions"]["deny"])


if __name__ == "__main__":
    unittest.main()
