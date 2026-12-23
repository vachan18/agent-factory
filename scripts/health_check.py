#!/usr/bin/env python3
"""Report the health of a project's Agent Factory setup in one place.

Runs the checks of check_updates.py, trace_check.py and drift_check.py, and adds:
- CLAUDE.md imports AGENTS.md, which Claude Code does not read by itself when a CLAUDE.md exists;
- a skill copied for both Claude Code and Copilot is the same in both folders;
- stage documents at the project root no longer hold their template's text;
- the example guard hook, if installed for Claude Code or Copilot, is registered, not switched off in the settings
  of the project, the user or the computer, covers every tool, blocks when it cannot run, and also checks tool
  output for secrets.
Each line is OK, NOTE (worth knowing) or ACTION (needs a change). By default it only reads files, and files cannot
prove that an agent runs the guard. --run-hook runs the hook command from the settings, and --live starts Claude Code
to see it stop a call; use them only on a project you trust. Exit code 0 means nothing needs action, 1 means something
does, 2 means a usage error.

For CI, --profile picks which findings fail the run and which files must exist, and --require adds
files. Findings that fail the run are then shown as FAIL, and other ACTION lines do not change the
exit code.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys
from pathlib import Path

from adopt import COPILOT_HOOK, FACTORY_ROOT, HOOK_GUARD, HOOK_SETTINGS, RECORD_NAME, TEMPLATES, content_hash, factory_version, load_record
from check_updates import EXPLANATIONS, NEEDS_ACTION, compare
from drift_check import SHALLOW_NOTE, find_drift
from hook_probe import check_command, check_live
from trace_check import REQUIREMENTS, SPEC, TEMPLATE_TEXT, THREAT_MODEL, check_requirements, check_threats, read_document

OK, NOTE, ACTION, FAIL = "OK", "NOTE", "ACTION", "FAIL"
Line = tuple[str, str]  # (OK, NOTE or ACTION, message); main() turns an ACTION into FAIL for a profile
# One main document per lifecycle stage, in stage order.
STAGE_DOCUMENTS = ("requirements", "specification", "context-map", "agent-execution", "test-evaluation", "security-threat-model")
CODE = re.compile(r"^(```|~~~).*?^\1|`[^`\n]*`", re.DOTALL | re.MULTILINE)
AGENTS_IMPORT = re.compile(r"(?<!\S)@\S*\bAGENTS\.md\b")
SETTINGS_FILES = (HOOK_SETTINGS[1], ".claude/settings.local.json")
# Where an administrator puts Claude Code's settings on this system. No other settings can change them.
MANAGED_SETTINGS = Path(
    {"win32": "C:/Program Files/ClaudeCode", "darwin": "/Library/Application Support/ClaudeCode"}.get(sys.platform, "/etc/claude-code")
)
# The built-in tools that run commands or open files.
GUARDED_TOOLS = ("Bash", "PowerShell", "Read", "Write", "Edit", "MultiEdit", "NotebookEdit", "Grep")
COPILOT_SETTINGS = (".github/copilot/settings.json", ".github/copilot/settings.local.json")


def check_copies(target: Path) -> list[Line]:
    try:
        record = load_record(target)
    except ValueError as error:
        return [(ACTION, str(error))]
    results = compare(target, record)
    lines: list[Line] = []
    if record is None and results:
        lines.append((NOTE, f"No {RECORD_NAME}, so an edited copy cannot be told from an outdated one"))
    for status, destination, _ in sorted(results):
        if status != "UP TO DATE":
            # DIFFERS means "cannot tell": it can be the project's own AGENTS.md, so it is only a note here.
            action = status in NEEDS_ACTION and status != "DIFFERS"
            lines.append((ACTION if action else NOTE, f"{status}: {destination} ({EXPLANATIONS[status]})"))
    current = sum(status == "UP TO DATE" for status, _, _ in results)
    if current:
        lines.append((OK, f"{current} file(s) match Agent Factory {factory_version()}"))
    return lines


def check_instructions(target: Path) -> list[Line]:
    if not (target / "AGENTS.md").is_file():
        return []
    lines: list[Line] = [(OK, "AGENTS.md is present")]
    claude_files = [name for name in ("CLAUDE.md", ".claude/CLAUDE.md") if (target / name).is_file()]
    if not claude_files:
        return lines
    try:
        imported = any(
            (target / name).samefile(target / "AGENTS.md") or AGENTS_IMPORT.search(CODE.sub("", read_document(target / name)))
            for name in claude_files
        )
    except ValueError as error:
        return [*lines, (ACTION, str(error))]
    if imported:
        lines.append((OK, f"{claude_files[0]} imports AGENTS.md"))
    else:
        lines.append((ACTION, f"{claude_files[0]} does not import AGENTS.md, so Claude Code may not read it. Add a line with @AGENTS.md"))
    return lines


def folder_hashes(folder: Path) -> dict[str, str]:
    return {path.relative_to(folder).as_posix(): content_hash(path) for path in folder.rglob("*") if path.is_file()}


def check_skills(target: Path) -> list[Line]:
    claude, copilot = target / ".claude" / "skills", target / ".agents" / "skills"
    names = [{path.parent.name for path in base.glob("*/SKILL.md")} for base in (claude, copilot)]
    lines: list[Line] = [
        (ACTION, f"{name} differs between .claude/skills and .agents/skills, so agents follow different versions")
        for name in sorted(names[0] & names[1])
        if folder_hashes(claude / name) != folder_hashes(copilot / name)
    ]
    if names[0] or names[1]:
        lines.append((OK, f"{len(names[0])} skill(s) in .claude/skills, {len(names[1])} in .agents/skills"))
    return lines


def check_documents(target: Path) -> list[Line]:
    lines: list[Line] = []
    missing = []
    for template, name in (TEMPLATES[key] for key in STAGE_DOCUMENTS):
        if not (target / name).is_file():
            missing.append(name)
            continue
        try:
            text = read_document(target / name)
        except ValueError as error:
            lines.append((ACTION, str(error)))
            continue
        # Only the template's own placeholders count: other brackets are the project's text.
        placeholders = dict.fromkeys(TEMPLATE_TEXT.findall(read_document(FACTORY_ROOT / template)))
        left = [placeholder for placeholder in placeholders if placeholder in text]
        if left:
            more = f" and {len(left) - 1} more" if len(left) > 1 else ""
            lines.append((ACTION, f"{name} still has template text ({left[0]}{more})"))
        else:
            lines.append((OK, f"{name} has no template text left"))
    if missing:
        lines.append((NOTE, f"Not present: {', '.join(missing)}. Small changes do not need every document"))
    return lines


def check_traceability(target: Path) -> list[Line]:
    if not any((target / name).is_file() for name in (REQUIREMENTS, SPEC, THREAT_MODEL)):
        return []
    errors: list[str] = []
    try:
        requirements = check_requirements(target, errors)
        threats = check_threats(target, errors)
    except ValueError as error:
        return [(ACTION, str(error))]
    if errors:
        return [(ACTION, error) for error in errors]
    return [(OK, f"{requirements} requirement(s) and {threats} threat(s) checked, no gaps")]


def check_references(target: Path) -> list[Line]:
    try:
        problems, count, shallow = find_drift(target)
    except ValueError as error:
        return [(NOTE, f"Not checked: {error}")]
    lines: list[Line] = [(ACTION, problem) for problem in problems]
    if shallow:
        lines.append((NOTE, f"Partly checked: {SHALLOW_NOTE}"))
    if count and not problems:
        found = "links to" if shallow else "links to or names"  # names need the full history
        lines.append((OK, f"{count} document(s) checked, none {found} a missing file"))
    return lines


def guard_entries(settings: object, event: str = "PreToolUse") -> list[tuple[str, dict]]:
    """(matcher, hook) for every hook on this event that runs guard.py. The file is the project's: any shape is possible."""
    hooks = settings.get("hooks") if isinstance(settings, dict) else None
    groups = hooks.get(event) if isinstance(hooks, dict) else None
    entries = []
    for group in groups if isinstance(groups, list) else []:
        members = group.get("hooks") if isinstance(group, dict) else None
        for hook in members if isinstance(members, list) else []:
            if isinstance(hook, dict) and "guard.py" in str(hook.get("command")):
                entries.append((str(group.get("matcher") or "*"), hook))
    return entries


def covers(matcher: str, tool: str) -> bool:
    if matcher == "*":
        return True
    try:
        return bool(re.fullmatch(matcher, tool))
    except re.error:
        return False


def read_settings(path: Path, name: str, lines: list[Line]) -> dict:
    """The settings in a file. Empty when there is none, or when it cannot be read, which adds a line."""
    if not path.is_file():
        return {}
    try:
        settings = json.loads(read_document(path))
    except json.JSONDecodeError as error:
        lines.append((ACTION, f"{name} is not valid JSON: {error}"))
        return {}
    except ValueError as error:
        lines.append((ACTION, str(error)))
        return {}
    return settings if isinstance(settings, dict) else {}


def claude_settings(target: Path, lines: list[Line]) -> list[tuple[str, dict]]:
    """(name, settings) of each of Claude Code's settings files, the strongest first."""
    user = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "settings.json"
    managed = [*sorted((MANAGED_SETTINGS / "managed-settings.d").glob("*.json"), reverse=True), MANAGED_SETTINGS / "managed-settings.json"]
    files = [(path, f"the managed {path.name}") for path in managed]
    files += [(target / name, name) for name in reversed(SETTINGS_FILES)]
    files.append((user, "your user settings.json"))
    return [(name, read_settings(path, name, lines)) for path, name in files]


def links_outside(target: Path, names: tuple[str, ...]) -> list[Line]:
    return [
        (ACTION, f"{name} leads to {real}, outside the project, where a change to the guard does not show in the project's own history")
        for name in names
        if (path := target / name).exists() and not (real := path.resolve()).is_relative_to(target.resolve())
    ]


def check_guard(target: Path) -> list[Line]:
    lines: list[Line] = []
    layers = claude_settings(target, lines)
    entries = [entry for _, settings in layers for entry in guard_entries(settings)]
    managed = any(name.startswith("the managed") and guard_entries(settings) for name, settings in layers)
    denied = [rule for _, settings in layers if isinstance(rules := settings.get("permissions"), dict) for rule in rules.get("deny") or []]

    guard = target / HOOK_GUARD[1]
    if not guard.is_file():
        if any(guard_entries(settings) for name, settings in layers if name in SETTINGS_FILES):
            lines.append((ACTION, f"The settings run a guard hook, but {HOOK_GUARD[1]} does not exist"))
            return lines
        return [line for line in lines if any(name in line[1] for name in SETTINGS_FILES)]
    if not entries:
        lines.append((ACTION, f"{HOOK_GUARD[1]} is installed, but no PreToolUse hook in {' or '.join(SETTINGS_FILES)} runs it, so it does not run"))
        return lines

    if not managed:  # nothing outside the managed settings can switch off a managed hook
        disabled = next(((name, settings["disableAllHooks"]) for name, settings in layers if "disableAllHooks" in settings), None)
        if disabled and disabled[1] is True:
            lines.append((ACTION, f"{disabled[0]} sets disableAllHooks, so Claude Code does not run the guard hook"))
        for name, settings in layers:
            if not name.startswith("the managed"):
                continue
            only_plugins = settings.get("strictPluginOnlyCustomization")
            if settings.get("allowManagedHooksOnly") is True or only_plugins is True or (isinstance(only_plugins, list) and "hooks" in only_plugins):
                lines.append((ACTION, f"{name} allows only managed hooks, so Claude Code does not run the guard hook of this project"))
    example = json.loads((FACTORY_ROOT / HOOK_SETTINGS[0]).read_text(encoding="utf-8"))
    uncovered = [tool for tool in GUARDED_TOOLS if not any(covers(matcher, tool) for matcher, _ in entries)]
    if uncovered:
        lines.append((ACTION, f"The guard hook's matcher does not cover {', '.join(uncovered)}"))
    if any(hook.get("onFailure") != "block" for _, hook in entries):
        lines.append((ACTION, 'The guard hook has no "onFailure": "block", so a call is allowed when the hook cannot run'))
    if any(hook.get("async") for _, hook in entries):
        lines.append((ACTION, 'The guard hook has "async": true, so it runs in the background and cannot block a call'))
    if any(hook.get("if") for _, hook in entries):
        lines.append((ACTION, 'The guard hook has an "if" condition, so it does not run for every call'))
    lines.extend(links_outside(target, (".claude", ".claude/hooks", HOOK_GUARD[1], *SETTINGS_FILES)))
    if not any(status == ACTION for status, _ in lines):
        lines.append((OK, "The guard hook is registered for Claude Code, and no settings file that was found switches it off"))
    if not uncovered and not any(matcher in ("*", ".*") for matcher, _ in entries):
        lines.append((NOTE, "The guard hook's matcher names its tools, so it does not see others, such as the tools of an MCP server. "
                      f'To check every tool, set "matcher": "*" as in {HOOK_SETTINGS[0]}'))
    if any("${CLAUDE_PROJECT_DIR" in str(hook.get("command")) for _, hook in entries):
        lines.append((NOTE, "The guard hook's command uses ${CLAUDE_PROJECT_DIR}, which PowerShell cannot read. Copilot CLI also runs this hook, "
                      f"and on Windows it blocks nearly every call. If you use both, copy the command from {HOOK_SETTINGS[0]}"))
    if not any(guard_entries(settings, "PostToolUse") for _, settings in layers):
        lines.append((NOTE, "No PostToolUse hook runs the guard, so it does not hide secrets in tool output. "
                      f"To add it, copy the PostToolUse and PostToolUseFailure blocks from {HOOK_SETTINGS[0]}"))
    if not any(guard_entries(settings, "ConfigChange") for _, settings in layers):
        lines.append((NOTE, "No ConfigChange hook runs the guard, so settings that switch it off take effect during a session. "
                      f"To add it, copy the ConfigChange block from {HOOK_SETTINGS[0]}"))
    missing = [rule for rule in example["permissions"]["deny"] if rule not in denied]
    if missing:
        lines.append((NOTE, f"Deny rules in the example but not in your settings: {', '.join(missing)}"))
    return lines


def copilot_entries(settings: dict) -> list[dict]:
    hooks = settings.get("hooks")
    entries = hooks.get("preToolUse") if isinstance(hooks, dict) else None
    return [
        hook for hook in (entries if isinstance(entries, list) else [])
        if isinstance(hook, dict) and any("guard.py" in str(hook.get(key)) for key in ("bash", "powershell", "command"))
    ]  # fmt: skip


def copilot_hooks(target: Path, lines: list[Line]) -> list[tuple[str, dict]]:
    """(name, settings) of each hook file of the project that runs the guard before a tool call."""
    files = [(f".github/hooks/{path.name}", path) for path in sorted((target / ".github/hooks").glob("*.json"))]
    found = [(name, read_settings(path, name, lines)) for name, path in files]
    return [(name, settings) for name, settings in found if copilot_entries(settings)]


def check_copilot_guard(target: Path) -> list[Line]:
    lines: list[Line] = []
    guard = COPILOT_HOOK[0][1]
    installed = (target / guard).is_file()
    files = copilot_hooks(target, lines)
    if not installed and not files:
        return []
    if not installed:
        return [*lines, (ACTION, f"{files[0][0]} runs a guard hook, but {guard} does not exist")]
    if not files:
        return [*lines, (ACTION, f"{guard} is installed, but no preToolUse hook in .github/hooks/*.json runs it, so it does not run")]
    for name, settings in files:
        if settings.get("disableAllHooks") is True:
            lines.append((ACTION, f"{name} sets disableAllHooks, so Copilot does not run the guard hook in it"))
    user = Path(os.environ.get("COPILOT_HOME") or Path.home() / ".copilot") / "settings.json"
    for path, name in [*((target / name, name) for name in COPILOT_SETTINGS), (user, "your user settings.json for Copilot")]:
        if read_settings(path, name, lines).get("disableAllHooks") is True:
            lines.append((ACTION, f"{name} sets disableAllHooks, so Copilot CLI does not run the guard hook"))
    lines.extend(links_outside(target, (".github", ".github/hooks", guard)))
    if not any(status == ACTION for status, _ in lines):
        lines.append((OK, "The guard hook is registered for Copilot, and no settings file that was found switches it off"))
    return lines


def check_proof(target: Path, run_hook: bool, live: bool) -> list[Line]:
    """How far it is proven that the guard is enforced. The settings alone prove nothing: an agent must run the hook."""
    ignored: list[Line] = []  # check_guard and check_copilot_guard report these
    claude = [hook for _, settings in claude_settings(target, ignored) for _, hook in guard_entries(settings)]
    copilot = [hook for _, settings in copilot_hooks(target, ignored) for hook in copilot_entries(settings)]
    lines: list[Line] = []
    for agent, title, hooks in (("claude", "Claude Code", claude), ("copilot", "Copilot", copilot)):
        if not hooks:
            continue
        if run_hook:
            for hook in hooks:
                problem = check_command(target, agent, hook)
                if problem:
                    lines.append((ACTION, f"The guard hook's command for {title} does not work: {problem}"))
                else:
                    lines.append((OK, f"The guard hook's command for {title} works: it blocked a force push and allowed git status"))
        if live and agent == "claude":
            problem = check_live(target)
            lines.append((ACTION, f"The guard in Claude Code: {problem}") if problem else (OK, "Enforced: Claude Code ran the guard, which stopped a test call"))
        elif agent == "claude":
            lines.append((NOTE, "Not proven that Claude Code enforces the guard: files only show how it is set up. To see it stop a call, add --live"))
        else:
            lines.append((NOTE, "Not proven that Copilot enforces the guard. Copilot CLI runs it only in a trusted folder; "
                          "follow the live test in docs/COMPATIBILITY-TESTS.md"))
        if not run_hook:
            lines.append((NOTE, f"The guard hook's command for {title} was not run. To run it with two test calls, add --run-hook"))
    if (run_hook or live) and not lines:
        lines.append((ACTION, "There is no guard hook to test"))
    elif live and not claude:
        lines.append((ACTION, "--live tests Claude Code, and no guard hook is registered for it"))
    return lines


SECTIONS = (
    ("Copied files", check_copies, "no skills, instructions or guard hook copied from Agent Factory"),
    ("Instructions", check_instructions, "no AGENTS.md"),
    ("Skills", check_skills, "no project skills"),
    ("Documents", check_documents, ""),
    ("Traceability", check_traceability, f"no {REQUIREMENTS}, {SPEC} or {THREAT_MODEL}"),
    ("References", check_references, "no Markdown documents"),
    ("Guard hook", check_guard, "not installed for Claude Code"),
    ("Copilot guard hook", check_copilot_guard, "not installed for Copilot"),
)
PROOF = "Proof that the guard is enforced"
ALL_AREAS = (*(title for title, _, _ in SECTIONS), PROOF)
REQUIRABLE = {
    "instructions": "AGENTS.md",
    **{key: TEMPLATES[key][1] for key in STAGE_DOCUMENTS},
    "guard-hook": HOOK_GUARD[1],
}
# Profile: (areas whose ACTION lines fail the run, files that must exist).
PROFILES = {
    "basic": (("Copied files", "Instructions", "Skills", "Guard hook", "Copilot guard hook", PROOF), ("instructions",)),
    "standard": (ALL_AREAS, ("instructions", "requirements", "specification")),
    "strict": (ALL_AREAS, tuple(REQUIRABLE)),
}


def check_required(target: Path, names: list[str]) -> list[Line]:
    lines: list[Line] = []
    for file_name in (REQUIRABLE[name] for name in names):
        if (target / file_name).is_file():
            lines.append((OK, f"{file_name} is required and present"))
        else:
            lines.append((ACTION, f"{file_name} is required but not present"))
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Report the health of a project's Agent Factory setup: copied files, instructions, skills, "
            "documents, traceability, references and the guard hook. Only reads files, unless you add --run-hook or --live; "
            "exits 1 when something needs action."
        ),
        epilog="Example: python scripts/health_check.py C:\\work\\my-app",
    )
    parser.add_argument("target", type=Path, help="existing project directory")
    parser.add_argument(
        "--profile",
        choices=PROFILES,
        help=(
            "for CI: basic fails on setup problems, standard also on document, traceability and reference gaps "
            "and needs requirements.md and spec.md, strict needs every stage document and the guard hook"
        ),
    )
    parser.add_argument(
        "--require",
        nargs="+",
        choices=REQUIRABLE,
        default=[],
        metavar="ITEM",
        help=f"fail when one of these is missing: {', '.join(REQUIRABLE)}",
    )
    parser.add_argument(
        "--run-hook",
        action="store_true",
        help="run the guard hook's command from the project's settings with two test calls. Only for a project you trust",
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help=(
            "start Claude Code in the project and check that the guard stops a test call. Uses a local stand-in for the model: "
            "no cost, no login. Your other hooks run too. Only for a project you trust"
        ),
    )
    args = parser.parse_args(argv)

    target = args.target.expanduser().resolve()
    if not target.is_dir():
        parser.error("target must be an existing project directory")

    # The report quotes project text, which a Windows console encoding may not have characters for.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(errors="replace")

    enforcing = bool(args.profile or args.require)
    areas, profile_items = PROFILES[args.profile] if args.profile else (ALL_AREAS, ())
    required = list(dict.fromkeys([*profile_items, *args.require]))

    sections = [(title, check(target), empty) for title, check, empty in SECTIONS]
    if proof := check_proof(target, args.run_hook, args.live):
        sections.append((PROOF, proof, ""))
    # Documents always notes the missing ones, and References reads any project's Markdown, so neither
    # of those alone means that Agent Factory is used.
    used = any(status != NOTE for title, lines, _ in sections if title not in ("References", PROOF) for status, _ in lines)
    if not required and not used and not (args.run_hook or args.live):
        print(f"Nothing to check: no Agent Factory files found in {target}.")
        return 0

    print(f"Agent Factory health check of {target}")
    if required:
        sections.append(("Required files", check_required(target, required), ""))
        areas = (*areas, "Required files")
    counts = {OK: 0, NOTE: 0, ACTION: 0, FAIL: 0}
    for title, lines, empty in sections:
        print(f"\n{title}")
        if not lines:
            print(f"  -       Nothing to check: {empty}")
        for status, message in lines:
            if enforcing and status == ACTION and title in areas:
                status = FAIL
            counts[status] += 1
            print(f"  {status:<6}  {message}")
    if not enforcing:
        print(f"\nSummary: {counts[ACTION]} need action, {counts[NOTE]} note(s), {counts[OK]} ok.")
        return 1 if counts[ACTION] else 0
    print(f"\nSummary: {counts[FAIL]} failed, {counts[ACTION]} need action, {counts[NOTE]} note(s), {counts[OK]} ok.")
    checked = f"the {args.profile} profile" if args.profile else "the required checks"
    print(f"Result: {'failed' if counts[FAIL] else 'passed'} {checked}.")
    return 1 if counts[FAIL] else 0


if __name__ == "__main__":
    sys.exit(main())
