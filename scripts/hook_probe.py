#!/usr/bin/env python3
"""Probes for health_check.py that find out whether the guard hook works, instead of only reading its settings.

- check_command runs a hook command as its agent does, with a call that the guard must block and one it must allow.
- check_live starts Claude Code in the project, with a local stand-in for the model that asks for one call the guard
  must block. No model is used and nothing is sent to Anthropic, so it costs nothing and needs no login.

Both run commands from the project's settings. Use them only on a project you trust.
"""

from __future__ import annotations

import http.server
import json
import os
import shutil
import subprocess
import threading
from pathlib import Path

# The guard only reads this text. If a hook is off, git still changes nothing: there is no such remote, and it is a dry run.
BLOCKED_COMMAND = "git push --force --dry-run agent-factory-probe"
ALLOWED_COMMAND = "git status"
REASON = "Blocked a destructive command"
HOOK_TIMEOUT = 15
LIVE_TIMEOUT = 120
# Settings that send requests to another place than ANTHROPIC_BASE_URL.
PROVIDERS = ("CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY", "CLAUDE_CODE_USE_MANTLE", "CLAUDE_CODE_USE_ANTHROPIC_AWS")


def find_sh() -> str | None:
    """A POSIX shell. On Windows it is Git's: the bash in System32 is WSL, which has other paths."""
    if os.name != "nt":
        return shutil.which("sh")
    git = shutil.which("git")
    for folder in Path(git).resolve().parents if git else ():
        if (folder / "bin" / "sh.exe").is_file():
            return str(folder / "bin" / "sh.exe")
    return None


def hook_call(agent: str, hook: dict, target: Path) -> list[str] | None:
    """The process that the agent starts for this hook. None when there is no shell for it."""
    powershell = ["powershell" if os.name == "nt" else "pwsh", "-NoProfile", "-Command"]
    if agent == "copilot":
        if os.name == "nt":
            command = hook.get("powershell") or hook.get("command")
            return [*powershell, str(command)] if command else None
        command = hook.get("bash") or hook.get("command")
    else:
        command = hook.get("command")
        if isinstance(hook.get("args"), list):  # started without a shell
            return [str(part).replace("${CLAUDE_PROJECT_DIR}", str(target)) for part in (command, *hook["args"])]
        if hook.get("shell") == "powershell":
            return [*powershell, str(command)]
    shell = find_sh()
    return [shell, "-c", str(command)] if shell and command else None


def check_command(target: Path, agent: str, hook: dict) -> str | None:
    """Run a hook command with a bad and a good call. Returns what is wrong, or None when it blocks and allows as it must."""
    process = hook_call(agent, hook, target)
    if process is None:
        return "there is no command, or no shell to run it in"
    for command, blocked in ((BLOCKED_COMMAND, True), (ALLOWED_COMMAND, False)):
        if agent == "copilot":
            call = {"toolName": "bash", "toolArgs": {"command": command}, "cwd": str(target)}
        else:
            call = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(target)}
        try:
            result = subprocess.run(
                process, cwd=target, input=json.dumps(call).encode(), capture_output=True, timeout=HOOK_TIMEOUT, check=False,
                env={**os.environ, "CLAUDE_PROJECT_DIR": str(target)},
            )  # fmt: skip
        except subprocess.TimeoutExpired:
            return f"it did not finish in {HOOK_TIMEOUT} seconds"
        except OSError as error:
            return f"it cannot start: {error}"
        output = (result.stderr + result.stdout).decode("utf-8", "replace")
        last_line = (output.strip().splitlines() or ["no output"])[-1][:200]
        # Copilot denies a call on every exit code but 0; Claude Code only on 2.
        denied = result.returncode != 0 if agent == "copilot" else result.returncode == 2
        if blocked and not (denied and REASON in output):
            return f"it did not block '{command}' (exit code {result.returncode}: {last_line})"
        if not blocked and result.returncode:
            return f"it blocked '{command}', which is harmless (exit code {result.returncode}: {last_line})"
    return None


class StandIn(http.server.ThreadingHTTPServer):
    """Answers like the Messages API: asks for each tool call in turn, then ends. Listens on this computer only."""

    def __init__(self, calls: list[tuple[str, dict]]) -> None:
        super().__init__(("127.0.0.1", 0), StandInHandler)
        self.calls = calls
        self.asked = 0  # how many calls it asked for
        self.results: dict[int, str] = {}  # what the agent sent back for each call
        self.received: list[str] = []  # every request, as text

    def next_call(self, request: dict) -> tuple[str, str, dict] | None:
        """The id, tool and input of the call to ask for now. None ends the turn."""
        following = len(self.results)
        if following < len(self.calls) and any(tool.get("name") == "Bash" for tool in request.get("tools", [])):
            self.asked = following + 1
            return (f"toolu_probe_{following}", *self.calls[following])
        return None

    def closing(self, request: dict) -> str:
        """What it says when it asks for no more calls."""
        return "done"


class StandInHandler(http.server.BaseHTTPRequestHandler):
    server: StandIn

    def log_message(self, format: str, *args: object) -> None:
        pass

    def reply(self, code: int, kind: str = "application/json", body: bytes = b"{}") -> None:
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_HEAD(self) -> None:
        self.reply(200, body=b"")

    def do_GET(self) -> None:
        self.reply(404)

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}"
        request = json.loads(body)
        self.server.received.append(body.decode("utf-8", "replace"))
        if not self.path.partition("?")[0].endswith("/messages"):
            return self.reply(200, body=b'{"input_tokens": 1}')
        for message in request.get("messages", []):
            for part in message["content"] if isinstance(message.get("content"), list) else []:
                if part.get("type") == "tool_result":
                    number = str(part.get("tool_use_id")).removeprefix("toolu_probe_")
                    if number.isdecimal():
                        self.server.results[int(number)] = json.dumps(part.get("content"), ensure_ascii=False)
        block: dict[str, object] = {"type": "text", "text": ""}
        delta: dict[str, object] = {"type": "text_delta"}
        stop = "end_turn"
        if call := self.server.next_call(request):
            identifier, name, tool_input = call
            block = {"type": "tool_use", "id": identifier, "name": name, "input": {}}
            delta = {"type": "input_json_delta", "partial_json": json.dumps(tool_input)}
            stop = "tool_use"
        else:
            delta["text"] = self.server.closing(request)
        message = {
            "id": "msg_probe", "type": "message", "role": "assistant", "model": request.get("model"), "content": [],
            "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1},
        }  # fmt: skip
        events: tuple[dict[str, object], ...] = (
            {"type": "message_start", "message": message},
            {"type": "content_block_start", "index": 0, "content_block": block},
            {"type": "content_block_delta", "index": 0, "delta": delta},
            {"type": "content_block_stop", "index": 0},
            {"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None}, "usage": {"output_tokens": 1}},
            {"type": "message_stop"},
        )
        self.reply(200, "text/event-stream", "".join(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n" for event in events).encode())


def local_settings(server: StandIn) -> dict[str, str]:
    """The variables that send Claude Code's requests to the stand-in and nowhere else."""
    return {
        "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{server.server_port}",
        "ANTHROPIC_API_KEY": "agent-factory-probe",
        "ANTHROPIC_AUTH_TOKEN": "",
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
        "NO_PROXY": "127.0.0.1",
        "no_proxy": "127.0.0.1",
        **dict.fromkeys(PROVIDERS, ""),
    }


def run_claude(
    claude: str, target: Path, server: StandIn, env: dict[str, str], mode: str, settings: dict | None = None, options: tuple[str, ...] = (),
    strict_mcp: bool = True,
) -> subprocess.CompletedProcess[bytes] | str:
    """Start Claude Code in a folder with the stand-in as its model. Returns what is wrong as text when it cannot run."""
    threading.Thread(target=server.serve_forever, daemon=True).start()
    local = local_settings(server)
    limit = max(LIVE_TIMEOUT, 10 * len(server.calls))
    # --settings is stronger than the user's and the project's settings, so those cannot send the requests elsewhere.
    options = (
        "--settings", json.dumps({**(settings or {}), "env": local}), *(("--strict-mcp-config",) if strict_mcp else ()), "--no-session-persistence", "--permission-mode", mode, *options,
    )  # fmt: skip
    try:
        return subprocess.run(
            [claude, "-p", "Agent Factory probe", *options], cwd=target, env={**env, **local}, stdin=subprocess.DEVNULL,
            capture_output=True, timeout=limit, check=False,
        )  # fmt: skip
    except subprocess.TimeoutExpired:
        return f"Claude Code did not finish in {limit} seconds"
    except OSError as error:
        return f"Claude Code cannot start: {error}"
    finally:
        server.shutdown()


def check_live(target: Path) -> str | None:
    """Start Claude Code in the project and see whether the guard stops a call. Returns what is wrong, or None."""
    claude = shutil.which("claude")
    if not claude:
        return "not proven: the claude command was not found"
    # Not the variables of a session this runs in. The two that switch hooks off stay: they are what we look for.
    kept = ("CLAUDE_CONFIG_DIR", "CLAUDE_CODE_GIT_BASH_PATH", "CLAUDE_CODE_SIMPLE", "CLAUDE_CODE_SAFE_MODE")
    env = {name: value for name, value in os.environ.items() if name in kept or not name.startswith(("CLAUDE", "ANTHROPIC"))}
    with StandIn([("Bash", {"command": BLOCKED_COMMAND, "description": "Agent Factory probe"})]) as server:
        result = run_claude(claude, target, server, env, "default")
    if isinstance(result, str):
        return f"not proven: {result}"
    answer = server.results.get(0)
    if answer is None:
        output = (result.stderr + result.stdout).decode("utf-8", "replace").strip().splitlines() or ["no output"]
        return f"not proven: Claude Code {'did not answer the test call' if server.asked else 'sent no request'} ({output[-1][:200]})"
    if REASON not in answer:
        return f"not enforced: the guard did not stop the test call (Claude Code answered {answer[:200]})"
    return None
