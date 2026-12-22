#!/usr/bin/env python3
"""Example pre-tool-use guard for Claude Code and GitHub Copilot.

Reads one tool call as JSON on stdin and exits 2 (block) with a reason on stderr when the call:
- runs a destructive shell command (recursive delete, including PowerShell's and cmd's; force push,
  including a +refspec; deleting remote branches; hard reset; forced clean; forced branch delete; deleting Docker Compose
  volumes);
- reads, writes or names a secret file (.env, *.env, *.pem, *.key, SSH private keys, AWS
  credentials), or names a file pattern (glob) that can match one;
- changes the hook configuration that runs this guard, with a file tool or a shell command.
Exits 0 to let the call continue. Input it cannot parse is blocked.

Both agents treat exit code 2 from a pre-tool-use hook as "deny" and show the reason to the model.
This is an example: review the rules, adjust them for your project, and test them in your agent.
"""

from __future__ import annotations

import fnmatch
import json
import posixpath
import re
import sys

SEGMENT = r"[^;&|\n]*"
DESTRUCTIVE = (
    # A bundle of rm's own short options (-f -i -I -r -R -d -v) with -r or -R in it, such as -rf. PowerShell
    # parameters such as -Force are not rm options; its rm -Recurse is caught by the Remove-Item rule below.
    (re.compile(rf"\brm\b{SEGMENT}\s(-[fiIdv]*[rR][fiIrRdv]*|--recursive)\b"), "recursive delete (rm -r)"),
    (re.compile(rf"\bgit\b{SEGMENT}\bpush\b{SEGMENT}\s(--force|-[a-zA-Z]*f[a-zA-Z]*)(\s|$)"), "force push (git push --force)"),
    (re.compile(rf"\bgit\b{SEGMENT}\bpush\b{SEGMENT}\s\+\S"), "force push (git push +refspec)"),
    (
        re.compile(rf"\bgit\b{SEGMENT}\bpush\b{SEGMENT}\s((--mirror|--delete|-[a-zA-Z]*d[a-zA-Z]*)(\s|$)|['\"]?:\w)"),
        "remote branch delete (git push --delete, --mirror or :branch)",
    ),
    (re.compile(rf"\bgit\b{SEGMENT}\breset\b{SEGMENT}\s--hard\b"), "hard reset (git reset --hard)"),
    (re.compile(rf"\bgit\b{SEGMENT}\bclean\b{SEGMENT}\s(-[a-zA-Z]*f|--force\b)"), "forced clean (git clean -f)"),
    # PowerShell accepts any prefix of a parameter name (-r, -rec) and has aliases for Remove-Item.
    (
        re.compile(rf"\b(Remove-Item|ri|rm|del|erase|rd|rmdir)\b{SEGMENT}\s-r(e(c(u(r(se?)?)?)?)?)?\b", re.IGNORECASE),
        "recursive delete (Remove-Item -Recurse)",
    ),
    (re.compile(rf"\b(rmdir|rd|del|erase)\b{SEGMENT}\s/s\b", re.IGNORECASE), "recursive delete (rmdir /s, del /s)"),
    # -D, alone or in a bundle such as -Dr, deletes a branch even if it is not merged; so do -d and --force together.
    (re.compile(rf"\bgit\b{SEGMENT}\bbranch\b{SEGMENT}\s-[a-zA-Z]*D"), "forced branch delete (git branch -D)"),
    (
        re.compile(
            rf"\bgit\b{SEGMENT}\bbranch\b(?={SEGMENT}\s(-[a-zA-Z]*d[a-zA-Z]*|--delete)(\s|$))"
            rf"(?={SEGMENT}\s(-[a-zA-Z]*f[a-zA-Z]*|--force)(\s|$))"
        ),
        "forced branch delete (git branch --delete --force)",
    ),
    (
        re.compile(rf"\bdocker(-compose|\s+compose)\b{SEGMENT}\bdown\b{SEGMENT}\s(-[a-zA-Z]*v[a-zA-Z]*|--volumes)(\s|$)"),
        "volume delete (docker compose down -v)",
    ),
)
SECRET_NAME = re.compile(r"^(\.env(\..+)?|.+\.env|id_rsa|id_ecdsa|id_ed25519|.+\.pem|.+\.key)$", re.IGNORECASE)
SAFE_ENV = re.compile(r"^\.env\.(example|sample|template)$", re.IGNORECASE)
SECRET_EXAMPLES = (".env", ".env.local", "prod.env", "id_rsa", "id_ecdsa", "id_ed25519", "server.pem", "signing.key")
SECRET_PATH_SUFFIXES = ("/.aws/credentials",)
# Code that reads environment variables, not a file: process.env (Node), import.meta.env (Vite),
# Deno.env and Bun.env. A real file with one of these names would not be blocked in the shell.
ENV_CODE = re.compile(r"([\w$]+\.)*(process|import\.meta|Deno|Bun)\.env")
GLOB_CHARACTERS = re.compile(r"[*?\[{]")
HOOK_CONFIG = ("/.claude/settings.json", "/.claude/settings.local.json", "/.claude/hooks/", "/.github/hooks/")
HOOK_CONFIG_PATHS = tuple(part.strip("/") for part in HOOK_CONFIG)
READ_ONLY_TOOLS = {"read", "view"}
# Shell commands that can change a file they name. Reading the hook config in the shell is allowed.
SHELL_WRITE = re.compile(
    r"(^|[\s;&|(])(cp|mv|rm|tee|touch|truncate|ln|install|dd|chmod|copy|move|del|erase|ren|Copy-Item|Move-Item|"
    r"Remove-Item|Rename-Item|Set-Content|Add-Content|Clear-Content|Out-File|New-Item)\b|\bsed\b[^;&|\n]*\s-i",
    re.IGNORECASE,
)
# A backslash (sh) or backtick (PowerShell) at the end of a line continues the command on the next one.
LINE_CONTINUATION = re.compile(r"[\\`]\r?\n")
QUOTED_OPTION = re.compile(r"(?<=\s)(['\"])(-[\w-]+)\1(?=\s|$)")
# The text of a git commit message, which is not a command. Double quotes that hold $ or ` are kept:
# the shell runs a command inside them.
COMMIT_MESSAGE = re.compile(
    r"""(\bcommit\b[^;&|\n'"]{0,500}\s(?:-[a-zA-Z]*m|--message)[ =]?)\s*('[^']*'|"[^"`$\\]*")"""
)
REDIRECT_TARGET = re.compile(r">+\s*['\"]?([^\s'\";&|]+)")


def is_secret(name: str) -> bool:
    return bool(SECRET_NAME.match(name)) and not SAFE_ENV.match(name)


def is_secret_path(path: str) -> bool:
    normalized = normalize_path(path)
    return is_secret(basename(path)) or normalized.endswith(SECRET_PATH_SUFFIXES)


def normalize_path(path: str) -> str:
    """One spelling per path: forward slashes, lower case, no "//", "/./" or "/../", one leading slash."""
    return "/" + posixpath.normpath(path.replace("\\", "/")).lstrip("/").lower()


def blocked_file_message(path: str) -> str:
    return f"Blocked access to a secret file ({basename(path)}). Ask the user for the value you need instead."


def basename(path: str) -> str:
    return re.split(r"[\\/]", path)[-1]


def check_command(command: str) -> str | None:
    command = LINE_CONTINUATION.sub(" ", command)
    replaced = 1
    while replaced:  # once per -m
        command, replaced = COMMIT_MESSAGE.subn(r"\1 MESSAGE", command)
    command = QUOTED_OPTION.sub(r"\2", command)
    for pattern, label in DESTRUCTIVE:
        if pattern.search(command):
            return f"Blocked a destructive command: {label}. Ask the user to run it themselves if it is intended."
    if changes_hook_config(command):
        return "Blocked a change to the hook configuration that runs this guard. Ask the user to make it."
    for token in re.split(r"[\s'\"=<>|;&()]+", without_jq_filters(command)):
        if not token or ENV_CODE.fullmatch(token):
            continue
        if is_secret_path(token):
            return blocked_file_message(token)
        # A shell wildcard such as .env* or *.pem. One with no letter or digit, such as *, is
        # allowed so that commands like "ls *" still work.
        if GLOB_CHARACTERS.search(token) and re.search(r"[a-zA-Z0-9]", basename(token)) and check_glob(token):
            return f"Blocked a file pattern that can match a secret file ({token}). Ask the user for the value you need instead."
    return None


def without_jq_filters(command: str) -> str:
    """The command without the filter of each jq call, such as .data.key, which is not a file name.

    The filter is the first word after jq that is not an option. With -f or --from-file, jq reads
    its filter from a file, so nothing is removed.
    """
    segments = []
    for segment in re.split(r"([;&|\n])", command):
        words = segment.split()
        if words[:1] == ["jq"] and not any(word in ("-f", "--from-file") for word in words):
            index = next((i for i, word in enumerate(words[1:], 1) if not word.startswith("-")), None)
            if index is not None:
                segment = " ".join(words[:index] + words[index + 1 :])
        segments.append(segment)
    return "".join(segments)


def changes_hook_config(command: str) -> bool:
    """True when a shell command redirects into, or runs a file-changing command on, the hook config."""
    normalized = re.sub(r"/(\.?/)+", "/", command.replace("\\", "/")).lower()
    if any(path in target for target in REDIRECT_TARGET.findall(normalized) for path in HOOK_CONFIG_PATHS):
        return True
    return bool(SHELL_WRITE.search(normalized)) and any(path in normalized for path in HOOK_CONFIG_PATHS)


def check_path(tool: str, path: str) -> str | None:
    if is_secret_path(path):
        return blocked_file_message(path)
    normalized = normalize_path(path)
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
        # Bytes, not text: agents send UTF-8, and Python may read text as another encoding.
        call = json.loads(sys.stdin.buffer.read())
        reason = check(call) if isinstance(call, dict) else "the input was not a JSON object"
    except (ValueError, TypeError) as error:
        reason = f"the guard could not read the tool call ({error})"
    if reason:
        if not reason.startswith("Blocked"):
            reason = f"Blocked because {reason}."
        sys.stderr.buffer.write(f"{reason}\n".encode("utf-8", "replace"))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
