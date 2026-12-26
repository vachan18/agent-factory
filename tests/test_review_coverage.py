"""Which code a security review has read, and what the next one has to read."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import review_coverage  # noqa: E402
import test_security_scan  # noqa: E402
del sys.path[:2]

CHANGED, NEVER, FINDING, MODEL, GONE, SAME = "Changed", "Never reviewed", "Had a finding", "The threat model changed", "Deleted", "Not changed"


class CoverageTests(test_security_scan.ScanTest):
    def setUp(self) -> None:
        super().setUp()
        self.record_file = self.project / "security-report" / "reviewed.json"
        self.commit({"routes/orders.py": "orders\n", "routes/users.py": "users\n", "auth.py": "auth\n"})

    def commit(self, files: dict[str, str]) -> str:
        """As a person does it, so without the files that Git ignores."""
        self.write(files)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x")
        return self.git("rev-parse", "HEAD")

    def run_it(self, *arguments: str, project: Path | None = None) -> int:
        self.said = io.StringIO()
        with contextlib.redirect_stdout(self.said):
            return review_coverage.main([arguments[0], str(project or self.project), *arguments[1:]])

    def record(self, *read: str, found: tuple[str, ...] = (), commit: str = "", project: Path | None = None) -> int:
        data = {"commit": commit or self.git("rev-parse", "HEAD"), "read": list(read), "findings": [{"title": "SECRET TITLE", "path": [{"file": name, "line": 1, "code": "x"}]} for name in found]}
        return self.run_it("record", "--findings", self.write_findings(data), project=project)

    def write_findings(self, data: dict) -> str:
        path = self.root / "findings.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return str(path)

    def status(self, project: Path | None = None) -> dict[str, list[str]]:
        """The lines under each heading."""
        self.assertEqual(self.run_it("status", project=project), 0, self.said.getvalue())
        parts: dict[str, list[str]] = {}
        heading = ""
        for line in self.said.getvalue().splitlines():
            if line.startswith("- "):
                parts[heading].append(line[2:])
            elif line.endswith(":"):
                heading = next((name for name in (CHANGED, NEVER, FINDING, MODEL, GONE, SAME) if line.startswith(name)), line)
                parts[heading] = []
        return parts

    def test_with_no_record_everything_is_to_be_read(self) -> None:
        self.assertEqual(self.status(), {NEVER: ["app.py", "auth.py", "routes/ (2 files)"]})

    def test_the_record_is_not_written_through_a_link(self) -> None:
        outside = self.root / "outside"
        outside.write_text("mine\n")
        self.record_file.parent.mkdir()
        try:
            (self.record_file.parent / ".gitignore").symlink_to(outside)
        except OSError:
            self.skipTest("links need a permission on this computer")
        self.assertEqual(self.record("auth.py"), 2)
        self.assertIn("is a link", self.said.getvalue())
        self.assertEqual(outside.read_text(), "mine\n")
        self.assertFalse(self.record_file.exists())

    def test_only_what_changed_is_to_be_read_again(self) -> None:
        self.assertEqual(self.record("routes/", "app.py", "auth.py"), 0)
        self.assertEqual(self.status(), {SAME: ["app.py", "auth.py", "routes/ (2 files)"]})
        self.git("mv", "auth.py", "login.py")
        self.git("rm", "-q", "app.py")
        self.commit({"routes/orders.py": "other\n", "routes/new.py": "new\n"})
        self.assertEqual(self.status(), {CHANGED: ["routes/orders.py"], NEVER: ["login.py", "routes/new.py"], GONE: ["app.py", "auth.py"], SAME: ["routes/users.py"]})

    def test_work_that_is_not_committed(self) -> None:
        self.record("routes/", "auth.py")
        self.write({"auth.py": "changed\n", "extra.py": "new\n", "app.py": "changed\n"})
        (self.project / "routes" / "users.py").unlink()
        self.assertEqual(self.status(), {CHANGED: ["auth.py"], NEVER: ["app.py", "extra.py"], GONE: ["routes/users.py"], SAME: ["routes/orders.py"]})
        # The commit does not hold what the agent read.
        self.assertEqual(self.record("app.py", "extra.py"), 0)
        self.assertIn("app.py", self.said.getvalue())
        self.assertEqual(self.status()[NEVER], ["app.py", "extra.py"])

    def test_what_was_read_must_be_named(self) -> None:
        self.assertEqual(self.record(".", "./", "", "/", "..", "rout", "nothing.py", "routes/ and more", "auth.py"), 0)
        self.assertIn("nothing.py", self.said.getvalue())
        self.assertEqual(self.status(), {NEVER: ["app.py", "routes/ (2 files)"], SAME: ["auth.py"]})
        self.record("./routes", "app.py")
        self.assertEqual(self.status(), {SAME: ["app.py", "auth.py", "routes/ (2 files)"]})

    def test_a_file_with_a_finding_is_read_again_until_nothing_is_found(self) -> None:
        self.record("routes/", "app.py", "auth.py")
        self.record("routes/", found=("routes/orders.py", "auth.py"))
        self.assertEqual(self.status(), {FINDING: ["auth.py", "routes/orders.py"], SAME: ["app.py", "routes/users.py"]})
        self.record("app.py")
        self.assertEqual(self.status()[FINDING], ["auth.py", "routes/orders.py"])
        self.record("auth.py", "routes/orders.py")
        self.assertNotIn(FINDING, self.status())
        self.assertNotIn("SECRET", self.record_file.read_text(encoding="utf-8"))

    def test_a_review_of_an_older_commit(self) -> None:
        old = self.git("rev-parse", "HEAD")
        self.commit({"auth.py": "changed\n"})
        self.record("auth.py", "app.py", commit=old)
        self.assertEqual(self.status(), {CHANGED: ["auth.py"], NEVER: ["routes/ (2 files)"], SAME: ["app.py"]})

    def test_a_changed_threat_model_makes_everything_old(self) -> None:
        for name, change in (("new", "one\n"), ("changed", "two\n"), ("not committed", "three\n"), ("deleted", None)):
            with self.subTest(name):
                self.record("auth.py", "app.py")
                if change is None:
                    self.git("rm", "-q", "-f", "docs/security-threat-model.md")
                    self.git("commit", "-q", "-m", "x")
                elif name == "not committed":
                    self.write({"docs/security-threat-model.md": change})
                else:
                    self.commit({"docs/security-threat-model.md": change})
                self.assertEqual(self.status()[MODEL], ["app.py", "auth.py"])
        # A review of one part must not make the others look current.
        self.record("app.py")
        self.assertEqual((self.status()[MODEL], self.status()[SAME]), (["auth.py"], ["app.py"]))

    def test_what_cannot_be_read_changes_nothing(self) -> None:
        self.record("auth.py")
        before = self.record_file.read_bytes()
        self.assertEqual(self.record("app.py", commit="0" * 40), 2)
        for commit in ("--output=x", "HEAD", "HEAD\0x", "\ud800", "", self.git("rev-parse", "HEAD") + "\nx"):
            with self.subTest(commit=commit):
                self.assertEqual(self.record("app.py", commit=commit) if commit else self.run_it("record", "--findings", self.write_findings({"commit": "", "read": [], "findings": []})), 2)
                self.assertIn("commit", self.said.getvalue())
        path = self.root / "findings.json"
        good = {"commit": self.git("rev-parse", "HEAD"), "read": ["app.py"], "findings": []}
        for text in ("{", "[]", "[" * 100_000, *(json.dumps({**good, **wrong}) for wrong in ({"commit": 1}, {"read": "app.py"}, {"read": [1]}, {"findings": {}}, {"findings": [1]}, {"findings": [{"path": [{"file": 1}]}]}))):
            with self.subTest(text[:60]):
                path.write_text(text, encoding="utf-8")
                self.assertEqual(self.run_it("record", "--findings", str(path)), 2)
        self.assertEqual(self.run_it("record", "--findings", str(self.root / "none.json")), 2)
        self.assertEqual(self.record_file.read_bytes(), before)

    def test_a_damaged_record_is_not_used(self) -> None:
        self.record("auth.py")
        good = json.loads(self.record_file.read_text(encoding="utf-8"))["auth.py"]
        for text in ("{", "[]", "[" * 100_000, '{"auth.py": 1}', json.dumps({"auth.py": {**good, "finding": "no"}}), json.dumps({"auth.py": {"content": good["content"]}}), json.dumps({"auth.py": {**good, "date": "yesterday"}})):
            with self.subTest(text[:60]):
                self.record_file.write_text(text, encoding="utf-8")
                self.assertEqual((self.run_it("status"), self.record("app.py")), (2, 2))
                self.assertIn("Delete", self.said.getvalue())
                self.assertEqual(self.record_file.read_text(encoding="utf-8"), text)

    def test_a_record_that_came_with_the_project_is_not_used(self) -> None:
        self.record("auth.py")
        self.git("add", "-f", "security-report/reviewed.json")
        self.assertEqual(self.run_it("status"), 2)
        self.assertIn("in Git", self.said.getvalue())

    def test_names(self) -> None:
        names = ("a folder/with space.py", "caf\u00e9/\u65e5\u672c.py")
        self.commit(dict.fromkeys(names, "x\n"))
        self.record(*names)
        self.assertEqual(self.status()[SAME], sorted(names))

    def test_a_name_cannot_write_a_line_of_its_own(self) -> None:
        files = {"a.py\n- fake.py": "1"}
        with unittest.mock.patch.object(review_coverage, "files_of", return_value=files), unittest.mock.patch.object(review_coverage, "is_text", return_value=True):
            self.assertEqual(self.status()[NEVER], ["a.py - fake.py"])

    def test_a_secret_is_not_shown(self) -> None:
        token = "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8"
        self.assertEqual(self.record(token, "x" * 100_000), 0)
        self.assertNotIn(token, self.said.getvalue())
        self.assertLess(len(self.said.getvalue()), 2_000)
        self.assertEqual(self.record("app.py", commit=token), 2)
        self.assertNotIn(token, self.said.getvalue())
        self.record("auth.py")
        entry = json.loads(self.record_file.read_text(encoding="utf-8"))["auth.py"]
        for date in (token, f"\x1b]0;x\x07{token}"):
            with self.subTest(date=date):
                self.record_file.write_text(json.dumps({"auth.py": {**entry, "date": date}}), encoding="utf-8")
                self.assertEqual(self.run_it("status"), 2)
                self.assertNotIn(token, self.said.getvalue())

    def test_a_folder_of_a_repository(self) -> None:
        folder = self.project / "routes"
        self.record("orders.py", project=folder)
        self.assertEqual(self.status(folder), {NEVER: ["users.py"], SAME: ["orders.py"]})

    def test_files_that_are_not_text_are_counted(self) -> None:
        (self.project / "logo.png").write_bytes(b"\x89PNG\0\0")
        self.commit({})
        self.assertEqual(self.status(), {NEVER: ["app.py", "auth.py", "routes/ (2 files)"]})
        self.assertIn("1 file that is not text", self.said.getvalue())

    def test_the_record_stays_private_and_the_scan_leaves_it_alone(self) -> None:
        self.record("auth.py")
        before = self.record_file.read_bytes()
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.report = self.project / "security-report"
        self.assertEqual(self.scan(), 0)
        self.assertEqual(self.record_file.read_bytes(), before)

    def test_outside_a_repository(self) -> None:
        self.assertEqual(self.run_it("status", project=self.temp), 2)




if __name__ == "__main__":
    unittest.main()
