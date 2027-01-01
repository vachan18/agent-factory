#!/usr/bin/env python3
"""Dependency-free repository checks for Agent Factory documentation and skills."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parents[1]
LINK_PATTERN = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
SKILL_INDEX_PATTERN = re.compile(r"^- `([^`]+)`\s*$")
REQUIRED_SKILL_SECTIONS = ("When to use", "Example", "Done when")
# After compaction, Claude Code keeps only the first 5,000 tokens of a loaded skill, and the Agent
# Skills specification recommends the same maximum. 4 bytes per token is an estimate.
SKILL_SIZE_LIMIT = 20_000
USES_KEY = re.compile(r"(?:^\s*(?:-\s+)?|[{,]\s*)uses:(.*)$")
EMPTY_OR_BLOCK_VALUE = re.compile(r"^\s*(?:[|>][-+0-9]*)?\s*(?:#.*)?$")
ACTION_VALUE = re.compile(r"""^\s*['"]?([^'"\s#,}]+)""")
BLOCK_SCALAR = re.compile(r":\s*[|>][-+0-9]*\s*(?:#.*)?$")
PINNED_ACTION_PATTERN = re.compile(r"@[0-9a-f]{40}$")
# SKILL.md frontmatter fields, checked against https://agentskills.io/specification and
# https://code.claude.com/docs/en/skills on 2026-12-22. Claude Code ignores a field it does not
# recognize without an error, so a misspelled field would silently do nothing.
PORTABLE_SKILL_FIELDS = frozenset(
    {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
)
CLAUDE_CODE_SKILL_FIELDS = frozenset(
    {
        "when_to_use", "argument-hint", "arguments", "disable-model-invocation", "user-invocable",
        "disallowed-tools", "model", "effort", "context", "agent", "background", "hooks", "paths",
        "shell",
    }
)
SKILL_BOOLEAN_FIELDS = ("disable-model-invocation", "user-invocable", "background")
SKILL_BOOLEAN_VALUES = frozenset({"true", "false", "yes", "no", "on", "off", "1", "0"})
SKILL_FIELD_VALUES = {
    "context": ("fork",),
    "effort": ("low", "medium", "high", "xhigh", "max"),
    "shell": ("bash", "powershell"),
}


def without_fenced_code(text: str) -> str:
    visible_lines = []
    fence_character = None
    fence_length = 0

    for line in text.splitlines():
        stripped = line.lstrip()
        marker = re.match(r"(`{3,}|~{3,})", stripped)
        if marker:
            token = marker.group(1)
            if fence_character is None:
                fence_character = token[0]
                fence_length = len(token)
            elif token[0] == fence_character and len(token) >= fence_length:
                fence_character = None
                fence_length = 0
            visible_lines.append("")
            continue
        # Blank out code lines instead of dropping them, so line numbers stay true.
        visible_lines.append(line if fence_character is None else "")
    return "\n".join(visible_lines)


def markdown_files() -> list[Path]:
    """Markdown files in the repository. In a git checkout, files git ignores (such as .venv/) are
    skipped; files not yet added are still checked."""
    if (ROOT / ".git").exists():
        listed = subprocess.run(
            ["git", "-C", str(ROOT), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            capture_output=True,
            check=True,
        ).stdout.decode("utf-8")
        candidates = [ROOT / name for name in listed.split("\0") if name]
    else:
        candidates = [path for path in ROOT.rglob("*") if ".git" not in path.relative_to(ROOT).parts]
    return sorted(path for path in candidates if path.is_file() and path.suffix.lower() in {".md", ".mdc"})


def heading_slug(heading: str) -> str:
    """The anchor GitHub gives a heading: link text kept, punctuation dropped, spaces to hyphens."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading)
    return re.sub(r"[^\w\- ]", "", text.lower()).replace(" ", "-")


def heading_anchors(path: Path) -> set[str]:
    """Anchors a Markdown file defines: one per heading outside code blocks, plus <a id/name>."""
    anchors: set[str] = set()
    seen: dict[str, int] = {}
    for line in without_fenced_code(path.read_text(encoding="utf-8")).splitlines():
        heading = re.match(r"^#{1,6}\s+(.*?)(?:\s+#+)?\s*$", line)
        if heading:
            slug = heading_slug(heading.group(1))
            count = seen.get(slug, 0)
            seen[slug] = count + 1
            anchors.add(slug if count == 0 else f"{slug}-{count}")
        anchors.update(re.findall(r"""<a\s[^>]*\b(?:id|name)=["']([^"']+)["']""", line))
    return anchors


def validate_links(files: list[Path], errors: list[str]) -> None:
    root = ROOT.resolve()
    anchors: dict[Path, set[str]] = {}
    for file_path in files:
        text = without_fenced_code(file_path.read_text(encoding="utf-8"))
        for line_number, line in enumerate(text.splitlines(), start=1):
            for match in LINK_PATTERN.finditer(line):
                raw_target = match.group(1).strip()
                if raw_target.startswith("<"):
                    closing_bracket = raw_target.find(">")
                    target = (
                        raw_target[1:closing_bracket]
                        if closing_bracket >= 0
                        else raw_target
                    )
                else:
                    target = raw_target.split(maxsplit=1)[0]

                parsed = urlsplit(target)
                if parsed.scheme or target.startswith("//"):
                    continue

                candidate = (file_path.parent / unquote(parsed.path)).resolve() if parsed.path else file_path
                if not candidate.is_relative_to(root):
                    errors.append(
                        f"{file_path.relative_to(ROOT)}:{line_number}: "
                        f"local link escapes the repository: {target}"
                    )
                elif not candidate.exists():
                    errors.append(
                        f"{file_path.relative_to(ROOT)}:{line_number}: "
                        f"missing local link target: {target}"
                    )
                elif parsed.fragment and candidate.is_file() and candidate.suffix.lower() in {".md", ".mdc"}:
                    if candidate not in anchors:
                        anchors[candidate] = heading_anchors(candidate)
                    if unquote(parsed.fragment).lower() not in anchors[candidate]:
                        errors.append(
                            f"{file_path.relative_to(ROOT)}:{line_number}: "
                            f"missing heading anchor: {target}"
                        )


def skill_sections(body: str) -> list[tuple[str, list[str]]]:
    """Split a skill body into (## heading, lines under it); headings inside code blocks do not count."""
    sections: list[tuple[str, list[str]]] = []
    for visible, line in zip(without_fenced_code(body).splitlines(), body.splitlines()):
        if visible.startswith("## "):
            sections.append((visible[3:].strip(), []))
        elif sections:
            sections[-1][1].append(line)
    return sections


def has_content(lines: list[str]) -> bool:
    """True when a section holds more than blank lines, subheadings, and HTML comments."""
    text = re.sub(r"<!--.*?-->", "", "\n".join(lines), flags=re.DOTALL)
    return any(line.strip() and not re.match(r"#{1,6}\s", line.lstrip()) for line in text.splitlines())


def validate_skill_sections(relative: Path, body: str, errors: list[str]) -> None:
    """Require the sections every skill needs, each with content under its heading."""
    sections = skill_sections(body)
    for name in (*REQUIRED_SKILL_SECTIONS, "Boundaries"):
        if name == "Boundaries":
            found = [(h, lines) for h, lines in sections if "boundaries" in h.lower() or "safety" in h.lower()]
        else:
            found = [(h, lines) for h, lines in sections if h.lower() == name.lower()]
        if not found:
            hint = " (a heading containing 'boundaries' or 'safety')" if name == "Boundaries" else ""
            errors.append(f"{relative}: missing required section '## {name}'{hint}.")
        elif not any(has_content(lines) for _, lines in found):
            errors.append(f"{relative}: section '## {found[0][0]}' is empty.")


def validate_skill_fields(relative: Path, fields: dict[str, str], errors: list[str]) -> None:
    """Reject unknown frontmatter fields and values Claude Code does not accept."""
    for key in sorted(set(fields) - PORTABLE_SKILL_FIELDS - CLAUDE_CODE_SKILL_FIELDS):
        errors.append(
            f"{relative}: unknown frontmatter field '{key}'. Claude Code ignores it without an "
            "error; check the spelling against .agents/skills/README.md."
        )
    for key in SKILL_BOOLEAN_FIELDS:
        if key in fields and fields[key].lower() not in SKILL_BOOLEAN_VALUES:
            errors.append(f"{relative}: '{key}' must be true or false, not '{fields[key]}'.")
    for key, allowed in SKILL_FIELD_VALUES.items():
        if key in fields and fields[key] not in allowed:
            errors.append(
                f"{relative}: '{key}' must be one of {', '.join(allowed)}, not '{fields[key]}'."
            )
    if len(fields.get("compatibility", "")) > 500:
        errors.append(f"{relative}: compatibility exceeds 500 characters.")
    for key in ("agent", "background"):
        if key in fields and fields.get("context") != "fork":
            errors.append(f"{relative}: '{key}' applies only with 'context: fork'.")


def validate_skills(errors: list[str]) -> None:
    skill_root = ROOT / ".agents" / "skills"
    skill_files = sorted(skill_root.glob("*/SKILL.md"))
    if not skill_files:
        errors.append("No .agents/skills/<name>/SKILL.md files were found.")
        return

    names = []
    for skill_file in skill_files:
        # Reading as text turns CRLF into LF, so a Windows checkout measures the same size.
        text = skill_file.read_text(encoding="utf-8")
        lines = text.splitlines()
        relative = skill_file.relative_to(ROOT)
        size = len(text.encode("utf-8"))
        if size > SKILL_SIZE_LIMIT:
            errors.append(
                f"{relative}: {size:,} bytes is over the {SKILL_SIZE_LIMIT:,}-byte limit (about "
                "5,000 tokens). After compaction Claude Code can drop the rest; move detail to a "
                "separate file in the skill's folder."
            )
        if len(lines) < 3 or lines[0].strip() != "---":
            errors.append(f"{relative}: missing YAML frontmatter opening delimiter.")
            continue
        try:
            closing = lines.index("---", 1)
        except ValueError:
            errors.append(f"{relative}: missing YAML frontmatter closing delimiter.")
            continue

        fields = {}
        key = None
        for line in lines[1:closing]:
            field = re.match(r"^([A-Za-z][A-Za-z0-9_-]*):\s*(.*?)\s*$", line)
            if field:
                key = field.group(1)
                value = field.group(2)
                if ": " in value and value[:1] not in "\"'":
                    errors.append(
                        f"{relative}: '{key}' contains ': ' and must be quoted to be valid YAML."
                    )
                # A YAML block scalar (">" or "|") keeps its text on the indented lines below.
                fields[key] = "" if re.fullmatch(r"[>|][-+]?", value) else value.strip("\"'")
            elif key and line[:1].isspace() and line.strip():
                fields[key] = f"{fields[key]} {line.strip()}".strip()

        name = fields.get("name", "")
        description = fields.get("description", "")
        if not name:
            errors.append(f"{relative}: frontmatter requires a non-empty name.")
        elif name != skill_file.parent.name:
            errors.append(
                f"{relative}: name '{name}' does not match directory "
                f"'{skill_file.parent.name}'."
            )
        if not description:
            errors.append(f"{relative}: frontmatter requires a non-empty description.")
        elif len(description) > 1024:
            errors.append(f"{relative}: description exceeds 1024 characters.")
        if not any(line.startswith("# ") for line in lines[closing + 1 :]):
            errors.append(f"{relative}: skill body requires a Markdown title.")
        validate_skill_fields(relative, fields, errors)
        validate_skill_sections(relative, "\n".join(lines[closing + 1 :]), errors)
        if name:
            names.append(name)

    if len(names) != len(set(names)):
        errors.append("Skill frontmatter names must be unique.")

    index = skill_root / "README.md"
    if not index.is_file():
        errors.append(".agents/skills/README.md is missing.")
        return
    indexed_names = {
        match.group(1)
        for line in index.read_text(encoding="utf-8").splitlines()
        if (match := SKILL_INDEX_PATTERN.match(line))
    }
    if indexed_names != set(names):
        missing = sorted(set(names) - indexed_names)
        stale = sorted(indexed_names - set(names))
        if missing:
            errors.append(f"Skill index is missing: {', '.join(missing)}.")
        if stale:
            errors.append(f"Skill index has unknown entries: {', '.join(stale)}.")


def guide_table_names(text: str, heading: str) -> set[str]:
    """Return the backticked names in the first column of the table under a heading."""
    section = text.split(f"\n## {heading}\n", 1)[-1].split("\n## ", 1)[0]
    return set(re.findall(r"^\| `([^`]+)` \|", section, flags=re.MULTILINE))


def validate_getting_started(errors: list[str]) -> None:
    """Keep the newcomer guide's skill and template tables in step with the repository."""
    guide = ROOT / "docs" / "GETTING-STARTED.md"
    if not guide.is_file():
        errors.append("docs/GETTING-STARTED.md is missing.")
        return
    text = guide.read_text(encoding="utf-8")
    checks = (
        (
            "skill",
            "Which skill do I need?",
            {path.parent.name for path in (ROOT / ".agents" / "skills").glob("*/SKILL.md")},
        ),
        ("template", "Templates", {path.stem for path in (ROOT / "templates").glob("*.md")}),
    )
    for kind, heading, actual in checks:
        listed = guide_table_names(text, heading)
        for name in sorted(actual - listed):
            errors.append(f"docs/GETTING-STARTED.md: '{heading}' table is missing {kind}: {name}.")
        for name in sorted(listed - actual):
            errors.append(f"docs/GETTING-STARTED.md: '{heading}' table lists unknown {kind}: {name}.")


def validate_readme_counts(errors: list[str]) -> None:
    """Every "N skills" and "N templates" in the README, alt text included, must match the folders."""
    actual = {
        "skills": len(list((ROOT / ".agents" / "skills").glob("*/SKILL.md"))),
        "templates": len(list((ROOT / "templates").glob("*.md"))),
    }
    for number, line in enumerate((ROOT / "README.md").read_text(encoding="utf-8").splitlines(), 1):
        for count, kind in re.findall(r"\b(\d+) (skills|templates)\b", line):
            if int(count) != actual[kind]:
                errors.append(
                    f"README.md:{number}: says {count} {kind}, but there are {actual[kind]}. The banner "
                    "image shows these numbers too, and this check cannot read it: update both."
                )


def indent_of(line: str) -> int:
    return len(line) - len(line.lstrip())


def workflow_uses(text: str) -> list[tuple[int, str]]:
    """Return (line number, action) for every `uses:` key in a workflow.

    Without a YAML library, this follows the YAML forms workflows use: block scalars such as
    `run: |` are skipped (their text is a script, not keys), a `uses:` value may sit on the next,
    more-indented line or in a `|`/`>` block, and `uses:` may appear inside a `{ ... }` mapping.
    """
    lines = text.splitlines()
    found: list[tuple[int, str]] = []
    skip_deeper_than: int | None = None
    index = 0
    while index < len(lines):
        line, number = lines[index], index + 1
        index += 1
        if skip_deeper_than is not None:
            if not line.strip() or indent_of(line) > skip_deeper_than:
                continue
            skip_deeper_than = None
        if line.lstrip().startswith("#"):
            continue
        match = USES_KEY.search(line)
        if match:
            value = match.group(1)
            if EMPTY_OR_BLOCK_VALUE.match(value):
                while index < len(lines) and not lines[index].strip():
                    index += 1
                value = ""
                if index < len(lines) and indent_of(lines[index]) > indent_of(line):
                    value = lines[index]
                    index += 1
            action = ACTION_VALUE.match(value)
            if action:
                found.append((number, action.group(1)))
        elif BLOCK_SCALAR.search(line):
            skip_deeper_than = indent_of(line)
    return found


def validate_workflow_pins(errors: list[str]) -> None:
    """Require third-party GitHub Actions to be pinned to a full commit SHA, not a movable tag."""
    workflows = ROOT / ".github" / "workflows"
    for workflow in sorted([*workflows.glob("*.yml"), *workflows.glob("*.yaml")]):
        for line_number, action in workflow_uses(workflow.read_text(encoding="utf-8")):
            if action.startswith(("./", "docker://")) or PINNED_ACTION_PATTERN.search(action):
                continue
            errors.append(
                f"{workflow.relative_to(ROOT)}:{line_number}: action '{action}' must be "
                "pinned to a full commit SHA; keep the version in a comment."
            )


def read_json(path: Path, errors: list[str]) -> dict | None:
    relative = path.relative_to(ROOT)
    if not path.is_file():
        errors.append(f"{relative} is missing.")
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        errors.append(f"{relative}: invalid JSON: {error}.")
        return None
    if not isinstance(data, dict):
        errors.append(f"{relative}: expected a JSON object.")
        return None
    return data


def validate_plugin(errors: list[str]) -> None:
    """Keep the Claude Code plugin manifests in step with VERSION and with each other.

    `claude plugin validate .` checks the manifest format; this checks what it cannot know.
    """
    plugin = read_json(ROOT / ".claude-plugin" / "plugin.json", errors)
    marketplace = read_json(ROOT / ".claude-plugin" / "marketplace.json", errors)
    if plugin is None or marketplace is None:
        return
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    if plugin.get("version") != version:
        errors.append(
            f".claude-plugin/plugin.json: version '{plugin.get('version')}' must match "
            f"VERSION '{version}'."
        )
    skills = plugin.get("skills")
    if not isinstance(skills, str) or not (ROOT / skills).is_dir():
        errors.append(f".claude-plugin/plugin.json: skills path '{skills}' is not a folder.")
    entries = [entry for entry in marketplace.get("plugins") or [] if isinstance(entry, dict)]
    matching = [entry for entry in entries if entry.get("name") == plugin.get("name")]
    if not matching:
        errors.append(
            f".claude-plugin/marketplace.json: no plugin entry named '{plugin.get('name')}'."
        )
    elif matching[0].get("source") not in ("./", "."):
        errors.append(
            ".claude-plugin/marketplace.json: the plugin's source must be './', "
            "the repository root."
        )
    elif "version" in matching[0]:
        errors.append(
            ".claude-plugin/marketplace.json: remove the plugin entry's version; "
            "plugin.json's version is the one Claude Code uses."
        )


ROUTER_SKILL = "using-agent-factory"
PLUGIN_ROOT_PATH = re.compile(r"\$\{CLAUDE_PLUGIN_ROOT\}/([^\"'\s]+)")
# Claude Code caps a SessionStart hook's output at 10,000 characters; past that it injects
# only a 2,000-character preview.
SESSION_START_LIMIT = 10_000


def validate_router(errors: list[str]) -> None:
    """The routing skill must name every other skill, or a new skill is never routed to."""
    router = ROOT / ".agents" / "skills" / ROUTER_SKILL / "SKILL.md"
    if not router.is_file():
        errors.append(f".agents/skills/{ROUTER_SKILL}/SKILL.md is missing.")
        return
    text = router.read_text(encoding="utf-8")
    for skill in sorted(path.parent.name for path in (ROOT / ".agents" / "skills").glob("*/SKILL.md")):
        if skill != ROUTER_SKILL and f"`{skill}`" not in text:
            errors.append(
                f".agents/skills/{ROUTER_SKILL}/SKILL.md: routing table does not name `{skill}`."
            )


def validate_plugin_hooks(errors: list[str]) -> None:
    """Files a plugin hook names must exist; what SessionStart injects must fit Claude Code's cap."""
    path = ROOT / "hooks" / "hooks.json"
    if not path.is_file():
        return
    config = read_json(path, errors)
    if config is None:
        return
    events = config.get("hooks")
    if not isinstance(events, dict):
        errors.append("hooks/hooks.json: expected a top-level 'hooks' object.")
        return
    for event, groups in events.items():
        for group in groups if isinstance(groups, list) else []:
            for hook in group.get("hooks", []) if isinstance(group, dict) else []:
                command = hook.get("command", "") if isinstance(hook, dict) else ""
                for relative in PLUGIN_ROOT_PATH.findall(command):
                    target = ROOT / relative
                    if not target.is_file():
                        errors.append(f"hooks/hooks.json: {event} hook names missing file {relative}.")
                    elif event == "SessionStart":
                        size = len(target.read_text(encoding="utf-8"))
                        if size >= SESSION_START_LIMIT:
                            errors.append(
                                f"{relative}: {size} characters; a SessionStart hook's output must "
                                f"stay under {SESSION_START_LIMIT}."
                            )


def main(argv: list[str] | None = None) -> int:
    argparse.ArgumentParser(description=__doc__).parse_args(argv)
    errors: list[str] = []
    files = markdown_files()
    validate_links(files, errors)
    validate_skills(errors)
    validate_getting_started(errors)
    validate_readme_counts(errors)
    validate_workflow_pins(errors)
    validate_plugin(errors)
    validate_router(errors)
    validate_plugin_hooks(errors)

    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        print(f"Validation failed with {len(errors)} error(s).", file=sys.stderr)
        return 1

    print(
        f"Validation passed: local links and heading anchors in {len(files)} Markdown files, "
        "skill manifests, the routing skill, the getting-started guide, and the plugin manifests "
        "and hooks checked."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
