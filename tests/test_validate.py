from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("validate", ROOT / "scripts" / "validate.py")
validate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(validate)


class ValidateTests(unittest.TestCase):
    def setUp(self) -> None:
        self._temporary = tempfile.TemporaryDirectory()
        self.root = Path(self._temporary.name).resolve()
        self._original_root = validate.ROOT
        validate.ROOT = self.root

    def tearDown(self) -> None:
        validate.ROOT = self._original_root
        self._temporary.cleanup()

    def write(self, relative: str, text: str) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def write_skill(self, name: str, frontmatter: str) -> None:
        self.write(
            f".agents/skills/{name}/SKILL.md",
            f"---\n{frontmatter}\n---\n\n# Title\n",
        )
        self.write(".agents/skills/README.md", f"- `{name}`\n")

    def skill_errors(self) -> list[str]:
        errors: list[str] = []
        validate.validate_skills(errors)
        return errors

    def test_broken_link_after_code_block_reports_its_real_line(self) -> None:
        path = self.write("doc.md", "# T\n\n```\na\nb\nc\n```\n\n[bad](nope.md)\n")
        errors: list[str] = []

        validate.validate_links([path], errors)

        self.assertEqual(len(errors), 1)
        self.assertIn("doc.md:9:", errors[0])

    def test_links_inside_code_blocks_are_ignored(self) -> None:
        path = self.write("doc.md", "```\n[bad](nope.md)\n```\n")
        errors: list[str] = []

        validate.validate_links([path], errors)

        self.assertEqual(errors, [])

    def test_valid_skill_passes(self) -> None:
        self.write_skill("demo", "name: demo\ndescription: Does a thing. Use when X.")

        self.assertEqual(self.skill_errors(), [])

    def test_folded_description_is_read_as_its_text(self) -> None:
        self.write_skill("demo", "name: demo\ndescription: >\n  Does a thing.\n  Use when X.")

        self.assertEqual(self.skill_errors(), [])

    def test_empty_block_description_is_rejected(self) -> None:
        self.write_skill("demo", "name: demo\ndescription: >")

        errors = self.skill_errors()

        self.assertTrue(any("non-empty description" in error for error in errors), errors)

    def test_unquoted_colon_space_in_value_is_rejected(self) -> None:
        self.write_skill("demo", "name: demo\ndescription: Applies practices: clarify scope.")

        errors = self.skill_errors()

        self.assertTrue(any("must be quoted" in error for error in errors), errors)

    def test_quoted_colon_space_in_value_passes(self) -> None:
        self.write_skill("demo", 'name: demo\ndescription: "Applies practices: clarify scope."')

        self.assertEqual(self.skill_errors(), [])

    def test_name_must_match_directory(self) -> None:
        self.write_skill("demo", "name: other\ndescription: Does a thing.")

        errors = self.skill_errors()

        self.assertTrue(any("does not match directory" in error for error in errors), errors)

    def write_guide(self, skills: list[str], templates: list[str]) -> None:
        skill_rows = "".join(f"| `{name}` | Use it. |\n" for name in skills)
        template_rows = "".join(f"| `{name}` | `{name}.md` | Use it. |\n" for name in templates)
        self.write(
            "docs/GETTING-STARTED.md",
            "# Guide\n\n## Which skill do I need?\n\n| Skill | Use |\n|---|---|\n"
            f"{skill_rows}\n## Templates\n\n| Name | Becomes | Use |\n|---|---|---|\n"
            f"{template_rows}\n## Next\n",
        )

    def guide_errors(self) -> list[str]:
        errors: list[str] = []
        validate.validate_getting_started(errors)
        return errors

    def test_guide_listing_every_skill_and_template_passes(self) -> None:
        self.write_skill("demo", "name: demo\ndescription: Does a thing.")
        self.write("templates/plan.md", "# Plan\n")
        self.write_guide(["demo"], ["plan"])

        self.assertEqual(self.guide_errors(), [])

    def test_guide_missing_a_skill_or_template_fails(self) -> None:
        self.write_skill("demo", "name: demo\ndescription: Does a thing.")
        self.write("templates/plan.md", "# Plan\n")
        self.write_guide([], [])

        errors = self.guide_errors()

        self.assertTrue(any("missing skill: demo" in error for error in errors), errors)
        self.assertTrue(any("missing template: plan" in error for error in errors), errors)

    def test_guide_listing_removed_skill_or_template_fails(self) -> None:
        self.write_skill("demo", "name: demo\ndescription: Does a thing.")
        self.write("templates/plan.md", "# Plan\n")
        self.write_guide(["demo", "gone"], ["plan", "old"])

        errors = self.guide_errors()

        self.assertTrue(any("unknown skill: gone" in error for error in errors), errors)
        self.assertTrue(any("unknown template: old" in error for error in errors), errors)

    def test_index_must_list_every_skill(self) -> None:
        self.write_skill("demo", "name: demo\ndescription: Does a thing.")
        self.write(".agents/skills/README.md", "- `stale`\n")

        errors = self.skill_errors()

        self.assertIn("Skill index is missing: demo.", errors)
        self.assertIn("Skill index has unknown entries: stale.", errors)


if __name__ == "__main__":
    unittest.main()
