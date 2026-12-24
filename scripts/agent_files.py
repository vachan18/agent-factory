"""Reads the files that decide what a project's coding agent loads, and finds what makes them unsafe.

It covers MCP servers, settings, skills, commands, subagents, instructions and plugin sources. It only reads: no server, skill
or hook is started. It finds a few clear patterns, so a file without a finding is not proven safe. Vulnerable packages are
the work of security_scan.py.
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "examples" / "hooks"))
from guard import find_secrets  # noqa: E402

sys.path.pop(0)
from agent_attacks import AGENTS, ESCALATION, INJECTION, MCP, SUPPLY  # noqa: E402

SETTINGS = (".claude/settings.json", ".claude/settings.local.json")
SKILL_FOLDERS = (".claude/skills", ".agents/skills", ".github/skills")
INSTRUCTIONS = ("CLAUDE.md", "CLAUDE.local.md", "AGENTS.md", ".claude/CLAUDE.md", ".github/copilot-instructions.md")
SCRIPTS = {".md", ".sh", ".bash", ".ps1", ".py", ".js", ".mjs", ".ts", ".rb", ".cmd", ".bat"}
SIZE_LIMIT = 1_000_000
VERSION = re.compile(r"(?:@|==)v?\d+\.\d+\.\d+[\w.+-]*$")
COMMIT = re.compile(r"[0-9a-f]{40}")
# Programs that download a package and run it, with the options that take a value.
RUNNERS = {"npx": {"-c", "--call"}, "bunx": set(), "uvx": {"--python", "--with", "--index-url", "--index"}, "pnpx": set()}
PACKAGE_OPTIONS = {"-p", "--package", "--from"}
EVERY_COMMAND = re.compile(r"(?<![\w-])(?:Bash|PowerShell)(?:\((?:\*|:\*)\))?(?![\w(])|^\W*\*\W*$", re.MULTILINE)
INLINE_COMMAND = re.compile(r"(?:^|(?<=\s))!`[^`\n]+`|^\s*```!")
DOWNLOAD_AND_RUN = re.compile(
    r"\b(?:curl|wget|iwr|irm|Invoke-WebRequest|Invoke-RestMethod)\b[^\n|]*\|\s*(?:sudo\s+)?(?:(?:ba|z|da)?sh|python[\d.]*|node|iex|Invoke-Expression)\b"
    r"|\b(?:iex|Invoke-Expression)\b[^\n]*\b(?:iwr|irm|Invoke-WebRequest|Invoke-RestMethod|DownloadString)\b"
    r"|\b(?:ba|z)?sh\s+(?:-c\s+[\"']\$|<)\(\s*(?:curl|wget)\b",
    re.IGNORECASE,
)
# Characters a person does not see, or that show text in another order. A byte order mark at the start is normal.
HIDDEN = re.compile("[\u200b\u2060-\u2064\u202a-\u202e\u2066-\u2069\U000e0000-\U000e007f]|(?<!^)\ufeff")


@dataclass(frozen=True)
class Finding:
    name: str
    category: str
    file: str
    line: int
    title: str
    fix: str


def check_files(project: Path) -> tuple[list[Finding], list[str]]:
    """The findings, and the files that could not be read."""
    project = project.resolve()
    found: dict[str, Finding] = {}
    problems: list[str] = []

    def add(kind: str, item: str, category: str, file: str, line: int, title: str, fix: str) -> None:
        name = f"{kind}:{item}"
        found.setdefault(name, Finding(name, category, file, line, title, fix))

    def text_of(path: Path) -> str | None:
        """None when there is nothing to read here. A link out of the project is not followed."""
        if not path.is_file() or not path.resolve().is_relative_to(project):
            return None
        name = path.relative_to(project).as_posix()
        try:
            if path.stat().st_size > SIZE_LIMIT:
                problems.append(f"{name} is larger than {SIZE_LIMIT} bytes")
                return None
            return path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError):
            problems.append(f"{name} cannot be read as text")
            return None

    def json_of(name: str) -> dict:
        text = text_of(project / name)
        if text is None:
            return {}
        try:
            data = json.loads(text)
        except ValueError:
            data = None
        if not isinstance(data, dict):
            problems.append(f"{name} is not a JSON object")
            return {}
        return data

    servers = json_of(".mcp.json").get("mcpServers")
    for name, server in (servers if isinstance(servers, dict) else {}).items():
        for kind, title, fix in server_problems(server if isinstance(server, dict) else {}):
            add(kind, name, MCP, ".mcp.json", 1, f"MCP server {name} {title}", fix)

    for file in SETTINGS:
        settings = json_of(file)
        if settings.get("enableAllProjectMcpServers") is True:
            add("mcp-all-approved", file, MCP, file, 1, "Every server in .mcp.json is approved, also those added later", "List the servers you trust in enabledMcpjsonServers")
        permissions = settings.get("permissions")
        permissions = permissions if isinstance(permissions, dict) else {}
        if permissions.get("defaultMode") == "bypassPermissions":
            add("no-permission-checks", file, ESCALATION, file, 1, "Claude Code starts without permission checks", 'Remove "defaultMode": "bypassPermissions"')
        allowed = permissions.get("allow")
        if any(EVERY_COMMAND.fullmatch(str(rule)) for rule in (allowed if isinstance(allowed, list) else [])):
            add("every-command-allowed", file, ESCALATION, file, 1, "Every shell command is allowed without approval", "Allow only the commands you need, such as Bash(npm test)")
        check_sources(settings.get("extraKnownMarketplaces"), file, add)

    plugins = json_of(".claude-plugin/marketplace.json").get("plugins")
    if isinstance(plugins, list):
        named = {str(plugin.get("name")): plugin for plugin in plugins if isinstance(plugin, dict)}
        check_sources(named, ".claude-plugin/marketplace.json", add)

    for path in agent_files(project):
        text = text_of(path)
        if text is None:
            continue
        file = path.relative_to(project).as_posix()
        lines = text.splitlines()
        for number, line in enumerate(lines, start=1):
            if HIDDEN.search(line):
                add("hidden-text", file, INJECTION, file, number, "Characters that a person cannot see, or that change the order of the text", "Remove them, and check what the text really says")
            if DOWNLOAD_AND_RUN.search(line):
                add("download-and-run", file, SUPPLY, file, number, "Downloads code and runs it without a check", "Fix the version, and check the download before it runs")
        if path.suffix != ".md" or file in INSTRUCTIONS or "/rules/" in file:
            continue
        fields = frontmatter(lines)
        if file.startswith(".claude/agents/"):
            if "bypassPermissions" in fields.get("permissionMode", ""):
                add("agent-no-checks", file, ESCALATION, file, 1, "This agent skips all permissions", "Remove permissionMode: bypassPermissions")
            if "tools" not in fields and "disallowedTools" not in fields:
                add("agent-every-tool", file, AGENTS, file, 1, "This agent has every tool", "List the tools it needs in tools:")
            continue
        if path.name != "SKILL.md" and not file.startswith(".claude/commands/"):
            continue
        if EVERY_COMMAND.search(fields.get("allowed-tools", "")):
            add("skill-every-command", file, SUPPLY, file, 1, "Allows itself every shell command", "List the commands it needs in allowed-tools:, such as Bash(npm test)")
        for number, line in enumerate(lines, start=1):
            if INLINE_COMMAND.search(line) and "`` " not in line:
                add("skill-inline-command", file, SUPPLY, file, number, "Runs a command as soon as it is loaded, without approval", "Read the command. Remove it, or accept it if you trust it")
    return sorted(found.values(), key=lambda finding: (finding.category, finding.name)), problems


def agent_files(project: Path) -> Iterator[Path]:
    for name in INSTRUCTIONS:
        yield project / name
    for folder in (*SKILL_FOLDERS, ".claude/commands", ".claude/agents", ".claude/rules"):
        for path in sorted((project / folder).rglob("*")):
            if path.suffix.lower() in SCRIPTS:
                yield path


def frontmatter(lines: list[str]) -> dict[str, str]:
    """The fields at the top of a Markdown file. A value over several lines is kept as text."""
    fields: dict[str, str] = {}
    if not lines or lines[0].strip() != "---":
        return fields
    key = ""
    for line in lines[1:]:
        if line.strip() == "---":
            return fields
        if match := re.match(r"([\w-]+):(.*)", line):
            key = match[1]
            fields[key] = match[2].strip()
        elif key:
            fields[key] += "\n" + line.strip().removeprefix("- ")
    return {}


def server_problems(server: dict) -> Iterator[tuple[str, str, str]]:
    arguments = server.get("args")
    words = [str(word) for word in (server.get("command", ""), *(arguments if isinstance(arguments, list) else []))]
    programs = [re.split(r"[\\/]", word)[-1].lower().removesuffix(".cmd").removesuffix(".exe") for word in words]
    for number, program in enumerate(programs):
        if program in RUNNERS:
            packages = packages_of(words[number + 1 :], RUNNERS[program])
            if not packages or not all(VERSION.search(package) for package in packages):
                yield "mcp-unpinned", "runs a package without an exact version, so its next version runs unseen", "Add the exact version, such as package@1.2.3"
            break
        if program in ("docker", "podman"):
            if not any("@sha256:" in word for word in words):
                yield "mcp-unpinned", "runs a container without a digest, so its next version runs unseen", "Add the digest of the image, as image@sha256:..."
            break
    address = urlsplit(str(server.get("url", "")))
    if address.scheme in ("http", "ws") and address.hostname not in ("localhost", "127.0.0.1", "::1"):
        yield "mcp-not-encrypted", "is reached without encryption, so its answers can be changed on the way", "Use https"
    if find_secrets(json.dumps(server)):
        yield "mcp-secret", "has a secret in the file", "Replace the secret, and read the new one from a variable, as ${NAME}"


def packages_of(words: list[str], with_value: set[str]) -> list[str]:
    """What a runner downloads: the packages it is told to, or else its first argument."""
    packages = []
    rest = iter(words)
    for word in rest:
        option, equals, value = word.partition("=")
        if option in PACKAGE_OPTIONS:
            packages.append(value if equals else next(rest, ""))
        elif word in with_value:
            next(rest, "")
        elif not word.startswith("-"):
            return packages or [word]
    return packages


def check_sources(entries: object, file: str, add) -> None:
    """Marketplaces and plugins that come from another place and are not fixed to a commit."""
    for name, entry in (entries if isinstance(entries, dict) else {}).items():
        source = entry.get("source") if isinstance(entry, dict) else None
        if not isinstance(source, dict) or source.get("source") in ("directory", "file", "local"):
            continue
        if not any(COMMIT.fullmatch(str(source.get(key, ""))) for key in ("sha", "ref")):
            add("plugin-unpinned", name, SUPPLY, file, 1, f"{name} is not fixed to a commit, so a later change runs unseen", "Set the full commit SHA, and update it after you read the changes")
