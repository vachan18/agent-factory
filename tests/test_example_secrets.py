"""The examples in security/secrets/, and this repository's own secret scan."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "security" / "secrets"
HOOK = EXAMPLES / "pre-commit"
WORKFLOWS = (EXAMPLES / "secret-scan.yml", ROOT / ".github" / "workflows" / "secret-scan.yml")
# Put together here, so that no scanner takes this file for one with a real token in it.
FAKE_TOKEN = "gh" + "p_" + "8fK2mQ9xLw" + "7vRt3ZpYn5" + "BdHc6JsUa1" + "EgXo4T"


class WorkflowTests(unittest.TestCase):
    def test_the_scan_is_pinned_read_only_and_hides_what_it_finds(self) -> None:
        for path in WORKFLOWS:
            with self.subTest(workflow=path):
                text = path.read_text(encoding="utf-8")
                self.assertTrue(re.findall(r"uses: (\S+)", text))
                for action in re.findall(r"uses: (\S+)", text):
                    self.assertRegex(action, r"^actions/[\w-]+@[0-9a-f]{40}$")
                self.assertEqual(re.findall(r"^permissions:\n((?:  .+\n)+)", text, re.MULTILINE), ["  contents: read\n"])
                self.assertIn("persist-credentials: false", text)
                self.assertIn("fetch-depth: 0", text)  # without it, only the last commit is scanned
                self.assertNotIn("pull_request_target", text)
                # The download is checked before it is unpacked, and the scan does not print a secret into the log.
                self.assertRegex(text, r"SHA256: [0-9a-f]{64}\n")
                self.assertLess(text.index("sha256sum --check"), text.index("tar "))
                self.assertRegex(text, r"gitleaks git .*--redact")

    def test_both_workflows_use_the_same_release(self) -> None:
        releases = {tuple(re.findall(r"(?:VERSION|SHA256): \S+", path.read_text(encoding="utf-8"))) for path in WORKFLOWS}
        self.assertEqual(len(releases), 1)
        self.assertEqual(len(releases.pop()), 2)


@unittest.skipUnless(shutil.which("git"), "needs git")
class PreCommitTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.repo, ignore_errors=True)
        self.git("init", "-q")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.com")
        self.git("config", "core.hooksPath", ".git/hooks")  # not the one from this user's own settings
        self.hook = self.repo / ".git" / "hooks" / "pre-commit"
        self.hook.parent.mkdir(exist_ok=True)
        self.hook.write_bytes(HOOK.read_bytes().replace(b"\r\n", b"\n"))
        self.hook.chmod(0o755)

    def git(self, *args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["git", *args], cwd=self.repo, env=env, capture_output=True, text=True, encoding="utf-8", check=False)

    def commit(self, content: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        (self.repo / "a.txt").write_text(content, encoding="utf-8")
        self.git("add", "a.txt")
        return self.git("commit", "-m", "x", env=env)

    def fake_gitleaks(self, code: int) -> dict[str, str]:
        """An environment in which "gitleaks" records its arguments and exits with this code."""
        folder = self.repo / "bin"
        folder.mkdir(exist_ok=True)
        program = folder / "gitleaks"
        program.write_text(f'#!/bin/sh\necho "$@" > arguments.txt\nexit {code}\n', encoding="utf-8", newline="\n")
        program.chmod(0o755)
        return {**os.environ, "PATH": os.pathsep.join([str(folder), os.environ["PATH"]])}

    def test_the_result_of_the_scan_decides(self) -> None:
        result = self.commit("x", self.fake_gitleaks(1))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Commit stopped", result.stderr)
        self.assertNotIn("--no-verify", result.stderr)  # an agent would try it
        arguments = (self.repo / "arguments.txt").read_text(encoding="utf-8").split()
        self.assertLessEqual({"git", "--pre-commit", "--staged", "--redact"}, set(arguments))
        self.assertEqual(self.commit("y", self.fake_gitleaks(0)).returncode, 0)

    def test_a_missing_scanner_stops_the_commit(self) -> None:
        folders = [folder for folder in os.environ["PATH"].split(os.pathsep) if not shutil.which("gitleaks", path=folder)]
        result = self.commit("x", {**os.environ, "PATH": os.pathsep.join(folders)})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Gitleaks is not installed", result.stderr)

    @unittest.skipUnless(shutil.which("gitleaks"), "needs Gitleaks")
    def test_gitleaks_stops_a_token_and_passes_a_clean_commit(self) -> None:
        result = self.commit(f"token = '{FAKE_TOKEN}'\n")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn(FAKE_TOKEN, result.stdout + result.stderr)
        result = self.commit("nothing to hide\n")
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
