#!/usr/bin/env python3
"""Example guard hook for Claude Code and GitHub Copilot.

Before a tool call, it reads the call as JSON on stdin and exits 2 (block), with a reason on stderr and as JSON on
stdout, when the call:
- runs a destructive shell command (recursive delete, including PowerShell's and cmd's; force push,
  including a +refspec; deleting remote branches; hard reset; forced clean; forced branch delete; deleting Docker Compose
  volumes);
- reads, writes or names a secret file (.env, private keys, the logins that tools save, and the project's own list in
  guard-paths.txt), or names a file pattern (glob) that can match one;
- writes a secret, such as a token or a private key, or holds one in a command;
- skips the git hooks, or changes them or the hook configuration that runs this guard.
Exits 0 to let the call continue. A call it cannot parse, or cannot check in time, is blocked.

After a tool call, it prints the tool's output with the secrets hidden, when it holds any. Here it cannot block: if it
fails, the model sees the original output.

Both agents treat exit code 2 from a pre-tool-use hook as "deny". Claude Code shows the model the reason
on stderr, Copilot the one in the JSON.
This is an example: review the rules, adjust them for your project, and test them in your agent.
"""

from __future__ import annotations

import base64
import faulthandler
import fnmatch
import json
import math
import os
import posixpath
import re
import sys
import threading
from collections.abc import Iterator
from pathlib import Path

# Seconds. Copilot lets a call through when its hook times out, after 10 seconds in the example config.
TIME_LIMIT = 5
# The parts of a command that are checked on their own.
SEPARATOR = re.compile(r"[;&|\n]+")
# An option ends at a space, a redirect, a bracket, a quote or a backtick, or with the command.
END = r"(?=[\s<>()`'\"]|$)"


def long_option(name: str, shortest: str) -> str:
    """A pattern for a long option and its shortened forms, which rm and git accept: --hard, --har, --ha."""
    pattern = ""
    for character in reversed(name[len(shortest) :]):
        pattern = f"(?:{character}{pattern})?"
    return shortest + pattern


GIT = re.compile(r"\bgit\b")
PUSH = re.compile(r"\bpush\b")
BRANCH = re.compile(r"\bbranch\b")
# Each rule: words that must follow each other in one part of a command, options that must all come
# after them, and the reason. Looking for one after the other keeps the time in line with the length
# of the command; one pattern for a whole rule can take minutes on a long line.
DESTRUCTIVE = (
    # A bundle of rm's own short options (-f -i -I -r -R -d -v) with -r or -R in it, such as -rf. PowerShell
    # parameters such as -Force are not rm options; its rm -Recurse is caught by the Remove-Item rule below.
    ((re.compile(r"\brm\b"),), (re.compile(rf"\s(-[fiIdv]*[rR][fiIrRdv]*|{long_option('--recursive', '--r')})\b"),), "recursive delete (rm -r)"),
    ((GIT, PUSH), (re.compile(rf"\s(--force|-[a-zA-Z]*f[a-zA-Z]*){END}"),), "force push (git push --force)"),
    ((GIT, PUSH), (re.compile(r"\s['\"]?\+\S"),), "force push (git push +refspec)"),
    (
        (GIT, PUSH),
        (
            re.compile(
                rf"\s(({long_option('--mirror', '--m')}|{long_option('--delete', '--de')}|-[a-zA-Z]*d[a-zA-Z]*){END}|['\"]?:\w)"
            ),
        ),
        "remote branch delete (git push --delete, --mirror or :branch)",
    ),
    ((GIT, re.compile(r"\breset\b")), (re.compile(rf"\s{long_option('--hard', '--ha')}\b"),), "hard reset (git reset --hard)"),
    ((GIT, re.compile(r"\bclean\b")), (re.compile(rf"\s(-[a-zA-Z]*f|{long_option('--force', '--f')}\b)"),), "forced clean (git clean -f)"),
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
            re.compile(rf"\s(-[a-zA-Z]*d[a-zA-Z]*|{long_option('--delete', '--de')}){END}"),
            re.compile(rf"\s(-[a-zA-Z]*f[a-zA-Z]*|{long_option('--force', '--forc')}){END}"),
        ),
        "forced branch delete (git branch --delete --force)",
    ),
    (
        (re.compile(r"\bdocker(-compose|\s+compose)\b"), re.compile(r"\bdown\b")),
        (re.compile(rf"\s(-[a-zA-Z]*v[a-zA-Z]*|--volumes){END}"),),
        "volume delete (docker compose down -v)",
    ),
)
# Ways to skip the git hooks, which may look for secrets, as (words, options) like DESTRUCTIVE. The subcommand must
# follow git and its options here: in "git log --grep commit -n 5", -n is something else.
GIT_COMMIT = re.compile(r"\bgit(?:\.exe)?(?:\s+-\S+(?:\s+[^-\s]\S*)?){0,10}\s+commit\b")
SKIPS_GIT_HOOKS = (
    ((GIT,), (re.compile(rf"\s{long_option('--no-verify', '--no-veri')}{END}"),)),
    ((GIT_COMMIT,), (re.compile(r"\s-[aeiopqsvz]*n"),)),  # git push -n is a dry run
    ((GIT,), (re.compile(r"\s(-c|--config-env)[\s=]*['\"]?core\.hookspath\s*=", re.IGNORECASE),)),
    (
        # Setting or removing it. Reading it is allowed, also with 2>/dev/null after it.
        (GIT, re.compile(r"\bconfig\b(?!['\"]?(?:\s+--\S+){0,5}\s+['\"]?(?:--)?get\b)")),
        (re.compile(r"\bunset(-all)?\s+core\.hookspath|\bcore\.hookspath(=|\s+(?!\d?\s*[<>]|[)}])\S)", re.IGNORECASE),),
    ),
    ((re.compile(r"\bSKIP\s*=\s*['\"]?[\w,-]*gitleaks"),), ()),  # read by the pre-commit framework
)
SECRET_NAME = re.compile(
    r"^(\.env(\..+)?|.+\.env|\.envrc|id_(rsa|dsa|ecdsa|ed25519)(_sk)?|.+\.(pem|key|p12|pfx|jks|keystore|ppk|tfstate(\.backup)?)|"
    r"[._]netrc|\.git-credentials|\.pgpass|\.pypirc|\.vault-token|credentials\.json|credentials\.tfrc\.json|"
    r"application_default_credentials\.json|service[-_]?account(?!.*\.(example|sample|template)\.).*\.json)$",
    re.IGNORECASE,
)
# The project's own rules for secret files. See README.md.
PROJECT_PATHS = Path(__file__).with_name("guard-paths.txt")
SAFE_ENV = re.compile(r"^\.env\.(example|sample|template)$", re.IGNORECASE)
# Stands for any name in the examples below. It is not a letter people use, so x* and *_* do not match it.
ANY_NAME = "\u02cd"
# Names to try a file pattern on.
SECRET_EXAMPLES = (
    ".env", ".env.local", "prod.env", "id_rsa", "id_ecdsa", "id_ed25519", "server.pem", "signing.key",
    ".envrc", "id_dsa", ".netrc", ".git-credentials", ".pgpass", ".pypirc", ".vault-token",
    *(ANY_NAME + ending for ending in (".p12", ".pfx", ".jks", ".keystore", ".ppk", ".tfstate")),
)  # fmt: skip
# Tried only on a pattern with four characters or more before its first wildcard, such as cred*. *.json and c* can match
# one of these too, but also a lot of ordinary files.
SECRET_JSON_EXAMPLES = ("credentials.json", "application_default_credentials.json", "service-account.json", "service_account.json")
SECRET_PATH_SUFFIXES = (
    "/.aws/credentials", "/.docker/config.json", "/.kube/config", "/.config/gh/hosts.yml", "/github cli/hosts.yml", "/gcloud/credentials.db",
    "/gcloud/access_tokens.db", "/.azure/accesstokens.json", "/.azure/msal_token_cache.json", "/.azure/msal_token_cache.bin",
    "/.azure/service_principal_entries.json", "/.azure/service_principal_entries.bin", "/.cargo/credentials", "/.cargo/credentials.toml",
)  # fmt: skip
# Folders that hold only secrets, and .ssh, where every file is a key except the ones named here.
SECRET_FOLDER = re.compile(
    r"/(\.aws/sso/cache|gcloud/legacy_credentials)/|/\.ssh/(?!config(\.d/|$)|known_hosts|authorized_keys|allowed_signers|.*\.pub$)"
)
# Code that reads environment variables, not a file: process.env (Node), import.meta.env (Vite),
# Deno.env and Bun.env. A real file with one of these names would not be blocked in the shell.
ENV_CODE = re.compile(r"([\w$]+\.)*(process|import\.meta|Deno|Bun)\.env")
GLOB_CHARACTERS = re.compile(r"[*?\[{]")
# Claude Code's Grep takes several patterns in one glob, separated by spaces or commas outside {}.
GLOB_LIST_ITEM = re.compile(r"(?:\{[^}]*\}|[^\s,{])+")
HOOK_CONFIG = ("/.claude/settings.json", "/.claude/settings.local.json", "/.claude/hooks/", "/.github/hooks/", "/.git/hooks/")
HOOK_CONFIG_MESSAGE = "Blocked a change to the hook configuration (this guard, or the git hooks). Ask the user to make it."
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
# The shells whose syntax the guard reads. A tool it does not know is checked as each of them.
SHELLS = ("bash", "powershell", "cmd")
# Programs that run the text after them as a command, and the shell that reads it. None: the same shell.
INNER_SHELLS = {
    **dict.fromkeys(("bash", "sh", "dash", "zsh", "ksh"), "bash"),
    **dict.fromkeys(("powershell", "pwsh"), "powershell"),
    "cmd": "cmd",
    **dict.fromkeys(("eval", "iex", "invoke-expression"), None),
}
# Commands inside commands, such as bash -c "..." or $(...). Real ones are a few levels deep.
MAX_DEPTH = 8
# Limits on following links, which takes time: words in one command, and characters in one path.
MAX_LINK_CHECKS = 1000
MAX_PATH = 4096
SINGLE_QUOTES = {"bash": "'", "powershell": "'\u2018\u2019\u201a\u201b", "cmd": ""}
DOUBLE_QUOTES = {"bash": '"', "powershell": '"\u201c\u201d\u201e', "cmd": '"'}
ESCAPE = {"bash": "\\", "powershell": "`", "cmd": "^"}
BLANKS = {"bash": " \t\r", "powershell": " \t\r\v\f\x85\xa0", "cmd": " \t\r;,="}
SEPARATORS = {"bash": ";&|", "powershell": ";&|", "cmd": "&|"}
OPENING = {"bash": "(", "powershell": "({", "cmd": "("}
CLOSING = {"bash": ")", "powershell": ")}", "cmd": ")"}
DASHES = "\u2013\u2014\u2015"  # PowerShell reads these as "-" at the start of a parameter.
# Characters with no special meaning in any shell, read in one step for speed.
PLAIN = re.compile(r"[\w./:@%+-]+")
# Stands for such a character. To the rules it is a letter, so the text 'do rm' does not hold the word rm.
GAP = "\u02cd"
REDIRECTS = ("<", "<<", "<<-", "<<<", ">", ">>")
# Characters that would split a word again when the rules read the parsed command.
WORD_BREAKERS = re.compile(r"""[\s\x00-\x1f;&|<>()'"`]""")
# In bash's $'...': \x2d, \u002d, \055 or a single character such as \n.
ANSI_ESCAPE = re.compile(r"\\(?:x([0-9a-fA-F]{1,2})|u([0-9a-fA-F]{1,4})|U([0-9a-fA-F]{1,8})|([0-7]{1,3})|(.))", re.DOTALL)
IFS = re.compile(r"\$(?:IFS\b|\{IFS[^}]{0,20}\})")
MESSAGE_OPTION = re.compile(r"(-[aeinopqsvz]*m|--message=?)")
PATH_WORD = re.compile(r"""[^\s'"=<>|;&()`]+""")
REDIRECT_TARGET = re.compile(r">+\|?\s*['\"]?([^\s'\";&|]+)")
# Where a secret can start: not in the middle of a word, but after an escape such as \n in JSON or %20 in a URL.
START = r"(?:(?<![A-Za-z0-9])|(?<=\\[nrt])|(?<=%[0-9A-Fa-f]{2}))"
# Secrets with a format of their own.
SECRET_FORMATS = tuple(
    (kind, re.compile(f"{START}(?:{pattern})"))
    for kind, pattern in (
        ("GitHub token", r"gh[pour]_[A-Za-z0-9]{36,}|ghs_[\w.-]{36,}|github_pat_\w{60,}"),
        ("AWS access key ID", r"A[KS]IA[A-Z2-7]{16}(?![A-Za-z0-9])"),
        ("Google API key", r"AIza[\w-]{35}"),
        ("Google OAuth secret", r"GOCSPX-[\w-]{28}"),
        ("Google access token", r"ya29\.[\w-]{30,}"),
        ("Azure key", r"(?:(?<=AccountKey=)|(?<=SharedAccessKey=))[A-Za-z0-9+/]{43,86}={1,2}"),
        ("Azure client secret", r"[\w~.]{3}\dQ~[\w~.-]{31,34}"),
        ("GitLab token", r"gl(?:pat|dt|ptt|cbt|rt|ft|soat|agent|oas)-[\w.-]{20,}"),
        ("Slack token", r"xox[abeoprs]-[\w-]{20,}|xapp-\d-[\w-]{20,}"),
        ("Slack webhook", r"https://hooks\.slack\.com/services/T\w{6,20}/B\w{6,20}/\w{16,}"),
        ("Stripe key", r"[sr]k_(?:live|test)_[A-Za-z0-9]{16,}"),
        ("npm token", r"npm_[A-Za-z0-9]{36}"),
        ("PyPI token", r"pypi-AgE[\w-]{50,}"),
        ("Anthropic key", r"sk-ant-[a-z0-9]{1,20}-[\w-]{40,}"),
        ("OpenAI key", r"sk-(?:proj|svcacct|admin)-[\w-]{40,}|sk-[A-Za-z0-9]{40,}"),
        ("Hugging Face token", r"hf_[A-Za-z0-9]{34}"),
        ("JSON web token", r"(?<![_-])eyJ[\w-]{10,}\.eyJ[\w-]{10,}\.[\w-]{20,}"),
    )
)
# Up to the last line of the key, or as far as the text goes when the key is cut off.
PRIVATE_KEY = re.compile(
    r"-----BEGIN (?:[A-Z0-9]{1,20} ){0,3}PRIVATE KEY(?: BLOCK)?-----((?:[^-]+|-(?!----))*)(-----END [A-Z0-9 ]{0,60}-----)?"
)
KEY_LINE = re.compile(r"[A-Za-z0-9+/=]{40}")
PUTTY_KEY = re.compile(r"Private-Lines: \d+\s+([A-Za-z0-9+/=\s]{40,})")
URL_PASSWORD = re.compile(r"://[^\s/:@'\"<>]{0,100}:([^\s/@'\"<>]{8,200})@")
# A value after a name that says it is secret: API_KEY=..., "token": "...", --password ..., Bearer ...
SECRET_WORD = (
    r"(?:(?:api|access|secret|private|encryption|signing|auth|account|master)[_-]?key|secret|token|passw(?:or)?d|pwd|passphrase|credential)"
)
SECRET_VALUE = r"""(?P<value>[^\s"'`<>;,()\[\]{}\\&|]{16,})"""
NAMED_SECRETS = tuple(
    re.compile(pattern + SECRET_VALUE, re.IGNORECASE)
    for pattern in (
        # The name can go on, as in SECRET_KEY_BASE, tokenValue or token2, but "tokenizer" is another word.
        # Then an equals sign or a colon, also with a type, as in password: str = "...".
        rf"(?P<name>{SECRET_WORD}(?:[_-][\w-]{{0,30}}|(?-i:[A-Z])\w{{0,30}}|s?\d{{0,3}}))[\\\"'\]]{{0,4}}"
        r"\s{0,5}(?::\s?\w{1,20}\s?=|=>|:=|[:=>])\s{0,5}[\\\"'`]{0,4}(?:(?:Bearer|Basic|token)\s{1,3})?",
        rf"(?<![\w-])--[\w-]{{0,30}}(?P<name>{SECRET_WORD}[\w-]{{0,30}})\s{{1,3}}[\"']?",
        r"\b(?P<name>)(?:Bearer|Basic)\s{1,3}",
    )
)
# Names that hold a secret word but no secret, such as token_url, secretName and password_hash. The other word starts
# after a separator or with a capital letter: password_admin does not end in "min".
HUMP = r"(?-i:(?<=[a-z0-9])(?=[A-Z]))"
HARMLESS_NAME = re.compile(
    rf"(?:[_-]|{HUMP})(?:hash|sha\d*|digest|checksum|fingerprint|id|ur[il]|name|path|file|type|length|count|max|min|arn)$", re.IGNORECASE
)
HARMLESS_PREFIX = re.compile(rf"(?:(?<![A-Za-z])|{HUMP})(?:page|continuation|pagination|cancellation|sync|public)[_-]?$", re.IGNORECASE)
PLACEHOLDER = re.compile(r"example|placeholder|your|change.?me|dummy|redacted|password|x{5}|\*{3}|12345678", re.IGNORECASE)
# What the guard puts in the place of a secret in the output of a tool.
REDACTED = re.compile(
    rf"\[REDACTED: (?:{'|'.join([*(kind for kind, _ in SECRET_FORMATS), 'private key', 'password in a URL', 'secret value'])})\]"
)
UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.IGNORECASE)


def find_secrets(text: str) -> list[tuple[int, int, str]]:
    """Where the secrets in a text are, in order: start, end and kind. The end is the first position after it."""
    found: list[tuple[int, int, str]] = []
    for key in PRIVATE_KEY.finditer(text):
        # Text that only mentions the first line of a key has no key after it.
        body = KEY_LINE.search(text, key.start(1), key.end(1))
        if body and (key[2] or body.start() < key.start(1) + 300):
            found.append((key.start(), key.end(), "private key"))
    found += [(*match.span(1), "private key") for match in PUTTY_KEY.finditer(text)]
    for kind, pattern in SECRET_FORMATS:
        found += [(*match.span(), kind) for match in pattern.finditer(text) if not PLACEHOLDER.search(match[0])]
    for match in URL_PASSWORD.finditer(text):
        if match[1][0] not in "$%{" and is_mixed(match[1]) and not PLACEHOLDER.search(match[1]):
            found.append((*match.span(1), "password in a URL"))
    for pattern in NAMED_SECRETS:
        for match in pattern.finditer(text):
            name = match["name"]
            harmless = name and (HARMLESS_NAME.search(name) or HARMLESS_PREFIX.search(text, max(0, match.start() - 20), match.start()))
            if not harmless and looks_random(match["value"]):
                found.append((*match.span("value"), "secret value"))
    # The first rule that finds a text names it: the exact formats come before the general rules.
    result: list[tuple[int, int, str]] = []
    for start, end, kind in sorted(found, key=lambda item: item[0]):
        if result and start < result[-1][1]:
            result[-1] = (result[-1][0], max(end, result[-1][1]), result[-1][2])
        else:
            result.append((start, end, kind))
    return result


def check_secrets(text: str, action: str) -> str | None:
    # The reason names the kind only: the agent and its logs keep the reason.
    if secrets := find_secrets(text):
        return f"Blocked {action} a secret ({secrets[0][2]}). Use an environment variable, or ask the user to add the value."
    return None


def check_written(text: str) -> str | None:
    if REDACTED.search(text):
        return (
            "Blocked writing [REDACTED: ...], which stands for a secret that was hidden from you. It would replace the "
            "real value. Change only the lines around it, or ask the user."
        )
    return check_secrets(text, "writing")


def written_texts(value: object) -> Iterator[str]:
    """The texts a tool call sends or writes. Not the ones it replaces, so that a secret can be removed."""
    if isinstance(value, str):
        if value.lstrip().startswith("*** Begin Patch"):
            value = "\n".join(line.lstrip()[1:] for line in value.splitlines() if line.lstrip().startswith("+"))
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from written_texts(item)
    elif isinstance(value, dict):
        for key, item in value.items():
            if not str(key).lower().startswith("old"):
                yield from written_texts(item)


def is_mixed(text: str) -> bool:
    return bool(re.search(r"[A-Za-z]", text) and re.search(r"\d", text))


def looks_random(value: str) -> bool:
    """True for a value that a person would not write, such as a generated key. False for names, paths and examples."""
    if not is_mixed(value) or value[0] in "$%@" or "://" in value or UUID.fullmatch(value) or PLACEHOLDER.search(value):
        return False
    counts = [value.count(character) for character in set(value)]
    if -sum(count / len(value) * math.log2(count / len(value)) for count in counts) < 3:
        return False
    for part in re.split(r"[\W_]+", value):
        letters = sum(map(len, re.findall(r"[A-Z]?[a-z]{3,}|[A-Z]{4,}", part)))
        # A part of a name is short, a number, or mostly whole words with at most one number.
        if len(part) > 3 and not part.isdigit() and (len(re.findall(r"\d+", part)) > 1 or letters < len(part) / 2):
            return True
    return False


def is_secret(name: str) -> bool:
    return bool(SECRET_NAME.match(name)) and not SAFE_ENV.match(name.partition(GAP)[0])


def is_secret_path(path: str) -> bool:
    normalized = normalize_path(path)
    if (protected := project_rule(normalized)) is not None:
        return protected
    if normalized.endswith(SECRET_PATH_SUFFIXES) or SECRET_FOLDER.search(normalized):
        return True
    return is_secret(basename(path)) or is_secret(basename(normalized))


# From guard-paths.txt: each pattern, how it is written, and whether it protects a path or makes an exception.
project_rules: list[tuple[re.Pattern[str], str, bool]] = []


def load_project_rules() -> None:
    project_rules.clear()
    try:
        lines = PROJECT_PATHS.read_text(encoding="utf-8-sig").splitlines()
    except FileNotFoundError:
        return
    except (OSError, ValueError) as error:
        raise ValueError(f"{PROJECT_PATHS.name}: {error}") from None
    for line in lines:
        rule = line.strip().replace("\\", "/").lower()
        path = rule.removeprefix("!").removeprefix("./").strip("/")
        if path and not rule.startswith("#"):
            wildcards = {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}
            pattern = "".join(wildcards.get(part) or re.escape(part) for part in re.split(r"(\*\*/|\*\*|\*|\?)", path))
            # It matches at any depth. A folder also stands for everything in it.
            project_rules.append((re.compile(f"/{pattern}(?:/|$)"), path, not rule.startswith("!")))


def project_rule(normalized: str) -> bool | None:
    """True when the project protects this path, False when it makes an exception, None when it says nothing."""
    return next((protects for pattern, _, protects in reversed(project_rules) if pattern.search(normalized)), None)


def normalize_path(path: str) -> str:
    """One spelling per path: forward slashes, lower case, no "//", "/./" or "/../", one leading slash.

    Windows ignores dots and spaces at the end of a name, and NAME::$DATA is the content of NAME.
    """
    parts = posixpath.normpath(path.replace("\\", "/")).lower().removesuffix("::$data").split("/")
    return "/" + "/".join(part.rstrip(". ") or part for part in parts).lstrip("/")


def link_target(path: str, cwd: str) -> str | None:
    """The real path, when a link leads to another place. None when there is no link, or for a network path.

    cwd must be a real path itself.
    """
    if os.name == "nt":
        path = re.sub(r"^/([a-zA-Z])(?=/)", r"\1:", path.replace("\\", "/"))  # Git Bash's /c/folder
    if not path or len(path) > MAX_PATH or path.startswith("//"):
        return None
    try:
        path = os.path.expanduser(path)
        # Most words of a command are not paths. This finds out quickly.
        if not os.path.isabs(path) and not os.path.lexists(os.path.join(cwd, path.split("/")[0])):
            return None
        full = os.path.join(cwd, path)
        real = os.path.realpath(full)
    except (OSError, ValueError):
        return None
    return None if os.path.normcase(real) == os.path.normcase(os.path.normpath(full)) else real


def follow_links(commands: list[list[str]], cwd: str) -> list[list[str]]:
    """The commands with each link replaced by the path it leads to."""
    targets: dict[str, str] = {}

    def target(path: str) -> str:
        if path not in targets:
            if len(targets) >= MAX_LINK_CHECKS:
                return path
            targets[path] = link_target(path, cwd) or path
        return targets[path]

    # Also the path in --file=path, @path and a,b.
    return [
        [
            found if (found := target(word)) != word else "".join(map(target, re.split(r"([=@,])", word)))
            for word in words
        ]
        for words in commands
    ]


def blocked_file_message(path: str) -> str:
    name = basename(posixpath.normpath(path.replace("\\", "/")))
    return f"Blocked access to a secret file ({name}). Ask the user for the value you need instead."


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


class Unreadable(Exception):
    """A command that the guard cannot follow, so it blocks it."""


class Parser:
    """Splits a command into words as its shell does, without the quotes and escapes.

    It is not a full shell: it does not expand variables or run anything. An unclosed quote or bracket
    runs to the end of the text.
    """

    def __init__(self, text: str, shell: str, depth: int) -> None:
        if depth > MAX_DEPTH:
            raise Unreadable(f"the command is nested more than {MAX_DEPTH} levels deep")
        self.text = text
        self.shell = shell
        self.depth = depth
        self.position = 0
        self.commands: list[list[str]] = []  # the result: the words of each simple command
        self.words: list[str] = []  # the words of the current command; a redirect is one of its own
        self.word: list[str] | None = None  # the parts of the current word
        self.heredocs: list[tuple[str, bool]] = []  # end marks to look for, and whether tabs may precede them

    def parse(self, until: str = "") -> list[list[str]]:
        """Read commands up to the closing character of a substitution, or to the end."""
        text, shell = self.text, self.shell
        outer: list[list[str]] = []  # the words before each open bracket: the command goes on after it
        while self.position < len(text):
            character = text[self.position]
            if character == until and not outer:
                break
            if character == "\n":
                self.position += 1
                self.end_command()
                self.skip_heredocs()
            elif character in BLANKS[shell]:
                self.position += 1
                self.end_word()
            elif character in SEPARATORS[shell]:
                self.position += 1
                self.end_command()
            elif character in OPENING[shell]:
                self.position += 1
                self.end_word()
                outer.append(self.words)
                self.words = []
            elif character in CLOSING[shell]:
                self.position += 1
                self.end_command()
                if outer:
                    self.words = outer.pop()
                    self.words.append("_")
            elif character in "<>":
                self.redirect(character)
            elif self.word is None and character == "#" and shell != "cmd":
                self.position = self.find("\n")
            else:
                self.word_part(character)
        self.end_command()
        for self.words in outer:
            self.end_command()
        return self.commands

    def find(self, mark: str) -> int:
        """Where the mark is next, or the end of the text."""
        index = self.text.find(mark, self.position)
        return len(self.text) if index < 0 else index

    def add(self, part: str) -> None:
        if self.word is None:
            self.word = []
        self.word.append(part)

    def word_part(self, character: str) -> None:
        text, shell = self.text, self.shell
        if character == ESCAPE[shell]:
            self.escape()
        elif character in SINGLE_QUOTES[shell] or character in DOUBLE_QUOTES[shell]:
            ends_word = shell == "powershell" and self.word is None  # there, 'a'b is two words, but a'b' is one
            if character in SINGLE_QUOTES[shell]:
                self.single_quotes()
            else:
                self.position += 1
                self.double_quotes()
            if ends_word:
                self.end_word()
        elif character == "`" and shell == "bash":
            self.backticks()
        elif character == "$" and shell != "cmd":
            self.dollar()
        elif shell == "powershell" and text.startswith(("@'\n", "@'\r\n", '@"\n', '@"\r\n'), self.position):
            self.position += 2
            end = self.find("\n" + text[self.position - 1] + "@")
            self.add(text[self.position : end])
            self.position = end + 3
        elif plain := PLAIN.match(text, self.position):
            self.position = plain.end()
            self.add(plain[0])
        else:
            self.position += 1
            self.add("-" if self.word is None and shell == "powershell" and character in DASHES else character)

    def escape(self) -> None:
        """A backslash (bash), backtick (PowerShell) or caret (cmd) outside quotes."""
        following = self.text[self.position + 1 : self.position + 3]
        self.position += 2
        if following == "\r\n":
            self.position += 1
        if following == "\r\n" or following[:1] == "\n":
            if self.shell == "powershell":
                self.end_word()
        elif following:
            self.add(self.escaped(following[0]))

    def escaped(self, character: str) -> str:
        # PowerShell's `n, `t and so on are control characters, not letters.
        return "\n" if self.shell == "powershell" and character in "0abfnrtv" else character

    def single_quotes(self) -> None:
        quotes = SINGLE_QUOTES[self.shell]
        while True:
            self.position += 1
            end = min(self.find(quote) for quote in quotes)
            self.add(self.text[self.position : end])
            self.position = end + 1
            if self.shell != "powershell" or self.text[self.position : self.position + 1] not in tuple(quotes):
                return
            self.add("'")  # PowerShell: '' is a quote inside the text

    def double_quotes(self) -> None:
        text, shell = self.text, self.shell
        self.add("")
        while self.position < len(text):
            character = text[self.position]
            following = text[self.position + 1 : self.position + 2]
            if character in DOUBLE_QUOTES[shell]:
                self.position += 1
                if shell != "powershell" or not following or following not in DOUBLE_QUOTES[shell]:
                    return
                self.add('"')  # PowerShell: "" is a quote inside the text
                self.position += 1
            elif character == "\n" and shell == "cmd":
                return
            elif character == ESCAPE[shell] and shell != "cmd" and following:
                self.position += 2
                if shell == "powershell":
                    self.add(self.escaped(following))
                elif following != "\n":
                    self.add(following if following in '$`"\\' else character + following)
            elif character == "`" and shell == "bash":
                self.backticks()
            elif character == "$" and following == "(" and shell != "cmd":
                self.substitution()
            elif plain := PLAIN.match(text, self.position):
                self.position = plain.end()
                self.add(plain[0])
            else:
                self.position += 1
                self.add(character)

    def dollar(self) -> None:
        text = self.text
        following = text[self.position + 1 : self.position + 2]
        if following == "(":
            self.substitution()
        elif self.shell == "bash" and following == "'":
            self.position += 2
            self.add("")
            while self.position < len(text) and text[self.position] != "'":
                match = ANSI_ESCAPE.match(text, self.position)
                self.add(ansi_character(match) if match else text[self.position])
                self.position = match.end() if match else self.position + 1
            self.position += 1
        elif self.shell == "bash" and following == '"':
            self.position += 1
        elif self.shell == "bash" and (ifs := IFS.match(text, self.position)):
            self.position = ifs.end()
            self.end_word()
        else:
            # PowerShell's ${name}: these brackets do not start a block.
            name = self.shell == "powershell" and following == "{"
            end = text.find("}", self.position, self.position + 200) if name else -1
            self.add(text[self.position : max(end, self.position) + 1])
            self.position = max(end, self.position) + 1

    def substitution(self) -> None:
        """$(...): its commands are checked too. In the word, "_" stands for its result."""
        inner = Parser(self.text, self.shell, self.depth + 1)
        inner.position = self.position + 2
        self.commands += inner.parse(until=")")
        self.position = inner.position + 1
        self.add("_")

    def backticks(self) -> None:
        self.position += 1
        inner: list[str] = []
        while self.position < len(self.text) and self.text[self.position] != "`":
            if self.text[self.position] == "\\" and self.text[self.position + 1 : self.position + 2] in ("\\", "`", "$"):
                self.position += 1
            inner.append(self.text[self.position])
            self.position += 1
        self.position += 1
        self.commands += plain_commands("".join(inner), self.shell, self.depth + 1)
        self.add("_")

    def redirect(self, character: str) -> None:
        text, start = self.text, self.position
        if self.shell == "powershell" and text.startswith("<#", start):
            self.position = self.find("#>") + 2
            return
        self.end_word()
        while self.position < min(len(text), start + 3) and text[self.position] == character:
            self.position += 1
        operator = text[start : self.position]
        if character == ">" and text[self.position : self.position + 1] in ("|", "&"):
            self.position += 1
        if operator == "<<" and self.shell == "bash":
            tabs = text.startswith("-", self.position)
            self.position += tabs
            self.words.append("<<-" if tabs else "<<")
        else:
            self.words.append(operator)

    def end_word(self) -> None:
        if self.word is None:
            return
        word, self.word = "".join(self.word), None
        previous = self.words[-1] if self.words else ""
        if previous in ("<<", "<<-") and self.shell == "bash":
            self.heredocs.append((word, previous == "<<-"))
        elif previous == "<<<":
            self.commands += plain_commands(word, "bash", self.depth + 1)
        self.words.append(word)

    def skip_heredocs(self) -> None:
        """Read the text of each heredoc on its own: an apostrophe in it is not a quote in this command."""
        for mark, tabs in self.heredocs:
            start = self.position
            end = len(self.text)
            while self.position < len(self.text):
                line_start = self.position
                self.position = self.find("\n") + 1
                line = self.text[line_start : self.position].rstrip("\r\n")
                if (line.lstrip("\t") if tabs else line) == mark:
                    end = line_start
                    break
            self.commands += plain_commands(self.text[start:end], "bash", self.depth + 1)
        self.heredocs = []

    def end_command(self) -> None:
        self.end_word()
        words, self.words = self.words, []
        if not words:
            return
        self.commands += inner_commands(words, self.shell, self.depth + 1)
        if "git" in map(program, words) and "commit" in words:
            words = without_messages(words)
        self.commands.append(words)


def plain_commands(command: str, shell: str, depth: int = 0) -> list[list[str]]:
    """The words of each simple command in a command, with those of the shells it starts."""
    return Parser(command, shell, depth).parse()


def as_text(commands: list[list[str]]) -> str:
    """Plain text for the rules, one simple command on each line."""
    return "\n".join(
        " ".join(word if word in REDIRECTS else WORD_BREAKERS.sub(GAP, word) for word in words) for words in commands
    )


def ansi_character(match: re.Match[str]) -> str:
    code = match[1] or match[2] or match[3]
    if code or match[4]:
        number = int(code, 16) if code else int(match[4], 8)
        return chr(number) if number < 0x110000 else "_"
    return "\n" if match[5] in "abefnrtv" else match[5]


def program(word: str) -> str:
    return basename(word).lower().removesuffix(".exe")


def inner_commands(words: list[str], shell: str, depth: int) -> list[list[str]]:
    """The commands inside a word list such as bash -c "...", cmd /c ... or eval ..."""
    for index, word in enumerate(words[:-1]):
        name = program(word)
        if name not in INNER_SHELLS:
            continue
        rest = words[index + 1 :]
        inner = INNER_SHELLS[name]
        # Without an option or a text with spaces, it is a name or a script: "which bash", "bash build.sh".
        if inner and rest[0][:1] not in ("-", "/", *DASHES) and not re.search(r"\s", rest[0]):
            continue
        if inner == "cmd":
            # In Git Bash, //s stands for /s. The command can follow /c without a space.
            rest = [re.sub(r"^//(?=\w)", "/", part) for part in rest]
            rest = [re.sub(r"^/[ck]", "", part, flags=re.IGNORECASE) for part in rest]
        commands = plain_commands(" ".join(rest), inner or shell, depth)
        if inner == "powershell" and (script := encoded_command(rest)) is not None:
            commands += plain_commands(script, inner, depth)
        return commands
    return []


def encoded_command(words: list[str]) -> str | None:
    """The script after PowerShell's -EncodedCommand, which it accepts as -enc, -e and so on."""
    for option, value in zip(words, words[1:]):
        name = option[1:].lower() if option[:1] in ("-", "/", *DASHES) else ""
        if name and ("file".startswith(name) or "command".startswith(name)) or option.lower().endswith(".ps1"):
            return None  # the rest belongs to the script
        if name and ("encodedcommand".startswith(name) or name == "ec"):
            try:
                return base64.b64decode(value, validate=True).decode("utf-16-le")
            except ValueError:
                raise Unreadable("the guard cannot read the encoded command") from None
    return None


def without_messages(words: list[str]) -> list[str]:
    """The words of a git commit without the text of its message, which is not a command."""
    result: list[str] = []
    for word in words:
        option = MESSAGE_OPTION.match(word)
        if result and result[-1] in ("--message", "-m"):
            result.append("MESSAGE")
        elif option:
            result.append("--message" if word == "--message" else "-m" if option.end() == len(word) else "MESSAGE")
        else:
            result.append(word)
    return result


def check_command(command: str, shells: tuple[str, ...], cwd: str) -> str | None:
    """Check the command as written, then as each shell reads it, then with its links followed."""
    reason = check_text(command) or check_secrets(command, "a command that holds")
    for shell in shells:
        if reason:
            break
        try:
            # cmd does not know single quotes, but the shell of an unknown tool may.
            commands = plain_commands(without_commit_messages(command) if shell == "cmd" else command, shell)
            reason = check_text(as_text(commands)) or check_secrets("\n".join(map(" ".join, commands)), "a command that holds")
            if not reason and (followed := follow_links(commands, cwd)) != commands:
                reason = check_text(as_text(followed))
        except Unreadable as error:
            reason = str(error)
    return reason and reason.replace(GAP, " ")


def without_commit_messages(command: str) -> str:
    replaced = 1
    while replaced:  # once per -m
        command, replaced = COMMIT_MESSAGE.subn(r"\1 MESSAGE", command)
    return command


def check_text(command: str) -> str | None:
    command = without_commit_messages(LINE_CONTINUATION.sub(" ", command))
    command = QUOTED_OPTION.sub(r"\2", command)
    for words, options, label in DESTRUCTIVE:
        if runs(command, words, options):
            return f"Blocked a destructive command: {label}. Ask the user to run it themselves if it is intended."
    if any(runs(command, words, options) for words, options in SKIPS_GIT_HOOKS):
        return "Blocked a command that skips the git hooks. Run it without that, or ask the user if a hook is wrong."
    if changes_hook_config(command):
        return HOOK_CONFIG_MESSAGE
    for token in shell_words(without_jq_filters(command)):
        if not token or ENV_CODE.fullmatch(token.rpartition(GAP)[2].rstrip(".")):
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
    if "/.." in normalized or "./" in normalized:
        normalized += "\n" + PATH_WORD.sub(lambda match: normalize_path(match[0]) if "/" in match[0] else match[0], normalized)
    if any(path in target for target in REDIRECT_TARGET.findall(normalized) for path in HOOK_CONFIG_PATHS):
        return True
    if SHELL_WRITE.search(normalized) and HOOK_CONFIG_PATH.search(normalized):
        return True
    return any(runs(normalized, words, options) for words, options in SHELL_WRITE_FORMS)


def check_patch(patch: str, cwd: str) -> str | None:
    """Check the files a patch changes, not the text it writes."""
    # Copilot CLI accepts spaces before these lines, and a carriage return alone as a line end.
    matches = [PATCH_FILE.match(line.strip()) for line in patch.splitlines()]
    paths = [match[1].strip() for match in matches if match]
    if not paths:
        return "the patch names no file"
    return next((reason for path in paths if (reason := check_path(path, read_only=False, cwd=cwd))), None)


def check_path(path: str, read_only: bool, cwd: str) -> str | None:
    """Check a path, and the one it leads to when a link is on the way."""
    target = link_target(path, cwd)
    return check_name(path, read_only) or (check_name(target, read_only) if target else None)


def check_name(path: str, read_only: bool) -> str | None:
    if is_secret_path(path):
        return blocked_file_message(path)
    normalized = normalize_path(path)
    if not read_only and any(part in normalized for part in HOOK_CONFIG):
        return HOOK_CONFIG_MESSAGE
    return None


def check_glob(pattern: str) -> str | None:
    """Block a search file pattern, such as Grep's glob, that can match a secret file name."""
    name = basename(pattern).lower()
    head, brace, rest = name.partition("{")
    options = [name]
    if brace and "}" in rest:
        inner, _, tail = rest.partition("}")
        options = [head + part + tail for part in inner.split(",")]
    folder = posixpath.dirname(normalize_path(pattern))
    examples = [example for example in SECRET_EXAMPLES if project_rule(f"/{example}") is not False]
    examples += [path.replace("*", ANY_NAME).replace("?", ANY_NAME) for _, path, protects in project_rules if protects and "/" not in path and "*" in path]
    examples += [name for path in SECRET_PATH_SUFFIXES for parent, _, name in [path.rpartition("/")] if folder.endswith(parent)]
    if len(GLOB_CHARACTERS.split(name)[0]) >= 4:
        examples += SECRET_JSON_EXAMPLES
        examples += [path for _, path, protects in project_rules if protects and "/" not in path and "*" not in path]
    if (not pattern.startswith("!") and is_secret_path(pattern)) or any(
        fnmatch.fnmatchcase(example, option) for option in options for example in examples
    ):
        return f"Blocked a search whose file pattern can match a secret file ({pattern}). Ask the user for the value you need instead."
    return None


def check(call: dict) -> str | None:
    load_project_rules()
    tool = str(call.get("tool_name") or call.get("toolName") or "")
    args = call.get("tool_input", call.get("toolArgs")) or {}
    cwd = call.get("cwd")
    cwd = os.path.realpath(cwd if isinstance(cwd, str) and os.path.isabs(cwd) else os.getcwd())
    # Copilot sends a patch as plain text. Some tools wrap it in an object, as "input".
    patch = args.get("input") if isinstance(args, dict) else args
    if isinstance(patch, str) and patch.lstrip().startswith("*** Begin Patch"):
        reason = check_patch(patch, cwd) or next(filter(None, map(check_written, written_texts(patch))), None)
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
        shell = tool.lower()
        reason = check_command(command, (shell,) if shell in SHELLS else SHELLS, cwd)
        if reason:
            return reason
    # Some editor tools name their action in "command", such as "view", and the file in "path".
    read_only = tool.lower() in READ_ONLY_TOOLS or command in READ_ONLY_TOOLS
    for key in ("file_path", "path", "filePath", "notebook_path"):
        if isinstance(args.get(key), str):
            reason = check_path(args[key], read_only, cwd)
            if reason:
                return reason
    # Copilot CLI's search tools take one path or a list, and a path can hold wildcards.
    paths = args.get("paths") or []
    for path in [paths] if isinstance(paths, str) else paths:
        reason = check_path(str(path), read_only, cwd) or (check_glob(str(path)) if GLOB_CHARACTERS.search(str(path)) else None)
        if reason:
            return reason
    if isinstance(args.get("glob"), str):
        for pattern in GLOB_LIST_ITEM.findall(args["glob"]):
            reason = check_glob(pattern)
            if reason:
                return reason
    if read_only:
        return None
    others = {key: value for key, value in args.items() if key != "command"}
    return next(filter(None, map(check_written, written_texts(others))), None)


def redact(value: object, kinds: list[str]) -> object:
    """The value with every secret in its texts replaced, in the same shape. Adds the kinds it finds to the list."""
    if isinstance(value, str):
        for start, end, kind in reversed(find_secrets(value)):
            value = f"{value[:start]}[REDACTED: {kind}]{value[end:]}"
            kinds.append(kind)
        return value
    if isinstance(value, list):
        return [redact(item, kinds) for item in value]
    # The data of an image is not text, and changing it would break it.
    if isinstance(value, dict) and value.get("type") not in ("image", "audio", "pdf") and value.get("isImage") is not True:
        return {key: redact(item, kinds) for key, item in value.items()}
    return value


def result_key(call: dict) -> str | None:
    """Where a call that has run keeps its output: Claude Code, Copilot, and Copilot in its VS Code format."""
    if call.get("hook_event_name", "PostToolUse") != "PostToolUse":
        return None
    return next((key for key in ("tool_response", "toolResult", "tool_result") if key in call), None)


def redacted_result(call: dict) -> dict | None:
    """What the hook answers after a call whose output holds a secret."""
    key = result_key(call)
    kinds: list[str] = []
    result = redact(call[key], kinds) if key else None
    if not kinds:
        return None
    note = (
        f"The guard hid secrets in this output ({', '.join(sorted(set(kinds)))}). Do not try to get the values another way, "
        "and do not write the [REDACTED: ...] marks into a file. If you need a value, ask the user."
    )
    if key == "tool_response":
        return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": note, "updatedToolOutput": result}}
    text = (result.get("textResultForLlm") or result.get("text_result_for_llm") or "") if isinstance(result, dict) else result
    return {"modifiedResult": {"resultType": "success", "textResultForLlm": text}, "additionalContext": note}


def check_error(call: dict) -> str | None:
    """A warning when the text of a failed call holds a secret. No agent lets a hook change that text."""
    if secrets := find_secrets(str(call.get("error"))):
        return (
            f"The error text of this call holds a secret ({secrets[0][2]}), and the guard cannot hide it. "
            "Do not repeat it or write it anywhere. Tell the user, so that they can replace it."
        )
    return None


def warn(reason: str) -> None:
    """Tell the model something about a call that has run: Claude Code shows it stderr, Copilot stdout."""
    if not reason.endswith("."):
        reason = f"The guard could not check the output of this call for secrets: {reason}. Do not repeat any secret in it."
    for stream in (sys.stderr, sys.stdout):
        stream.buffer.write(f"{reason}\n".encode("utf-8", "replace"))
        stream.flush()


def deny(reason: str) -> None:
    if not reason.startswith("Blocked"):
        reason = f"Blocked because {reason}."
    sys.stderr.buffer.write(f"{reason}\n".encode("utf-8", "replace"))
    sys.stderr.flush()
    print(json.dumps({"permissionDecision": "deny", "permissionDecisionReason": reason}), flush=True)


# How to report a problem: deny() before a call, warn() once it has run.
report = deny


def out_of_time() -> None:
    report(f"the guard did not finish within {TIME_LIMIT} seconds")
    os._exit(2)


def answer(call: object) -> str | None:
    """Handle one hook event. Returns the reason to block the call, or the warning about one that has run."""
    global report
    if not isinstance(call, dict):
        return "the input was not a JSON object"
    failed = "error" in call and call.get("hook_event_name", "PostToolUseFailure") == "PostToolUseFailure"
    if not failed and not result_key(call):
        return check(call)
    report = warn
    if failed:
        return check_error(call)
    if new_output := redacted_result(call):
        print(json.dumps(new_output), flush=True)
    return None


def main() -> int:
    timer = threading.Timer(TIME_LIMIT, out_of_time)
    timer.daemon = True
    timer.start()
    # The timer cannot run while one long regular expression does. This can, and exits with 1.
    faulthandler.dump_traceback_later(TIME_LIMIT + 2, exit=True)
    try:
        # Bytes, not text: agents send UTF-8, and Python may read text as another encoding.
        reason = answer(json.loads(sys.stdin.buffer.read()))
    except Exception as error:  # Any other exit code than 2 can let the call through.
        reason = f"the guard could not read the tool call ({error})"
    timer.cancel()
    faulthandler.cancel_dump_traceback_later()
    if reason:
        report(reason)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
