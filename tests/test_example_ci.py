from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / "examples" / "ci" / "agent-factory-check.yml"


class ExampleWorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.text = WORKFLOW.read_text(encoding="utf-8")

    def test_actions_are_pinned_and_permissions_are_read_only(self) -> None:
        uses = re.findall(r"uses: (\S+)", self.text)
        self.assertTrue(uses)
        for action in uses:
            with self.subTest(action=action):
                self.assertRegex(action, r"^actions/[\w-]+@[0-9a-f]{40}$")
        self.assertEqual(re.findall(r"^permissions:\n((?:  .+\n)+)", self.text, re.MULTILINE), ["  contents: read\n"])
        self.assertEqual(self.text.count("persist-credentials: false"), self.text.count("actions/checkout@"))
        self.assertNotIn("pull_request_target", self.text)

    def test_the_project_is_checked_out_with_its_history(self) -> None:
        # drift_check.py needs it to see deleted and renamed files.
        project_step = self.text.split("- name: ")[1]
        self.assertIn("path: project", project_step)
        self.assertIn("fetch-depth: 0", project_step)

    def test_the_command_runs_in_the_layout_the_workflow_creates(self) -> None:
        command = re.findall(r"^\s+run: python (.+)$", self.text, re.MULTILINE)
        self.assertEqual(len(command), 1)
        self.assertEqual(re.findall(r"^\s+path: (\S+)$", self.text, re.MULTILINE), ["project", "agent-factory"])
        workspace = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, workspace)
        for folder in ("scripts", ".agents", "instructions", "templates", "docs", "examples", ".github"):
            shutil.copytree(ROOT / folder, workspace / "agent-factory" / folder, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy2(ROOT / "VERSION", workspace / "agent-factory" / "VERSION")
        (workspace / "project").mkdir()

        def run() -> subprocess.CompletedProcess[str]:
            return subprocess.run(
                [sys.executable, *command[0].split()], cwd=workspace, capture_output=True, text=True, check=False
            )

        result = run()
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("AGENTS.md is required but not present", result.stdout)
        (workspace / "project" / "AGENTS.md").write_text("rules\n", encoding="utf-8")
        result = run()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
