from __future__ import annotations

import datetime
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
NEW_ADR = ROOT / "scripts" / "new_adr.py"


class NewAdrCliTests(unittest.TestCase):
    def run_new_adr(self, target: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(NEW_ADR), str(target), *arguments],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_default_is_dry_run(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            result = self.run_new_adr(target, "Use PostgreSQL")

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("WOULD CREATE: docs/adr/0001-use-postgresql.md", result.stdout)
            self.assertFalse((target / "docs").exists())

    def test_apply_creates_first_adr_from_factory_template(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            result = self.run_new_adr(target, "Use PostgreSQL", "--apply")

            self.assertEqual(result.returncode, 0, result.stderr)
            text = (target / "docs" / "adr" / "0001-use-postgresql.md").read_text(encoding="utf-8")
            self.assertTrue(text.startswith("# ADR-0001: Use PostgreSQL\n"))
            self.assertIn("> Status: Proposed  \n", text)
            self.assertIn(f"> Date: {datetime.date.today().isoformat()}  \n", text)
            self.assertIn("## Decision drivers", text)

    def test_number_follows_highest_existing_adr(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            adr_dir = target / "docs" / "adr"
            adr_dir.mkdir(parents=True)
            (adr_dir / "0001-first.md").write_text("x", encoding="utf-8")
            (adr_dir / "0007-seventh.md").write_text("x", encoding="utf-8")
            (adr_dir / "template.md").write_text("x", encoding="utf-8")
            (adr_dir / "notes.md").write_text("x", encoding="utf-8")

            result = self.run_new_adr(target, "Cache: Redis or none?", "--apply")

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((adr_dir / "0008-cache-redis-or-none.md").is_file())

    def test_project_template_is_used_when_present(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            adr_dir = target / "docs" / "adr"
            adr_dir.mkdir(parents=True)
            (adr_dir / "template.md").write_text(
                "# ADR-[number]: [short decision title]\n\nOur own section.\n", encoding="utf-8"
            )

            result = self.run_new_adr(target, "Pick a queue", "--apply")

            self.assertEqual(result.returncode, 0, result.stderr)
            text = (adr_dir / "0001-pick-a-queue.md").read_text(encoding="utf-8")
            self.assertEqual(text, "# ADR-0001: Pick a queue\n\nOur own section.\n")

    def test_title_without_letters_or_digits_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            result = self.run_new_adr(Path(temporary), "?!", "--apply")

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("title", result.stderr)

    def test_factory_directory_cannot_be_a_target(self) -> None:
        result = self.run_new_adr(ROOT, "Anything")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Agent Factory directory", result.stderr)

    @unittest.skipIf(sys.platform == "win32", "creating symlinks needs extra rights on Windows")
    def test_symlinked_adr_directory_cannot_escape_target(self) -> None:
        with tempfile.TemporaryDirectory() as temporary, tempfile.TemporaryDirectory() as outside:
            target = Path(temporary)
            (target / "docs").mkdir()
            (target / "docs" / "adr").symlink_to(outside, target_is_directory=True)

            result = self.run_new_adr(target, "Escape", "--apply")

            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(list(Path(outside).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
