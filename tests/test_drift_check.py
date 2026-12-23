from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DRIFT = ROOT / "scripts" / "drift_check.py"
ADOPT = ROOT / "scripts" / "adopt.py"
CODE = "def total(items):\n    return sum(item.price for item in items)\n" * 5


def remove_tree(path: Path) -> None:
    """Git marks its object files read-only, which stops rmtree on Windows."""
    for file in path.rglob("*"):
        if file.is_file():
            file.chmod(stat.S_IWRITE | stat.S_IREAD)
    shutil.rmtree(path)


class DriftCheckCliTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = Path(tempfile.mkdtemp())
        self.addCleanup(remove_tree, temporary)
        self.target = temporary / "project"
        self.target.mkdir()
        # The tester's own git config, such as commit signing, must not matter.
        self.env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        self.git("init", "-q")

    def git(self, *arguments: str, cwd: Path | None = None) -> None:
        identity = ("-c", "user.name=Test", "-c", "user.email=test@example.invalid")
        subprocess.run(["git", *identity, *arguments], cwd=cwd or self.target, env=self.env, check=True, capture_output=True)

    def commit(self) -> None:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "change")

    def write(self, name: str, text: str) -> None:
        path = self.target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def check(self, code: int, target: Path | None = None) -> str:
        result = subprocess.run(
            [sys.executable, str(DRIFT), str(target or self.target)],
            capture_output=True, text=True, encoding="utf-8", env={**self.env, "PYTHONIOENCODING": "utf-8"}, check=False,
        )
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def test_renamed_file_is_reported_with_its_current_name(self) -> None:
        self.write("src/cart.py", CODE)
        self.write("spec.md", "# Spec\n\nTotals are in `src/cart.py:12`.\n")
        self.commit()
        self.assertIn("no drift", self.check(0))
        self.git("mv", "src/cart.py", "src/basket.py")
        self.commit()
        self.git("mv", "src/basket.py", "src/checkout.py")
        self.commit()
        self.assertIn("DRIFT: spec.md:3: `src/cart.py:12` was renamed to src/checkout.py", self.check(1))

    def test_deleted_files_and_folders_are_reported(self) -> None:
        self.write("src/old/api.py", CODE)
        self.write("tool.cfg", "x = 1\n")
        self.write("docs/guide.md", "`src/old/api.py::total`, `./src/old/`, `../src/old/api.py#L2` and `tool.cfg`.\n")
        self.commit()
        self.git("rm", "-q", "-r", "src", "tool.cfg")
        self.commit()
        output = self.check(1)
        for mention in ("src/old/api.py::total", "./src/old/", "../src/old/api.py#L2", "tool.cfg"):
            with self.subTest(mention=mention):
                self.assertIn(f"DRIFT: docs/guide.md:1: `{mention}` was deleted", output)

    def test_a_change_that_is_not_committed_yet_is_seen(self) -> None:
        self.write("src/a.py", CODE)
        self.write("README.md", "See `src/a.py`.\n")
        self.commit()
        (self.target / "src/a.py").unlink()
        self.assertIn("`src/a.py` was deleted", self.check(1))

    def test_paths_that_never_existed_are_not_reported(self) -> None:
        self.write("src/build/x.py", CODE)
        self.write("README.md", "Use `origin/main`, `src/new.py`, `N/A`, `*.py`, `build` and `application/json`.\n")
        self.commit()
        self.git("rm", "-q", "-r", "src")
        self.commit()
        self.check(0)

    def test_a_file_that_was_deleted_and_added_again_is_not_reported(self) -> None:
        self.write("src/a.py", CODE)
        self.write("README.md", "See `src/a.py`.\n")
        self.commit()
        self.git("rm", "-q", "src/a.py")
        self.commit()
        self.write("src/a.py", "new = True\n")
        self.check(0)

    def test_broken_links_are_reported(self) -> None:
        self.write("docs/setup guide.md", "# Setup\n")
        self.write(
            "docs/index.md",
            "[ok](setup%20guide.md#setup) [web](https://example.com/x.md) [here](#top) [root](/docs/index.md)\n"
            "[gone](missing.md)\n\n```text\n[example](not-checked.md)\n```\n\nWrite `[text](not-checked.md)`.\n",
        )
        output = self.check(1)
        self.assertIn("DRIFT: docs/index.md:2: link target does not exist: missing.md", output)
        self.assertIn("1 problem", output)

    def test_less_common_link_forms(self) -> None:
        self.write("app/(auth)/page v1.md", "# Page\n")
        self.write(
            "README.md",
            "[a](app/(auth)/page%20v1.md) [b](<app/(auth)/page v1.md> \"Title\") ([c](app/)) [up](../../issues)\n"
            "[ref]: app/(auth)/page%20v1.md\n[bad](app/(auth)/gone.md)\n[bad-ref]: gone.md\n",
        )
        output = self.check(1)
        self.assertIn("README.md:3: link target does not exist: app/(auth)/gone.md", output)
        self.assertIn("README.md:4: link target does not exist: gone.md", output)
        self.assertIn("2 problem(s)", output)

    def test_historical_and_copied_documents_are_skipped(self) -> None:
        self.write("src/a.py", CODE)
        for name in ("CHANGELOG.md", "docs/adr/0001-x.md", "docs/plans/p.md", ".claude/skills/x/SKILL.md",
                     ".agents/skills/x/SKILL.md", "templates/t.md"):
            self.write(name, "`src/a.py` and [x](missing.md)\n")
        self.write("README.md", "`src/a.py` was removed in 2.0. <!-- drift-ignore -->\n")
        self.commit()
        self.git("rm", "-q", "src/a.py")
        self.commit()
        self.assertIn("Checked 1 document(s)", self.check(0))

    def test_ignored_documents_are_not_read(self) -> None:
        self.write(".gitignore", "node_modules/\n")
        self.write("node_modules/x/README.md", "[x](missing.md)\n")
        self.check(0)

    def test_shallow_clone_says_that_history_is_missing(self) -> None:
        self.write("src/a.py", CODE)
        self.write("README.md", "See `src/a.py`.\n")
        self.commit()
        self.git("rm", "-q", "src/a.py")
        self.commit()
        clone = self.target.parent / "clone"
        self.git("clone", "-q", "--depth", "1", self.target.as_uri(), str(clone))
        self.assertIn("NOTE: this is a shallow clone", self.check(0, clone))

    def test_project_in_a_subfolder_of_the_repository(self) -> None:
        self.write("app/src/a.py", CODE)
        self.write("app/README.md", "See `src/a.py`.\n")
        self.write("README.md", "[x](missing.md)\n")
        self.commit()
        self.git("mv", "app/src/a.py", "app/src/b.py")
        self.commit()
        output = self.check(1, self.target / "app")
        self.assertIn("README.md:1: `src/a.py` was renamed to src/b.py", output)
        self.assertNotIn("missing.md", output)

    def test_unusual_text_does_not_stop_the_check(self) -> None:
        self.write("src/größe.py", CODE)
        self.write("docs/ü.md", f"`src/größe.py` `{'x/' * 3000}` ` ` `/` `..`\n")
        self.commit()
        self.git("rm", "-q", "src/größe.py")
        self.commit()
        self.assertIn("docs/ü.md:1: `src/größe.py` was deleted", self.check(1))
        (self.target / "bad.md").write_bytes(b"\xff\xfe")
        self.assertIn("bad.md is not UTF-8", self.check(1))

    def test_fresh_adoption_has_no_drift(self) -> None:
        subprocess.run(
            [sys.executable, str(ADOPT), str(self.target), "--agent", "claude-code", "--agent", "copilot",
             "--instructions", "--skills", "debugging", "--templates", "requirements", "specification", "context-map",
             "agent-execution", "test-evaluation", "security-threat-model", "handoff", "--apply"],
            check=True, capture_output=True,
        )
        self.commit()
        self.check(0)

    def test_deleted_stage_document_is_not_reported_for_the_guides_that_offer_it(self) -> None:
        subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "adopt.py"), str(self.target), "--agent", "claude-code", "--instructions", "--apply"],
            check=True, capture_output=True,
        )
        self.write("context-map.md", "# Map\n")
        self.write("src/cart.py", CODE)
        self.write("README.md", "# App\n\nStart with `context-map.md`.\n")
        with (self.target / "docs/AI-SDLC.md").open("a", encoding="utf-8") as file:
            file.write("\nOur own note on `src/cart.py`.\n")
        self.commit()
        (self.target / "context-map.md").unlink()
        (self.target / "src/cart.py").unlink()
        self.commit()
        output = self.check(1)
        self.assertIn("README.md:3: `context-map.md` was deleted", output)
        self.assertIn("`src/cart.py` was deleted", output)
        self.assertIn("2 problem(s)", output)

    def test_folder_outside_git_is_a_usage_error(self) -> None:
        outside = self.target.parent / "plain"
        outside.mkdir()
        self.assertIn("git", self.check(2, outside))


if __name__ == "__main__":
    unittest.main()
