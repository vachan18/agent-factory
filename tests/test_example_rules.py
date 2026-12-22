from __future__ import annotations

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "examples" / "rules"


class ExampleRuleTests(unittest.TestCase):
    def rule_files(self) -> list[Path]:
        files = sorted(path for path in RULES.glob("*.md") if path.name != "README.md")
        self.assertTrue(files, "examples/rules/ has no rule files")
        return files

    def test_frontmatter_has_only_quoted_paths(self) -> None:
        for path in self.rule_files():
            with self.subTest(rule=path.name):
                lines = path.read_text(encoding="utf-8").splitlines()
                self.assertEqual(lines[0], "---", "frontmatter must start on the first line")
                frontmatter = lines[1 : lines.index("---", 1)]
                # paths is the only field Claude Code reads; a glob starting with * or { must be
                # quoted to be valid YAML, so every pattern is quoted.
                self.assertEqual(frontmatter[0], "paths:")
                patterns = frontmatter[1:]
                self.assertTrue(patterns, "paths must list at least one pattern")
                for line in patterns:
                    self.assertRegex(line, r'^  - "[^"]+"$')
                self.assertTrue(any(line.startswith("# ") for line in lines), "rule needs a title")

    def test_readme_lists_every_rule(self) -> None:
        readme = (RULES / "README.md").read_text(encoding="utf-8")
        listed = set(re.findall(r"^\| \[`([^`]+)`\]\(([^)]+)\)", readme, flags=re.MULTILINE))
        self.assertEqual(listed, {(path.stem, path.name) for path in self.rule_files()})


if __name__ == "__main__":
    unittest.main()
