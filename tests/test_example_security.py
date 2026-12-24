"""The workflow in security/scanners/, and the one of this repository."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "security" / "scanners"
WORKFLOWS = (EXAMPLES / "security-scan.yml", ROOT / ".github" / "workflows" / "security-scan.yml")
SECRETS_WORKFLOW = ROOT / "security" / "secrets" / "secret-scan.yml"


class WorkflowTests(unittest.TestCase):
    def test_only_the_job_that_uploads_may_write(self) -> None:
        for path in WORKFLOWS:
            with self.subTest(workflow=path):
                text, _, upload = path.read_text(encoding="utf-8").partition("\n  upload-sarif:\n")
                self.assertEqual(re.findall(r"^    permissions:\n((?:      .+\n)+)", upload, re.MULTILINE), ["      contents: read\n      actions: read\n      security-events: write\n"])
                self.assertNotIn(": write", text)
                # It runs nothing of the project, no scanner and no command.
                self.assertNotIn("run:", upload)
                self.assertEqual([re.sub("@.*", "", name) for name in re.findall(r"uses: (\S+)", upload)], ["actions/download-artifact", "github/codeql-action/upload-sarif"])
                self.assertEqual(len(re.findall(r"uses: \S+@[0-9a-f]{40} # v\d", upload)), 2)
                for words in ("needs: security-scan", "!cancelled()", "needs.security-scan.outputs.sarif", "head.repo.full_name == github.repository", "dependabot[bot]"):
                    self.assertIn(words, upload)
                self.assertNotIn("secrets.", upload)

    def test_the_register_is_checked_even_when_the_scan_fails(self) -> None:
        for path in WORKFLOWS:
            self.assertRegex(path.read_text(encoding="utf-8"), r"        if: always\(\)\n        run: python (agent-factory/)?scripts/vulnerabilities\.py check (\.|project)\n")

    def test_the_main_branch_is_scanned_too(self) -> None:
        # GitHub needs it to compare, and an exception that has expired fails only there.
        for path in WORKFLOWS:
            text = path.read_text(encoding="utf-8")
            self.assertIn("  push:\n    branches: [main]", text)
            self.assertRegex(text, r"  schedule:\n    - cron: ")

    def test_everything_is_pinned_read_only_and_without_secrets(self) -> None:
        for path in WORKFLOWS:
            with self.subTest(workflow=path):
                text = path.read_text(encoding="utf-8").partition("\n  upload-sarif:\n")[0]
                actions = re.findall(r"uses: (\S+)", text)
                self.assertTrue(actions)
                for action in actions:  # not trivy-action, whose tags were replaced once
                    self.assertRegex(action, r"^actions/[\w-]+@[0-9a-f]{40}$")
                self.assertEqual(re.findall(r"^permissions:\n((?:  .+\n)+)", text, re.MULTILINE), ["  contents: read\n"])
                self.assertEqual(text.count("persist-credentials: false"), text.count("actions/checkout@"))
                self.assertNotIn("pull_request_target", text)
                self.assertNotIn("secrets.", text)
                self.assertIn("fetch-depth: 0", text)
                self.assertEqual(len(re.findall(r"_SHA256: [0-9a-f]{64}\n", text)), 2)
                self.assertLess(text.index("sha256sum --check --strict"), text.index("tar -xzf"))
                self.assertIn("--require-hashes", text)
                # A value from the event goes through a variable, never straight into a command.
                self.assertEqual(re.findall(r"^ +run:.*\$\{\{", text, re.MULTILINE), [])

    def test_no_plain_value_breaks_the_yaml(self) -> None:
        # In a value without quotes, ": " starts a new key. GitHub then refuses the whole file, and the pull request shows no check.
        paths = [*(ROOT / ".github" / "workflows").glob("*.yml"), *(ROOT / "examples").rglob("*.yml"), *(ROOT / "security").rglob("*.yml")]
        self.assertTrue({*WORKFLOWS, SECRETS_WORKFLOW} <= set(paths))
        for path in paths:
            with self.subTest(workflow=path):
                values = re.findall(r"^ *(?:- )?(?:run|name|if): (?![|>\"'])(.*)", path.read_text(encoding="utf-8"), re.MULTILINE)
                self.assertEqual([value for value in values if ": " in value], [])

    def test_both_workflows_install_the_same_scanners(self) -> None:
        versions = {tuple(re.findall(r"\w+_(?:VERSION|SHA256): \S+", path.read_text(encoding="utf-8"))) for path in WORKFLOWS}
        self.assertEqual(len(versions), 1)

    def test_gitleaks_is_the_one_of_the_secret_scan(self) -> None:
        secrets = SECRETS_WORKFLOW.read_text(encoding="utf-8")
        for name in ("VERSION", "SHA256"):
            value = re.findall(rf"\b{name}: (\S+)", secrets)[0]
            self.assertIn(f"GITLEAKS_{name}: {value}\n", WORKFLOWS[0].read_text(encoding="utf-8"))

    def test_the_readme_names_the_versions_that_are_installed(self) -> None:
        readme = (EXAMPLES / "README.md").read_text(encoding="utf-8")
        text = WORKFLOWS[0].read_text(encoding="utf-8")
        requirements = (EXAMPLES / "requirements.txt").read_text(encoding="utf-8")
        for name in ("Semgrep", "Bandit"):
            version = re.findall(rf"^{name.lower()}==(\S+)", requirements, re.MULTILINE)[0]
            self.assertIn(f"{name} {version}", readme)
        for name in ("Gitleaks", "Trivy"):
            version = re.findall(rf"{name.upper()}_VERSION: (\S+)", text)[0]
            self.assertIn(f"{name} {version}", readme)


if __name__ == "__main__":
    unittest.main()
