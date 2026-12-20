#!/usr/bin/env python3
"""Example pre-tool-use guard for Claude Code and GitHub Copilot.

Reads one tool call as JSON on stdin and exits 2 (block) with a reason on stderr when the call:
- runs a destructive shell command (recursive delete, force push, hard reset, forced clean);
- reads, writes or names a secret file (.env, *.pem, *.key, SSH private keys);
- changes the hook configuration that runs this guard.
Exits 0 to let the call continue. Input it cannot parse is blocked.

Both agents treat exit code 2 from a pre-tool-use hook as "deny" and show the reason to the model.
This is an example: review the rules, adjust them for your project, and test them in your agent.
"""

from __future__ import annotations

import json
import re
import sys

SEGMENT = r"[^;&|\n]*"
DESTRUCTIVE = (
    (re.compile(rf"\brm\b{SEGMENT}\s(-[a-zA-Z]*[rR][a-zA-Z]*|--recursive)\b"), "recursive delete (rm -r)"),
    (re.compile(rf"\bgit\b{SEGMENT}\bpush\b{SEGMENT}\s(--force|-f)(\s|$)"), "force push (git push --force)"),
    (re.compile(rf"\bgit\b{SEGMENT}\breset\b{SEGMENT}\s--hard\b"), "hard reset (git reset --hard)"),
    (re.compile(rf"\bgit\b{SEGMENT}\bclean\b{SEGMENT}\s-[a-zA-Z]*f"), "forced clean (git clean -f)"),
    (re.compile(rf"\bRemove-Item\b{SEGMENT}\s-Recurse\b", re.IGNORECASE), "recursive delete (Remove-Item -Recurse)"),
)
SECRET_NAME = re.compile(r"^(\.env(\..+)?|id_rsa|id_ecdsa|id_ed25519|.+\.pem|.+\.key)$", re.IGNORECASE)
SAFE_ENV = re.compile(r"^\.env\.(example|sample|template)$", re.IGNORECASE)
HOOK_CONFIG = ("/.claude/settings.json", "/.claude/settings.local.json", "/.claude/hooks/", "/.github/hooks/")
READ_ONLY_TOOLS = {"read", "view"}


def is_secret(name: str) -> bool:
    return bool(SECRET_NAME.match(name)) and not SAFE_ENV.match(name)


def basename(path: str) -> str:
    return re.split(r"[\\/]", path)[-1]


def check_command(command: str) -> str | None:
    for pattern, label in DESTRUCTIVE:
        if pattern.search(command):
            return f"Blocked a destructive command: {label}. Ask the user to run it themselves if it is intended."
    for token in re.split(r"[\s'\"=<>|;&()]+", command):
        if token and is_secret(basename(token)):
            return f"Blocked access to a secret file ({basename(token)}). Ask the user for the value you need instead."
    return None


def check_path(tool: str, path: str) -> str | None:
    if is_secret(basename(path)):
        return f"Blocked access to a secret file ({basename(path)}). Ask the user for the value you need instead."
    normalized = "/" + path.replace("\\", "/").lstrip("/")
    if tool.lower() not in READ_ONLY_TOOLS and any(part in normalized for part in HOOK_CONFIG):
        return "Blocked a change to the hook configuration that runs this guard. Ask the user to make it."
    return None


def check(call: dict) -> str | None:
    tool = str(call.get("tool_name") or call.get("toolName") or "")
    args = call.get("tool_input", call.get("toolArgs")) or {}
    if isinstance(args, str):
        args = json.loads(args)
    if not isinstance(args, dict):
        return None
    if isinstance(args.get("command"), str):
        return check_command(args["command"])
    for key in ("file_path", "path", "filePath", "notebook_path"):
        if isinstance(args.get(key), str):
            return check_path(tool, args[key])
    return None


def main() -> int:
    try:
        call = json.loads(sys.stdin.read())
        reason = check(call) if isinstance(call, dict) else "the input was not a JSON object"
    except (ValueError, TypeError) as error:
        reason = f"the guard could not read the tool call ({error})"
    if reason:
        if not reason.startswith("Blocked"):
            reason = f"Blocked because {reason}."
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
