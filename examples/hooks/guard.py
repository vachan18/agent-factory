#!/usr/bin/env python3
"""Example guard hook for Claude Code and GitHub Copilot.

Before a tool call, it reads the call as JSON on stdin and exits 2 (block), with a reason on stderr and as JSON on
stdout, when the call:
- runs a destructive shell command (recursive delete, including PowerShell's and cmd's; force push,
  including a +refspec; deleting remote branches; hard reset; forced clean; forced branch delete; deleting Docker Compose
  volumes), except a recursive delete of only the folders that the project lists in guard-delete.txt;
- reads, writes or names a secret file (.env, private keys, the logins that tools save, and the project's own list in
  guard-paths.txt), or names a file pattern (glob) that can match one;
- writes a secret, such as a token or a private key, or holds one in a command;
- skips the git hooks, or changes them or the hook configuration that runs this guard, or starts an agent without it.
Exits 0 to let the call continue. A call it cannot parse, or cannot check in time, is blocked.

When a settings file changes during a session of Claude Code, it exits 2 to keep the old settings, if the new ones switch
the guard off.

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
import functools
import itertools
import json
import math
import os
import posixpath
import re
import sys
import threading
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import unquote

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
TERRAFORM = re.compile(r"\b(terraform|tofu)\b")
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
    ((TERRAFORM,), (re.compile(rf"\sdestroy{END}"),), "infrastructure delete (terraform destroy)"),
    ((TERRAFORM, re.compile(r"\sapply\b")), (re.compile(rf"\s--?destroy{END}"),), "infrastructure delete (terraform apply -destroy)"),
    ((re.compile(r"\bkubectl\b"),), (re.compile(rf"\sdelete{END}"),), "cluster resource delete (kubectl delete)"),
    (
        (re.compile(r"\bdd\b"),),
        (re.compile(r"\s['\"]?of=['\"]?/dev/(sd|hd|vd|xvd|nvme|mmcblk|r?disk|mapper/|md|dm-)"),),
        "overwriting a disk (dd of=/dev/...)",
    ),
    ((GIT, re.compile(rf"\bstash\s+clear{END}")), (), "deleting every stash (git stash clear)"),
)
# SQL that deletes a table, a schema or a database, in a command that also names a database client. They can be in
# different parts of it, as in echo "..." | psql.
SQL_CLIENT = re.compile(r"(?<![\w.-])(psql|mysql|mariadb|sqlite3|sqlcmd)(\.exe)?(?![\w.-])")
SQL_DROP = re.compile(r"(?<![A-Za-z0-9_])DROP[\s\u02cd]+(TABLE|DATABASE|SCHEMA)(?![A-Za-z0-9_])", re.IGNORECASE)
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
# Folders the agent may delete with everything in them, such as node_modules: one plain name on each line. See README.md.
DELETABLE_FOLDERS = Path(__file__).with_name("guard-delete.txt")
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
# Whole commands that keep a secret file out of git and never open it. Only spaces: a new line starts another command.
IGNORES_FILE = re.compile(r"git check-ignore(?: -[qvn]+)*(?: (?!-)[\w./-]+)+|echo (['\"]?)[\w./*-]+\1 ?>> ?\.gitignore")
GLOB_CHARACTERS = re.compile(r"[*?\[{]")
# Claude Code's Grep takes several patterns in one glob, separated by spaces or commas outside {}.
GLOB_LIST_ITEM = re.compile(r"(?:\{[^}]*\}|[^\s,{])+")
HOOK_CONFIG = (
    "/.claude/settings.json", "/.claude/settings.local.json", "/.claude/hooks/", "/.github/hooks/", "/.git/hooks/",
    # Copilot: a settings file of the project, or of the user, can switch every hook off.
    "/.github/copilot/settings.json", "/.github/copilot/settings.local.json", "/.copilot/settings.json", "/.copilot/config.json", "/.copilot/hooks/",
    # Settings that an administrator manages, for Claude Code and for Copilot.
    "/managed-settings.json", "/managed-settings.d/", "/github-copilot/policy.d/", "/github/copilot/policy.d/",
    # These can hold core.hooksPath.
    "/.git/config", "/.gitconfig",
)  # fmt: skip
HOOK_CONFIG_MESSAGE = "Blocked a change to the hook configuration (this guard, or the git hooks). Ask the user to make it. To read it, use cat or your file tool."
# Workflows run on GitHub with the project's secrets. "!.github/workflows/" in guard-paths.txt allows changes to them.
WORKFLOWS = "/.github/workflows/"
WORKFLOW_MESSAGE = "Blocked a change to a GitHub workflow, which runs with the project's secrets. Show the change to the user and ask them to make it. Reading it is allowed."
# A person decides which findings of scripts/security_scan.py may stay.
ACCEPTED = "/.security/accepted.json"
ACCEPTED_MESSAGE = "Blocked a change to the list of accepted security findings. Only a person may accept one: tell the user its ID and the reason. Reading the list is allowed."
# The folders above those files. Moving or deleting one takes the hooks with it.
HOOK_FOLDER = re.compile(r"/(\.claude|\.github|\.github/copilot|\.git|\.copilot)$")
# Files and folders to try a wildcard on. Only below a folder that starts with a dot: *.json would match managed-settings.json.
HOOK_FOLDERS = tuple(tuple(path.strip("/").split("/")) for path in HOOK_CONFIG if path.startswith("/.") and path[-1] == "/")
HOOK_EXAMPLES = (
    *(tuple(path.strip("/").split("/")) for path in HOOK_CONFIG if re.match(r"/\..+/", path)),
    *((*folder, name) for folder in HOOK_FOLDERS for name in ("guard.py", "guard-paths.txt", "guard-delete.txt", "copilot-guard.json", "pre-commit")),
)


class Protected:
    """The files that the agent may read but not change, and the ways to find their names in a command."""

    def __init__(self, *others: str) -> None:
        self.workflows = WORKFLOWS in others
        self.accepted = ACCEPTED in others
        # The ones inside a project.
        self.project = (*HOOK_CONFIG[:7], *HOOK_CONFIG[-2:], *others)
        self.parts = (*HOOK_CONFIG, *others)
        paths = [part.strip("/") for part in self.parts]
        self.path = re.compile("|".join(("" if path[0] == "." else r"(?<![\w-])") + re.escape(path) for path in paths))
        # A file name in quotes in a program, such as open('.claude/settings.json'). Other text can mention the file.
        self.in_code = re.compile(rf"""['"`][^\s'"`]*(?:{self.path.pattern})[^\s'"`]*['"`]""")

    def is_parent(self, path: str) -> bool:
        """True for a folder above those files."""
        return bool(HOOK_FOLDER.search(path)) or (self.accepted and path.endswith("/.security"))

    def can_match(self, pattern: str) -> tuple[bool, bool]:
        """Whether a wildcard can match one of the files, and whether it can match a folder above them."""
        file = matches_hook(pattern) or (self.workflows and matches_workflow(pattern))
        folders = (".claude", ".github", *([".security"] if self.accepted else []))
        return file or (self.accepted and can_match(pattern, (".security", "accepted.json"))), any(can_match(pattern, (name,)) for name in folders)


HOOKS_ONLY, HOOKS_AND_WORKFLOWS, HOOKS_AND_ACCEPTED = Protected(), Protected(WORKFLOWS), Protected(ACCEPTED)
EVERYTHING = Protected(WORKFLOWS, ACCEPTED)
protected = EVERYTHING  # see check()
# Programs that only read the files they are given, or only show text. Any other program that names a hook file is
# blocked: a list of the ones that change files can never be complete.
READERS = frozenset(
    "[ [[ actionlint ag awk basename bat cat cksum claude cmp compare-object comm copilot cut diff dir dirname du echo egrep fgrep file find findstr for foreach "
    "gawk gc gci get-childitem get-content get-filehash get-item get-itemproperty gh gi grep head jq less ls md5sum more nl od printf readlink realpath "
    "resolve-path rg sed select-string sha1sum sha256sum shasum sls stat tac tail test test-path tree type wc which write-host write-output yamllint".split()
)
# Programs that only search or show the text they are given. A command made of nothing else cannot run that text.
TEXT_PROGRAMS = frozenset("cat cd echo egrep fgrep findstr grep head ls printf pwd rg select-string sls tail wc write-host write-output".split())
GIT_READERS = frozenset(
    "add blame cat-file check-ignore commit describe diff fetch grep log ls-files ls-tree notes push rev-list rev-parse shortlog show status tag".split()
)
# Options that make one of these programs change files.
READER_WRITES = {
    "find": re.compile(r"-(delete|exec(dir)?|ok(dir)?|fprint[0f]?|fls)$"),
    **dict.fromkeys(("sed", "awk", "gawk"), re.compile(r"-([a-zA-Z]*i|-in-place|-include)([.=].*)?$")),
    "git": re.compile(r"--output(=|$)"),
}
# Programs that change or replace a whole folder.
FOLDER_CHANGERS = frozenset(
    "attrib chmod chown copy copy-item cp cpi del erase expand-archive git icacls install link ln mi mklink move move-item mv rd ren rename rename-item "
    "ri rm rmdir rni robocopy rsync remove-item shred takeown trash unzip xcopy".split()
)
LINK_TYPES = {"junction", "symboliclink", "hardlink"}
CHANGE_FOLDER = {"cd", "chdir", "pushd", "set-location", "sl", "push-location"}
# Words before the program itself.
BEFORE_PROGRAM = {"sudo", "doas", "env", "time", "nohup", "command", "builtin", "exec", "xargs", "nice", "if", "elif", "while", "until", "then", "do", "else", "!", "{"}
ASSIGNMENT = re.compile(r"[A-Za-z_]\w*\+?=")
INTERPRETER = re.compile(r"(python[\d.]*|py|node|deno|bun|ruby|perl|php)$")
# Options and variables that start Claude Code without the hooks of the project, or without asking for permission.
NO_HOOKS_OPTIONS = {"--bare", "--safe-mode", "--restricted", "--dangerously-skip-permissions", "--allow-dangerously-skip-permissions"}
NO_HOOKS_VARIABLE = re.compile(r"\bCLAUDE_CODE_(SIMPLE|SAFE_MODE)\s*=")
NO_HOOKS_MESSAGE = "Blocked starting an agent without its hooks or its permission checks, or switching them off. Start it with its normal settings, or ask the user."
# Marks around the text of a heredoc, among the commands of a parsed command.
HEREDOC, HEREDOC_END = "\u02cdheredoc", "\u02cdheredoc-end"
# Arguments of any tool that hold a file, or a command.
FILE_ARGUMENT = re.compile(r"(path|file|filename|uri|dir|directory|folder)s?$|^(source|src|destination|dest|target|from|to)$", re.IGNORECASE)
COMMAND_ARGUMENT = re.compile(r"^(command|cmd|script)s?$", re.IGNORECASE)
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
    ((re.compile(r"\bsed\b"),), (re.compile(r"\s(-[a-z]*i|--in-place\b)"), HOOKS_ONLY.path)),
    ((GIT, re.compile(r"\b(checkout|restore)\b")), (HOOKS_ONLY.path,)),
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
MAX_FOLDER = 400
SINGLE_QUOTES = {"bash": "'", "powershell": "'\u2018\u2019\u201a\u201b", "cmd": ""}
DOUBLE_QUOTES = {"bash": '"', "powershell": '"\u201c\u201d\u201e', "cmd": '"'}
ESCAPE = {"bash": "\\", "powershell": "`", "cmd": "^"}
BLANKS = {"bash": " \t\r", "powershell": " \t\r\v\f\x85\xa0", "cmd": " \t\r;,="}
SEPARATORS = {"bash": ";&|", "powershell": ";&|", "cmd": "&|"}
OPENING = {"bash": "(", "powershell": "({", "cmd": "("}
CLOSING = {"bash": ")", "powershell": ")}", "cmd": ")"}
# PowerShell can list a whole folder tree and pipe it to a delete: Get-ChildItem -Recurse -File | Remove-Item.
LISTS_FOLDER = {"get-childitem", "gci", "dir", "ls"}
WHOLE_TREE = re.compile(r"-(r(e(c(u(r(se?)?)?)?)?)?|s|dep(th?)?)(:|$)", re.IGNORECASE)
DELETES_ITEM = {"remove-item", "ri", "rm", "del", "erase", "rd", "rmdir"}
FILTERS = {"where-object", "where", "?"}
DASHES = "\u2013\u2014\u2015"  # PowerShell reads these as "-" at the start of a parameter.
# Where a shell can see a command and the parser only a comment or text: variables and substitutions, a carriage return,
# and PowerShell's <#, --% and @' or @".
HARD_TO_READ = re.compile(rf"[$`\r]|<#|[-{DASHES}]%|@[{SINGLE_QUOTES['powershell']}{DOUBLE_QUOTES['powershell']}]")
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
# In bash, "#" starts a comment only after one of these.
BEFORE_COMMENT = " \t\n;&|()<>"
# Bash's ${name#text}, ${name/text/text} and so on, where a single quote is a quote also inside double quotes.
CUTS_TEXT = re.compile(r"\$\{[!#]?(?:\w+|[@*#?$!-])(?:\[[^\]]{0,100}\])?[#%/^,]")
HEREDOC_START = re.compile(r"(?<!<)<<(?!<)")
# PowerShell's text between @' and '@, or @" and "@, which starts on the next line.
HERE_STRING = re.compile(r"@(['\"\u2018-\u201e])[ \t]*\r?\n")
# After PowerShell's --%, only a new line, a pipe, && and || end the arguments, and only double quotes are quotes.
VERBATIM = re.compile(r"--%(?![^\s;|&(){},])")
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


deletable_folders: set[str] = set()


def load_deletable_folders() -> None:
    deletable_folders.clear()
    try:
        lines = DELETABLE_FOLDERS.read_text(encoding="utf-8-sig").splitlines()
    except FileNotFoundError:
        return
    except (OSError, ValueError) as error:
        raise ValueError(f"{DELETABLE_FOLDERS.name}: {error}") from None
    for name in filter(None, map(str.strip, lines)):
        if name.startswith("#"):
            continue
        # Not a path or a wildcard, and no name with a dot, such as .git, except a cache.
        if not re.fullmatch(r"\w[\w-]*|\.[\w-]*cache", name):
            raise ValueError(f"{DELETABLE_FOLDERS.name}: {name} is not a plain folder name")
        deletable_folders.add(name)


def deletes_only_listed_folders(command: str) -> bool:
    """True for one delete command that names nothing but folders from guard-delete.txt, such as rm -rf dist."""
    name, *words = command.split() or [""]
    options = [word for word in words if word.startswith("-")]
    folders = {word.removeprefix("./") for word in words if not word.startswith("-")}
    return (
        "\n" not in command.strip()
        and name in ("rm", "Remove-Item")
        and bool(folders)
        and folders <= deletable_folders
        and all(re.fullmatch(r"-([rRfv]+|-recursive|-force|Recurse|Force)", option) for option in options)
    )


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
        self.heredocs: list[tuple[str, bool, bool]] = []  # end marks to look for, whether tabs may precede them, and whether one is quoted
        self.quoted = False  # a part of the current word is in quotes or escaped
        self.braces = 0  # bash's ${ that are open, outside quotes
        self.nested = 0  # double quotes inside "${...}"
        self.lists_tree = False  # this part of a PowerShell pipeline lists a whole folder tree
        self.gets_tree = False  # an earlier part of the pipeline does
        self.after_pipe = False  # nothing was read since the last pipe

    def parse(self, until: str = "") -> list[list[str]]:
        """Read commands up to the closing character of a substitution, or to the end."""
        text, shell = self.text, self.shell
        # The words before each open bracket, with gets_tree and lists_tree there: the command goes on after it.
        outer: list[tuple[list[str], bool, bool]] = []
        while self.position < len(text):
            character = text[self.position]
            if character == until and not outer:
                break
            if character == "\n":
                self.position += 1
                self.end_command()
                self.end_pipeline(outer)
                self.skip_heredocs()
            elif character in BLANKS[shell]:
                self.position += 1
                self.end_word()
            elif character in SEPARATORS[shell]:
                self.end_command()
                if character == "|" and not text.startswith("||", self.position):
                    self.position += 1
                    self.gets_tree = self.gets_tree or self.lists_tree
                    self.lists_tree, self.after_pipe = False, True
                else:
                    self.position += 2 if character == "|" else 1
                    self.end_pipeline(outer)
            elif character in OPENING[shell]:
                self.position += 1
                self.end_word()
                outer.append((self.words, self.gets_tree, self.lists_tree))
                self.words = []
                self.lists_tree = self.after_pipe = False
            elif character in CLOSING[shell]:
                self.position += 1
                self.end_command()
                if outer:
                    result = self.lists_tree or self.gets_tree  # the last pipeline in the brackets gives a tree
                    self.words, self.gets_tree, self.lists_tree = outer.pop()
                    if not (self.words and program(self.words[0]) in FILTERS):
                        self.lists_tree = self.lists_tree or result
                    self.words.append("_")
            elif character in "<>":
                self.redirect(character)
            elif self.word is None and character == "#" and self.starts_comment():
                self.position = self.find("\n")
            else:
                self.word_part(character)
        self.end_command()
        for self.words, self.gets_tree, self.lists_tree in outer:
            self.end_command()
        return self.commands

    def starts_comment(self) -> bool:
        if self.shell == "bash":
            return not self.braces and (not self.position or self.text[self.position - 1] in BEFORE_COMMENT)
        return self.shell == "powershell"

    def end_pipeline(self, outer: list[tuple[list[str], bool, bool]]) -> None:
        """Forget what the pipeline lists. After a pipe, it goes on: on the next line, or after PowerShell's "&"."""
        if not self.after_pipe:
            self.gets_tree = bool(outer) and outer[-1][1]
            self.lists_tree = False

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
            self.quoted = True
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
        elif shell == "powershell" and self.word is None and (here := HERE_STRING.match(text, self.position)):
            self.here_string(here)
        elif shell == "powershell" and self.word is None and VERBATIM.match(text, self.position) and self.words[-1:] not in ([">"], [">>"]):
            self.verbatim()
        elif plain := PLAIN.match(text, self.position):
            self.position = plain.end()
            self.add(plain[0])
        else:
            self.position += 1
            if character == "}" and self.braces:
                self.braces -= 1
            self.add("-" if self.word is None and shell == "powershell" and character in DASHES else character)

    def here_string(self, start: re.Match[str]) -> None:
        text = self.text
        quotes = next(quotes for quotes in (SINGLE_QUOTES["powershell"], DOUBLE_QUOTES["powershell"]) if start[1] in quotes)
        end = re.compile(f"\n[{quotes}]@").search(text, start.end() - 1)
        content = text[start.end() : end.start() if end else len(text)]
        self.position = end.end() if end else len(text)
        self.add(content)
        if quotes == DOUBLE_QUOTES["powershell"]:
            self.commands += Parser(content, self.shell, self.depth + 1).substitutions()

    def verbatim(self) -> None:
        """The arguments after PowerShell's --%, which it does not read."""
        text = self.text
        self.add("--%")
        self.position += 3
        self.end_word()
        in_quotes = False
        while self.position < len(text):
            character = text[self.position]
            if character == "\n" or not in_quotes and (character == "|" or text.startswith("&&", self.position)):
                break
            self.position += 1
            if character == '"':
                in_quotes = not in_quotes
                self.add("")
            elif character.isspace() and not in_quotes:
                self.end_word()
            else:
                self.add(character)

    def substitutions(self) -> list[list[str]]:
        """The commands in a text that is not a command itself, but in which the shell runs $(...) and bash's `...`."""
        for_command = re.compile(re.escape(ESCAPE[self.shell]) + r"|\$\(" + ("|`" if self.shell == "bash" else ""))
        while found := for_command.search(self.text, self.position):
            self.position = found.start()
            if found[0] == "$(":
                self.substitution()
            elif found[0] == ESCAPE[self.shell]:
                self.position += 2
            else:
                self.backticks()
        return self.commands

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
            self.quoted = True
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
            elif character == "$" and following == "{" and shell == "bash":
                self.braces_in_quotes()
            elif plain := PLAIN.match(text, self.position):
                self.position = plain.end()
                self.add(plain[0])
            else:
                self.position += 1
                self.add(character)

    def braces_in_quotes(self, depth: int = 1) -> None:
        """Bash's "${name...}", in which quotes start again."""
        if depth > MAX_DEPTH:
            raise Unreadable(f"the command is nested more than {MAX_DEPTH} levels deep")
        text = self.text
        cuts = CUTS_TEXT.match(text, self.position)
        self.position = cuts.end() if cuts else self.position + 2
        self.add("${")
        while self.position < len(text):
            character = text[self.position]
            if character == "}":
                self.position += 1
                self.add("}")
                return
            if character == "$" and text.startswith("${", self.position):
                self.braces_in_quotes(depth + 1)
            elif character == "$" and (text.startswith("$(", self.position) or cuts):
                self.dollar()
            elif character == "`":
                self.backticks()
            elif character == "\\":
                self.escape()
            elif character == "'" and cuts:
                self.single_quotes()
            elif character == '"':
                self.position += 1
                self.nested += 1
                if self.nested > MAX_DEPTH:
                    raise Unreadable(f"the command is nested more than {MAX_DEPTH} levels deep")
                self.double_quotes()
                self.nested -= 1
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
            self.braces += self.shell == "bash" and following == "{"
            self.add(text[self.position : max(end, self.position) + 1])
            self.position = max(end, self.position) + 1

    def substitution(self) -> None:
        """$(...): its commands are checked too. In the word, "_" stands for its result."""
        inner = Parser(self.text, self.shell, self.depth + 1)
        inner.position = self.position + 2
        self.commands += inner.parse(until=")")
        self.lists_tree = self.lists_tree or inner.lists_tree or inner.gets_tree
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
            if self.word is None:
                self.position = self.find("#>") + 2
            else:  # in the middle of a word, it is not a comment
                self.position += 2
                self.add("<#")
            return
        in_word = self.shell == "powershell" and self.word is not None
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
        if in_word and text[self.position : self.position + 1].strip():
            self.add("")  # PowerShell reads a>b as one word, so what follows does not start a comment or a text block

    def end_word(self) -> None:
        if self.word is None:
            return
        word, self.word = "".join(self.word), None
        quoted, self.quoted = self.quoted, False
        previous = self.words[-1] if self.words else ""
        if previous in ("<<", "<<-") and self.shell == "bash":
            self.heredocs.append((word, previous == "<<-", quoted))
        elif previous == "<<<":
            self.commands += plain_commands(word, "bash", self.depth + 1)
        self.words.append(word)

    def skip_heredocs(self) -> None:
        """Read the text of each heredoc on its own: an apostrophe in it is not a quote in this command."""
        for mark, tabs, quoted in self.heredocs:
            start = self.position
            end = len(self.text)
            while self.position < len(self.text):
                line_start = self.position
                self.position = self.find("\n") + 1
                line = self.text[line_start : self.position].rstrip("\r\n")
                if (line.lstrip("\t") if tabs else line) == mark:
                    end = line_start
                    break
            reader = self.heredoc_reader(self.text[start:end])
            if not quoted:
                self.commands += Parser(self.text[start:end], "bash", self.depth + 1).substitutions()
            self.commands.append([HEREDOC, reader])
            self.commands += plain_commands(self.text[start:end], "bash", self.depth + 1)
            self.commands.append([HEREDOC_END])
        self.heredocs = []

    def heredoc_reader(self, text: str) -> str:
        """What a heredoc is: "shell" commands, "hook-code" that names a hook file, or other "text"."""
        for words in reversed(self.commands):
            for name in map(program, words):
                if name in INNER_SHELLS:
                    return "shell"
                if INTERPRETER.match(name):
                    return "hook-code" if protected.in_code.search(text.replace("\\", "/").lower()) else "text"
            if "<<" in words or "<<-" in words:
                break
        return "text"

    def end_command(self) -> None:
        self.end_word()
        words, self.words = self.words, []
        if not words:
            return
        self.after_pipe = False
        if self.shell == "powershell":
            started = without_prefixes(words)
            if started and program(started[0]) in LISTS_FOLDER and any(map(WHOLE_TREE.match, started)):
                self.lists_tree = True
            if self.gets_tree and program(words[0]) in DELETES_ITEM:
                words.append("-Recurse")  # that is what it amounts to, so the rule for Remove-Item -Recurse finds it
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
            option = next((i for i, part in enumerate(rest) if re.match(r"/[ck]", part, re.IGNORECASE)), None)
            if option is not None:  # the first one only: a later one belongs to a cmd that this one starts
                rest[option] = rest[option][2:]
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
    only_text = all(only_shows_text(command, shell) for shell in shells)
    reason = check_text(command, only_text) or check_secrets(command, "a command that holds")
    for shell, text in [(shell, text) for shell in shells for text in readings(command, shell)]:
        if reason:
            break
        try:
            # cmd does not know single quotes, but the shell of an unknown tool may.
            commands = plain_commands(without_commit_messages(text) if shell == "cmd" else text, shell)
            reason = check_text(as_text(commands), only_text) or check_secrets("\n".join(map(" ".join, commands)), "a command that holds")
            reason = reason or check_hooks(commands, shell, cwd)
            if not reason and (followed := follow_links(commands, cwd)) != commands:
                reason = check_text(as_text(followed), only_text) or check_hooks(followed, shell, cwd)
        except Unreadable as error:
            reason = str(error)
    return reason and reason.replace(GAP, " ")


def readings(command: str, shell: str) -> list[str]:
    """The command, and other ways to read it when the guard cannot know which one is right. It checks them all."""
    if shell != "bash":
        return [command]
    texts = [command]
    if "\r" in command:  # Git Bash ignores it, other bashes do not
        texts += [command.replace("\r", ""), command.replace("\\\r\n", "\n")]
    # In ((1<<2)), a[1<<2] and ${x:-<<a}, no heredoc starts.
    return texts + [HEREDOC_START.sub("< <", text) for text in texts if any(is_open(text[: start.start()]) for start in HEREDOC_START.finditer(text))]


def is_open(text: str) -> bool:
    """True when a text ends inside (( or ${, or its last line inside [. It does not look at quotes."""
    line = text[text.rfind("\n") + 1 :]
    return text.rfind("((") > text.rfind("))") or text.rfind("${") > text.rfind("}") or line.rfind("[") > line.rfind("]")


def only_shows_text(command: str, shell: str) -> bool:
    """True for a command such as grep -rn "rm -rf" docs, which names a destructive command but cannot run it."""
    if HARD_TO_READ.search(command):
        return False
    try:
        commands = plain_commands(command, shell)
    except Unreadable:
        return False
    for words in commands:
        if words[0].lower() not in TEXT_PROGRAMS:
            return False
        # rg can start a program for each file.
        if any(word.startswith(("--pre", "--hostname-bin")) for word in words):
            return False
        # Text written to a file can be a script. The parser reads 2>&1 as "2 > 1".
        if any(word.startswith(">") and target not in ("/dev/null", "1", "2") for word, target in zip(words, [*words[1:], ""])):
            return False
    return True


def without_commit_messages(command: str) -> str:
    replaced = 1
    while replaced:  # once per -m
        command, replaced = COMMIT_MESSAGE.subn(r"\1 MESSAGE", command)
    return command


def check_text(command: str, only_text: bool = False) -> str | None:
    """Check the text of a command. With only_text, one that only searches or shows text, it may name any command."""
    # Before lines are joined: PowerShell runs what follows a \ at the end of a line as a new command.
    if IGNORES_FILE.fullmatch(command):
        return None
    command = without_commit_messages(LINE_CONTINUATION.sub(" ", command))
    command = QUOTED_OPTION.sub(r"\2", command)
    if not only_text and not deletes_only_listed_folders(command):
        label = next((label for words, options, label in DESTRUCTIVE if runs(command, words, options)), None)
        if not label and SQL_CLIENT.search(command) and SQL_DROP.search(command):
            label = "deleting a table or database (DROP)"
        if label:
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
    """True when a shell command redirects into, or runs a file-changing command on, the hook config.

    It reads the text, so it also finds words in prose. Workflows are named there often, so only check_hooks looks for them.
    """
    normalized = re.sub(r"/(\.?/)+", "/", command.replace("\\", "/")).lower()
    if "/.." in normalized or "./" in normalized:
        normalized += "\n" + PATH_WORD.sub(lambda match: normalize_path(match[0]) if "/" in match[0] else match[0], normalized)
    if any(map(HOOKS_ONLY.path.search, REDIRECT_TARGET.findall(normalized))):
        return True
    if SHELL_WRITE.search(normalized) and HOOKS_ONLY.path.search(normalized):
        return True
    return any(runs(normalized, words, options) for words, options in SHELL_WRITE_FORMS)


class HookPaths:
    """Where the hooks of this project are, and whether a path leads to them."""

    def __init__(self, cwd: str) -> None:
        self.names = functools.lru_cache(maxsize=1000)(self.find_names)
        self.cwd = self.full(cwd, "")
        self.root = cwd
        guard = Path(__file__).resolve()
        installed = str(guard.parents[2]) if guard.parts[-3:-1] in ((".claude", "hooks"), (".github", "hooks")) else None
        for folder in filter(None, (os.environ.get("CLAUDE_PROJECT_DIR"), installed)):
            real = os.path.realpath(folder)
            if f"{self.cwd}/".startswith(f"{self.full(real, '')}/"):
                self.root = real
                break
        self.prefix = self.full(self.root, "")
        self.own_folders = [f"{self.prefix}/{name}" for name in (".claude", ".github", ".git", ".security")]
        # The real place of each one that is reached through a link.
        self.linked: list[str] = []
        for path in protected.project:
            if (target := link_target(path.strip("/"), self.root)) is not None:
                self.linked.append(self.full(target, ""))

    @staticmethod
    def full(path: str, folder: str) -> str:
        """The normalized full path of a path, as seen from a folder that is one."""
        path = path.replace("\\", "/")
        if path.startswith("~"):
            try:
                path = os.path.expanduser(path).replace("\\", "/")
            except ValueError:
                pass  # on Linux and macOS, a user name with a character that no name can have
        if os.name == "nt":
            path = re.sub(r"^/([a-zA-Z])(?=/|$)", r"\1:", path)  # Git Bash's /c/folder
        absolute = path.startswith("/") or re.match(r"[a-zA-Z]:", path)
        return normalize_path(path if absolute else f"{folder}/{path}")

    def inside(self, path: str) -> str:
        """The part of a full path below the project folder. Other paths stay as they are."""
        return path[len(self.prefix) :] if f"{path}/".startswith(f"{self.prefix}/") else path

    def is_hook(self, path: str) -> bool:
        """True for the full path of a hook file, or of a folder that holds only hooks."""
        return any(part in f"{self.inside(path)}/" for part in protected.parts) or any(f"{path}/".startswith(f"{link}/") for link in self.linked)

    def find_names(self, word: str, folder: str) -> tuple[bool, bool]:
        """Whether a word names a hook file, and whether it names a folder that holds one. Use names, which remembers."""
        if protected.path.search(re.sub(r"/(\.?/)+", "/", word.replace("\\", "/")).lower()):
            return True, False
        hook = parent = False
        for part in {word, *re.split(r"[=,@]", word)} if len(word) <= MAX_PATH else ():
            if not part or part.startswith("-") or re.search(r"\s", part):
                continue
            path = self.full(part, folder)
            inner = self.inside(path)
            hook = hook or self.is_hook(path)
            parent = parent or protected.is_parent(inner)
            if GLOB_CHARACTERS.search(inner):  # in the word, or in the folder, as after cd .cl*
                head, brace, rest = inner.partition("{")
                choices, _, tail = rest.partition("}")
                for option in [head + choice + tail for choice in choices.split(",")[:20]] if brace else [inner]:
                    file, above = protected.can_match(option)
                    hook, parent = hook or file, parent or above
        return hook, parent

    def has_other_name(self, path: str) -> bool:
        """True when a file is a hook file under another name (a hard link)."""
        try:
            found = os.stat(path)
            if found.st_nlink < 2:
                return False
            places = [Path(self.root, name.strip("/")) for name in protected.project]
            files = [file for place in places for file in (place.iterdir() if place.is_dir() else [place])]
            return any(os.path.samestat(found, file.stat()) for file in files if file.is_file())
        except (OSError, ValueError):
            return False


def without_prefixes(words: list[str]) -> list[str]:
    """The words from the program on, without sudo, variables, options of these, and so on."""
    for index, word in enumerate(words):
        if words[index + 1 : index + 2] == ["="]:  # PowerShell's $x = command
            return without_prefixes(words[index + 2 :])
        if not (word in BEFORE_PROGRAM or word.startswith("-") or ASSIGNMENT.match(word)):
            return words[index:]
    return []


def can_match(pattern: str, path: tuple[str, ...]) -> bool:
    """True when a shell wildcard can match the path. A name that starts with a dot needs one in the pattern."""
    parts = pattern.split("/")[-len(path) :]
    return len(parts) == len(path) and all(
        part and fnmatch.fnmatchcase(name, part) and (name[0] != "." or part[0] in ".[") for name, part in zip(path, parts)
    )


def matches_hook(pattern: str) -> bool:
    """True when a wildcard can match a hook file, or a path in a folder of hooks."""
    parts = pattern.split("/")
    return any(can_match(pattern, example) for example in HOOK_EXAMPLES) or any(
        # Not when the name is only wildcards: .claude/**/*.md is about other files.
        re.search(r"\w", name) and can_match(f"{parent}/{name}", folder)
        for parent, name in zip(parts, parts[1:])
        for folder in HOOK_FOLDERS
    )


def matches_workflow(pattern: str) -> bool:
    """True when a wildcard can match a workflow, or the folder that holds them."""
    folder, _, name = pattern.rpartition("/")
    return can_match(pattern, (".github", "workflows")) or (
        can_match(folder, (".github", "workflows")) and (name.endswith((".yml", ".yaml")) or any(fnmatch.fnmatchcase(file, name) for file in ("ci.yml", "ci.yaml")))
    )


def check_hooks(commands: list[list[str]], shell: str, cwd: str) -> str | None:
    """Block a command that names a hook file, unless its program only reads, and one that switches the hooks off."""
    paths = HookPaths(cwd)
    folder = paths.cwd
    named = False  # an earlier command showed names of hook files, which a pipe can hand to the next one
    for full_words in without_heredoc_text(commands):
        if full_words[0] == HEREDOC:
            return HOOK_CONFIG_MESSAGE
        words, written = split_redirects(full_words)
        if any(paths.names(word, folder)[0] for word in written):
            return HOOK_CONFIG_MESSAGE
        started = without_prefixes(words)
        name = program(started[0]).lstrip("(") if started else ""
        if name not in READERS - {"claude", "copilot"} and NO_HOOKS_VARIABLE.search(" ".join(words)):
            return NO_HOOKS_MESSAGE
        if not started:
            continue
        if starts_without_hooks(started, cwd):
            return NO_HOOKS_MESSAGE
        operands = [word for word in started[1:] if not word.startswith("-")]
        if name in CHANGE_FOLDER or name in ("popd", "pop-location"):
            folder = next_folder(name, operands, folder, paths)
            continue
        if name in INNER_SHELLS and started[1:2] and (INNER_SHELLS[name] is None or started[1][0:1] in ("-", "/", *DASHES)):
            continue  # its command is in the list too
        here, subcommand = folder, ""
        if name == "git":
            started, here, subcommand = split_git(started, folder, paths)
        elif name == "find":  # the folders it searches come first; the words after an option are patterns
            started = [name, *itertools.takewhile(lambda word: word[0:1] not in ("-", "("), started[1:]), *find_actions(started)]
        found = named_files(name, started, here, paths)
        hook = any(is_hook for is_hook, _ in found)
        parent = any(is_parent for _, is_parent in found)
        reads = only_reads(name, subcommand, started, found)
        if shell == "powershell" and paths.names(started[0], here)[0]:
            return HOOK_CONFIG_MESSAGE  # [IO.File]::WriteAllText('.claude/settings.json', ...): only the brackets are read here
        if hook and not reads and not runs_a_hook(started, name, found):
            return HOOK_CONFIG_MESSAGE
        # "find .claude | xargs rm": the names come through the pipe.
        if (parent or (named and not operands)) and not reads and changes_folders(name, started, operands):
            return HOOK_CONFIG_MESSAGE
        named = named or hook or parent or protected.is_parent(paths.inside(here))
    return None


def without_heredoc_text(commands: list[list[str]]) -> Iterator[list[str]]:
    """The commands without the text of heredocs that no shell runs. The mark of one with code that names a hook file stays."""
    heredocs: list[str] = []
    for words in commands:
        if words[0] == HEREDOC:
            heredocs.append(words[1])
            if words[1] == "hook-code":
                yield words
        elif words[0] == HEREDOC_END:
            heredocs.pop()
        elif all(kind == "shell" for kind in heredocs):
            yield words


def split_redirects(full_words: list[str]) -> tuple[list[str], list[str]]:
    """The words of a command without its redirects, and the files these write. A file after < is only read."""
    words, written = [], []
    operator = ""
    for word in full_words:
        if operator.startswith(">"):
            written.append(word)
        if not operator and word not in REDIRECTS:
            words.append(word)
        operator = word if word in REDIRECTS else ""
    return words, written


def next_folder(name: str, operands: list[str], folder: str, paths: HookPaths) -> str:
    """The folder after a command such as cd or popd."""
    if name not in CHANGE_FOLDER:
        return paths.cwd
    target = next((word for word in operands if word.lower() != "/d"), "~")
    if "$" in target or target == "_":
        return folder
    folder = paths.full(target, folder)
    return folder if len(folder) < MAX_FOLDER else paths.cwd  # almost no real folder is that deep


def split_git(words: list[str], folder: str, paths: HookPaths) -> tuple[list[str], str, str]:
    """A git command without the options before its subcommand, the folder it works in, and the subcommand."""
    while words[1:3] and words[1].startswith("-"):
        if words[1] == "-C" and words[2:]:
            folder = paths.full(words[2], folder)
        words = [words[0], *words[3 if words[1] in ("-C", "-c") else 2 :]]
    return words, folder, words[1] if words[1:] else ""


def named_files(name: str, words: list[str], folder: str, paths: HookPaths) -> list[tuple[bool, bool]]:
    """For each word after the program: whether it names a hook file, and whether it names a folder that holds one."""
    found = [paths.names(word, folder) for word in words[1:]]
    if INTERPRETER.match(name):
        found = [
            (bool(protected.in_code.search(word.replace("\\", "/").lower())) if re.search(r"\s", word) else hook, parent)
            for word, (hook, parent) in zip(words[1:], found)
        ]
    if name in ("cp", "rsync"):  # copying the project's own folder to another place reads it
        found[:-1] = [(hook, parent and paths.full(word, folder) not in paths.own_folders) for word, (hook, parent) in zip(words[1:-1], found)]
    return found


def changes_folders(name: str, words: list[str], operands: list[str]) -> bool:
    """True for a program that changes or replaces whole folders."""
    makes_link = name in ("new-item", "ni") and any(word.lower() in LINK_TYPES for word in operands)
    extracts = name == "tar" and any(re.match(r"-?[a-z]*x|--extract|--get", word) for word in words[1:2])
    return name in FOLDER_CHANGERS or makes_link or extracts or name == "find"


def find_actions(words: list[str]) -> list[str]:
    """The options of find that change files. -exec with a program that only reads does not."""
    return [
        word for word, following in zip(words, [*words[1:], ""])
        if READER_WRITES["find"].match(word) and not (word.startswith(("-exec", "-ok")) and program(following) in READERS - set(READER_WRITES))
    ]  # fmt: skip


def only_reads(name: str, subcommand: str, words: list[str], found: list[tuple[bool, bool]]) -> bool:
    """True when this program, with these options, does not change the files it names."""
    if name not in READERS and not (name == "git" and subcommand in GIT_READERS):
        return False
    writes = READER_WRITES.get(name)
    if not writes:
        return True
    # The program text of sed and awk can write to a file it names.
    in_text = name in ("sed", "awk", "gawk") and any(hook and re.search(r"\s", word) for word, (hook, _) in zip(words[1:], found))
    return not in_text and not any(map(writes.match, words[1:]))


def runs_a_hook(words: list[str], name: str, found: list[tuple[bool, bool]]) -> bool:
    """True when the only hook file in a command is a script that it runs, or one that Python's json.tool shows."""
    if sum(hook for hook, _ in found) != 1 or not (INTERPRETER.match(name) or name in INNER_SHELLS):
        return False
    index = next((index for index, word in enumerate(words[1:]) if not word.startswith("-")), 0)
    if words[1:3] == ["-m", "json.tool"]:
        return len(words) == 4
    return found[index][0] and not re.search(r"\s", words[index + 1]) and not any(word.startswith(("-c", "-e", "-m", "-p", "-i")) for word in words[1 : index + 1])


def starts_without_hooks(words: list[str], cwd: str) -> bool:
    """True for "claude --bare" and other ways to start or set up an agent so that the project's hooks do not run, or nothing needs permission."""
    index = next((i for i, word in enumerate(words[:4]) if program(word).split("@")[0] in ("claude", "claude-code", "copilot")), None)
    if index is None or (index and program(words[0]) not in ("npx", "bunx", "pnpm", "yarn", "npm")):
        return False
    options = words[index + 1 :]
    if "config" in options[:1] and any(word.lower().startswith(("disableallhooks", "hooks")) for word in options):
        return True
    for option, following in zip(options, [*options[1:], ""]):
        name, equals, value = option.partition("=")
        value = value if equals else following
        if name in NO_HOOKS_OPTIONS or (name == "--setting-sources" and "project" not in value.split(",")):
            return True
        if name == "--permission-mode" and value.lower() == "bypasspermissions":
            return True
        if name == "--settings":
            if not value.lstrip().startswith("{"):
                try:
                    value = Path(cwd, value).read_text(encoding="utf-8")
                except (OSError, ValueError):
                    continue
            if re.search(r'"disableAllHooks"\s*:\s*true', value):
                return True
    return False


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
    if path.lower().startswith("file://"):
        path = re.sub(r"^/(?=[a-zA-Z]:)", "", unquote(path[7:]))
    target = link_target(path, cwd)
    reason = check_name(path, read_only) or (check_name(target, read_only) if target else None)
    if not reason and not read_only and len(path) <= MAX_PATH:
        hooks = HookPaths(cwd)
        full = hooks.full(target or path, hooks.cwd)
        if hooks.is_hook(full) or hooks.has_other_name(os.path.join(cwd, target or path)):
            return HOOK_CONFIG_MESSAGE
    return reason


def check_name(path: str, read_only: bool) -> str | None:
    if is_secret_path(path):
        return blocked_file_message(path)
    normalized = normalize_path(path)
    if not read_only and any(part in normalized for part in protected.parts):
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


def named_values(value: object, key: str = "") -> Iterator[tuple[str, str]]:
    """Each text in the arguments of a tool, with the name of its argument. A list gives its name to its items."""
    if isinstance(value, str):
        yield key, value
    elif isinstance(value, list):
        for item in value:
            yield from named_values(item, key)
    elif isinstance(value, dict):
        for name, item in value.items():
            yield from named_values(item, str(name))


def check(call: dict) -> str | None:
    global protected
    load_project_rules()
    load_deletable_folders()
    protected = EVERYTHING
    reason = check_call(call)
    if reason != HOOK_CONFIG_MESSAGE:
        return reason
    # What is it a change to? The project can allow the ones that are not about hooks.
    protected = HOOKS_ONLY
    if reason := check_call(call):
        return reason
    for path, message, protected in ((WORKFLOWS, WORKFLOW_MESSAGE, HOOKS_AND_WORKFLOWS), (ACCEPTED, ACCEPTED_MESSAGE, HOOKS_AND_ACCEPTED)):
        if project_rule(path) is not False and (reason := check_call(call)):
            return message if reason == HOOK_CONFIG_MESSAGE else reason
    return None


def check_call(call: dict) -> str | None:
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
    reason = None
    for key, value in named_values({key: value for key, value in args.items() if key != "command"}):
        if FILE_ARGUMENT.search(key) and "\n" not in value:
            reason = check_path(value, read_only, cwd)
        elif COMMAND_ARGUMENT.search(key):
            reason = check_command(value, SHELLS, cwd)
        if reason:
            return reason
    if read_only:
        return None
    others = {key: value for key, value in args.items() if key != "command"}
    return next(filter(None, map(check_written, written_texts(others))), None)


# The settings files of Claude Code, the strongest first. MANAGED_SETTINGS is the place on this system.
MANAGED_SETTINGS = {"win32": "C:/Program Files/ClaudeCode", "darwin": "/Library/Application Support/ClaudeCode"}.get(sys.platform, "/etc/claude-code")
# What the settings must keep: the guard before these tools, and these deny rules.
GUARDED_TOOLS = ("Bash", "Read", "Write", "Edit")
KEPT_RULES = ("Edit(./.claude/settings.json)", "Edit(./.claude/settings.local.json)", "Edit(./.claude/hooks/**)")


def check_config_change(call: dict) -> str | None:
    """Keep Claude Code from loading settings that were changed during a session, when they switch the guard off."""
    if call.get("source") not in ("project_settings", "local_settings", "user_settings"):
        return None
    project = Path(os.environ.get("CLAUDE_PROJECT_DIR") or str(call.get("cwd") or "."), ".claude")
    user = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    managed = Path(MANAGED_SETTINGS)
    files = [*sorted(managed.glob("managed-settings.d/*.json"), reverse=True), managed / "managed-settings.json"]
    files += [project / "settings.local.json", project / "settings.json", user / "settings.json"]
    disabled = None
    guarded: set[str] = set()
    rules: set[str] = set()
    for file in files:
        if not file.is_file():
            continue
        settings = json.loads(file.read_text(encoding="utf-8-sig"))
        if disabled is None and "disableAllHooks" in settings:
            disabled = settings["disableAllHooks"]
        rules.update(map(str, settings.get("permissions", {}).get("deny", [])))
        for group in settings.get("hooks", {}).get("PreToolUse", []):
            for hook in group.get("hooks", []):
                if "guard.py" in str(hook.get("command")) and not hook.get("async") and not hook.get("if"):
                    matcher = group.get("matcher") or "*"
                    guarded.update(tool for tool in GUARDED_TOOLS if matcher == "*" or re.fullmatch(matcher, tool))
    if disabled is True or not guarded.issuperset(GUARDED_TOOLS) or not rules.issuperset(KEPT_RULES):
        return "the changed settings would switch the guard off, or remove a rule that protects it"
    return None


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
    if call.get("hook_event_name") == "ConfigChange":
        return check_config_change(call)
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
