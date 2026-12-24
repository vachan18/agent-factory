from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ADOPT = ROOT / "scripts" / "adopt.py"
HEALTH = ROOT / "scripts" / "health_check.py"
SETTINGS = ".claude/settings.json"


def make_writable(folder: Path) -> None:
    """Git marks its object files read-only, which stops rmtree on Windows."""
    for file in folder.rglob("*"):
        if file.is_file():
            file.chmod(stat.S_IWRITE | stat.S_IREAD)


class HealthCheckCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.target = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.target)
        # The settings of the person who runs the tests must not count.
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home)
        environment = {"CLAUDE_CONFIG_DIR": str(self.home / "claude"), "COPILOT_HOME": str(self.home / "copilot")}
        patcher = unittest.mock.patch.dict(os.environ, environment)
        patcher.start()
        self.addCleanup(patcher.stop)

    def adopt(self, *arguments: str) -> None:
        result = subprocess.run(
            [sys.executable, str(ADOPT), str(self.target), *arguments, "--apply"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def write(self, name: str, text: str) -> None:
        path = self.target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def read(self, name: str) -> str:
        return (self.target / name).read_text(encoding="utf-8")

    def check(self, code: int, *arguments: str) -> str:
        result = subprocess.run(
            [sys.executable, str(HEALTH), str(self.target), *arguments], capture_output=True, text=True, check=False
        )
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout

    def assert_action(self, output: str, text: str) -> None:
        self.assertTrue(
            any(line.startswith("  ACTION") and text in line for line in output.splitlines()),
            f"no ACTION line with {text!r} in:\n{output}",
        )

    def edit_hook(self, change) -> None:
        settings = json.loads(self.read(SETTINGS))
        change(settings)
        self.write(SETTINGS, json.dumps(settings))

    def test_full_fresh_adoption_needs_no_action(self) -> None:
        self.adopt("--agent", "claude-code", "--instructions", "--skills", "debugging", "--hooks")
        output = self.check(0)
        self.assertNotIn("ACTION", output)
        for section in ("Copied files", "Instructions", "Skills", "Documents", "Traceability", "References", "Guard hook"):
            self.assertIn(f"\n{section}\n", output)
        self.assertIn("Summary: 0 need action", output)

    def test_project_without_agent_factory_files(self) -> None:
        self.write("README.md", "# App\n")
        self.assertIn("Nothing to check", self.check(0))

    def test_outdated_and_edited_copies(self) -> None:
        self.adopt("--agent", "copilot", "--skills", "debugging", "code-review")
        self.write(".agents/skills/code-review/SKILL.md", "my edit\n")
        output = self.check(0)
        self.assertIn("NOTE    EDITED: .agents/skills/code-review/SKILL.md", output)
        record = json.loads(self.read(".agent-factory.json"))
        record["files"][".agents/skills/code-review/SKILL.md"]["sha256"] = "0" * 64
        self.write(".agent-factory.json", json.dumps(record))
        self.assert_action(self.check(1), "CONFLICT: .agents/skills/code-review/SKILL.md")

    def test_broken_record_is_reported_and_other_checks_still_run(self) -> None:
        self.write(".agent-factory.json", "{")
        self.write("security-threat-model.md", "# Threats\n")
        output = self.check(1)
        self.assert_action(output, "not valid JSON")
        self.assert_action(output, "no THR-### rows")

    def test_claude_md_must_import_agents_md(self) -> None:
        self.write("AGENTS.md", "rules\n")
        self.write("CLAUDE.md", "See [`AGENTS.md`](AGENTS.md), or add `@AGENTS.md`.\n")
        self.assert_action(self.check(1), "CLAUDE.md does not import AGENTS.md")
        for text in ("# Mine\n\n@AGENTS.md\n", "Follow @./AGENTS.md first.\n"):
            with self.subTest(text=text):
                self.write("CLAUDE.md", text)
                self.assertNotIn("ACTION", self.check(0))

    def test_agents_md_without_claude_md_is_fine(self) -> None:
        self.write("AGENTS.md", "rules\n")
        self.check(0)

    def test_different_copies_of_a_skill_for_two_agents(self) -> None:
        self.adopt("--agent", "copilot", "--agent", "claude-code", "--skills", "debugging")
        self.check(0)
        self.write(".claude/skills/debugging/SKILL.md", "my edit\n")
        self.assert_action(self.check(1), "debugging differs between .claude/skills and .agents/skills")

    def test_documents_with_template_text(self) -> None:
        self.adopt("--templates", "context-map")
        self.assert_action(self.check(1), "context-map.md still has template text ([name/role]")
        text = self.read("context-map.md")
        for placeholder, value in (("[name/role]", "Ana"), ("[YYYY-MM-DD]", "2026-12-22"), ("[release/commit or unknown]", "0.8.1")):
            text = text.replace(placeholder, value)
        # Brackets the template did not have are the project's own text.
        self.write("context-map.md", text + "\n- [x] reviewed [see note]\n")
        output = self.check(0)
        self.assertIn("OK      context-map.md", output)
        self.assertIn("NOTE    Not present: requirements.md", output)

    def test_traceability_gaps(self) -> None:
        self.write("requirements.md", "| ID | Requirement |\n|---|---|\n| REQ-001 | Users sign in. |\n")
        self.assert_action(self.check(1), "spec.md not found, so 1 requirement(s)")

    def test_text_the_console_cannot_show_does_not_stop_the_report(self) -> None:
        self.write("requirements.md", "| ID | Requirement |\n|---|---|\n| REQ-001 | [入力 → text] |\n")
        result = subprocess.run(
            [sys.executable, str(HEALTH), str(self.target)],
            capture_output=True, env={**os.environ, "PYTHONIOENCODING": "cp1252"}, check=False,
        )
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(b"Summary:", result.stdout)

    def test_document_that_is_not_utf8(self) -> None:
        (self.target / "requirements.md").write_bytes(b"\xff\xfe\x00")
        self.assert_action(self.check(1), "requirements.md is not UTF-8")

    def test_guard_hook_that_does_not_protect(self) -> None:
        def hook(settings: dict) -> dict:
            return settings["hooks"]["PreToolUse"][0]

        cases = (
            (lambda s: s.pop("hooks"), "does not run"),
            (lambda s: hook(s)["hooks"][0].pop("onFailure"), "onFailure"),
            (lambda s: hook(s).update(matcher="Bash|Read|Write|Edit"), "does not cover PowerShell, MultiEdit, NotebookEdit, Grep"),
        )
        self.adopt("--agent", "claude-code", "--hooks")
        original = self.read(SETTINGS)
        for change, message in cases:
            with self.subTest(message=message):
                self.write(SETTINGS, original)
                self.edit_hook(change)
                self.assert_action(self.check(1), message)
        self.write(SETTINGS, "{ not json")
        self.assert_action(self.check(1), "not valid JSON")
        for settings in ("[]", '{"hooks": []}', '{"hooks": {"PreToolUse": [1, {"hooks": [2]}]}}'):
            with self.subTest(settings=settings):
                self.write(SETTINGS, settings)
                self.assert_action(self.check(1), "does not run")
        (self.target / SETTINGS).unlink()
        self.assert_action(self.check(1), "does not run")

    def test_guard_hook_that_is_switched_off(self) -> None:
        self.adopt("--agent", "claude-code", "--hooks")
        self.edit_hook(lambda s: s.update(disableAllHooks=True))
        output = self.check(1)
        self.assert_action(output, ".claude/settings.json sets disableAllHooks")
        self.assertNotIn("The guard hook is registered", output)
        # The local file wins over the shared one, in both directions.
        self.write(".claude/settings.local.json", '{"disableAllHooks": false}')
        self.check(0)
        self.edit_hook(lambda s: s.pop("disableAllHooks"))
        self.write(".claude/settings.local.json", '{"disableAllHooks": true}')
        self.assert_action(self.check(1), ".claude/settings.local.json sets disableAllHooks")

    def test_guard_hook_that_is_switched_off_in_the_user_settings(self) -> None:
        self.adopt("--agent", "claude-code", "--agent", "copilot", "--hooks")
        for folder in ("claude", "copilot"):
            (self.home / folder).mkdir()
        (self.home / "claude/settings.json").write_text('{"disableAllHooks": true}', encoding="utf-8")
        self.assert_action(self.check(1), "your user settings.json sets disableAllHooks")
        self.edit_hook(lambda s: s.update(disableAllHooks=False))  # the project's settings win over the user's
        self.check(0)
        (self.home / "copilot/settings.json").write_text('{"disableAllHooks": true}', encoding="utf-8")
        self.assert_action(self.check(1), "your user settings.json for Copilot sets disableAllHooks")

    def test_managed_settings_count_most(self) -> None:
        self.adopt("--agent", "claude-code", "--hooks")
        managed = self.home / "managed"
        (managed / "managed-settings.d").mkdir(parents=True)
        sys.path.insert(0, str(HEALTH.parent))
        self.addCleanup(sys.path.remove, str(HEALTH.parent))
        import health_check

        guard = {"hooks": {"PreToolUse": [{"hooks": [{"type": "command", "command": "python3 /opt/guard.py", "onFailure": "block"}]}]}}
        cases = (
            ({"disableAllHooks": True}, "managed-settings.json sets disableAllHooks"),
            ({"allowManagedHooksOnly": True}, "allows only managed hooks"),
            ({"strictPluginOnlyCustomization": ["hooks"]}, "allows only managed hooks"),
            ({**guard, "allowManagedHooksOnly": True}, None),
        )
        with unittest.mock.patch.object(health_check, "MANAGED_SETTINGS", managed):
            for settings, message in cases:
                for name in ("managed-settings.json", "managed-settings.d/10-a.json"):
                    with self.subTest(settings=settings, name=name):
                        (managed / name).write_text(json.dumps(settings), encoding="utf-8")
                        actions = [text for status, text in health_check.check_guard(self.target) if status == "ACTION"]
                        (managed / name).unlink()
                        if message:
                            self.assertTrue(any(message.replace("managed-settings.json", Path(name).name) in text for text in actions), actions)
                        else:
                            self.assertEqual(actions, [])
            # A project cannot switch off a managed hook.
            (managed / "managed-settings.json").write_text(json.dumps(guard), encoding="utf-8")
            self.edit_hook(lambda s: s.update(disableAllHooks=True))
            self.assertFalse([text for status, text in health_check.check_guard(self.target) if status == "ACTION"])

    def test_guard_hook_that_cannot_block_or_leads_elsewhere(self) -> None:
        self.adopt("--agent", "claude-code", "--hooks")
        original = self.read(SETTINGS)
        for key, value, message in (("async", True, "in the background"), ("if", "Bash(git *)", "does not run for every call")):
            with self.subTest(key=key):
                self.edit_hook(lambda s: s["hooks"]["PreToolUse"][0]["hooks"][0].update({key: value}))
                self.assert_action(self.check(1), message)
                self.write(SETTINGS, original)
        shutil.move(self.target / ".claude", self.home / "elsewhere")
        if os.name == "nt":
            command = ["cmd", "/c", "mklink", "/J", str(self.target / ".claude"), str(self.home / "elsewhere")]
            subprocess.run(command, check=True, capture_output=True)
            self.addCleanup(os.rmdir, self.target / ".claude")  # the link only
        else:
            os.symlink(self.home / "elsewhere", self.target / ".claude", target_is_directory=True)
            self.addCleanup(os.unlink, self.target / ".claude")
        self.assert_action(self.check(1), "outside the project")

    def test_copilot_guard_hook_that_does_not_run(self) -> None:
        self.adopt("--agent", "copilot", "--hooks")
        config = ".github/hooks/copilot-guard.json"
        original = self.read(config)
        self.assertIn("The guard hook is registered for Copilot", self.check(0))
        for name in (".github/copilot/settings.json", ".github/copilot/settings.local.json"):
            with self.subTest(name=name):
                self.write(name, '{"disableAllHooks": true}')
                self.assert_action(self.check(1), f"{name} sets disableAllHooks")
                (self.target / name).unlink()
        self.write(config, json.dumps({**json.loads(original), "disableAllHooks": True}))
        self.assert_action(self.check(1), f"{config} sets disableAllHooks")
        self.write(config, '{"version": 1, "hooks": {}}')
        self.assert_action(self.check(1), "no preToolUse hook")
        self.write(config, original)
        (self.target / ".github/hooks/guard.py").unlink()
        self.assert_action(self.check(1), ".github/hooks/guard.py does not exist")

    def test_files_alone_never_prove_that_the_guard_is_enforced(self) -> None:
        self.adopt("--agent", "claude-code", "--agent", "copilot", "--hooks")
        output = self.check(0)
        self.assertIn("NOTE    Not proven that Claude Code enforces the guard", output)
        self.assertIn("NOTE    Not proven that Copilot enforces the guard", output)
        self.assertNotIn("Enforced:", output)
        # A guard that lets everything through looks the same in the settings. Only running it shows the difference.
        for name in (".claude/hooks/guard.py", ".github/hooks/guard.py"):
            self.write(name, "import sys\nsys.exit(0)\n")
        self.assertIn("The guard hook is registered", self.check(0))
        output = self.check(1, "--run-hook")
        self.assert_action(output, "command for Claude Code does not work")
        self.assert_action(output, "command for Copilot does not work")
        self.assertIn("  FAIL    The guard hook's command", self.check(1, "--run-hook", "--profile", "basic"))

    def test_a_probe_without_a_guard_needs_action(self) -> None:
        self.assert_action(self.check(1, "--run-hook"), "no guard hook to test")
        self.adopt("--agent", "copilot", "--hooks")
        self.assert_action(self.check(1, "--live"), "no guard hook is registered for it")

    def test_an_older_matcher_and_a_missing_config_change_hook_are_notes(self) -> None:
        self.adopt("--agent", "claude-code", "--hooks")
        self.assertNotIn("names its tools", self.check(0))
        self.edit_hook(lambda s: s["hooks"]["PreToolUse"][0].update(matcher="Bash|PowerShell|Read|Write|Edit|MultiEdit|NotebookEdit|Grep"))
        self.edit_hook(lambda s: s["hooks"].pop("ConfigChange"))
        output = self.check(0)
        self.assertRegex(output, "NOTE    .*names its tools")
        self.assertRegex(output, "NOTE    No ConfigChange hook")

    def test_switched_off_hooks_without_the_guard_are_not_reported(self) -> None:
        self.write(SETTINGS, '{"disableAllHooks": true}')
        self.check(0)

    def test_guard_registered_but_file_missing(self) -> None:
        self.adopt("--agent", "claude-code", "--hooks")
        (self.target / ".claude/hooks/guard.py").unlink()
        self.assert_action(self.check(1), "guard.py does not exist")

    def test_guard_hook_with_a_match_all_matcher_or_local_settings(self) -> None:
        self.adopt("--agent", "claude-code", "--hooks")
        self.edit_hook(lambda s: s["hooks"]["PreToolUse"][0].update(matcher="*"))
        self.check(0)
        (self.target / SETTINGS).rename(self.target / ".claude/settings.local.json")
        self.check(0)

    def test_changed_guard_and_removed_deny_rules_are_notes(self) -> None:
        self.adopt("--agent", "claude-code", "--hooks")
        self.edit_hook(lambda s: s["permissions"]["deny"].remove("Read(.env)"))
        self.write(".claude/hooks/guard.py", self.read(".claude/hooks/guard.py") + "# ours\n")
        output = self.check(0)
        self.assertIn("NOTE    EDITED: .claude/hooks/guard.py", output)
        self.assertIn("Read(.env)", output)

    def test_missing_output_hook_is_a_note(self) -> None:
        # Projects that installed the guard before it checked outputs must merge this block by hand.
        self.adopt("--agent", "claude-code", "--hooks")
        self.assertNotIn("output", self.check(0).split("Guard hook")[-1])
        for change in (
            lambda s: s["hooks"].pop("PostToolUse"),
            lambda s: s["hooks"].update(PostToolUse=[{"matcher": "Edit|Write", "hooks": [{"type": "command", "command": "format.sh"}]}]),
        ):
            self.edit_hook(change)
            output = self.check(0)
            self.assertRegex(output, "NOTE    .*No PostToolUse hook runs the guard")
            self.assertIn("The guard hook is registered", output)

    def test_hook_command_that_breaks_copilot_on_windows_is_a_note(self) -> None:
        # The command in versions 0.3.0 to 0.9.2. It still works in Claude Code, so it must not fail a build.
        old = 'python3 "${CLAUDE_PROJECT_DIR:-.}/.claude/hooks/guard.py"'
        self.adopt("--agent", "claude-code", "--hooks")
        self.assertNotIn("PowerShell cannot", self.check(0))
        self.edit_hook(lambda s: s["hooks"]["PreToolUse"][0]["hooks"][0].update(command=old))
        output = self.check(0)
        self.assertRegex(output, "NOTE    .*PowerShell cannot")
        self.assertIn("The guard hook is registered", output)

    def test_outdated_guard_needs_action(self) -> None:
        self.adopt("--agent", "claude-code", "--hooks")
        self.write(".claude/hooks/guard.py", "# old guard\n")
        record = json.loads(self.read(".agent-factory.json"))
        record["hooks"][".claude/hooks/guard.py"]["sha256"] = hashlib.sha256(b"# old guard\n").hexdigest()
        self.write(".agent-factory.json", json.dumps(record))
        self.assert_action(self.check(1), "OUTDATED: .claude/hooks/guard.py")

    def test_outdated_copilot_guard_needs_action(self) -> None:
        self.write(".github/hooks/guard.py", "# old guard\n")
        entry = {"source": "examples/hooks/guard.py", "sha256": hashlib.sha256(b"# old guard\n").hexdigest()}
        record = {"factory_version": "0.9.0", "files": {}, "hooks": {".github/hooks/guard.py": entry}}
        self.write(".agent-factory.json", json.dumps(record))
        output = self.check(1)
        self.assert_action(output, "OUTDATED: .github/hooks/guard.py")
        self.assertIn("not installed for Claude Code", output)

    def test_shallow_clone_does_not_claim_that_names_were_checked(self) -> None:
        self.addCleanup(make_writable, self.target)
        source = self.target / "source"
        self.write("source/README.md", "# App\n")
        identity = ("-c", "user.name=t", "-c", "user.email=t@example.invalid")
        for arguments in (("init", "-q"), ("add", "-A"), (*identity, "commit", "-qm", "1"),
                          (*identity, "commit", "-qm", "2", "--allow-empty")):
            subprocess.run(["git", "-C", str(source), *arguments], check=True)
        self.target = self.target / "clone"
        subprocess.run(["git", "clone", "-q", "--depth", "1", source.as_uri(), str(self.target)], check=True)
        self.write("AGENTS.md", "# Agents\n")
        output = self.check(0)
        self.assertIn("Partly checked: this is a shallow clone", output)
        self.assertIn("2 document(s) checked, none links to a missing file", output)
        self.assertNotIn("names a missing file", output)

    def test_it_changes_nothing(self) -> None:
        self.adopt("--agent", "claude-code", "--instructions", "--skills", "debugging", "--hooks", "--templates", "requirements")
        before = {p: p.read_bytes() for p in self.target.rglob("*") if p.is_file()}
        self.check(1)
        self.assertEqual(before, {p: p.read_bytes() for p in self.target.rglob("*") if p.is_file()})

    def test_missing_project_is_a_usage_error(self) -> None:
        result = subprocess.run(
            [sys.executable, str(HEALTH), str(self.target / "nope")], capture_output=True, text=True, check=False
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("existing project directory", result.stderr)

    def test_drift_fails_the_standard_profile_but_not_basic(self) -> None:
        subprocess.run(["git", "init", "-q", str(self.target)], check=True)
        self.addCleanup(self.make_writable)
        self.write("README.md", "[x](missing.md)\n")
        self.assertIn("Nothing to check", self.check(0))
        self.write("AGENTS.md", "rules\n")
        self.assert_action(self.check(1), "README.md:1: link target does not exist: missing.md")
        self.check(0, "--profile", "basic")
        self.assertIn("  FAIL    README.md:1:", self.check(1, "--profile", "standard"))
        self.write("README.md", "# App\n")
        self.assertIn("  OK      2 document(s) checked", self.check(0))

    def make_writable(self) -> None:
        """Git marks its object files read-only, which stops rmtree on Windows."""
        for path in self.target.rglob("*"):
            if path.is_file():
                path.chmod(stat.S_IWRITE | stat.S_IREAD)

    def test_a_folder_outside_git_is_a_note(self) -> None:
        self.write("AGENTS.md", "rules\n")
        self.assertIn("NOTE    Not checked: git could not read the project", self.check(0))

    def test_basic_profile_fails_on_setup_problems_only(self) -> None:
        self.adopt("--agent", "claude-code", "--instructions", "--templates", "requirements")
        self.check(1)
        output = self.check(0, "--profile", "basic")
        self.assert_action(output, "requirements.md still has template text")
        self.assertNotIn("FAIL", output)
        self.assertIn("Result: passed the basic profile", output)
        self.write("CLAUDE.md", "my own\n")
        output = self.check(1, "--profile", "basic")
        self.assertIn("  FAIL    CLAUDE.md does not import AGENTS.md", output)
        self.assertIn("Result: failed the basic profile", output)

    def test_standard_profile_fails_on_documents_and_requires_the_main_ones(self) -> None:
        self.write("AGENTS.md", "rules\n")
        output = self.check(1, "--profile", "standard")
        for name in ("requirements.md", "spec.md"):
            self.assertIn(f"  FAIL    {name} is required but not present", output)
        self.write("requirements.md", "| ID | Requirement |\n|---|---|\n| REQ-001 | Users sign in. |\n")
        spec = (
            "DES-001 Use sessions.\n\n| Requirement | Design | Criterion | Test |\n|---|---|---|---|\n"
            "| REQ-001 | DES-001 | AC-001 | {test} |\n"
        )
        self.write("spec.md", spec.format(test="TEST-001"))
        self.check(0, "--profile", "standard")
        self.write("spec.md", spec.format(test=""))
        self.assertIn("  FAIL    REQ-001 in spec.md has no TEST", self.check(1, "--profile", "standard"))

    def test_strict_profile_requires_every_document_and_the_guard(self) -> None:
        output = self.check(1, "--profile", "strict")
        for name in ("AGENTS.md", "requirements.md", "spec.md", "context-map.md", "agent-execution.md",
                     "test-evaluation.md", "security-threat-model.md", ".claude/hooks/guard.py"):
            with self.subTest(name=name):
                self.assertIn(f"  FAIL    {name} is required but not present", output)

    def test_profile_does_not_pass_an_empty_project(self) -> None:
        self.assertIn("AGENTS.md is required but not present", self.check(1, "--profile", "basic"))

    def test_require_adds_to_a_profile_or_to_the_default(self) -> None:
        self.write("AGENTS.md", "rules\n")
        self.check(0, "--profile", "basic")
        output = self.check(1, "--profile", "basic", "--require", "security-threat-model")
        self.assertIn("  FAIL    security-threat-model.md is required but not present", output)
        self.assertIn("Result: failed the basic profile", output)
        self.assertIn(".claude/hooks/guard.py is required", self.check(1, "--require", "guard-hook"))
        self.assertIn("  OK      AGENTS.md is required and present", self.check(0, "--require", "instructions"))

    def test_unknown_profile_is_a_usage_error(self) -> None:
        self.check(2, "--profile", "extreme")


if __name__ == "__main__":
    unittest.main()
