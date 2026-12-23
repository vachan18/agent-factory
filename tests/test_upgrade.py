"""Upgrade projects set up by each released version, using that release's own adopt.py and files."""

from __future__ import annotations

import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
UNRECORDED = ("v0.1.0", "v0.2.0")  # released before adopt.py wrote .agent-factory.json
SETTINGS = ".claude/settings.json"
RECORD = ".agent-factory.json"
COPILOT_GUARD = ".github/hooks/guard.py"


def git(*arguments: str) -> bytes:
    return subprocess.run(["git", "-C", str(ROOT), *arguments], capture_output=True, check=True).stdout


def release_tags() -> list[str]:
    try:
        return git("tag", "--list", "v*", "--sort=v:refname").decode().split()
    except (OSError, subprocess.CalledProcessError):
        return []


def run(script: Path, target: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(script), str(target), *arguments],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
    )


def current(name: str, target: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return run(ROOT / "scripts" / name, target, *arguments)


def snapshot(target: Path) -> dict[str, bytes]:
    return {path.relative_to(target).as_posix(): path.read_bytes() for path in target.rglob("*") if path.is_file()}


def statuses(output: str) -> set[str]:
    """The statuses check_updates.py lists, such as OUTDATED. It does not list files that are up to date."""
    return {line.split(":")[0] for line in output.splitlines() if line.split(":")[0].isupper()}


class UpgradeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tags = release_tags()
        if not cls.tags:
            message = "needs the release tags; run: git fetch --tags"
            if os.environ.get("GITHUB_ACTIONS"):
                raise AssertionError(message)  # a skip would go unnoticed there
            raise unittest.SkipTest(message)
        cls.workspace = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.workspace)
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(cls.adopt_release, cls.tags))

    @classmethod
    def adopt_release(cls, tag: str) -> None:
        """Copy every skill, the instructions and, if the release can, the hook, for both agents."""
        factory, project = cls.workspace / tag, cls.workspace / f"{tag}-project"
        zipfile.ZipFile(io.BytesIO(git("archive", "--format=zip", tag))).extractall(factory)
        project.mkdir()
        adopt = factory / "scripts" / "adopt.py"
        cls.adopt_all(tag, adopt, project)
        # What the current version would install: the result an upgrade should reach.
        fresh = cls.workspace / f"{tag}-fresh"
        fresh.mkdir()
        cls.adopt_all(tag, ROOT / "scripts" / "adopt.py", fresh)

    @classmethod
    def adopt_all(cls, tag: str, adopt: Path, project: Path) -> None:
        """Copy what release `tag` offers, with the given adopt.py."""
        factory = cls.workspace / tag
        skills = [path.parent.name for path in (factory / ".agents" / "skills").glob("*/SKILL.md")]
        can_hook = '"--hooks"' in (factory / "scripts" / "adopt.py").read_text(encoding="utf-8")
        for agent, options in (("copilot", []), ("claude-code", ["--hooks"] if can_hook else [])):
            result = run(adopt, project, "--agent", agent, "--instructions", "--skills", *skills, *options, "--apply")
            if result.returncode:
                raise AssertionError(f"{tag}: adopt.py failed: {result.stderr}")

    def for_each(self, tags: list[str], upgrade: Callable[[str, Path], None]) -> None:
        """Run `upgrade` on a fresh copy of each release's project, in parallel, and report failures by release."""
        self.assertTrue(tags)

        def attempt(tag: str) -> None:
            with tempfile.TemporaryDirectory() as temporary:
                project = Path(temporary) / "project"
                shutil.copytree(self.workspace / f"{tag}-project", project)
                upgrade(tag, project)

        with ThreadPoolExecutor(4) as pool:
            attempts = [(tag, pool.submit(attempt, tag)) for tag in tags]
        for tag, future in attempts:
            with self.subTest(release=tag):
                future.result()

    def apply(self, project: Path, *arguments: str) -> str:
        result = current("update_adopted.py", project, *arguments, "--apply")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def assert_up_to_date(self, tag: str, project: Path) -> None:
        """Each file matches a fresh adoption, and check_updates.py agrees.

        Files the project lacks are not compared: an update does not add a template that joined the
        instruction bundle after the project was set up.
        """
        upgraded = snapshot(project)
        for name, content in snapshot(self.workspace / f"{tag}-fresh").items():
            if name in upgraded and name not in (SETTINGS, RECORD):  # updates never change the settings
                self.assertEqual(upgraded[name].replace(b"\r\n", b"\n"), content.replace(b"\r\n", b"\n"), name)
        check = current("check_updates.py", project)
        self.assertEqual((check.returncode, statuses(check.stdout)), (0, set()), check.stdout)

    def recorded(self) -> list[str]:
        return [tag for tag in self.tags if tag not in UNRECORDED]

    def test_untouched_project_updates_fully_and_rolls_back(self) -> None:
        def upgrade(tag: str, project: Path) -> None:
            before = snapshot(project)
            self.assertLessEqual(statuses(current("check_updates.py", project).stdout), {"OUTDATED", "NEW IN FACTORY"})

            self.apply(project)

            self.assert_up_to_date(tag, project)
            if SETTINGS in before:
                self.assertEqual((project / SETTINGS).read_bytes(), before[SETTINGS])
            self.apply(project, "--rollback")
            self.assertEqual(snapshot(project), before)

        # An update from the current release may have nothing to change, and then nothing to roll back.
        self.for_each([tag for tag in self.recorded() if git("diff", "--name-only", tag, "HEAD", "--", ".agents/skills")], upgrade)

    def test_edited_files_are_kept_and_the_rest_is_updated(self) -> None:
        edited = ("AGENTS.md", ".agents/skills/api-design/SKILL.md", ".claude/skills/api-design/SKILL.md")

        def upgrade(tag: str, project: Path) -> None:
            for name in edited:
                with (project / name).open("a", encoding="utf-8") as file:
                    file.write("\nOur own rule.\n")
            before = snapshot(project)

            self.apply(project)

            after = snapshot(project)
            for name in edited:
                self.assertEqual(after[name], before[name], name)
            self.assertLessEqual(statuses(current("check_updates.py", project).stdout), {"EDITED", "CONFLICT"})

        self.for_each(self.recorded(), upgrade)

    def test_project_without_a_record_is_replaced_only_when_asked(self) -> None:
        def upgrade(tag: str, project: Path) -> None:
            before = snapshot(project)

            self.assertIn("KEPT", self.apply(project))

            after = snapshot(project)
            self.assertEqual({name: after[name] for name in before}, before)

            self.apply(project, "--replace-conflicts")

            self.assert_up_to_date(tag, project)

        self.for_each([tag for tag in self.tags if tag in UNRECORDED], upgrade)

    def test_health_check_reports_settings_that_an_updated_guard_needs(self) -> None:
        def upgrade(tag: str, project: Path) -> None:
            self.assertIn("Run health_check.py", self.apply(project))
            health = current("health_check.py", project, "--profile", "basic")
            self.assertEqual(health.returncode, 1, health.stdout)
            self.assertIn('FAIL    The guard hook has no "onFailure": "block"', health.stdout)

        self.for_each(["v0.4.0"], upgrade)  # its settings came before onFailure

    def test_old_copilot_hook_copied_by_hand_is_kept_and_reported(self) -> None:
        def upgrade(tag: str, project: Path) -> None:
            for name in ("guard.py", "copilot-guard.json"):
                destination = project / ".github" / "hooks" / name
                destination.parent.mkdir(exist_ok=True)
                shutil.copy2(self.workspace / tag / "examples" / "hooks" / name, destination)
            before = (project / COPILOT_GUARD).read_bytes()

            self.apply(project, "--replace-conflicts")

            self.assertEqual((project / COPILOT_GUARD).read_bytes(), before)
            self.assertIn(f"DIFFERS: {COPILOT_GUARD}", current("check_updates.py", project).stdout)

        self.for_each(["v0.3.0", "v0.8.0"], upgrade)


if __name__ == "__main__":
    unittest.main()
