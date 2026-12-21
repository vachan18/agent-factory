#!/usr/bin/env python3
"""Example pre-tool-use guard for Claude Code and GitHub Copilot.

Reads one tool call as JSON on stdin and exits 2 (block) with a reason on stderr when the call:
- runs a destructive shell command (recursive delete, including PowerShell's and cmd's; force push,
  including a +refspec; hard reset; forced clean);
- reads, writes or names a secret file (.env, *.env, *.pem, *.key, SSH private keys), or searches
  with a file pattern (glob) that can match one;
- changes the hook configuration that runs this guard, with a file tool or a shell command.
Exits 0 to let the call continue. Input it cannot parse is blocked.

Both agents treat exit code 2 from a pre-tool-use hook as "deny" and show the reason to the model.
This is an example: review the rules, adjust them for your project, and test them in your agent.
"""

from __future__ import annotations

import fnmatch
import json
import re
import sys

SEGMENT = r"[^;&|\n]*"
DESTRUCTIVE = (
    # A bundle of rm's own short options (-f -i -I -r -R -d -v) with -r or -R in it, such as -rf. PowerShell
    # parameters such as -Force are not rm options; its rm -Recurse is caught by the Remove-Item rule below.
    (re.compile(rf"\brm\b{SEGMENT}\s(-[fiIdv]*[rR][fiIrRdv]*|--recursive)\b"), "recursive delete (rm -r)"),
    (re.compile(rf"\bgit\b{SEGMENT}\bpush\b{SEGMENT}\s(--force|-[a-zA-Z]*f[a-zA-Z]*)(\s|$)"), "force push (git push --force)"),
    (re.compile(rf"\bgit\b{SEGMENT}\bpush\b{SEGMENT}\s\+\S"), "force push (git push +refspec)"),
    (re.compile(rf"\bgit\b{SEGMENT}\breset\b{SEGMENT}\s--hard\b"), "hard reset (git reset --hard)"),
    (re.compile(rf"\bgit\b{SEGMENT}\bclean\b{SEGMENT}\s-[a-zA-Z]*f"), "forced clean (git clean -f)"),
    # PowerShell accepts any prefix of a parameter name (-r, -rec) and has aliases for Remove-Item.
    (
        re.compile(rf"\b(Remove-Item|ri|rm|del|erase|rd|rmdir)\b{SEGMENT}\s-r(e(c(u(r(se?)?)?)?)?)?\b", re.IGNORECASE),
        "recursive delete (Remove-Item -Recurse)",
    ),
    (re.compile(rf"\b(rmdir|rd|del|erase)\b{SEGMENT}\s/s\b", re.IGNORECASE), "recursive delete (rmdir /s, del /s)"),
)
SECRET_NAME = re.compile(r"^(\.env(\..+)?|.+\.env|id_rsa|id_ecdsa|id_ed25519|.+\.pem|.+\.key)$", re.IGNORECASE)
SAFE_ENV = re.compile(r"^\.env\.(example|sample|template)$", re.IGNORECASE)
SECRET_EXAMPLES = (".env", ".env.local", "prod.env", "id_rsa", "id_ecdsa", "id_ed25519", "server.pem", "signing.key")
HOOK_CONFIG = ("/.claude/settings.json", "/.claude/settings.local.json", "/.claude/hooks/", "/.github/hooks/")
HOOK_CONFIG_PATHS = tuple(part.strip("/") for part in HOOK_CONFIG)
READ_ONLY_TOOLS = {"read", "view"}
# Shell commands that can change a file they name. Reading the hook config in the shell is allowed.
SHELL_WRITE = re.compile(
    r"(^|[\s;&|(])(cp|mv|rm|tee|touch|truncate|ln|install|dd|chmod|copy|move|del|erase|ren|Copy-Item|Move-Item|"
    r"Remove-Item|Rename-Item|Set-Content|Add-Content|Clear-Content|Out-File|New-Item)\b|\bsed\b[^;&|\n]*\s-i",
    re.IGNORECASE,
)
REDIRECT_TARGET = re.compile(r">+\s*['\"]?([^\s'\";&|]+)")


def is_secret(name: str) -> bool:
    return bool(SECRET_NAME.match(name)) and not SAFE_ENV.match(name)


def basename(path: str) -> str:
    return re.split(r"[\\/]", path)[-1]


def check_command(command: str) -> str | None:
    for pattern, label in DESTRUCTIVE:
        if pattern.search(command):
            return f"Blocked a destructive command: {label}. Ask the user to run it themselves if it is intended."
    if changes_hook_config(command):
        return "Blocked a change to the hook configuration that runs this guard. Ask the user to make it."
    for token in re.split(r"[\s'\"=<>|;&()]+", command):
        if token and is_secret(basename(token)):
            return f"Blocked access to a secret file ({basename(token)}). Ask the user for the value you need instead."
    return None


def changes_hook_config(command: str) -> bool:
    """True when a shell command redirects into, or runs a file-changing command on, the hook config."""
    normalized = command.replace("\\", "/")
    if any(path in target for target in REDIRECT_TARGET.findall(normalized) for path in HOOK_CONFIG_PATHS):
        return True
    return bool(SHELL_WRITE.search(normalized)) and any(path in normalized for path in HOOK_CONFIG_PATHS)


def check_path(tool: str, path: str) -> str | None:
    if is_secret(basename(path)):
        return f"Blocked access to a secret file ({basename(path)}). Ask the user for the value you need instead."
    normalized = "/" + path.replace("\\", "/").lstrip("/")
    if tool.lower() not in READ_ONLY_TOOLS and any(part in normalized for part in HOOK_CONFIG):
        return "Blocked a change to the hook configuration that runs this guard. Ask the user to make it."
    return None


def check_glob(pattern: str) -> str | None:
    """Block a search file pattern, such as Grep's glob, that can match a secret file name."""
    name = basename(pattern).lower()
    head, brace, rest = name.partition("{")
    options = [name]
    if brace and "}" in rest:
        inner, _, tail = rest.partition("}")
        options = [head + part + tail for part in inner.split(",")]
    if any(fnmatch.fnmatchcase(example, option) for option in options for example in SECRET_EXAMPLES):
        return f"Blocked a search whose file pattern can match a secret file ({pattern}). Ask the user for the value you need instead."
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
            reason = check_path(tool, args[key])
            if reason:
                return reason
            break
    if isinstance(args.get("glob"), str):
        return check_glob(args["glob"])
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
