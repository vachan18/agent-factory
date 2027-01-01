from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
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

    def link_errors(self, *paths: Path) -> list[str]:
        errors: list[str] = []
        validate.validate_links(list(paths), errors)
        return errors

    def test_links_to_existing_headings_pass(self) -> None:
        self.write(
            "docs/guide.md",
            "# Guide\n\n## Live test of the `guard` hooks\n\n## Notes\n\n## Notes\n\n"
            "## Results — 2026 (draft)\n\n<a id=\"custom-spot\"></a>\n",
        )
        doc = self.write(
            "doc.md",
            "# Doc\n\n## Local part\n\n"
            "[a](docs/guide.md#live-test-of-the-guard-hooks) [b](docs/guide.md#notes-1) "
            "[c](docs/guide.md#results--2026-draft) [d](docs/guide.md#custom-spot) "
            "[e](#local-part) [f](scripts/run.py#L10) [g](https://example.com/x.md#nowhere)\n",
        )
        self.write("scripts/run.py", "print()\n")

        self.assertEqual(self.link_errors(doc), [])

    def test_link_to_missing_heading_is_reported(self) -> None:
        self.write("docs/guide.md", "# Guide\n\n## Setup\n\n```\n## Hidden\n```\n")
        doc = self.write("doc.md", "# Doc\n\n[a](docs/guide.md#install)\n[b](docs/guide.md#hidden)\n[c](#nowhere)\n")

        errors = self.link_errors(doc)

        self.assertEqual(len(errors), 3, errors)
        self.assertIn("doc.md:3: missing heading anchor: docs/guide.md#install", errors[0])
        self.assertIn("doc.md:4:", errors[1])
        self.assertIn("doc.md:5: missing heading anchor: #nowhere", errors[2])

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_files_git_ignores_are_not_scanned(self) -> None:
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.write(".gitignore", ".venv/\n")
        self.write(".venv/lib/package.md", "[broken](nope.md)\n")
        self.write("README.md", "# Readme\n")
        self.write("docs/new-and-not-added.md", "# New\n")

        names = [path.relative_to(self.root).as_posix() for path in validate.markdown_files()]

        self.assertCountEqual(names, ["README.md", "docs/new-and-not-added.md"])

    def test_outside_a_git_checkout_every_markdown_file_is_scanned(self) -> None:
        self.write("README.md", "# Readme\n")
        self.write("docs/a.md", "# A\n")

        names = [path.relative_to(self.root).as_posix() for path in validate.markdown_files()]

        self.assertCountEqual(names, ["README.md", "docs/a.md"])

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

    def test_every_documented_optional_field_passes(self) -> None:
        self.write_skill(
            "demo",
            "name: demo\n"
            "description: Does a thing.\n"
            "license: MIT\n"
            "compatibility: Needs git.\n"
            "metadata:\n  owner: team\n"
            "allowed-tools: Bash(git add *) Bash(git status *) Read\n"
            "when_to_use: When asked to do the thing.\n"
            "argument-hint: '[issue-number]'\n"
            "arguments:\n  - issue\n"
            "disable-model-invocation: true\n"
            "user-invocable: Yes\n"
            "disallowed-tools: AskUserQuestion\n"
            "model: inherit\n"
            "effort: high\n"
            "context: fork\n"
            "agent: Explore\n"
            "background: false\n"
            "hooks:\n  PreToolUse:\n    - matcher: Bash\n"
            "paths: src/**/*.py, tests/**/*.py\n"
            "shell: powershell",
        )

        self.assertEqual(self.skill_errors(), [])

    def test_unknown_or_misspelled_field_is_rejected(self) -> None:
        for field in ("allowed_tools: Read", "disableModelInvocation: true", "version: 1"):
            with self.subTest(field=field):
                self.write_skill("demo", f"name: demo\ndescription: Does a thing.\n{field}")

                errors = self.skill_errors()

                self.assertTrue(any("unknown frontmatter field" in error for error in errors), errors)

    def test_invalid_field_values_are_rejected(self) -> None:
        cases = {
            "disable-model-invocation: sometimes": "must be true or false",
            "user-invocable: maybe": "must be true or false",
            "context: subagent\nagent: Explore": "'context' must be one of fork",
            "effort: extreme": "'effort' must be one of",
            "shell: zsh": "'shell' must be one of bash, powershell",
            f"compatibility: {'x' * 501}": "compatibility exceeds 500 characters",
            "agent: Explore": "'agent' applies only with 'context: fork'",
            "background: false": "'background' applies only with 'context: fork'",
        }
        for field, expected in cases.items():
            with self.subTest(field=field[:40]):
                self.write_skill("demo", f"name: demo\ndescription: Does a thing.\n{field}")

                errors = self.skill_errors()

                self.assertTrue(any(expected in error for error in errors), errors)

    def write_skill_of_size(self, size: int, newline: str = "\n") -> None:
        """A valid skill whose text is `size` bytes long with LF line endings."""
        self.write_skill("demo", "name: demo\ndescription: Demo skill.")
        path = self.root / ".agents" / "skills" / "demo" / "SKILL.md"
        text = path.read_text(encoding="utf-8")
        # Two-byte characters, so counting characters instead of bytes would be caught.
        missing = size - len(text.encode("utf-8"))
        text += "\u00e9" * (missing // 2) + "x" * (missing % 2)
        path.write_bytes(text.replace("\n", newline).encode("utf-8"))

    def test_skill_at_the_size_limit_passes(self) -> None:
        self.write_skill_of_size(20_000)

        self.assertEqual(self.skill_errors(), [])

    def test_skill_over_the_size_limit_is_reported(self) -> None:
        self.write_skill_of_size(20_001)

        errors = self.skill_errors()

        self.assertEqual(len(errors), 1, errors)
        self.assertIn("demo", errors[0])
        self.assertIn("20,001 bytes", errors[0])
        self.assertIn("20,000", errors[0])

    def test_windows_line_endings_do_not_count_toward_the_size(self) -> None:
        self.write_skill_of_size(20_000, newline="\r\n")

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

    def readme_errors(self, text: str) -> list[str]:
        self.write_skill("demo", "name: demo\ndescription: Does a thing.")
        self.write("templates/plan.md", "# Plan\n")
        self.write("templates/spec.md", "# Spec\n")
        self.write("README.md", text)
        errors: list[str] = []
        validate.validate_readme_counts(errors)
        return errors

    def test_readme_with_the_right_counts_passes(self) -> None:
        self.assertEqual(self.readme_errors("![1 skills, 2 templates](a.webp)\n\n- **[1 skills](x)**\n"), [])

    def test_readme_with_a_wrong_count_fails_in_alt_text_and_text(self) -> None:
        errors = self.readme_errors("![3 skills, 2 templates](a.webp)\n\n- **[4 templates](x)**\n")

        self.assertEqual(len(errors), 2, errors)
        self.assertIn("README.md:1: says 3 skills, but there are 1", errors[0])
        self.assertIn("README.md:3: says 4 templates, but there are 2", errors[1])
        self.assertIn("banner", errors[0])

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

    def plugin_errors(
        self, plugin: dict | None = None, entry: dict | None = None, version: str = "1.2.3"
    ) -> list[str]:
        self.write("VERSION", f"{version}\n")
        (self.root / ".agents" / "skills").mkdir(parents=True, exist_ok=True)
        plugin = plugin or {"name": "demo", "version": "1.2.3", "skills": "./.agents/skills"}
        entry = entry or {"name": "demo", "source": "./"}
        self.write(".claude-plugin/plugin.json", json.dumps(plugin))
        self.write(
            ".claude-plugin/marketplace.json",
            json.dumps({"name": "demo", "owner": {"name": "x"}, "plugins": [entry]}),
        )
        errors: list[str] = []
        validate.validate_plugin(errors)
        return errors

    def test_matching_plugin_manifests_pass(self) -> None:
        self.assertEqual(self.plugin_errors(), [])

    def test_plugin_version_must_match_version_file(self) -> None:
        errors = self.plugin_errors(version="1.3.0")

        self.assertEqual(len(errors), 1, errors)
        self.assertIn("must match VERSION '1.3.0'", errors[0])

    def test_plugin_skills_path_must_be_a_folder(self) -> None:
        errors = self.plugin_errors(
            plugin={"name": "demo", "version": "1.2.3", "skills": "./skills"}
        )

        self.assertEqual(len(errors), 1, errors)
        self.assertIn("is not a folder", errors[0])

    def test_marketplace_must_list_the_plugin_from_the_root(self) -> None:
        missing = self.plugin_errors(entry={"name": "other", "source": "./"})
        elsewhere = self.plugin_errors(entry={"name": "demo", "source": "./plugins/demo"})
        versioned = self.plugin_errors(entry={"name": "demo", "source": "./", "version": "1.2.3"})

        self.assertIn("no plugin entry named 'demo'", missing[0])
        self.assertIn("source must be './'", elsewhere[0])
        self.assertIn("remove the plugin entry's version", versioned[0])

    def test_invalid_or_missing_manifest_is_reported(self) -> None:
        self.write("VERSION", "1.2.3\n")
        self.write(".claude-plugin/plugin.json", "{not json")
        errors: list[str] = []
        validate.validate_plugin(errors)

        self.assertTrue(any("plugin.json: invalid JSON" in error for error in errors), errors)
        self.assertTrue(any("marketplace.json is missing" in error for error in errors), errors)

    def router_errors(self, routed: list[str]) -> list[str]:
        for name in ("demo", "other"):
            self.write(f".agents/skills/{name}/SKILL.md", "x")
        table = "\n".join(f"| task | `{name}` |" for name in routed)
        self.write(".agents/skills/using-agent-factory/SKILL.md", f"# Router\n\n{table}\n")
        errors: list[str] = []
        validate.validate_router(errors)
        return errors

    def test_router_naming_every_skill_passes(self) -> None:
        self.assertEqual(self.router_errors(["demo", "other"]), [])

    def test_router_missing_a_skill_fails(self) -> None:
        errors = self.router_errors(["demo"])

        self.assertEqual(len(errors), 1, errors)
        self.assertIn("does not name `other`", errors[0])

    def test_missing_router_fails(self) -> None:
        errors: list[str] = []
        validate.validate_router(errors)

        self.assertTrue(any("using-agent-factory/SKILL.md is missing" in e for e in errors), errors)

    def hook_errors(self, command: str, event: str = "SessionStart") -> list[str]:
        config = {"hooks": {event: [{"hooks": [{"type": "command", "command": command}]}]}}
        self.write("hooks/hooks.json", json.dumps(config))
        errors: list[str] = []
        validate.validate_plugin_hooks(errors)
        return errors

    def test_hook_naming_existing_small_file_passes(self) -> None:
        self.write("ctx.md", "short")

        self.assertEqual(self.hook_errors('cat "${CLAUDE_PLUGIN_ROOT}/ctx.md"'), [])

    def test_hook_naming_missing_file_fails(self) -> None:
        errors = self.hook_errors('cat "${CLAUDE_PLUGIN_ROOT}/gone.md"')

        self.assertEqual(len(errors), 1, errors)
        self.assertIn("missing file gone.md", errors[0])

    def test_session_start_output_over_the_cap_fails(self) -> None:
        self.write("ctx.md", "x" * validate.SESSION_START_LIMIT)

        errors = self.hook_errors('cat "${CLAUDE_PLUGIN_ROOT}/ctx.md"')
        other_event = self.hook_errors('cat "${CLAUDE_PLUGIN_ROOT}/ctx.md"', event="Stop")

        self.assertEqual(len(errors), 1, errors)
        self.assertIn("must stay under", errors[0])
        self.assertEqual(other_event, [])

    def test_no_hooks_file_passes(self) -> None:
        errors: list[str] = []
        validate.validate_plugin_hooks(errors)

        self.assertEqual(errors, [])


class CommandLineTests(unittest.TestCase):
    def run_validate(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        script = Path(__file__).resolve().parents[1] / "scripts" / "validate.py"
        return subprocess.run([sys.executable, str(script), *arguments], capture_output=True, text=True, check=False)

    def test_help_shows_usage_without_validating(self) -> None:
        result = self.run_validate("--help")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("usage:", result.stdout)
        self.assertNotIn("Validation passed", result.stdout)

    def test_unknown_argument_is_refused(self) -> None:
        result = self.run_validate("--bogus")

        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn("unrecognized arguments: --bogus", result.stderr)



if __name__ == "__main__":
    unittest.main()
