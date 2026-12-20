from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("validate", ROOT / "scripts" / "validate.py")
validate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(validate)

SKILL_BODY = (
    "# Title\n\n## When to use\n\nX.\n\n## Example\n\nY.\n\n"
    "## Done when\n\n- Z.\n\n## Boundaries\n\n- W.\n"
)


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

    def write_skill(self, name: str, frontmatter: str, body: str | None = None) -> None:
        if body is None:
            body = SKILL_BODY
        self.write(
            f".agents/skills/{name}/SKILL.md",
            f"---\n{frontmatter}\n---\n\n{body}",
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

    def test_each_missing_required_section_is_reported(self) -> None:
        for heading in ("When to use", "Example", "Done when", "Boundaries"):
            with self.subTest(heading=heading):
                self.write_skill(
                    "demo", "name: demo\ndescription: Does a thing.",
                    SKILL_BODY.replace(f"## {heading}\n", f"## Renamed {len(heading)}\n"),
                )

                errors = self.skill_errors()

                self.assertEqual(len(errors), 1, errors)
                self.assertIn("missing required section", errors[0])

    def test_section_heading_inside_code_block_does_not_count(self) -> None:
        self.write_skill(
            "demo", "name: demo\ndescription: Does a thing.",
            SKILL_BODY.replace("## Done when\n", "```\n## Done when\n```\n"),
        )

        errors = self.skill_errors()

        self.assertTrue(any("'## Done when'" in error for error in errors), errors)

    def test_each_empty_required_section_is_reported(self) -> None:
        for heading, content in (
            ("When to use", "X."),
            ("Example", "Y."),
            ("Done when", "- Z."),
            ("Boundaries", "- W."),
        ):
            with self.subTest(heading=heading):
                self.write_skill(
                    "demo", "name: demo\ndescription: Does a thing.",
                    SKILL_BODY.replace(f"## {heading}\n\n{content}\n", f"## {heading}\n\n"),
                )

                errors = self.skill_errors()

                self.assertEqual(len(errors), 1, errors)
                self.assertIn(f"section '## {heading}' is empty", errors[0])

    def test_section_with_only_a_subheading_or_comment_is_empty(self) -> None:
        for filler in ("### Later\n", "<!-- TODO -->\n"):
            with self.subTest(filler=filler):
                self.write_skill(
                    "demo", "name: demo\ndescription: Does a thing.",
                    SKILL_BODY.replace("## Example\n\nY.\n", f"## Example\n\n{filler}"),
                )

                errors = self.skill_errors()

                self.assertEqual(len(errors), 1, errors)
                self.assertIn("section '## Example' is empty", errors[0])

    def test_code_block_counts_as_section_content(self) -> None:
        self.write_skill(
            "demo", "name: demo\ndescription: Does a thing.",
            SKILL_BODY.replace("## Example\n\nY.\n", "## Example\n\n```text\nWeak: ...\n```\n"),
        )

        self.assertEqual(self.skill_errors(), [])

    def test_safety_heading_counts_as_boundaries_section(self) -> None:
        for heading in ("Safety and quality boundaries", "External actions and safety"):
            with self.subTest(heading=heading):
                self.write_skill(
                    "demo", "name: demo\ndescription: Does a thing.",
                    SKILL_BODY.replace("## Boundaries\n", f"## {heading}\n"),
                )

                self.assertEqual(self.skill_errors(), [])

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

    def workflow_errors(self, text: str) -> list[str]:
        self.write(".github/workflows/ci.yml", text)
        errors: list[str] = []
        validate.validate_workflow_pins(errors)
        return errors

    def test_action_pinned_to_full_commit_sha_passes(self) -> None:
        errors = self.workflow_errors(
            "steps:\n"
            "  - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1\n"
            "  - uses: ./.github/actions/local\n"
            "  - uses: docker://alpine:3.20\n"
        )

        self.assertEqual(errors, [])

    def test_action_pinned_to_tag_or_branch_fails(self) -> None:
        for ref in ("v7", "main", "3d3c42e"):
            with self.subTest(ref=ref):
                errors = self.workflow_errors(f"steps:\n  - name: x\n    uses: 'actions/checkout@{ref}'\n")

                self.assertEqual(len(errors), 1, errors)
                self.assertIn("ci.yml:3:", errors[0])
                self.assertIn("full commit SHA", errors[0])

    def test_uses_text_inside_a_run_script_is_ignored(self) -> None:
        errors = self.workflow_errors(
            "steps:\n"
            "  - name: Explain\n"
            "    run: |\n"
            "      echo \"uses: actions/checkout@v7\"\n"
            "        uses: also/not-a-step@main\n"
            "  - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1\n"
        )

        self.assertEqual(errors, [])

    def test_uses_value_on_the_next_line_is_checked(self) -> None:
        for text in (
            "steps:\n  - uses:\n      actions/checkout@v7\n",
            "steps:\n  - uses: >-\n      actions/checkout@v7\n",
            "steps:\n  - uses: |\n      actions/checkout@v7\n",
        ):
            with self.subTest(text=text):
                errors = self.workflow_errors(text)

                self.assertEqual(len(errors), 1, errors)
                self.assertIn("ci.yml:2:", errors[0])
                self.assertIn("actions/checkout@v7", errors[0])

    def test_uses_in_a_flow_mapping_is_checked(self) -> None:
        errors = self.workflow_errors("steps:\n  - { name: x, uses: actions/checkout@v7 }\n")

        self.assertEqual(len(errors), 1, errors)
        self.assertIn("actions/checkout@v7", errors[0])

    def test_reusable_workflow_must_be_pinned(self) -> None:
        errors = self.workflow_errors(
            "jobs:\n  call:\n    uses: org/repo/.github/workflows/build.yml@main\n"
        )

        self.assertEqual(len(errors), 1, errors)
        self.assertIn("ci.yml:3:", errors[0])


if __name__ == "__main__":
    unittest.main()
