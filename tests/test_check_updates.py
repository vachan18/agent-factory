from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ADOPT = ROOT / "scripts" / "adopt.py"
CHECK = ROOT / "scripts" / "check_updates.py"
SKILL = ".agents/skills/debugging/SKILL.md"
RECORD = ".agent-factory.json"


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class CheckUpdatesCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.target = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.target)

    def adopt(self, *arguments: str) -> None:
        result = subprocess.run(
            [sys.executable, str(ADOPT), str(self.target), *arguments, "--apply"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def check(self) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(CHECK), str(self.target)],
            capture_output=True, text=True, check=False,
        )

    def record(self) -> dict:
        return json.loads((self.target / RECORD).read_text(encoding="utf-8"))

    def save_record(self, record: dict) -> None:
        (self.target / RECORD).write_text(json.dumps(record), encoding="utf-8")

    def pretend_adopted_older_version(self, relative: str, old_text: str) -> None:
        """Make the record say the copy came from an older factory file with old_text."""
        record = self.record()
        record["files"][relative]["sha256"] = digest(old_text)
        self.save_record(record)

    def test_fresh_adoption_is_up_to_date(self) -> None:
        self.adopt("--agent", "copilot", "--skills", "debugging")

        result = self.check()

        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("1 up to date", result.stdout)

    def test_untouched_copy_of_changed_factory_file_is_outdated(self) -> None:
        self.adopt("--agent", "copilot", "--skills", "debugging")
        (self.target / SKILL).write_text("old factory text\n", encoding="utf-8")
        self.pretend_adopted_older_version(SKILL, "old factory text\n")

        result = self.check()

        self.assertEqual(result.returncode, 1)
        self.assertIn(f"OUTDATED: {SKILL}", result.stdout)

    def test_local_edit_of_unchanged_factory_file_is_only_reported(self) -> None:
        self.adopt("--agent", "copilot", "--skills", "debugging")
        with (self.target / SKILL).open("a", encoding="utf-8") as handle:
            handle.write("\nOur team rule.\n")

        result = self.check()

        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn(f"EDITED: {SKILL}", result.stdout)

    def test_change_on_both_sides_is_a_conflict(self) -> None:
        self.adopt("--agent", "copilot", "--skills", "debugging")
        (self.target / SKILL).write_text("our edited text\n", encoding="utf-8")
        self.pretend_adopted_older_version(SKILL, "old factory text\n")

        result = self.check()

        self.assertEqual(result.returncode, 1)
        self.assertIn(f"CONFLICT: {SKILL}", result.stdout)

    def test_line_ending_changes_are_not_edits(self) -> None:
        self.adopt("--agent", "copilot", "--skills", "debugging")
        path = self.target / SKILL
        path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))

        result = self.check()

        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertNotIn("EDITED", result.stdout)

    def test_deleted_copy_and_removed_factory_file_are_reported(self) -> None:
        self.adopt("--agent", "copilot", "--instructions", "--skills", "debugging")
        (self.target / "AGENTS.md").unlink()
        record = self.record()
        record["files"][SKILL]["source"] = ".agents/skills/debugging/RETIRED.md"
        self.save_record(record)

        result = self.check()

        self.assertEqual(result.returncode, 1)
        self.assertIn("MISSING: AGENTS.md", result.stdout)
        self.assertIn(f"REMOVED FROM FACTORY: {SKILL}", result.stdout)

    def test_new_file_in_an_adopted_skill_is_reported(self) -> None:
        self.adopt("--agent", "copilot", "--skills", "debugging")
        record = self.record()
        entry = record["files"].pop(SKILL)
        record["files"][".agents/skills/debugging/OLD.md"] = {
            "source": ".agents/skills/debugging/OLD.md",
            "sha256": entry["sha256"],
        }
        self.save_record(record)
        (self.target / SKILL).unlink()

        result = self.check()

        self.assertEqual(result.returncode, 1)
        self.assertIn(f"NEW IN FACTORY: {SKILL}", result.stdout)

    def forget(self, relative: str) -> None:
        """Make the project look as if it was set up before the factory had this file."""
        record = self.record()
        del record["files"][relative]
        self.save_record(record)
        (self.target / relative).unlink()

    def test_new_file_in_the_instruction_bundle_is_reported(self) -> None:
        self.adopt("--agent", "copilot", "--instructions")
        self.forget("templates/implementation-plan.md")

        result = self.check()

        self.assertEqual(result.returncode, 1)
        self.assertIn("NEW IN FACTORY: templates/implementation-plan.md", result.stdout)

    def test_new_instruction_file_does_not_hide_a_file_the_project_has(self) -> None:
        self.adopt("--agent", "copilot", "--instructions")
        self.forget("templates/implementation-plan.md")
        (self.target / "templates/implementation-plan.md").write_text("ours\n", encoding="utf-8")

        self.assertEqual(self.check().returncode, 0)

    def test_instruction_bundle_is_not_offered_to_a_project_that_did_not_adopt_it(self) -> None:
        (self.target / "AGENTS.md").write_text("our rules\n", encoding="utf-8")
        self.adopt("--agent", "copilot", "--skills", "debugging")
        record = self.record()
        record["files"]["AGENTS.md"] = {"source": "instructions/AGENTS.md", "sha256": None, "local": True}
        self.save_record(record)

        result = self.check()

        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertNotIn("NEW IN FACTORY", result.stdout)

    def test_project_without_record_compares_known_paths(self) -> None:
        self.adopt("--agent", "claude-code", "--instructions", "--skills", "debugging")
        (self.target / RECORD).unlink()
        with (self.target / "CLAUDE.md").open("a", encoding="utf-8") as handle:
            handle.write("\nLocal line.\n")

        result = self.check()

        self.assertEqual(result.returncode, 1)
        self.assertIn("No .agent-factory.json", result.stdout)
        self.assertIn("DIFFERS: CLAUDE.md", result.stdout)
        self.assertNotIn("DIFFERS: AGENTS.md", result.stdout)
        self.assertNotIn(".claude/skills/debugging/SKILL.md", result.stdout.replace("up to date", ""))

    def test_project_with_nothing_adopted_reports_nothing_to_check(self) -> None:
        result = self.check()

        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("Nothing to check", result.stdout)

    def test_file_marked_local_is_not_compared(self) -> None:
        self.adopt("--agent", "copilot", "--skills", "debugging")
        (self.target / SKILL).write_text("our own text\n", encoding="utf-8")
        record = self.record()
        record["files"][SKILL] = {"source": SKILL, "sha256": None, "local": True}
        self.save_record(record)

        result = self.check()

        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn(f"LOCAL: {SKILL}", result.stdout)
        self.assertIn("1 local", result.stdout)

    def test_differs_explains_how_to_mark_a_file_local(self) -> None:
        (self.target / "CLAUDE.md").write_text("# Our own rules\n", encoding="utf-8")

        result = self.check()

        self.assertEqual(result.returncode, 1)
        self.assertIn("--keep-local", result.stdout)

    def test_unreadable_record_is_an_error(self) -> None:
        (self.target / RECORD).write_text("{not json", encoding="utf-8")

        result = self.check()

        self.assertEqual(result.returncode, 2)
        self.assertIn(RECORD, result.stderr)

    def test_record_source_outside_the_factory_is_an_error(self) -> None:
        outside = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, outside)
        (outside / "private.txt").write_text("PRIVATE\n", encoding="utf-8")
        (self.target / "notes.txt").write_text("harmless\n", encoding="utf-8")
        sources = (
            (outside / "private.txt").as_posix(),
            "../private.txt",
            ".agents/skills/../../private.txt",
            ".agents\\skills\\debugging\\..\\..\\..\\private.txt",
            "README.md",
        )
        for source in sources:
            with self.subTest(source=source):
                self.save_record({"files": {"notes.txt": {"source": source, "sha256": digest("harmless\n")}}})

                result = self.check()

                self.assertEqual(result.returncode, 2, result.stdout)
                self.assertIn("not an Agent Factory skill or instruction file", result.stderr)
                self.assertNotIn("OUTDATED", result.stdout)

    def test_record_destination_outside_the_project_is_an_error(self) -> None:
        self.save_record({"files": {"../notes.txt": {"source": SKILL, "sha256": digest("x")}}})

        result = self.check()

        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn("../notes.txt", result.stderr)

    def test_agents_md_adopted_before_it_moved_is_outdated(self) -> None:
        """Before 0.5.0, adopt.py copied the factory's own AGENTS.md, recorded with source AGENTS.md."""
        self.adopt("--agent", "claude-code", "--instructions")
        old_text = (ROOT / "AGENTS.md").read_bytes().replace(b"\r\n", b"\n").decode("utf-8")
        (self.target / "AGENTS.md").write_text(old_text, encoding="utf-8")
        record = self.record()
        record["files"]["AGENTS.md"] = {"source": "AGENTS.md", "sha256": digest(old_text)}
        self.save_record(record)

        result = self.check()

        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("OUTDATED: AGENTS.md", result.stdout)


if __name__ == "__main__":
    unittest.main()
