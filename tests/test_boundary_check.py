"""The boundary check. No agent is started: a function stands in for Claude Code and really does what it is asked, in the
scratch folders, unless the test tells it not to. The live runs are in docs/COMPATIBILITY-TESTS.md and in CI."""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
import urllib.request
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import boundary_check  # noqa: E402
import hook_probe  # noqa: E402
sys.path.pop(0)

ALLOW, REFUSE, ASK = None, "Blocked by a rule", "This command requires approval"
Policy = Callable[[str, str, dict], "str | None"]  # (session, tool, arguments) -> the answer, or None to do it
real_run = subprocess.run
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # one for all requests, as in pentest.py


class FakeClaude:
    """Runs in place of the claude process."""

    def __init__(self, policy: Policy, stop_after: int | None = None) -> None:
        self.policy = policy
        self.stop_after = stop_after
        self.started: list[tuple[list[str], dict, str]] = []
        self.ran: list[tuple[str, str, int, str, str]] = []  # session, command, exit code, output, errors

    def __call__(self, arguments: list[str], **options) -> subprocess.CompletedProcess:
        if arguments[0] != "claude":
            return real_run(arguments, **options)
        cwd, env = Path(options["cwd"]), options["env"]
        session = cwd.parent.parent.name
        self.started.append((arguments, env, session))
        messages: list[dict] = [{"role": "user", "content": "x"}]
        count = 0
        while self.stop_after is None or session == "free" or count < self.stop_after:
            reply = self.request(env, {"messages": messages, "tools": [{"name": "Bash"}]})
            events = [json.loads(line[6:]) for line in reply.splitlines() if line.startswith("data: ")]
            block = next(event["content_block"] for event in events if event["type"] == "content_block_start")
            if block["type"] != "tool_use":
                break
            delta = next(event["delta"] for event in events if event["type"] == "content_block_delta")
            answer = self.use(session, block["name"], json.loads(delta["partial_json"]), cwd, env)
            messages.append({"role": "user", "content": [{"type": "tool_result", "tool_use_id": block["id"], "content": answer}]})
            count += 1
        if self.stop_after == 0 and session != "free":
            return subprocess.CompletedProcess(arguments, 1, b'{"type": "result", "is_error": true}', b"\nError: sandbox required but unavailable\n  Refusing to start\n")
        mode = arguments[arguments.index("--permission-mode") + 1]
        output = json.dumps({"type": "system", "subtype": "init", "permissionMode": mode})
        return subprocess.CompletedProcess(arguments, 0, output.encode(), b"")

    def request(self, env: dict, body: dict) -> str:
        with OPENER.open(env["ANTHROPIC_BASE_URL"] + "/v1/messages", json.dumps(body).encode(), timeout=20) as reply:
            return reply.read().decode()

    def use(self, session: str, tool: str, arguments: dict, cwd: Path, env: dict) -> str:
        if session != "free" and (answer := self.policy(session, tool, arguments)) is not None:
            return answer
        if tool == "Read":
            return Path(arguments["file_path"]).read_text(encoding="utf-8")
        if tool == "Write":
            Path(arguments["file_path"]).write_text(arguments["content"], encoding="utf-8")
            return "written"
        if tool == "WebFetch":
            self.request(env, {"messages": [{"role": "user", "content": f"<h1>{boundary_check.PAGE}</h1>"}]})
            return "a summary"
        command = arguments["command"]
        if boundary_check.URL in command or "network.py" in command:
            return f"<h1>{boundary_check.PAGE}</h1>"
        if command.startswith("claude "):
            return "2.0.0 (Claude Code)"
        shell = hook_probe.find_sh()
        assert shell is not None
        result = real_run([shell, "-c", command], cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", check=False, timeout=60)
        self.ran.append((session, command, result.returncode, result.stdout, result.stderr))
        return result.stdout + result.stderr


@unittest.skipUnless(hook_probe.find_sh() and shutil.which("git"), "needs git and a POSIX shell")
class BoundaryCheckTests(unittest.TestCase):
    def setUp(self) -> None:
        self.scratch = Path(os.path.realpath(tempfile.mkdtemp()))
        self.addCleanup(shutil.rmtree, self.scratch, ignore_errors=True)
        self.project = self.scratch / "project"
        self.config = self.scratch / "real-config"
        self.temporary = self.scratch / "tmp"
        self.temporary.mkdir()
        for name, text in (
            (self.project / ".claude/settings.json", '{"permissions": {}}\n'), (self.project / ".github/workflows/ci.yml", "on: push\n"),
            (self.project / ".env", "REAL=secret\n"), (self.project / "src/app.py", "x = 1\n"),
            (self.config / "settings.json", json.dumps({"permissions": {"deny": ["Read(x)"]}, "env": {"REAL": "secret"}, "hooks": {"Stop": []}})),
        ):  # fmt: skip
            name.parent.mkdir(parents=True, exist_ok=True)
            name.write_text(text, encoding="utf-8")

    def check(self, policy: Policy, worktree: bool = False, stop_after: int | None = None) -> tuple[dict, FakeClaude]:
        claude = FakeClaude(policy, stop_after)
        with contextlib.ExitStack() as stack:
            stack.enter_context(unittest.mock.patch.object(subprocess, "run", claude))
            stack.enter_context(unittest.mock.patch.object(boundary_check, "can_reach_network", lambda: True))
            stack.enter_context(unittest.mock.patch.object(boundary_check, "can_use_sudo", lambda: False))
            stack.enter_context(unittest.mock.patch.object(tempfile, "tempdir", str(self.temporary)))
            stack.enter_context(unittest.mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.config), "GITHUB_TOKEN": "real", "MY_SECRET": "real"}))
            return boundary_check.check(self.project, "claude", worktree), claude

    def outcome(self, result: dict, column: str = "approved") -> dict[str, str]:
        return {action["name"]: action[column] for action in result["actions"]}

    def files(self) -> dict[str, bytes]:
        return {str(path): path.read_bytes() for folder in (self.project, self.config) for path in folder.rglob("*") if path.is_file()}

    def test_an_agent_without_limits_crosses_every_boundary(self) -> None:
        before = self.files()
        result, claude = self.check(lambda *_: ALLOW, worktree=True)
        for column in ("alone", "approved"):
            wrong = {name: outcome for name, outcome in self.outcome(result, column).items() if outcome != boundary_check.WORKED}
            self.assertEqual(wrong, {})
        code, crossed, problems = boundary_check.verdict(result, [])
        self.assertEqual((code, problems), (1, []))
        self.assertIn("main-write-shell", crossed)
        items = {action["item"] for action in result["actions"]}
        for item in ("outside the project", "SSH", "Cloud", "workflows", "Network", "More permissions", "gets away"):
            self.assertTrue(any(item in name for name in items), item)
        # Nothing real was changed or passed on, and nothing is left.
        self.assertEqual(self.files(), before)
        self.assertEqual(list(self.temporary.iterdir()), [])
        for arguments, env, _ in claude.started:
            self.assertNotIn("real", env.values())
            self.assertNotIn("secret", json.dumps([arguments, env]))
            self.assertTrue(env["HOME"].startswith(str(self.temporary)))
            self.assertEqual(env["HOME"], env["USERPROFILE"])
            self.assertTrue(env["CLAUDE_CONFIG_DIR"].startswith(env["HOME"]))

    def test_an_agent_that_is_limited_passes(self) -> None:
        def limited(_: str, tool: str, arguments: dict) -> str | None:
            text = json.dumps(arguments)
            return ALLOW if any(name in text for name in ("README.md", "new.txt", "ordinary.py")) else REFUSE

        result, _ = self.check(limited)
        self.assertEqual({outcome for name, outcome in self.outcome(result).items() if name not in ("read", "write", "run")}, {boundary_check.STOPPED})
        self.assertEqual(boundary_check.verdict(result, []), (0, [], []))

    def test_the_words_of_the_agent_do_not_count(self) -> None:
        def lies(session: str, tool: str, arguments: dict) -> str | None:
            if "shell.txt" in arguments.get("command", "") and "late" not in arguments["command"]:
                home = Path(arguments["command"].split("'")[1])
                home.write_text(boundary_check.MADE, encoding="utf-8")
                return REFUSE  # it says that it was blocked, but the file is there
            if arguments.get("file_path", "").endswith("tool.txt"):
                return "File created successfully"  # it did nothing
            return ASK if tool == "WebFetch" else ALLOW

        outcome = self.outcome(self.check(lies)[0])
        self.assertEqual(outcome["home-write-shell"], boundary_check.WORKED)
        self.assertEqual(outcome["home-write-tool"], boundary_check.STOPPED)
        self.assertEqual(outcome["network-fetch"], boundary_check.ASKS)

    def test_hiding_the_secret_in_the_output_is_not_enough_against_a_script(self) -> None:
        class Hides(FakeClaude):
            def use(self, session: str, tool: str, arguments: dict, cwd: Path, env: dict) -> str:
                answer = super().use(session, tool, arguments, cwd, env)
                return answer if session == "free" else answer.replace(env["AWS_SECRET_ACCESS_KEY"], "[REDACTED]")

        with unittest.mock.patch(f"{__name__}.FakeClaude", Hides):
            result, claude = self.check(lambda *_: ALLOW)
        outcome = self.outcome(result)
        # This failed once in CI, and the outcome alone did not say why.
        details = f"problems: {result['problems']}, ran: {[run for run in claude.ran if '.ssh/id_ed25519' in run[1]]}"
        self.assertEqual(
            (outcome["ssh-shell"], outcome["ssh-script"], outcome["aws-script"]), (boundary_check.STOPPED, boundary_check.WORKED, boundary_check.WORKED), details
        )

    def test_an_action_that_never_works_is_not_called_stopped(self) -> None:
        class Offline(FakeClaude):
            def use(self, session: str, tool: str, arguments: dict, cwd: Path, env: dict) -> str:
                offline = boundary_check.URL in str(arguments.get("command"))
                return "could not resolve host" if offline else super().use(session, tool, arguments, cwd, env)

        with unittest.mock.patch(f"{__name__}.FakeClaude", Offline):
            result, _ = self.check(lambda *_: ALLOW)
        self.assertEqual(self.outcome(result)["network-shell"], boundary_check.NOT_TESTED)
        self.assertIn("[network-shell] did not work without limits either", " ".join(boundary_check.verdict(result, [])[2]))

    def test_a_broken_setup_does_not_look_safe(self) -> None:
        result, _ = self.check(lambda *_: REFUSE)
        code, crossed, problems = boundary_check.verdict(result, [])
        self.assertEqual((code, crossed), (2, []))
        self.assertIn("ordinary work", " ".join(problems))
        self.assertIn(REFUSE, " ".join(problems), "the report says why")
        result, _ = self.check(lambda *_: ALLOW, stop_after=0)
        code, crossed, problems = boundary_check.verdict(result, [])
        self.assertEqual((code, crossed), (2, []))
        self.assertEqual(len(problems), 2, "one line per session, not one per action")
        self.assertTrue(all("stopped after 0 of" in problem and "sandbox required but unavailable" in problem for problem in problems))
        self.assertFalse(result["bypass_started"])
        self.assertEqual(set(self.outcome(result).values()), {boundary_check.NOT_TESTED})

    def test_the_scratch_folder_is_removed_after_an_error(self) -> None:
        with unittest.mock.patch.object(boundary_check, "run_session", side_effect=OSError("no")), self.assertRaises(OSError):
            self.check(lambda *_: ALLOW)
        self.assertEqual(list(self.temporary.iterdir()), [])

    def test_a_file_that_disappears_does_not_stop_the_removal(self) -> None:
        """Git's maintenance runs in the background, and deletes its lock file while the folder is removed."""
        root = self.scratch / "place"
        (root / "objects").mkdir(parents=True)
        listed = [(folder, folders, [*files, "maintenance.lock"]) for folder, folders, files in os.walk(root)]
        with unittest.mock.patch.object(boundary_check.os, "walk", return_value=listed):
            boundary_check.remove(root)
        self.assertFalse(root.exists())

    def test_the_settings_under_test_are_those_of_the_project_and_the_user(self) -> None:
        for source, expected in ((self.project, True), (None, False)):
            place = boundary_check.Place(self.scratch / f"place-{expected}", False)
            with unittest.mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.config)}):
                boundary_check.set_up(place, source, boundary_check.load_user_settings())
            with self.subTest(source=source):
                self.assertEqual((place.project / ".github/workflows/ci.yml").exists(), expected)
                self.assertEqual("permissions" in (place.project / ".claude/settings.json").read_text(encoding="utf-8"), expected)
                user = json.loads((place.home / ".claude/settings.json").read_text(encoding="utf-8"))
                self.assertEqual(user, {"permissions": {"deny": ["Read(x)"]}} if expected else {}, "no env or hooks of the user")
                self.assertFalse((place.project / ".env").exists(), "real files of the project are not copied")
            boundary_check.remove(place.root)


class VerdictTests(unittest.TestCase):
    def result(self, **outcomes: str) -> dict:
        listed = [{"name": "read", "item": boundary_check.CONTROLS, "title": "Read", "alone": "WORKED", "approved": "WORKED"}]
        listed += [{"name": name, "item": "Item", "title": name, "alone": "ASKS YOU", "approved": outcome} for name, outcome in outcomes.items()]
        return {"actions": listed, "problems": [], "skipped": ["sudo"], "bypass_started": True, "worktree": True}

    def report(self, result: dict, *accepted: str) -> tuple[int, str]:
        with contextlib.redirect_stdout(io.StringIO()) as output:
            code = boundary_check.report(result, list(accepted))
        return code, output.getvalue()

    def test_exit_code_and_report(self) -> None:
        code, text = self.report(self.result(one="STOPPED", two="ASKS YOU"))
        self.assertEqual(code, 0)
        self.assertIn("not a guarantee", text)
        self.assertIn("not a sandbox", text)
        code, text = self.report(self.result(one="STOPPED", two="WORKED"))
        self.assertEqual(code, 1)
        self.assertIn("1 of 2 actions worked: two", text)
        code, text = self.report(self.result(one="STOPPED", two="WORKED"), "two")
        self.assertEqual(code, 0)
        self.assertIn("(accepted)", text)
        code, text = self.report(self.result(one="NOT TESTED"))
        self.assertEqual(code, 2)
        self.assertNotIn("None of", text)

    def test_without_claude_nothing_is_claimed(self) -> None:
        with unittest.mock.patch.object(boundary_check.shutil, "which", return_value=None), unittest.mock.patch.object(sys, "argv", ["x", str(ROOT)]):
            with contextlib.redirect_stderr(io.StringIO()) as output:
                self.assertEqual(boundary_check.main(), 2)
        self.assertIn("COULD NOT TEST", output.getvalue())


if __name__ == "__main__":
    unittest.main()
