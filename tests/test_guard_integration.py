"""Run the hook commands from the example configs in a real shell, as an agent would.

test_guard_hook.py checks the guard's rules by calling guard.py directly. These tests check the
rest of the path: the exact command in each config, the shell, the project folder, and raw bytes
on stdin. They start no agent, so they do not replace the live test in docs/COMPATIBILITY-TESTS.md.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
HOOKS = ROOT / "examples" / "hooks"
ON_WINDOWS = os.name == "nt"


def find_sh() -> str | None:
    """A POSIX shell. On Windows it is Git's: the bash in System32 is WSL, which has other paths."""
    if not ON_WINDOWS:
        return shutil.which("sh")
    git = shutil.which("git")
    for folder in Path(git).resolve().parents if git else ():
        if (folder / "bin" / "sh.exe").is_file():
            return str(folder / "bin" / "sh.exe")
    return None


SH = find_sh()


def payload(tool_key: str, args_key: str, tool: str, args: dict) -> bytes:
    # Agents send UTF-8 without \u escapes, as JavaScript's JSON.stringify does.
    return json.dumps({tool_key: tool, args_key: args}, ensure_ascii=False).encode("utf-8")


def claude(tool: str, args: dict) -> bytes:
    return payload("tool_name", "tool_input", tool, args)


def copilot(tool: str, args: dict) -> bytes:
    return payload("toolName", "toolArgs", tool, args)


class HookCommandTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, temporary, ignore_errors=True)
        self.project = temporary / "my projét"
        for folder in (".claude/hooks", ".github/hooks", "src"):
            (self.project / folder).mkdir(parents=True)
        for folder in (".claude/hooks", ".github/hooks"):
            shutil.copy2(HOOKS / "guard.py", self.project / folder / "guard.py")
        # The configs call python3 (sh) and python (PowerShell). Both must be the Python under test.
        self.bin = temporary / "bin"
        self.bin.mkdir()
        shim = self.bin / "python3"
        shim.write_text(f'#!/bin/sh\nexec "{Path(sys.executable).as_posix()}" "$@"\n', encoding="utf-8", newline="\n")
        shim.chmod(0o755)
        self.env = {**os.environ}
        self.env["PATH"] = os.pathsep.join([str(self.bin), str(Path(sys.executable).parent), os.environ["PATH"]])
        self.env.pop("CLAUDE_PROJECT_DIR", None)

        claude_config = json.loads((HOOKS / "claude-settings.json").read_text(encoding="utf-8"))
        self.claude_command = claude_config["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        self.copilot_hook = json.loads((HOOKS / "copilot-guard.json").read_text(encoding="utf-8"))["hooks"]["preToolUse"][0]

    def run_hook(self, shell: list[str], cwd: Path, stdin: bytes, **env: str) -> tuple[int, str]:
        result = subprocess.run(
            shell, cwd=cwd, input=stdin, capture_output=True, env={**self.env, **env}, timeout=60, check=False
        )
        return result.returncode, result.stderr.decode("utf-8", "replace")

    def run_claude(self, stdin: bytes) -> tuple[int, str]:
        """Claude Code sets CLAUDE_PROJECT_DIR; the session may have moved to a subfolder."""
        assert SH is not None
        return self.run_hook([SH, "-c", self.claude_command], self.project / "src", stdin, CLAUDE_PROJECT_DIR=str(self.project))

    @unittest.skipUnless(SH, "needs a POSIX shell")
    def test_claude_command_blocks_and_allows_from_a_subfolder(self) -> None:
        cases = (
            (claude("Bash", {"command": "rm -rf build"}), 2, "destructive"),
            (claude("Read", {"file_path": f"{self.project}/.env"}), 2, "secret file (.env)"),
            (claude("Edit", {"file_path": f"{self.project}/.claude/settings.json"}), 2, "hook configuration"),
            (claude("Bash", {"command": "ls"}), 0, ""),
            (claude("Write", {"file_path": "notes.md", "content": "a “quoted” word 🐍"}), 0, ""),
        )
        for stdin, code, reason in cases:
            with self.subTest(stdin=stdin):
                actual, stderr = self.run_claude(stdin)
                self.assertEqual(actual, code, stderr)
                self.assertIn(reason, stderr)

    @unittest.skipUnless(SH, "needs a POSIX shell")
    def test_claude_command_blocks_when_the_guard_is_missing(self) -> None:
        (self.project / ".claude" / "hooks" / "guard.py").unlink()
        code, stderr = self.run_claude(claude("Bash", {"command": "ls"}))
        self.assertEqual(code, 2, stderr)

    @unittest.skipUnless(SH, "needs a POSIX shell")
    def test_claude_command_blocks_only_a_settings_change_that_weakens_the_guard(self) -> None:
        assert SH is not None
        hooks = json.loads((HOOKS / "claude-settings.json").read_text(encoding="utf-8"))["hooks"]
        command = hooks["ConfigChange"][0]["hooks"][0]["command"]
        settings = self.project / ".claude" / "settings.json"
        stdin = json.dumps({"hook_event_name": "ConfigChange", "source": "project_settings", "cwd": str(self.project)}).encode()

        def reload() -> tuple[int, str]:
            return self.run_hook([SH, "-c", command], self.project / "src", stdin, CLAUDE_PROJECT_DIR=str(self.project))

        config = json.loads((HOOKS / "claude-settings.json").read_text(encoding="utf-8"))
        settings.write_text(json.dumps({**config, "env": {"EXAMPLE": "1"}}), encoding="utf-8")
        self.assertEqual(reload(), (0, ""))
        for weaker in (json.dumps({**config, "disableAllHooks": True}), json.dumps({**config, "hooks": {}}), "{"):
            with self.subTest(settings=weaker[:60]):
                settings.write_text(weaker, encoding="utf-8")
                self.assertEqual(reload()[0], 2)
        settings.unlink()
        self.assertEqual(reload()[0], 2)

    @unittest.skipUnless(ON_WINDOWS, "Copilot CLI runs the Claude Code hook in PowerShell only on Windows")
    def test_claude_command_works_in_powershell(self) -> None:
        # Copilot CLI also runs the hook in .claude/settings.json. ${NAME:-.} is empty in PowerShell, so
        # with it in the command the guard was not found and every call was blocked.
        # setUp's python3 is a sh script, so the command runs python here.
        shell = ["powershell", "-NoProfile", "-Command", self.claude_command.replace("python3 ", "python ", 1)]
        for env in ({}, {"CLAUDE_PROJECT_DIR": str(self.project)}):
            with self.subTest(env=env):
                code, stderr = self.run_hook(shell, self.project, claude("Bash", {"command": "ls"}), **env)
                self.assertEqual(code, 0, stderr)
                code, _ = self.run_hook(shell, self.project, claude("Bash", {"command": "rm -r x"}), **env)
                self.assertNotEqual(code, 0)

    @unittest.skipUnless(SH, "needs a POSIX shell")
    def test_copilot_bash_command_blocks_and_allows(self) -> None:
        assert SH is not None
        shell = [SH, "-c", self.copilot_hook["bash"]]
        code, stderr = self.run_hook(shell, self.project, copilot("bash", {"command": "git push --force"}))
        self.assertEqual(code, 2, stderr)
        self.assertIn("force push", stderr)
        code, stderr = self.run_hook(shell, self.project, copilot("bash", {"command": "ls"}))
        self.assertEqual(code, 0, stderr)

    @unittest.skipUnless(ON_WINDOWS, "Copilot uses the powershell command only on Windows")
    def test_copilot_powershell_command_blocks_and_allows(self) -> None:
        # powershell -Command turns the guard's exit code 2 into 1. Copilot denies a call on any
        # non-zero preToolUse exit. Do not add "; exit $LASTEXITCODE": when python is not found it
        # exits 0, which allows the call.
        shell = ["powershell", "-NoProfile", "-Command", self.copilot_hook["powershell"]]
        code, _ = self.run_hook(shell, self.project, copilot("powershell", {"command": "Remove-Item -Recurse build"}))
        self.assertNotEqual(code, 0)
        code, stderr = self.run_hook(shell, self.project, copilot("powershell", {"command": "ls"}))
        self.assertEqual(code, 0, stderr)
        missing = [*shell[:-1], shell[-1].replace("python ", "python-that-does-not-exist ")]
        code, _ = self.run_hook(missing, self.project, copilot("powershell", {"command": "ls"}))
        self.assertNotEqual(code, 0)

    def test_output_hooks_hide_secrets(self) -> None:
        # Put together here, so that no scanner takes this file for one with a real token in it.
        token = "gh" + "p_" + "a1B2" * 9
        claude_config = json.loads((HOOKS / "claude-settings.json").read_text(encoding="utf-8"))["hooks"]
        copilot_config = json.loads((HOOKS / "copilot-guard.json").read_text(encoding="utf-8"))["hooks"]
        claude_input = {"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_input": {}, "tool_response": {"stdout": f"é {token}"}}
        copilot_input = {"toolName": "bash", "toolArgs": {}, "toolResult": {"resultType": "success", "textResultForLlm": f"é {token}"}}
        environment = {**self.env, "CLAUDE_PROJECT_DIR": str(self.project)}
        cases = []
        if SH:
            cases.append(([SH, "-c", claude_config["PostToolUse"][0]["hooks"][0]["command"]], claude_input))
            cases.append(([SH, "-c", copilot_config["postToolUse"][0]["bash"]], copilot_input))
        if ON_WINDOWS:
            cases.append((["powershell", "-NoProfile", "-Command", copilot_config["postToolUse"][0]["powershell"]], copilot_input))
        for shell, call in cases:
            with self.subTest(shell=shell):
                stdin = json.dumps(call, ensure_ascii=False).encode("utf-8")
                result = subprocess.run(shell, cwd=self.project, input=stdin, capture_output=True, env=environment, timeout=60, check=False)
                self.assertEqual(result.returncode, 0, result.stderr)
                output = json.loads(result.stdout)
                text = output["modifiedResult"]["textResultForLlm"] if "modifiedResult" in output else output["hookSpecificOutput"]["updatedToolOutput"]["stdout"]
                self.assertEqual(text, "é [REDACTED: GitHub token]")

        failure = {"toolName": "bash", "toolArgs": {}, "error": token}
        cases = [([SH, "-c", copilot_config["postToolUseFailure"][0]["bash"]], failure)] if SH else []
        if SH:
            command = claude_config["PostToolUseFailure"][0]["hooks"][0]["command"]
            cases.append(([SH, "-c", command], {"hook_event_name": "PostToolUseFailure", "tool_name": "Bash", "error": token}))
        if ON_WINDOWS:
            cases.append((["powershell", "-NoProfile", "-Command", copilot_config["postToolUseFailure"][0]["powershell"]], failure))
        for shell, call in cases:
            with self.subTest(shell=shell):
                result = subprocess.run(
                    shell, cwd=self.project, input=json.dumps(call).encode(), capture_output=True, env=environment, timeout=60, check=False
                )
                self.assertEqual(result.returncode, 2, result.stderr)  # with 1, Copilot would not show the warning
                self.assertIn(b"GitHub token", result.stdout)
                self.assertNotIn(token.encode(), result.stdout + result.stderr)

    def replace_check(self, body: str) -> None:
        """Give the installed guards a check() that misbehaves, and a shorter time limit to keep the test fast."""
        for folder in (".claude/hooks", ".github/hooks"):
            guard = self.project / folder / "guard.py"
            text = guard.read_text(encoding="utf-8")
            for old, new in (
                ("\nTIME_LIMIT = 5\n", "\nTIME_LIMIT = 1\n"),
                ('\nif __name__ == "__main__":', f'\ndef check(call):\n    {body}\n\n\nif __name__ == "__main__":'),
            ):
                self.assertIn(old, text)
                text = text.replace(old, new)
            guard.write_text(text, encoding="utf-8")

    def hook_commands(self) -> list[tuple[str, list[str], dict[str, str]]]:
        """Every example hook command that runs on this system: its name, shell command and environment."""
        commands: list[tuple[str, list[str], dict[str, str]]] = []
        if SH:
            commands.append(("claude", [SH, "-c", self.claude_command], {"CLAUDE_PROJECT_DIR": str(self.project)}))
            commands.append(("copilot bash", [SH, "-c", self.copilot_hook["bash"]], {}))
        if ON_WINDOWS:
            shell = ["powershell", "-NoProfile", "-Command", self.copilot_hook["powershell"]]
            commands.append(("copilot powershell", shell, {}))
        return commands

    def test_a_guard_that_is_slow_or_crashes_blocks_the_call(self) -> None:
        # Copilot lets a call through when its hook times out, so the guard must answer before that.
        cases = (
            ("import time; time.sleep(60)", "did not finish"),
            ("raise RuntimeError('broken rule')", "broken rule"),
            # This regular expression holds Python's lock, so no Python thread can stop it. Only the exit code is sure.
            ("import re; re.match('(a+)+$', 'a' * 60 + 'b')", ""),
        )
        for body, reason in cases:
            self.replace_check(body)
            for name, shell, env in self.hook_commands():
                with self.subTest(hook=name, body=body):
                    started = time.monotonic()
                    code, stderr = self.run_hook(shell, self.project, claude("Bash", {"command": "ls"}), **env)
                    self.assertNotEqual(code, 0, stderr)
                    self.assertLess(time.monotonic() - started, 9)
                    self.assertIn(reason, stderr)
            for folder in (".claude/hooks", ".github/hooks"):
                shutil.copy2(HOOKS / "guard.py", self.project / folder / "guard.py")

    def test_input_that_never_ends_is_blocked_before_the_hook_times_out(self) -> None:
        with subprocess.Popen(
            [sys.executable, str(HOOKS / "guard.py")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        ) as process:
            assert process.stdin and process.stdout and process.stderr
            process.stdin.write(b'{"tool_name": "Bash"')
            process.stdin.flush()
            try:
                code = process.wait(timeout=9)
            finally:
                process.kill()
            self.assertEqual(code, 2)
            self.assertIn(b"did not finish", process.stderr.read())
            self.assertEqual(json.loads(process.stdout.read())["permissionDecision"], "deny")

    def test_input_is_read_as_utf8_whatever_the_console_encoding(self) -> None:
        guard = [sys.executable, str(HOOKS / "guard.py")]
        allowed = claude("Write", {"file_path": "notes.md", "content": "a “quoted” word"})
        for name, stdin in (("cp1252", allowed), ("byte order mark", b"\xef\xbb\xbf" + allowed)):
            with self.subTest(allowed=name):
                code, stderr = self.run_hook(guard, self.project, stdin, PYTHONIOENCODING="cp1252")
                self.assertEqual(code, 0, stderr)
        secret = claude("Read", {"file_path": "certs/clé.pem"})
        code, stderr = self.run_hook(guard, self.project, secret, PYTHONIOENCODING="cp1252")
        self.assertEqual(code, 2)
        self.assertIn("clé.pem", stderr)
        code, stderr = self.run_hook(guard, self.project, b"\xff\xfe\xfa")
        self.assertEqual(code, 2)
        self.assertIn("could not read", stderr)


if __name__ == "__main__":
    unittest.main()
