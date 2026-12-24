"""The examples in security/policies/, and the map in security/README.md."""

from __future__ import annotations

import datetime
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SECURITY = ROOT / "security"
sys.path.insert(0, str(ROOT / "scripts"))
import security_scan  # noqa: E402

sys.path.pop(0)


class PolicyTests(unittest.TestCase):
    def read(self, until: str) -> tuple[dict[str, dict[str, str]], list[str]]:
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, True)
        entries = json.loads((SECURITY / "policies" / "accepted.json").read_text(encoding="utf-8"))
        for entry in entries:
            entry["until"] = until or entry["until"]
        (folder / ".security").mkdir()
        (folder / security_scan.ACCEPTED).write_text(json.dumps(entries), encoding="utf-8")
        return security_scan.read_accepted(folder)

    def test_the_example_is_accepted_with_a_date(self) -> None:
        accepted, problems = self.read((datetime.date.today() + datetime.timedelta(90)).isoformat())
        self.assertEqual((len(accepted), problems), (1, []))

    def test_the_example_accepts_nothing_until_it_is_filled_in(self) -> None:
        accepted, problems = self.read("")
        self.assertEqual((accepted, len(problems)), ({}, 1))

    def test_an_owner_is_asked_about_every_file_that_can_hide_a_finding(self) -> None:
        text = (SECURITY / "policies" / "CODEOWNERS").read_text(encoding="utf-8")
        paths = {line.split()[0].strip("/") for line in text.splitlines() if line.strip() and not line.startswith("#")}
        self.assertLessEqual({".security", ".github", *security_scan.FROM_BASE}, paths)

    def test_the_map_links_to_every_folder(self) -> None:
        text = (SECURITY / "README.md").read_text(encoding="utf-8")
        for folder in (path for path in SECURITY.iterdir() if path.is_dir()):
            self.assertIn(f"]({folder.name}/", text)


if __name__ == "__main__":
    unittest.main()
