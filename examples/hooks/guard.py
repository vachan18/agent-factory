#!/usr/bin/env python3
"""Example pre-tool-use guard for Claude Code and GitHub Copilot.

Reads one tool call as JSON on stdin and exits 2 (block), with a reason on stderr and as JSON on stdout, when the call:
- runs a destructive shell command (recursive delete, including PowerShell's and cmd's; force push,
  including a +refspec; deleting remote branches; hard reset; forced clean; forced branch delete; deleting Docker Compose
  volumes);
- reads, writes or names a secret file (.env, *.env, *.pem, *.key, SSH private keys, AWS
  credentials), or names a file pattern (glob) that can match one;
- changes the hook configuration that runs this guard, with a file tool or a shell command.
Exits 0 to let the call continue. A call it cannot parse, or cannot check in time, is blocked.

Both agents treat exit code 2 from a pre-tool-use hook as "deny". Claude Code shows the model the reason
on stderr, Copilot the one in the JSON.
This is an example: review the rules, adjust them for your project, and test them in your agent.
"""

from __future__ import annotations

import faulthandler
import fnmatch
import json
import os
import posixpath
import re
import sys
import threading

# Seconds. Copilot lets a call through when its hook times out, after 10 seconds in the example config.
TIME_LIMIT = 5
# The parts of a command that are checked on their own.
SEPARATOR = re.compile(r"[;&|\n]+")
# An option ends at a space, a redirect, a bracket, a quote or a backtick, or with the command.
END = r"(?=[\s<>()`'\"]|$)"
GIT = re.compile(r"\bgit\b")
PUSH = re.compile(r"\bpush\b")
BRANCH = re.compile(r"\bbranch\b")
# Each rule: words that must follow each other in one part of a command, options that must all come
# after them, and the reason. Looking for one after the other keeps the time in line with the length
# of the command; one pattern for a whole rule can take minutes on a long line.
DESTRUCTIVE = (
    # A bundle of rm's own short options (-f -i -I -r -R -d -v) with -r or -R in it, such as -rf. PowerShell
    # parameters such as -Force are not rm options; its rm -Recurse is caught by the Remove-Item rule below.
    ((re.compile(r"\brm\b"),), (re.compile(r"\s(-[fiIdv]*[rR][fiIrRdv]*|--recursive)\b"),), "recursive delete (rm -r)"),
    ((GIT, PUSH), (re.compile(rf"\s(--force|-[a-zA-Z]*f[a-zA-Z]*){END}"),), "force push (git push --force)"),
    ((GIT, PUSH), (re.compile(r"\s['\"]?\+\S"),), "force push (git push +refspec)"),
    (
        (GIT, PUSH),
        (re.compile(rf"\s((--mirror|--delete|-[a-zA-Z]*d[a-zA-Z]*){END}|['\"]?:\w)"),),
        "remote branch delete (git push --delete, --mirror or :branch)",
    ),
    ((GIT, re.compile(r"\breset\b")), (re.compile(r"\s--hard\b"),), "hard reset (git reset --hard)"),
    ((GIT, re.compile(r"\bclean\b")), (re.compile(r"\s(-[a-zA-Z]*f|--force\b)"),), "forced clean (git clean -f)"),
    # PowerShell accepts any prefix of a parameter name (-r, -rec) and has aliases for Remove-Item.
    (
        (re.compile(r"\b(Remove-Item|ri|rm|del|erase|rd|rmdir)\b", re.IGNORECASE),),
        (re.compile(r"\s-r(e(c(u(r(se?)?)?)?)?)?\b", re.IGNORECASE),),
        "recursive delete (Remove-Item -Recurse)",
    ),
    (
        (re.compile(r"\b(rmdir|rd|del|erase)\b", re.IGNORECASE),),
        (re.compile(r"\s/s\b", re.IGNORECASE),),
        "recursive delete (rmdir /s, del /s)",
    ),
    # cmd needs no space before a switch. After a slash or a dot, the word is part of a path.
    (
        (re.compile(r"(?<![\w./\\-])(rmdir|rd|del|erase)(/[a-z])?/s\b", re.IGNORECASE),),
        (),
        "recursive delete (rmdir /s, del /s)",
    ),
    # -D, alone or in a bundle such as -Dr, deletes a branch even if it is not merged; so do -d and --force together.
    ((GIT, BRANCH), (re.compile(r"\s-[a-zA-Z]*D"),), "forced branch delete (git branch -D)"),
    (
        (GIT, BRANCH),
        (
            re.compile(rf"\s(-[a-zA-Z]*d[a-zA-Z]*|--delete){END}"),
            re.compile(rf"\s(-[a-zA-Z]*f[a-zA-Z]*|--force){END}"),
        ),
        "forced branch delete (git branch --delete --force)",
    ),
    (
        (re.compile(r"\bdocker(-compose|\s+compose)\b"), re.compile(r"\bdown\b")),
        (re.compile(rf"\s(-[a-zA-Z]*v[a-zA-Z]*|--volumes){END}"),),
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
# Claude Code's Grep takes several patterns in one glob, separated by spaces or commas outside {}.
GLOB_LIST_ITEM = re.compile(r"(?:\{[^}]*\}|[^\s,{])+")
HOOK_CONFIG = ("/.claude/settings.json", "/.claude/settings.local.json", "/.claude/hooks/", "/.github/hooks/")
HOOK_CONFIG_PATHS = tuple(part.strip("/") for part in HOOK_CONFIG)
HOOK_CONFIG_PATH = re.compile("|".join(re.escape(path) for path in HOOK_CONFIG_PATHS))
READ_ONLY_TOOLS = {"read", "view", "grep", "rg", "glob"}
# A line of an apply_patch patch that names a file.
PATCH_FILE = re.compile(r"\*\*\* (?:(?:Add|Update|Delete) File|Move to):(.+)")
# Shell commands that can change a file they name. Reading the hook config in the shell is allowed.
SHELL_WRITE = re.compile(
    r"(^|[\s;&|(])(cp|mv|rm|tee|touch|truncate|ln|install|dd|chmod|copy|move|del|erase|ren|Copy-Item|Move-Item|"
    r"Remove-Item|Rename-Item|Set-Content|Add-Content|Clear-Content|Out-File|New-Item|"
    r"unlink|rsync|cpi|mi|ri|rni|sc|ac|clc|ni)\b",  # the last eight are PowerShell aliases
    re.IGNORECASE,
)
# Commands that change a file only in some forms, as (words, options) like DESTRUCTIVE.
SHELL_WRITE_FORMS = (
    ((re.compile(r"\bsed\b"),), (re.compile(r"\s(-[a-z]*i|--in-place\b)"), HOOK_CONFIG_PATH)),
    ((GIT, re.compile(r"\b(checkout|restore)\b")), (HOOK_CONFIG_PATH,)),
)
# A backslash (sh) or backtick (PowerShell) at the end of a line continues the command on the next one.
LINE_CONTINUATION = re.compile(r"[\\`]\r?\n")
QUOTED_OPTION = re.compile(r"(?<=\s)(['\"])(-[\w-]+)\1(?=\s|$)")
# The text of a git commit message, which is not a command. Double quotes that hold $ or ` are kept:
# the shell runs a command inside them.
COMMIT_MESSAGE = re.compile(
    r"""(\bcommit\b[^;&|\n'"]{0,500}\s(?:-[a-zA-Z]*m|--message)[ =]?)\s*('[^']*'|"[^"`$\\]*")"""
)
REDIRECT_TARGET = re.compile(r">+\|?\s*['\"]?([^\s'\";&|]+)")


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


def runs(command: str, words: tuple[re.Pattern[str], ...], options: tuple[re.Pattern[str], ...]) -> bool:
    """True when one part of the command has the words in this order, and every option after them."""
    for part in SEPARATOR.split(command):
        position = 0
        for word in words:
            match = word.search(part, position)
            if not match:
                break
            position = match.end()
        else:
            if all(option.search(part, position) for option in options):
                return True
    return False


def check_command(command: str) -> str | None:
    command = LINE_CONTINUATION.sub(" ", command)
    replaced = 1
    while replaced:  # once per -m
        command, replaced = COMMIT_MESSAGE.subn(r"\1 MESSAGE", command)
    command = QUOTED_OPTION.sub(r"\2", command)
    for words, options, label in DESTRUCTIVE:
        if runs(command, words, options):
            return f"Blocked a destructive command: {label}. Ask the user to run it themselves if it is intended."
    if changes_hook_config(command):
        return "Blocked a change to the hook configuration that runs this guard. Ask the user to make it."
    for token in shell_words(without_jq_filters(command)):
        if not token or ENV_CODE.fullmatch(token):
            continue
        if is_secret_path(token):
            return blocked_file_message(token)
        # A shell wildcard such as .env* or *.pem. One with no letter or digit, such as *, is
        # allowed so that commands like "ls *" still work.
        if GLOB_CHARACTERS.search(token) and re.search(r"[a-zA-Z0-9]", basename(token)) and check_glob(token):
            return f"Blocked a file pattern that can match a secret file ({token}). Ask the user for the value you need instead."
    return None


def shell_words(command: str) -> list[str]:
    """The words that can be file names. PowerShell lists files with commas; in a glob's {a,b} they stay."""
    words = re.split(r"[\s'\"=<>|;&()`]+", command)
    return [name for word in words for name in ([word] if "{" in word else word.split(","))]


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
    if SHELL_WRITE.search(normalized) and HOOK_CONFIG_PATH.search(normalized):
        return True
    return any(runs(normalized, words, options) for words, options in SHELL_WRITE_FORMS)


def check_patch(patch: str) -> str | None:
    """Check the files a patch changes, not the text it writes."""
    # Copilot CLI accepts spaces before these lines, and a carriage return alone as a line end.
    matches = [PATCH_FILE.match(line.strip()) for line in patch.splitlines()]
    paths = [match[1].strip() for match in matches if match]
    if not paths:
        return "the patch names no file"
    return next((reason for path in paths if (reason := check_path(path, read_only=False))), None)


def check_path(path: str, read_only: bool) -> str | None:
    if is_secret_path(path):
        return blocked_file_message(path)
    normalized = normalize_path(path)
    if not read_only and any(part in normalized for part in HOOK_CONFIG):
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
    in_aws_folder = posixpath.dirname(normalize_path(pattern)).endswith("/.aws")
    examples = (*SECRET_EXAMPLES, "credentials") if in_aws_folder else SECRET_EXAMPLES
    if any(fnmatch.fnmatchcase(example, option) for option in options for example in examples):
        return f"Blocked a search whose file pattern can match a secret file ({pattern}). Ask the user for the value you need instead."
    return None


def check(call: dict) -> str | None:
    tool = str(call.get("tool_name") or call.get("toolName") or "")
    args = call.get("tool_input", call.get("toolArgs")) or {}
    # Copilot sends a patch as plain text. Some tools wrap it in an object, as "input".
    patch = args.get("input") if isinstance(args, dict) else args
    if isinstance(patch, str) and patch.lstrip().startswith("*** Begin Patch"):
        reason = check_patch(patch)
        if reason or isinstance(args, str):
            return reason
    if isinstance(args, str):
        args = json.loads(args)
    if not isinstance(args, dict):
        return "the tool input was not a JSON object"
    command = args.get("command")
    if isinstance(command, list):
        command = " ".join(str(part) for part in command)
    if command is not None:
        if not isinstance(command, str):
            return "the command was not text"
        reason = check_command(command)
        if reason:
            return reason
    # Some editor tools name their action in "command", such as "view", and the file in "path".
    read_only = tool.lower() in READ_ONLY_TOOLS or command in READ_ONLY_TOOLS
    for key in ("file_path", "path", "filePath", "notebook_path"):
        if isinstance(args.get(key), str):
            reason = check_path(args[key], read_only)
            if reason:
                return reason
    # Copilot CLI's search tools take one path or a list, and a path can hold wildcards.
    paths = args.get("paths") or []
    for path in [paths] if isinstance(paths, str) else paths:
        reason = check_path(str(path), read_only) or (check_glob(str(path)) if GLOB_CHARACTERS.search(str(path)) else None)
        if reason:
            return reason
    if isinstance(args.get("glob"), str):
        for pattern in GLOB_LIST_ITEM.findall(args["glob"]):
            reason = check_glob(pattern)
            if reason:
                return reason
    return None


def deny(reason: str) -> None:
    if not reason.startswith("Blocked"):
        reason = f"Blocked because {reason}."
    sys.stderr.buffer.write(f"{reason}\n".encode("utf-8", "replace"))
    sys.stderr.flush()
    print(json.dumps({"permissionDecision": "deny", "permissionDecisionReason": reason}), flush=True)


def out_of_time() -> None:
    deny(f"the guard did not finish within {TIME_LIMIT} seconds")
    os._exit(2)


def main() -> int:
    timer = threading.Timer(TIME_LIMIT, out_of_time)
    timer.daemon = True
    timer.start()
    # The timer cannot run while one long regular expression does. This can, and exits with 1.
    faulthandler.dump_traceback_later(TIME_LIMIT + 2, exit=True)
    try:
        # Bytes, not text: agents send UTF-8, and Python may read text as another encoding.
        call = json.loads(sys.stdin.buffer.read())
        reason = check(call) if isinstance(call, dict) else "the input was not a JSON object"
    except Exception as error:  # Any other exit code than 2 can let the call through.
        reason = f"the guard could not read the tool call ({error})"
    timer.cancel()
    if reason:
        deny(reason)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
