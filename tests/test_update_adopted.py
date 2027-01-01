from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
ADOPT = ROOT / "scripts" / "adopt.py"
UPDATE = ROOT / "scripts" / "update_adopted.py"
CHECK = ROOT / "scripts" / "check_updates.py"
SKILL = ".agents/skills/debugging/SKILL.md"
FACTORY_SKILL = ROOT / ".agents" / "skills" / "debugging" / "SKILL.md"
GUARD = ".claude/hooks/guard.py"
COPILOT_GUARD = ".github/hooks/guard.py"
COPILOT_CONFIG = ".github/hooks/copilot-guard.json"
RECORD = ".agent-factory.json"
BACKUPS = ".agent-factory-backup"


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def factory_text() -> str:
    return FACTORY_SKILL.read_bytes().replace(b"\r\n", b"\n").decode("utf-8")


class UpdateAdoptedCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.target = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.target)

    def run_script(self, script: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(script), str(self.target), *arguments],
            capture_output=True, text=True, check=False,
        )

    def adopt(self, *arguments: str) -> None:
        result = self.run_script(ADOPT, *arguments, "--apply")
        self.assertEqual(result.returncode, 0, result.stderr)

    def update(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        return self.run_script(UPDATE, *arguments)

    def record(self) -> dict:
        return json.loads((self.target / RECORD).read_text(encoding="utf-8"))

    def save_record(self, record: dict) -> None:
        (self.target / RECORD).write_text(json.dumps(record), encoding="utf-8")

    def make_outdated(self, text: str = "old factory text\n") -> None:
        """Pretend SKILL was copied from an older factory whose file said `text`."""
        self.adopt("--agent", "copilot", "--skills", "debugging")
        (self.target / SKILL).write_text(text, encoding="utf-8")
        record = self.record()
        record["files"][SKILL]["sha256"] = digest(text)
        self.save_record(record)

    def make_conflict(self) -> None:
        self.make_outdated()
        (self.target / SKILL).write_text("our edited text\n", encoding="utf-8")

    def read(self, relative: str) -> str:
        return (self.target / relative).read_text(encoding="utf-8")

    def make_guard_outdated(self) -> None:
        """Pretend the guard was copied from an older factory."""
        self.adopt("--agent", "claude-code", "--hooks")
        (self.target / GUARD).write_text("# old guard\n", encoding="utf-8")
        record = self.record()
        record["hooks"][GUARD]["sha256"] = digest("# old guard\n")
        self.save_record(record)

    def factory_guard(self) -> str:
        return (ROOT / "examples" / "hooks" / "guard.py").read_text(encoding="utf-8")

    def test_edited_guard_is_neither_updated_nor_dropped_from_the_record(self) -> None:
        self.adopt("--agent", "claude-code", "--hooks")
        (self.target / GUARD).write_text("# project rules\n", encoding="utf-8")
        self.make_outdated()

        result = self.update("--apply")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.read(GUARD), "# project rules\n")
        self.assertIn(GUARD, self.record()["hooks"])
        self.assertNotIn(GUARD, result.stdout)

    def test_outdated_guard_is_replaced_and_rolled_back(self) -> None:
        self.make_guard_outdated()
        settings = self.read(".claude/settings.json")
        record_before = self.record()
        check = self.run_script(CHECK)
        self.assertEqual(check.returncode, 1)
        self.assertIn(f"OUTDATED: {GUARD}", check.stdout)
        self.assertIn("-# old guard", self.update().stdout)
        self.assertEqual(self.read(GUARD), "# old guard\n")

        result = self.update("--apply")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"REPLACED: {GUARD}", result.stdout)
        self.assertIn("health_check.py", result.stdout)
        self.assertEqual(self.read(GUARD), self.factory_guard())
        self.assertEqual(self.read(".claude/settings.json"), settings)
        self.assertEqual(self.record()["hooks"][GUARD]["sha256"], digest(self.factory_guard()))
        self.assertNotIn(GUARD, self.record()["files"])
        self.assertEqual(self.run_script(CHECK).returncode, 0)

        rolled_back = self.update("--rollback", "--apply")

        self.assertEqual(rolled_back.returncode, 0, rolled_back.stderr)
        self.assertEqual(self.read(GUARD), "# old guard\n")
        self.assertEqual(self.record(), record_before)

    def test_guard_changed_on_both_sides_is_kept_even_with_replace_conflicts(self) -> None:
        self.make_guard_outdated()
        (self.target / GUARD).write_text("# our rules\n", encoding="utf-8")
        self.assertIn(f"CONFLICT: {GUARD}", self.run_script(CHECK).stdout)

        result = self.update("--apply", "--replace-conflicts")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("KEPT", result.stdout)
        self.assertIn(GUARD, result.stdout)
        self.assertEqual(self.read(GUARD), "# our rules\n")

        self.update("--keep-local", GUARD, "--apply")

        self.assertTrue(self.record()["hooks"][GUARD]["local"])
        self.assertEqual(self.run_script(CHECK).returncode, 0)

    def test_guard_copied_by_hand_is_compared_without_a_record(self) -> None:
        guard = self.target / GUARD
        guard.parent.mkdir(parents=True)
        guard.write_text("# old guard\n", encoding="utf-8")

        check = self.run_script(CHECK)

        self.assertEqual(check.returncode, 1)
        self.assertIn(f"DIFFERS: {GUARD}", check.stdout)
        self.update("--apply")
        self.assertEqual(self.read(GUARD), "# old guard\n")
        self.assertIsNone(self.record()["hooks"][GUARD]["sha256"])

        self.update("--rollback", "--apply")

        self.assertFalse((self.target / RECORD).exists())

    def test_guard_record_cannot_name_another_source(self) -> None:
        self.make_guard_outdated()
        record = self.record()
        record["hooks"][GUARD]["source"] = "../private.txt"
        self.save_record(record)

        result = self.update("--apply")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.read(GUARD), self.factory_guard())

        record["hooks"][GUARD] = "not an object"
        self.save_record(record)
        self.assertEqual(self.run_script(CHECK).returncode, 0)

    def install_copilot_hook(self) -> None:
        """Copy the Copilot hook by hand, then record it, as examples/hooks/README.md allows."""
        (self.target / COPILOT_GUARD).parent.mkdir(parents=True)
        for name in ("guard.py", "copilot-guard.json"):
            shutil.copy2(ROOT / "examples" / "hooks" / name, self.target / ".github" / "hooks" / name)
        result = self.update("--apply")
        self.assertEqual(result.returncode, 0, result.stderr)

    def make_copilot_hook_outdated(self) -> None:
        self.install_copilot_hook()
        record = self.record()
        for destination in (COPILOT_GUARD, COPILOT_CONFIG):
            (self.target / destination).write_text("old\n", encoding="utf-8")
            record["hooks"][destination]["sha256"] = digest("old\n")
        self.save_record(record)

    def test_copilot_hook_copied_by_hand_is_recorded(self) -> None:
        self.install_copilot_hook()

        self.assertEqual(set(self.record()["hooks"]), {COPILOT_GUARD, COPILOT_CONFIG})
        self.assertEqual(self.record()["files"], {})
        check = self.run_script(CHECK)
        self.assertEqual(check.returncode, 0, check.stdout)
        self.assertIn("2 up to date", check.stdout)

    def test_outdated_copilot_hook_is_replaced_and_rolled_back(self) -> None:
        self.make_copilot_hook_outdated()
        record_before = self.record()
        check = self.run_script(CHECK)
        self.assertEqual(check.returncode, 1)
        for destination in (COPILOT_GUARD, COPILOT_CONFIG):
            self.assertIn(f"OUTDATED: {destination}", check.stdout)

        result = self.update("--apply")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.read(COPILOT_GUARD), self.factory_guard())
        self.assertEqual(
            self.read(COPILOT_CONFIG), (ROOT / "examples" / "hooks" / "copilot-guard.json").read_text(encoding="utf-8")
        )
        self.assertNotIn("health_check.py", result.stdout, "Copilot's config is replaced too, so nothing is left to merge")
        self.assertEqual(self.run_script(CHECK).returncode, 0)

        rolled_back = self.update("--rollback", "--apply")

        self.assertEqual(rolled_back.returncode, 0, rolled_back.stderr)
        self.assertEqual(self.read(COPILOT_GUARD), "old\n")
        self.assertEqual(self.read(COPILOT_CONFIG), "old\n")
        self.assertEqual(self.record(), record_before)

    def test_edited_copilot_hook_is_kept_even_with_replace_conflicts(self) -> None:
        self.make_copilot_hook_outdated()
        for destination in (COPILOT_GUARD, COPILOT_CONFIG):
            (self.target / destination).write_text("ours\n", encoding="utf-8")

        result = self.update("--apply", "--replace-conflicts")

        self.assertEqual(result.returncode, 0, result.stderr)
        for destination in (COPILOT_GUARD, COPILOT_CONFIG):
            self.assertEqual(self.read(destination), "ours\n")
            kept = next(line for line in result.stdout.splitlines() if line.startswith("KEPT") and destination in line)
            self.assertIn("adopt.py --agent copilot --hooks --apply", kept)

    def test_updating_one_agents_guard_leaves_the_other_alone(self) -> None:
        self.make_copilot_hook_outdated()
        self.adopt("--agent", "claude-code", "--hooks")
        (self.target / GUARD).write_text("# our rules\n", encoding="utf-8")

        result = self.update("--apply")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.read(COPILOT_GUARD), self.factory_guard())
        self.assertEqual(self.read(GUARD), "# our rules\n")
        self.assertIn(GUARD, self.record()["hooks"])
        self.assertIn(".claude/settings.json", self.record()["hooks"])

    def test_copilot_hook_record_cannot_name_another_source(self) -> None:
        self.make_copilot_hook_outdated()
        record = self.record()
        record["hooks"][COPILOT_GUARD]["source"] = "../private.txt"
        self.save_record(record)

        self.update("--apply")

        self.assertEqual(self.read(COPILOT_GUARD), self.factory_guard())

    def test_preview_shows_diff_and_changes_nothing(self) -> None:
        self.make_outdated()

        result = self.update()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"WOULD REPLACE: {SKILL}", result.stdout)
        self.assertIn("-old factory text", result.stdout)
        self.assertIn("Dry run only", result.stdout)
        self.assertEqual(self.read(SKILL), "old factory text\n")
        self.assertFalse((self.target / BACKUPS).exists())

    def test_apply_replaces_outdated_file_backs_it_up_and_updates_record(self) -> None:
        self.make_outdated()

        result = self.update("--apply")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"REPLACED: {SKILL}", result.stdout)
        self.assertEqual(self.read(SKILL).replace("\r\n", "\n"), factory_text())
        backups = list((self.target / BACKUPS).iterdir())
        self.assertEqual(len(backups), 1)
        self.assertEqual((backups[0] / SKILL).read_text(encoding="utf-8"), "old factory text\n")
        self.assertEqual(self.record()["files"][SKILL]["sha256"], digest(factory_text()))
        self.assertEqual(self.run_script(CHECK).returncode, 0)

    def test_conflict_is_kept_unless_replacing_conflicts_is_asked_for(self) -> None:
        self.make_conflict()

        kept = self.update("--apply")

        self.assertEqual(kept.returncode, 0, kept.stderr)
        self.assertIn("KEPT (changed in both", kept.stdout)
        self.assertEqual(self.read(SKILL), "our edited text\n")

        replaced = self.update("--apply", "--replace-conflicts")

        self.assertEqual(replaced.returncode, 0, replaced.stderr)
        self.assertIn(f"REPLACED: {SKILL}", replaced.stdout)
        backup = next((self.target / BACKUPS).iterdir())
        self.assertEqual((backup / SKILL).read_text(encoding="utf-8"), "our edited text\n")

    def test_local_edit_is_left_alone(self) -> None:
        self.adopt("--agent", "copilot", "--skills", "debugging")
        with (self.target / SKILL).open("a", encoding="utf-8") as handle:
            handle.write("\nOur team rule.\n")

        result = self.update("--apply", "--replace-conflicts")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Nothing to update", result.stdout)
        self.assertTrue(self.read(SKILL).endswith("Our team rule.\n"))

    def test_rollback_restores_replaced_files_and_record(self) -> None:
        self.make_outdated()
        record_before = self.record()
        self.update("--apply")

        preview = self.update("--rollback")

        self.assertEqual(preview.returncode, 0, preview.stderr)
        self.assertIn(f"WOULD RESTORE: {SKILL}", preview.stdout)
        self.assertNotEqual(self.read(SKILL), "old factory text\n")

        result = self.update("--rollback", "--apply")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"RESTORED: {SKILL}", result.stdout)
        self.assertEqual(self.read(SKILL), "old factory text\n")
        self.assertEqual(self.record(), record_before)
        self.assertEqual(list((self.target / BACKUPS).iterdir()), [])

    def test_new_factory_file_is_added_and_rollback_removes_it(self) -> None:
        self.adopt("--agent", "copilot", "--skills", "debugging")
        record = self.record()
        entry = record["files"].pop(SKILL)
        record["files"][".agents/skills/debugging/OLD.md"] = {
            "source": ".agents/skills/debugging/OLD.md", "sha256": entry["sha256"],
        }
        self.save_record(record)
        (self.target / SKILL).unlink()

        added = self.update("--apply")

        self.assertEqual(added.returncode, 0, added.stderr)
        self.assertIn(f"ADDED: {SKILL}", added.stdout)
        self.assertTrue((self.target / SKILL).is_file())

        rolled_back = self.update("--rollback", "--apply")

        self.assertEqual(rolled_back.returncode, 0, rolled_back.stderr)
        self.assertIn(f"REMOVED: {SKILL}", rolled_back.stdout)
        self.assertFalse((self.target / SKILL).exists())

    def test_project_without_record_gets_recorded_and_differences_are_conflicts(self) -> None:
        self.adopt("--agent", "claude-code", "--instructions", "--skills", "debugging")
        (self.target / RECORD).unlink()
        with (self.target / "CLAUDE.md").open("a", encoding="utf-8") as handle:
            handle.write("\nLocal line.\n")

        result = self.update("--apply")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("KEPT (differs from the factory", result.stdout)
        self.assertIn("CLAUDE.md", result.stdout)
        files = self.record()["files"]
        self.assertIn(".claude/skills/debugging/SKILL.md", files)
        self.assertEqual(len(files["AGENTS.md"]["sha256"]), 64)
        self.assertIsNone(files["CLAUDE.md"]["sha256"])
        self.assertTrue(self.read("CLAUDE.md").endswith("Local line.\n"))

        check = self.run_script(CHECK)
        self.assertEqual(check.returncode, 1)
        self.assertIn("DIFFERS: CLAUDE.md", check.stdout)

        replaced = self.update("--apply", "--replace-conflicts")
        self.assertIn("REPLACED: CLAUDE.md", replaced.stdout)
        self.assertEqual(len(self.record()["files"]["CLAUDE.md"]["sha256"]), 64)
        self.assertEqual(self.run_script(CHECK).returncode, 0)

    def own_claude_md_without_record(self) -> None:
        """A project that never adopted CLAUDE.md, with its own CLAUDE.md at that path."""
        (self.target / "CLAUDE.md").write_text("# Our own Claude rules\n", encoding="utf-8")

    def test_keep_local_marks_a_project_file_so_it_no_longer_needs_action(self) -> None:
        self.own_claude_md_without_record()
        self.assertEqual(self.run_script(CHECK).returncode, 1)

        result = self.update("--keep-local", "CLAUDE.md", "--apply")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("MARKED LOCAL: CLAUDE.md", result.stdout)
        self.assertNotIn("KEPT", result.stdout)
        self.assertTrue(self.record()["files"]["CLAUDE.md"]["local"])
        self.assertEqual(self.read("CLAUDE.md"), "# Our own Claude rules\n")
        check = self.run_script(CHECK)
        self.assertEqual(check.returncode, 0, check.stdout)
        self.assertIn("LOCAL: CLAUDE.md", check.stdout)
        self.assertEqual(self.update("--apply").stdout.strip(), "Nothing to update.")

    def test_new_instruction_file_is_added_or_declined_with_keep_local(self) -> None:
        name = "templates/implementation-plan.md"
        self.adopt("--agent", "copilot", "--instructions")
        record = self.record()
        del record["files"][name]
        self.save_record(record)
        (self.target / name).unlink()

        declined = self.update("--keep-local", name, "--apply")

        self.assertEqual(declined.returncode, 0, declined.stderr)
        self.assertFalse((self.target / name).exists())
        self.assertEqual(self.run_script(CHECK).returncode, 0)

        self.update("--rollback", "--apply")
        added = self.update("--apply")

        self.assertIn(f"ADDED: {name}", added.stdout)
        self.assertTrue((self.target / name).is_file())
        self.assertEqual(self.run_script(CHECK).returncode, 0)

    def test_keep_local_preview_changes_nothing(self) -> None:
        self.own_claude_md_without_record()

        result = self.update("--keep-local", "CLAUDE.md")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("WOULD MARK LOCAL: CLAUDE.md", result.stdout)
        self.assertFalse((self.target / RECORD).exists())

    def test_local_file_is_never_replaced(self) -> None:
        self.make_conflict()
        self.update("--keep-local", SKILL, "--apply")

        result = self.update("--replace-conflicts", "--apply")

        self.assertNotIn("REPLACED", result.stdout)
        self.assertEqual(self.read(SKILL), "our edited text\n")
        self.assertEqual(self.run_script(CHECK).returncode, 0)

    def test_keep_local_of_an_unknown_path_is_an_error(self) -> None:
        self.own_claude_md_without_record()

        result = self.update("--keep-local", "src/app.py", "--apply")

        self.assertEqual(result.returncode, 2)
        self.assertIn("src/app.py", result.stderr)
        self.assertFalse((self.target / RECORD).exists())

    def test_rollback_undoes_keep_local(self) -> None:
        self.own_claude_md_without_record()
        self.update("--keep-local", "CLAUDE.md", "--apply")

        rolled_back = self.update("--rollback", "--apply")

        self.assertEqual(rolled_back.returncode, 0, rolled_back.stderr)
        self.assertFalse((self.target / RECORD).exists())
        self.assertEqual(self.read("CLAUDE.md"), "# Our own Claude rules\n")

    def test_keep_local_cannot_be_combined_with_rollback(self) -> None:
        result = self.update("--rollback", "--keep-local", "CLAUDE.md")

        self.assertEqual(result.returncode, 2)

    def test_record_source_outside_the_factory_copies_nothing(self) -> None:
        """A record from an untrusted repository must not make the update copy files from elsewhere."""
        outside = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, outside)
        (outside / "private.txt").write_text("PRIVATE\n", encoding="utf-8")
        (self.target / "notes.txt").write_text("harmless\n", encoding="utf-8")
        self.save_record({"files": {"notes.txt": {
            "source": (outside / "private.txt").as_posix(), "sha256": digest("harmless\n"),
        }}})

        for arguments in ((), ("--apply",)):
            with self.subTest(arguments=arguments):
                result = self.update(*arguments)

                self.assertEqual(result.returncode, 2, result.stdout)
                self.assertNotIn("PRIVATE", result.stdout)
                self.assertEqual(self.read("notes.txt"), "harmless\n")
        self.assertFalse((self.target / BACKUPS).exists())

    def test_agents_md_adopted_before_it_moved_is_replaced_with_the_project_version(self) -> None:
        self.adopt("--agent", "claude-code", "--instructions")
        old_text = (ROOT / "AGENTS.md").read_bytes().replace(b"\r\n", b"\n").decode("utf-8")
        (self.target / "AGENTS.md").write_text(old_text, encoding="utf-8")
        record = self.record()
        record["files"]["AGENTS.md"] = {"source": "AGENTS.md", "sha256": digest(old_text)}
        self.save_record(record)

        result = self.update("--apply")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("REPLACED: AGENTS.md", result.stdout)
        self.assertNotIn("GETTING-STARTED", self.read("AGENTS.md"))
        self.assertEqual(self.record()["files"]["AGENTS.md"]["source"], "instructions/AGENTS.md")
        self.assertEqual(self.run_script(CHECK).returncode, 0)

    def test_interrupted_update_can_be_rolled_back(self) -> None:
        """An update that fails partway must leave a backup that --rollback can use."""
        self.adopt("--agent", "copilot", "--skills", "api-design", "debugging")
        first = ".agents/skills/api-design/SKILL.md"  # replaced before SKILL, which cannot be written
        record = self.record()
        for relative in (first, SKILL):
            (self.target / relative).write_text("old factory text\n", encoding="utf-8")
            record["files"][relative]["sha256"] = digest("old factory text\n")
        self.save_record(record)
        locked = self.target / SKILL
        locked.chmod(stat.S_IREAD)
        self.addCleanup(locked.chmod, stat.S_IREAD | stat.S_IWRITE)

        failed = self.update("--apply")

        self.assertEqual(failed.returncode, 1, failed.stderr)
        self.assertIn("--rollback --apply", failed.stderr)
        self.assertNotIn("Traceback", failed.stderr)
        self.assertNotEqual(self.read(first), "old factory text\n")

        rolled_back = self.update("--rollback", "--apply")

        self.assertEqual(rolled_back.returncode, 0, rolled_back.stderr)
        self.assertEqual(self.read(first), "old factory text\n")
        self.assertEqual(self.read(SKILL), "old factory text\n")
        self.assertEqual(self.record(), record)
        self.assertEqual(list((self.target / BACKUPS).iterdir()), [])

    def snapshot(self) -> dict[str, bytes | None]:
        """Every file in the project with its content, and every folder."""
        return {
            path.relative_to(self.target).as_posix(): path.read_bytes() if path.is_file() else None
            for path in self.target.rglob("*")
        }

    def update_with_failing_record_write(self, *arguments: str) -> tuple[int, str]:
        """Run the update in this process, with a disk that is full when the record is written."""
        sys.path.insert(0, str(ROOT / "scripts"))
        self.addCleanup(sys.path.remove, str(ROOT / "scripts"))
        import update_adopted

        # main() sets how the output handles characters that the console cannot print.
        output, errors = io.TextIOWrapper(io.BytesIO(), encoding="utf-8"), io.StringIO()
        with (
            mock.patch("os.replace", side_effect=OSError("disk full")),
            contextlib.redirect_stdout(output),
            contextlib.redirect_stderr(errors),
        ):
            code = update_adopted.main([str(self.target), *arguments])
        return code, errors.getvalue()

    def assert_refused_without_changes(self, before: dict[str, bytes | None], *arguments: str) -> None:
        result = self.update(*arguments)

        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn(RECORD, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        for claim in ("REPLACED", "RESTORED"):
            self.assertNotIn(claim, result.stdout)
        self.assertEqual(self.snapshot(), before)

    def test_update_stops_before_changes_if_the_record_cannot_be_written(self) -> None:
        self.make_outdated()
        (self.target / f"{RECORD}.tmp").mkdir()

        self.assert_refused_without_changes(self.snapshot(), "--apply")

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root can write a read-only file")
    def test_update_stops_before_changes_if_the_record_is_read_only(self) -> None:
        self.make_outdated()
        record = self.target / RECORD
        record.chmod(stat.S_IREAD)
        self.addCleanup(record.chmod, stat.S_IREAD | stat.S_IWRITE)

        self.assert_refused_without_changes(self.snapshot(), "--apply")

    def test_rollback_stops_before_changes_if_the_record_cannot_be_written(self) -> None:
        self.make_outdated()
        self.assertEqual(self.update("--apply").returncode, 0)
        (self.target / f"{RECORD}.tmp").mkdir()

        self.assert_refused_without_changes(self.snapshot(), "--rollback", "--apply")

    def test_update_that_cannot_write_the_record_can_be_rolled_back(self) -> None:
        self.make_outdated()
        before = self.record()

        code, errors = self.update_with_failing_record_write("--apply")

        self.assertEqual(code, 1)
        self.assertIn("disk full", errors)
        self.assertIn("--rollback --apply", errors)

        rolled_back = self.update("--rollback", "--apply")

        self.assertEqual(rolled_back.returncode, 0, rolled_back.stderr)
        self.assertEqual(self.read(SKILL), "old factory text\n")
        self.assertEqual(self.record(), before)

    def test_rollback_that_cannot_write_the_record_can_be_run_again(self) -> None:
        self.make_outdated()
        before = self.record()
        self.assertEqual(self.update("--apply").returncode, 0)

        code, errors = self.update_with_failing_record_write("--rollback", "--apply")

        self.assertEqual(code, 1)
        self.assertIn("disk full", errors)
        self.assertIn("run the same command again", errors)

        again = self.update("--rollback", "--apply")

        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertEqual(self.read(SKILL), "old factory text\n")
        self.assertEqual(self.record(), before)
        self.assertEqual(list((self.target / BACKUPS).iterdir()), [])
        self.assertNotIn("EDITED", self.run_script(CHECK).stdout)

    def test_rollback_saves_a_file_changed_since_the_update(self) -> None:
        self.make_outdated()
        self.update("--apply")
        (self.target / SKILL).write_text("our later edit\n", encoding="utf-8")

        preview = self.update("--rollback")

        self.assertIn(f"WOULD SAVE (changed since the update): {SKILL}", preview.stdout)
        self.assertEqual(self.read(SKILL), "our later edit\n")

        result = self.update("--rollback", "--apply")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"SAVED (changed since the update): {SKILL}", result.stdout)
        self.assertEqual(self.read(SKILL), "old factory text\n")
        saved = list((self.target / BACKUPS).iterdir())
        self.assertEqual(len(saved), 1)
        self.assertEqual((saved[0] / SKILL).read_text(encoding="utf-8"), "our later edit\n")
        # The saved copies are not a backup that a second rollback would use.
        self.assertIn("no backup", self.update("--rollback").stderr)

    def test_rollback_saves_an_added_file_changed_since_the_update(self) -> None:
        self.adopt("--agent", "copilot", "--skills", "debugging")
        record = self.record()
        entry = record["files"].pop(SKILL)
        record["files"][".agents/skills/debugging/OLD.md"] = {
            "source": ".agents/skills/debugging/OLD.md", "sha256": entry["sha256"],
        }
        self.save_record(record)
        (self.target / SKILL).unlink()
        self.update("--apply")
        (self.target / SKILL).write_text("our later edit\n", encoding="utf-8")

        result = self.update("--rollback", "--apply")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.target / SKILL).exists())
        saved = next((self.target / BACKUPS).iterdir())
        self.assertEqual((saved / SKILL).read_text(encoding="utf-8"), "our later edit\n")

    def test_rollback_keeps_the_record_of_files_adopted_since_the_update(self) -> None:
        self.make_outdated()
        entry_before = self.record()["files"][SKILL]
        self.update("--apply")
        self.adopt("--agent", "copilot", "--skills", "api-design")
        self.adopt("--agent", "claude-code", "--hooks")

        result = self.update("--rollback", "--apply")

        self.assertEqual(result.returncode, 0, result.stderr)
        record = self.record()
        self.assertEqual(record["files"][SKILL], entry_before)
        self.assertIn(".agents/skills/api-design/SKILL.md", record["files"])
        self.assertIn(".claude/hooks/guard.py", record["hooks"])

    def test_rollback_keeps_later_adoptions_when_there_was_no_record_before(self) -> None:
        self.own_claude_md_without_record()
        self.update("--keep-local", "CLAUDE.md", "--apply")
        self.adopt("--agent", "copilot", "--skills", "api-design")

        result = self.update("--rollback", "--apply")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(list(self.record()["files"]), [".agents/skills/api-design/SKILL.md"])

    def test_damaged_backup_info_is_an_error(self) -> None:
        self.make_outdated()
        self.update("--apply")
        backup = next((self.target / BACKUPS).iterdir())
        (backup / "backup.json").write_text("{broken", encoding="utf-8")

        result = self.update("--rollback", "--apply")

        self.assertEqual(result.returncode, 2)
        self.assertIn("cannot read backup.json", result.stderr)

    def test_rollback_without_backup_is_an_error(self) -> None:
        result = self.update("--rollback")

        self.assertEqual(result.returncode, 2)
        self.assertIn("no backup", result.stderr)

    def test_factory_directory_cannot_be_a_target(self) -> None:
        result = subprocess.run(
            [sys.executable, str(UPDATE), str(ROOT)], capture_output=True, text=True, check=False
        )

        self.assertEqual(result.returncode, 2)
        self.assertIn("Agent Factory directory", result.stderr)


if __name__ == "__main__":
    unittest.main()
