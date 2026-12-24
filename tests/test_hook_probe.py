"""The probes of health_check.py. No agent is started: a function stands in for Claude Code."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import hook_probe  # noqa: E402
sys.path.pop(0)

GUARD_REASON = "Blocked a destructive command: force push (git push --force)."


def script_hook(path: Path) -> dict:
    """A hook that is started without a shell, so that the tests need none."""
    return {"command": sys.executable, "args": ["${CLAUDE_PROJECT_DIR}/" + path.name]}


class CheckCommandTests(unittest.TestCase):
    def setUp(self) -> None:
        self.target = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.target, ignore_errors=True)

    def problem(self, code: str) -> str | None:
        hook = self.target / "hook.py"
        hook.write_text(code, encoding="utf-8")
        return hook_probe.check_command(self.target, "claude", script_hook(hook))

    def test_the_real_guard_works(self) -> None:
        shutil.copy2(ROOT / "examples" / "hooks" / "guard.py", self.target / "guard.py")
        self.assertIsNone(hook_probe.check_command(self.target, "claude", script_hook(self.target / "guard.py")))

    def test_the_example_commands_work_in_the_shell_of_each_agent(self) -> None:
        if hook_probe.find_sh() is None:
            self.skipTest("needs a POSIX shell")
        for folder in (".claude/hooks", ".github/hooks"):
            (self.target / folder).mkdir(parents=True)
            shutil.copy2(ROOT / "examples" / "hooks" / "guard.py", self.target / folder / "guard.py")
        # python3 and python, as the commands call them, must be the Python under test.
        shim = self.target / "bin" / "python3"
        shim.parent.mkdir()
        shim.write_text(f'#!/bin/sh\nexec "{Path(sys.executable).as_posix()}" "$@"\n', encoding="utf-8", newline="\n")
        shim.chmod(0o755)
        path = os.pathsep.join([str(shim.parent), str(Path(sys.executable).parent), os.environ["PATH"]])
        claude = json.loads((ROOT / "examples/hooks/claude-settings.json").read_text(encoding="utf-8"))["hooks"]["PreToolUse"][0]["hooks"][0]
        copilot = json.loads((ROOT / "examples/hooks/copilot-guard.json").read_text(encoding="utf-8"))["hooks"]["preToolUse"][0]
        with unittest.mock.patch.dict(os.environ, {"PATH": path}):
            self.assertIsNone(hook_probe.check_command(self.target, "claude", claude))
            self.assertIsNone(hook_probe.check_command(self.target, "copilot", copilot))
            neutral = {**claude, "command": claude["command"] + " || true"}
            self.assertIn("did not block", hook_probe.check_command(self.target, "claude", neutral) or "")

    def test_a_hook_that_does_not_protect_is_reported(self) -> None:
        self.assertIn("did not block", self.problem("pass") or "")
        self.assertIn("did not block", self.problem("raise SystemExit(2)") or "", "blocks, but not with the guard's reason")
        self.assertIn("did not block", self.problem(f"import sys; print({GUARD_REASON!r}); sys.exit(1)") or "", "Claude Code goes on after exit code 1")
        self.assertIn("harmless", self.problem(f"import sys; print({GUARD_REASON!r}); sys.exit(2)") or "", "blocks everything")
        with unittest.mock.patch.object(hook_probe, "HOOK_TIMEOUT", 1):
            self.assertIn("did not finish", self.problem("import time; time.sleep(5)") or "")
        self.assertIn("cannot start", hook_probe.check_command(self.target, "claude", {"command": "no-such-program-here", "args": []}) or "")
        self.assertIn("no command", hook_probe.check_command(self.target, "claude", {}) or "")


class CheckLiveTests(unittest.TestCase):
    """check_live with a stand-in for the claude process that sends requests as Claude Code does."""

    def live(self, answer: str | None, requests: int = 2) -> tuple[str | None, dict]:
        seen: dict = {}

        def claude(arguments: list[str], **options) -> subprocess.CompletedProcess[bytes]:
            seen.update(arguments=arguments, env=options["env"])
            messages: list[dict] = [{"role": "user", "content": "x"}]
            for _ in range(requests):
                body = json.dumps({"model": "m", "messages": messages, "tools": [{"name": "Bash"}]}).encode()
                url = options["env"]["ANTHROPIC_BASE_URL"] + "/v1/messages?beta=true"
                # Without the proxy of this computer, if it has one.
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                with opener.open(urllib.request.Request(url, body, {"Content-Type": "application/json"}), timeout=10) as reply:
                    seen["reply"] = reply.read().decode()
                if answer is not None:
                    messages.append({"role": "user", "content": [{"type": "tool_result", "tool_use_id": "toolu_probe_0", "content": answer}]})
            return subprocess.CompletedProcess(arguments, 0, b"done", b"")

        with unittest.mock.patch.object(hook_probe.shutil, "which", return_value="claude"):
            with unittest.mock.patch.object(hook_probe.subprocess, "run", claude):
                return hook_probe.check_live(ROOT), seen

    def test_a_call_that_the_guard_stops_is_enforced(self) -> None:
        problem, seen = self.live(f"PreToolUse:Bash hook error: {GUARD_REASON}")
        self.assertIsNone(problem)
        self.assertIn("end_turn", seen["reply"], "the call is asked for once")

    def test_the_stand_in_asks_for_each_call_in_turn(self) -> None:
        with hook_probe.StandIn([("Bash", {"command": "one"}), ("Read", {"file_path": "two"})]) as server:
            hook_probe.threading.Thread(target=server.serve_forever, daemon=True).start()
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            messages: list[dict] = [{"role": "user", "content": "x"}]
            for number, expected in enumerate(("one", "two", "end_turn")):
                body = json.dumps({"messages": messages, "tools": [{"name": "Bash"}]}).encode()
                with opener.open(f"http://127.0.0.1:{server.server_port}/v1/messages", body, timeout=10) as reply:
                    self.assertIn(expected, reply.read().decode())
                messages.append({"role": "user", "content": [{"type": "tool_result", "tool_use_id": f"toolu_probe_{number}", "content": f"r{number}"}]})
            server.shutdown()
        self.assertEqual(server.results, {0: '"r0"', 1: '"r1"'})

    def test_a_stand_in_can_choose_its_own_next_call(self) -> None:
        class Chooses(hook_probe.StandIn):
            def next_call(self, request: dict) -> tuple[str, str, dict] | None:
                return ("own_id", "Read", {"file_path": "chosen"}) if request["messages"][0]["content"] == "go" else None

        with Chooses([]) as server:
            hook_probe.threading.Thread(target=server.serve_forever, daemon=True).start()
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            for content, expected in (("go", ("own_id", "chosen", "tool_use")), ("stop", ("end_turn",))):
                body = json.dumps({"messages": [{"role": "user", "content": content}]}).encode()
                with opener.open(f"http://127.0.0.1:{server.server_port}/v1/messages", body, timeout=10) as reply:
                    text = reply.read().decode()
                for part in expected:
                    self.assertIn(part, text)
            server.shutdown()

    def test_the_mcp_servers_of_a_project_start_only_when_asked_for(self) -> None:
        for options, expected in (({}, True), ({"strict_mcp": False}, False)):
            with unittest.mock.patch.object(hook_probe.subprocess, "run") as run, hook_probe.StandIn([]) as server:
                hook_probe.run_claude("claude", ROOT, server, {}, "default", **options)
            self.assertEqual("--strict-mcp-config" in run.call_args.args[0], expected)

    def test_everything_else_is_not_proven(self) -> None:
        for answer, message in (
            ("This command requires approval", "not enforced"), ("fatal: 'agent-factory-probe' does not appear to be a git repository", "not enforced"),
        ):  # fmt: skip
            with self.subTest(answer=answer):
                self.assertIn(message, self.live(answer)[0] or "")
        self.assertIn("sent no request", self.live(None, requests=0)[0] or "")
        self.assertIn("did not answer", self.live(None, requests=1)[0] or "")
        with unittest.mock.patch.object(hook_probe.shutil, "which", return_value=None):
            self.assertIn("not found", hook_probe.check_live(ROOT) or "")

    def test_requests_stay_on_this_computer(self) -> None:
        with unittest.mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "real", "CLAUDE_CODE_OAUTH_TOKEN": "real", "CLAUDE_CODE_USE_BEDROCK": "1", "CLAUDE_CODE_SIMPLE": "1"}):
            _, seen = self.live("x")
        self.assertNotIn("real", seen["env"].values())
        self.assertFalse(seen["env"]["CLAUDE_CODE_USE_BEDROCK"])
        self.assertEqual(seen["env"]["CLAUDE_CODE_SIMPLE"], "1", "it switches hooks off, which the probe must see")
        settings = json.loads(seen["arguments"][seen["arguments"].index("--settings") + 1])
        for values in (seen["env"], settings["env"]):
            self.assertTrue(values["ANTHROPIC_BASE_URL"].startswith("http://127.0.0.1:"))
        self.assertIn("--no-session-persistence", seen["arguments"])

    def test_the_test_call_is_harmless(self) -> None:
        result = subprocess.run(["git", *hook_probe.BLOCKED_COMMAND.split()[1:]], cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--dry-run", hook_probe.BLOCKED_COMMAND)


if __name__ == "__main__":
    unittest.main()
