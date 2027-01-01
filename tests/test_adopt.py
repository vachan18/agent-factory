from __future__ import annotations

import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
ADOPT = ROOT / "scripts" / "adopt.py"


def link_folder(link: Path, folder: Path) -> None:
    """Link to a folder: a symlink, or on Windows a junction, which needs no special rights."""
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(folder), str(link))
    else:
        link.symlink_to(folder, target_is_directory=True)


class AdoptCliTests(unittest.TestCase):
    def run_adopt(self, target: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(ADOPT), str(target), *arguments],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_every_template_can_be_adopted(self) -> None:
        sys.path.insert(0, str(ROOT / "scripts"))
        try:
            import adopt
        finally:
            sys.path.remove(str(ROOT / "scripts"))
        on_disk = {path.relative_to(ROOT).as_posix() for path in (ROOT / "templates").glob("*.md")}

        by_name = {source for source, _ in adopt.TEMPLATES.values()}
        in_bundle = {source for source, _ in adopt.INSTRUCTION_BUNDLE if source.startswith("templates/")}

        self.assertEqual(by_name, on_disk, "TEMPLATES in adopt.py must list every templates/*.md")
        self.assertEqual(in_bundle, on_disk, "INSTRUCTION_BUNDLE must include every templates/*.md")

    def test_default_is_dry_run(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            result = self.run_adopt(target, "--templates", "requirements")

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("WOULD COPY: requirements.md", result.stdout)
            self.assertFalse((target / "requirements.md").exists())

    def test_apply_copies_selected_artifacts_and_instruction_dependencies(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            result = self.run_adopt(
                target,
                "--agent",
                "copilot",
                "--agent",
                "claude-code",
                "--instructions",
                "--skills",
                "api-design",
                "--templates",
                "requirements",
                "specification",
                "--apply",
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            expected_paths = (
                "AGENTS.md",
                "CLAUDE.md",
                ".github/copilot-instructions.md",
                "docs/AI-SDLC.md",
                "docs/ARTIFACT-MATRIX.md",
                "templates/requirements.md",
                "templates/specification.md",
                ".agents/skills/api-design/SKILL.md",
                ".claude/skills/api-design/SKILL.md",
                "requirements.md",
                "spec.md",
            )
            for relative_path in expected_paths:
                with self.subTest(path=relative_path):
                    self.assertTrue((target / relative_path).is_file())
            for relative_path in ("AGENTS.md", "CLAUDE.md"):
                with self.subTest(project_facing=relative_path):
                    copied = (target / relative_path).read_text(encoding="utf-8")
                    self.assertEqual(copied, (ROOT / "instructions" / relative_path).read_text(encoding="utf-8"))
                    # The factory's own instructions are for maintaining Agent Factory, not a project.
                    for factory_only in ("GETTING-STARTED", "validate.py", "Agent Factory repository"):
                        self.assertNotIn(factory_only, copied)

    def test_claude_md_imports_agents_md(self) -> None:
        """Claude Code reads only CLAUDE.md when both files exist; a link does not load AGENTS.md."""
        for path in (ROOT / "CLAUDE.md", ROOT / "instructions" / "CLAUDE.md"):
            with self.subTest(path=path.relative_to(ROOT).as_posix()):
                self.assertIn("@AGENTS.md", path.read_text(encoding="utf-8").splitlines())

    def test_existing_artifacts_are_skipped_without_overwriting(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            existing_template = target / "requirements.md"
            existing_template.write_text("project-owned template\n", encoding="utf-8")
            existing_skill = target / ".agents" / "skills" / "api-design"
            existing_skill.mkdir(parents=True)
            existing_skill_file = existing_skill / "SKILL.md"
            existing_skill_file.write_text("project-owned skill\n", encoding="utf-8")

            result = self.run_adopt(
                target,
                "--agent",
                "copilot",
                "--skills",
                "api-design",
                "--templates",
                "requirements",
                "--apply",
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                existing_template.read_text(encoding="utf-8"),
                "project-owned template\n",
            )
            self.assertEqual(
                existing_skill_file.read_text(encoding="utf-8"),
                "project-owned skill\n",
            )
            self.assertIn("SKIP (already exists): requirements.md", result.stdout)
            skill_path = Path(".agents") / "skills" / "api-design"
            self.assertIn(f"SKIP (already exists): {skill_path}", result.stdout)

    def test_apply_records_copied_skills_and_instructions(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            result = self.run_adopt(
                target, "--agent", "claude-code", "--instructions",
                "--skills", "debugging", "--templates", "requirements", "--apply",
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("RECORDED: .agent-factory.json", result.stdout)
            record = json.loads((target / ".agent-factory.json").read_text(encoding="utf-8"))
            self.assertEqual(record["factory_version"], (ROOT / "VERSION").read_text(encoding="utf-8").strip())
            files = record["files"]
            self.assertEqual(files[".claude/skills/debugging/SKILL.md"]["source"], ".agents/skills/debugging/SKILL.md")
            self.assertEqual(len(files["AGENTS.md"]["sha256"]), 64)
            self.assertIn("CLAUDE.md", files)
            self.assertNotIn("requirements.md", files, "filled-in templates belong to the project")

    def test_later_apply_adds_to_the_record(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            self.run_adopt(target, "--agent", "copilot", "--skills", "debugging", "--apply")
            self.run_adopt(target, "--agent", "copilot", "--skills", "release", "--apply")

            files = json.loads((target / ".agent-factory.json").read_text(encoding="utf-8"))["files"]
            self.assertIn(".agents/skills/debugging/SKILL.md", files)
            self.assertIn(".agents/skills/release/SKILL.md", files)

    def test_unreadable_record_stops_before_copying(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            (target / ".agent-factory.json").write_text("{not json", encoding="utf-8")

            result = self.run_adopt(target, "--agent", "copilot", "--skills", "debugging", "--apply")

            self.assertNotEqual(result.returncode, 0)
            self.assertIn(".agent-factory.json", result.stderr)
            self.assertFalse((target / ".agents").exists())

    def test_dry_run_and_templates_only_write_no_record(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            self.run_adopt(target, "--agent", "copilot", "--skills", "debugging")
            self.run_adopt(target, "--templates", "requirements", "--apply")

            self.assertFalse((target / ".agent-factory.json").exists())

    def test_hooks_install_guard_and_settings_for_claude_code(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            result = self.run_adopt(target, "--agent", "claude-code", "--hooks", "--apply")

            self.assertEqual(result.returncode, 0, result.stderr)
            guard = target / ".claude" / "hooks" / "guard.py"
            settings = target / ".claude" / "settings.json"
            self.assertEqual(guard.read_bytes(), (ROOT / "examples" / "hooks" / "guard.py").read_bytes())
            matcher = json.loads(settings.read_text(encoding="utf-8"))["hooks"]["PreToolUse"][0]["matcher"]
            self.assertEqual(matcher, "*")

    def test_hooks_print_the_block_instead_of_changing_existing_settings(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            settings = target / ".claude" / "settings.json"
            settings.parent.mkdir()
            settings.write_text('{"permissions": {}}\n', encoding="utf-8")

            result = self.run_adopt(target, "--agent", "claude-code", "--hooks", "--apply")

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(settings.read_text(encoding="utf-8"), '{"permissions": {}}\n')
            self.assertIn("SKIP (already exists): .claude/settings.json", result.stdout.replace("\\", "/"))
            self.assertIn('"PreToolUse"', result.stdout)
            self.assertTrue((target / ".claude" / "hooks" / "guard.py").is_file())

    def test_hook_copies_are_recorded_apart_from_tracked_files(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            self.run_adopt(target, "--agent", "claude-code", "--skills", "debugging", "--hooks", "--apply")

            record = json.loads((target / ".agent-factory.json").read_text(encoding="utf-8"))
            self.assertEqual(
                record["hooks"][".claude/hooks/guard.py"]["source"], "examples/hooks/guard.py"
            )
            self.assertIn(".claude/settings.json", record["hooks"])
            self.assertNotIn(".claude/hooks/guard.py", record["files"], "the guard is recorded under hooks")
            self.assertIn(".claude/skills/debugging/SKILL.md", record["files"])

    def test_hooks_dry_run_copies_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            result = self.run_adopt(target, "--agent", "claude-code", "--hooks")

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("WOULD COPY", result.stdout)
            self.assertFalse((target / ".claude").exists())

    def test_hooks_install_for_copilot_and_for_both_agents(self) -> None:
        copilot = {".github/hooks/guard.py", ".github/hooks/copilot-guard.json"}
        claude = {".claude/hooks/guard.py", ".claude/settings.json"}
        for agents, expected in ((("copilot",), copilot), (("claude-code", "copilot"), claude | copilot)):
            with self.subTest(agents=agents), tempfile.TemporaryDirectory() as temporary:
                target = Path(temporary)
                arguments = [part for agent in agents for part in ("--agent", agent)]
                result = self.run_adopt(target, *arguments, "--hooks", "--apply")

                self.assertEqual(result.returncode, 0, result.stderr)
                files = {path.relative_to(target).as_posix() for path in target.rglob("*") if path.is_file()}
                self.assertEqual(files, expected | {".agent-factory.json"})
                record = json.loads((target / ".agent-factory.json").read_text(encoding="utf-8"))
                self.assertEqual(set(record["hooks"]), expected)
                self.assertIn("trust the project folder", result.stdout)
                self.assertEqual("run /hooks" in result.stdout, "claude-code" in agents)
                check = subprocess.run(
                    [sys.executable, str(ROOT / "scripts" / "check_updates.py"), str(target)],
                    capture_output=True, text=True, check=False,
                )
                self.assertEqual(check.returncode, 0, check.stdout + check.stderr)

    def test_existing_copilot_hook_files_are_kept(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            config = target / ".github" / "hooks" / "copilot-guard.json"
            config.parent.mkdir(parents=True)
            config.write_text("{}\n", encoding="utf-8")
            result = self.run_adopt(target, "--agent", "copilot", "--hooks", "--apply")

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(config.read_text(encoding="utf-8"), "{}\n")
            self.assertIn("SKIP (already exists): .github/hooks/copilot-guard.json", result.stdout.replace("\\", "/"))

    def test_hooks_require_an_agent(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            result = self.run_adopt(target, "--hooks", "--apply")

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("--hooks requires at least one --agent", result.stderr)
            self.assertEqual(list(target.iterdir()), [])

    def test_rules_copy_to_claude_rules_without_a_record(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            result = self.run_adopt(target, "--rules", "testing", "ci-workflows", "--apply")

            self.assertEqual(result.returncode, 0, result.stderr)
            for name in ("testing", "ci-workflows"):
                self.assertEqual(
                    (target / ".claude" / "rules" / f"{name}.md").read_bytes(),
                    (ROOT / "examples" / "rules" / f"{name}.md").read_bytes(),
                )
            self.assertFalse((target / ".claude" / "rules" / "migrations.md").exists())
            self.assertFalse((target / ".agent-factory.json").exists(), "rules belong to the project")
            self.assertIn("examples/rules/README.md", result.stdout)

    def test_rules_skip_an_existing_rule_and_dry_run_copies_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            dry_run = self.run_adopt(target, "--rules", "migrations")
            self.assertIn("WOULD COPY", dry_run.stdout)
            self.assertFalse((target / ".claude").exists())

            existing = target / ".claude" / "rules" / "migrations.md"
            existing.parent.mkdir(parents=True)
            existing.write_text("project rule\n", encoding="utf-8")
            result = self.run_adopt(target, "--rules", "migrations", "--apply")

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(existing.read_text(encoding="utf-8"), "project rule\n")
            self.assertIn("SKIP (already exists)", result.stdout)

    def test_unknown_rule_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            for name in ("README", "nope"):
                with self.subTest(name=name):
                    result = self.run_adopt(target, "--rules", name, "--apply")

                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("invalid choice", result.stderr)
            self.assertEqual(list(target.iterdir()), [])

    def test_failed_copy_is_reported_and_earlier_copies_are_recorded(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            (target / "docs").write_text("a file where a folder is needed", encoding="utf-8")

            result = self.run_adopt(target, "--agent", "claude-code", "--instructions", "--apply")

            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertIn("ERROR: could not copy", result.stderr)
            self.assertNotIn("Traceback", result.stderr)
            record = json.loads((target / ".agent-factory.json").read_text(encoding="utf-8"))
            self.assertEqual(list(record["files"]), ["AGENTS.md"])

            (target / "docs").unlink()
            again = self.run_adopt(target, "--agent", "claude-code", "--instructions", "--apply")

            self.assertEqual(again.returncode, 0, again.stderr)
            self.assertTrue((target / "docs" / "AI-SDLC.md").is_file())

    def test_record_with_invalid_hooks_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            (target / ".agent-factory.json").write_text('{"files": {}, "hooks": []}', encoding="utf-8")

            result = self.run_adopt(target, "--agent", "claude-code", "--hooks", "--apply")

            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn("'hooks'", result.stderr)
            self.assertFalse((target / ".claude").exists())

    def test_adopted_documents_have_no_broken_links(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            templates = [path.stem for path in (ROOT / "templates").glob("*.md")]
            result = self.run_adopt(
                target, "--agent", "claude-code", "--instructions", "--templates", *templates, "--apply"
            )
            self.assertEqual(result.returncode, 0, result.stderr)

            for document in target.rglob("*.md"):
                for link in re.findall(r"\]\(([^)#\s]+)", document.read_text(encoding="utf-8")):
                    if not link.startswith("http"):
                        with self.subTest(document=document.name, link=link):
                            self.assertTrue((document.parent / link).exists())

    def test_factory_directory_cannot_be_a_target(self) -> None:
        result = self.run_adopt(ROOT, "--templates", "requirements", "--apply")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("target must not be the Agent Factory directory", result.stderr)

    def test_symlinked_destination_cannot_escape_target(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            temporary_root = Path(temporary)
            target = temporary_root / "project"
            outside = temporary_root / "outside"
            target.mkdir()
            outside.mkdir()
            try:
                (target / ".agents").symlink_to(outside, target_is_directory=True)
            except (OSError, NotImplementedError) as error:
                self.skipTest(f"directory symlinks are unavailable: {error}")

            result = self.run_adopt(
                target,
                "--agent",
                "copilot",
                "--skills",
                "api-design",
                "--apply",
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("destination escapes the target directory", result.stderr)
            self.assertFalse((outside / "skills" / "api-design").exists())

    def test_escaping_destination_stops_before_copying(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "project"
            outside = Path(temporary) / "outside"
            target.mkdir()
            outside.mkdir()
            link_folder(target / ".claude", outside)

            result = self.run_adopt(
                target, "--agent", "claude-code", "--instructions", "--skills", "debugging", "--apply"
            )

            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn("destination escapes the target directory", result.stderr)
            self.assertEqual([path.name for path in target.iterdir()], [".claude"])
            self.assertEqual(list(outside.iterdir()), [])

    def test_record_that_is_a_folder_stops_before_copying(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            (target / ".agent-factory.json").mkdir()

            result = self.run_adopt(target, "--agent", "claude-code", "--instructions", "--apply")

            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertNotIn("Traceback", result.stderr)
            self.assertEqual([path.name for path in target.iterdir()], [".agent-factory.json"])

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root can write a read-only file")
    def test_read_only_record_stops_before_copying(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            record = target / ".agent-factory.json"
            record.write_text('{"files": {}}', encoding="utf-8")
            record.chmod(0o444)
            self.addCleanup(lambda: record.exists() and record.chmod(0o644))

            result = self.run_adopt(target, "--agent", "claude-code", "--instructions", "--apply")
            record.chmod(0o644)

            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn("cannot be written", result.stderr)
            self.assertEqual([path.name for path in target.iterdir()], [".agent-factory.json"])

    def test_preview_refuses_a_record_that_apply_would_refuse(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            (target / ".agent-factory.json").write_text("{not json", encoding="utf-8")

            result = self.run_adopt(target, "--agent", "copilot", "--skills", "debugging")

            self.assertEqual(result.returncode, 2, result.stdout)
            self.assertIn("not valid JSON", result.stderr)
            self.assertNotIn("WOULD COPY", result.stdout)

    def test_folder_at_the_temporary_record_path_stops_before_copying(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            (target / ".agent-factory.json.tmp").mkdir()

            result = self.run_adopt(target, "--agent", "claude-code", "--instructions", "--apply")

            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn(".agent-factory.json.tmp", result.stderr)
            self.assertNotIn("Traceback", result.stderr)
            self.assertEqual([path.name for path in target.iterdir()], [".agent-factory.json.tmp"])

    @unittest.skipIf(sys.platform == "win32", "Windows ignores the read-only mode of a folder")
    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root can write in a read-only folder")
    def test_read_only_project_folder_stops_before_copying(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            skills = target / ".claude" / "skills"  # can be written, so the copy itself would work
            skills.mkdir(parents=True)
            target.chmod(0o555)
            self.addCleanup(lambda: target.exists() and target.chmod(0o755))

            result = self.run_adopt(target, "--agent", "claude-code", "--skills", "debugging", "--apply")
            target.chmod(0o755)

            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn(".agent-factory.json", result.stderr)
            self.assertEqual(list(skills.iterdir()), [])

    def import_adopt(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        self.addCleanup(sys.path.remove, str(ROOT / "scripts"))
        import adopt

        return adopt

    def test_interrupted_record_write_keeps_the_old_record(self) -> None:
        adopt = self.import_adopt()
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            record = target / ".agent-factory.json"
            record.write_text('{"files": {}}', encoding="utf-8")

            with mock.patch("os.replace", side_effect=OSError("disk full")), self.assertRaises(OSError):
                adopt.write_record(target, {"factory_version": "1.0.0", "files": {}})

            self.assertEqual(record.read_text(encoding="utf-8"), '{"files": {}}')
            self.assertEqual([path.name for path in target.iterdir()], [".agent-factory.json"])

    def test_record_write_does_not_follow_a_planted_link(self) -> None:
        adopt = self.import_adopt()
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "project"
            target.mkdir()
            outside = Path(temporary) / "outside.txt"
            outside.write_text("keep", encoding="utf-8")
            # A hard link, because Windows needs special rights for a symlink to a file.
            os.link(outside, target / ".agent-factory.json.tmp")

            adopt.write_record(target, {"factory_version": "1.0.0", "files": {}})

            self.assertEqual(outside.read_text(encoding="utf-8"), "keep")
            self.assertEqual([path.name for path in target.iterdir()], [".agent-factory.json"])

    def test_failed_record_write_is_reported(self) -> None:
        adopt = self.import_adopt()
        with tempfile.TemporaryDirectory() as temporary:
            output, errors = io.StringIO(), io.StringIO()
            with (
                mock.patch.object(adopt, "write_record", side_effect=OSError("disk full")),
                contextlib.redirect_stdout(output),
                contextlib.redirect_stderr(errors),
            ):
                code = adopt.main([temporary, "--agent", "claude-code", "--instructions", "--apply"])

            self.assertEqual(code, 1)
            self.assertIn("disk full", errors.getvalue())
            self.assertIn("update_adopted.py", errors.getvalue())
            self.assertNotIn("RECORDED", output.getvalue())

    def test_skipped_item_that_looks_wrong_gives_a_warning(self) -> None:
        arguments = ("--agent", "claude-code", "--instructions", "--skills", "debugging")
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            (target / "AGENTS.md").write_text("", encoding="utf-8")
            (target / "CLAUDE.md").mkdir()
            (target / ".claude" / "skills" / "debugging").mkdir(parents=True)
            (target / "docs").mkdir()
            (target / "docs" / "AI-SDLC.md").write_text("our own guide\n", encoding="utf-8")

            for extra in ((), ("--apply",)):
                with self.subTest(extra=extra):
                    result = self.run_adopt(target, *arguments, *extra)

                    self.assertEqual(result.returncode, 0, result.stderr)
                    lines = result.stdout.splitlines()
                    warnings = [
                        (lines[number - 1], line) for number, line in enumerate(lines) if line.startswith("WARNING:")
                    ]
                    skill = Path(".claude") / "skills" / "debugging"
                    self.assertEqual(
                        warnings,
                        [
                            ("SKIP (already exists): AGENTS.md", "WARNING: AGENTS.md is empty."),
                            (
                                "SKIP (already exists): CLAUDE.md",
                                "WARNING: CLAUDE.md is a folder, but Agent Factory has a file here.",
                            ),
                            (f"SKIP (already exists): {skill}", f"WARNING: {skill} has no SKILL.md."),
                        ],
                    )
            self.assertEqual((target / "AGENTS.md").read_text(encoding="utf-8"), "")
            self.assertEqual(list((target / "CLAUDE.md").iterdir()), [])

    def test_skill_folder_that_is_a_file_gives_a_warning(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            skill = Path(temporary) / ".claude" / "skills" / "debugging"
            skill.parent.mkdir(parents=True)
            skill.write_text("not a folder", encoding="utf-8")

            result = self.run_adopt(Path(temporary), "--agent", "claude-code", "--skills", "debugging")

            self.assertIn("debugging is not a folder, but Agent Factory has a folder here.", result.stdout)

    def test_broken_link_gives_a_warning(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            # Resolved, because Windows cannot expand a short path, such as RUNNER~1 in CI, in a link
            # whose target is missing. The link would seem to lead out of the project.
            target = Path(temporary).resolve()
            missing = target / "missing"
            missing.mkdir()
            (target / ".claude" / "skills").mkdir(parents=True)
            link_folder(target / ".claude" / "skills" / "debugging", missing)
            missing.rmdir()

            result = self.run_adopt(target, "--agent", "claude-code", "--skills", "debugging")

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("debugging is a link to something that does not exist.", result.stdout)



if __name__ == "__main__":
    unittest.main()
