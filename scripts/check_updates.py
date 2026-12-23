#!/usr/bin/env python3
"""Report which skills, instructions and guard hook a project copied from Agent Factory are out of date.

With the record adopt.py writes (.agent-factory.json), each file is compared three ways: the
project's copy, the hash recorded when it was copied, and the factory's current file. Without a
record, known adoption paths are compared with the factory directly. .claude/settings.json is not
compared: health_check.py reports what it misses. Reads only.
Exit code 0 means nothing needs action, 1 means something does, 2 means a usage error.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path, PurePosixPath

from adopt import (
    AGENT_INSTRUCTIONS,
    COPILOT_HOOK,
    FACTORY_ROOT,
    HOOK_GUARD,
    INSTRUCTION_BUNDLE,
    RECORD_NAME,
    content_hash,
    factory_version,
    load_record,
)

SKILL_SOURCES = PurePosixPath(".agents/skills")
# Only --instructions copies this file, and it names the templates that come with it. AGENTS.md is
# no such sign: a project can have its own.
INSTRUCTIONS_GUIDE = "docs/AI-SDLC.md"
SKILL_DESTINATIONS = (".agents/skills", ".claude/skills")
NEEDS_ACTION = ("OUTDATED", "CONFLICT", "NEW IN FACTORY", "REMOVED FROM FACTORY", "DIFFERS")
EXPLANATIONS = {
    "OUTDATED": "the factory changed it and you have not; safe to update",
    "CONFLICT": "changed in both the factory and your project; merge by hand",
    "EDITED": "your change; the factory has not changed it",
    "MISSING": "recorded as adopted but no longer in your project",
    "NEW IN FACTORY": "added to a skill or the instructions you adopted",
    "REMOVED FROM FACTORY": "no longer in the factory; decide whether to keep it",
    "DIFFERS": (
        "differs from the factory; without a record it cannot tell your edits from an outdated copy. "
        "If it is your own file, mark it with update_adopted.py --keep-local"
    ),
    "LOCAL": "marked as your project's own with --keep-local; not compared with the factory",
}
# Where each instruction file comes from now. A record may name an older source: before 0.5.0,
# AGENTS.md and CLAUDE.md were copied from the factory root instead of instructions/.
INSTRUCTION_SOURCES = {destination: source for source, destination in (*INSTRUCTION_BUNDLE, *AGENT_INSTRUCTIONS.values())}

# Destination and source of each hook file that is compared.
HOOK_SOURCES = {destination: source for source, destination in (HOOK_GUARD, *COPILOT_HOOK)}


def hash_or_none(path: Path) -> str | None:
    return content_hash(path) if path.is_file() else None


Result = tuple[str, str, str]  # (status, destination in the project, source in the factory)


def compare_recorded(target: Path, files: dict) -> list[Result]:
    results: list[Result] = []
    adopted_skill_dirs: dict[PurePosixPath, PurePosixPath] = {}
    for destination, entry in files.items():
        source = PurePosixPath(INSTRUCTION_SOURCES.get(destination, entry["source"]))
        if source.parent.parent == SKILL_SOURCES:  # a file directly in a skill folder, e.g. SKILL.md
            adopted_skill_dirs[source.parent] = PurePosixPath(destination).parent

        if entry.get("local"):
            results.append(("LOCAL", destination, source.as_posix()))
            continue
        local = hash_or_none(target / destination)
        factory = hash_or_none(FACTORY_ROOT / source)
        recorded = entry.get("sha256")
        if local is None:
            status = "MISSING"
        elif factory is None:
            status = "REMOVED FROM FACTORY"
        elif local == factory:
            status = "UP TO DATE"
        elif recorded is None:  # recorded without knowing which factory version it came from
            status = "DIFFERS"
        elif local == recorded:
            status = "OUTDATED"
        elif factory == recorded:
            status = "EDITED"
        else:
            status = "CONFLICT"
        results.append((status, destination, source.as_posix()))

    for source_dir, destination_dir in adopted_skill_dirs.items():
        for factory_file in sorted((FACTORY_ROOT / source_dir).rglob("*")):
            destination = (destination_dir / factory_file.relative_to(FACTORY_ROOT / source_dir).as_posix()).as_posix()
            if factory_file.is_file() and destination not in files and not (target / destination).exists():
                results.append(("NEW IN FACTORY", destination, factory_file.relative_to(FACTORY_ROOT).as_posix()))
    if INSTRUCTIONS_GUIDE in files and not files[INSTRUCTIONS_GUIDE].get("local"):
        for source_name, destination in INSTRUCTION_BUNDLE:
            if destination not in files and not (target / destination).exists():
                results.append(("NEW IN FACTORY", destination, source_name))
    return results


def compare_known_paths(target: Path) -> list[Result]:
    pairs = [*INSTRUCTION_BUNDLE, *AGENT_INSTRUCTIONS.values()]
    for skill in sorted(path for path in (FACTORY_ROOT / SKILL_SOURCES).iterdir() if path.is_dir()):
        for base in SKILL_DESTINATIONS:
            for skill_file in sorted(path for path in skill.rglob("*") if path.is_file()):
                relative = skill_file.relative_to(FACTORY_ROOT).as_posix()
                pairs.append((relative, f"{base}/{skill_file.relative_to(skill.parent).as_posix()}"))
    results: list[Result] = []
    for source, destination in pairs:
        local = hash_or_none(target / destination)
        if local is not None:
            same = local == content_hash(FACTORY_ROOT / source)
            results.append(("UP TO DATE" if same else "DIFFERS", destination, source))
    return results


def hook_entries(record: dict | None) -> dict[str, dict]:
    """The record's entries for compared hook files. load_record() does not check entries under "hooks"."""
    hooks = (record or {}).get("hooks", {})
    return {destination: hooks[destination] for destination in HOOK_SOURCES if isinstance(hooks.get(destination), dict)}


def compare(target: Path, record: dict | None) -> list[Result]:
    """Compare everything the project copied: skills, instructions and the guard hooks."""
    results = compare_known_paths(target) if record is None else compare_recorded(target, record["files"])
    entries = hook_entries(record)
    hooks = {
        destination: {**entries.get(destination, {}), "source": source}
        for destination, source in HOOK_SOURCES.items()
        if destination in entries or (target / destination).is_file()
    }
    return results + compare_recorded(target, hooks)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Report which skills, instructions and guard hook a project copied from Agent Factory are out of "
            "date. Reads only; exits 1 when something needs action."
        ),
        epilog="Example: python scripts/check_updates.py C:\\work\\my-app",
    )
    parser.add_argument("target", type=Path, help="existing project directory")
    args = parser.parse_args(argv)

    target = args.target.expanduser().resolve()
    if not target.is_dir():
        parser.error("target must be an existing project directory")
    try:
        record = load_record(target)
    except ValueError as error:
        parser.error(str(error))

    results = compare(target, record)
    if record is None:
        if results:
            print(
                f"No {RECORD_NAME}: comparing known Agent Factory paths with the factory "
                f"({factory_version()}). Files copied with adopt.py from now on are recorded."
            )
    else:
        print(f"Last recorded with Agent Factory {record.get('factory_version', 'unknown')}; the factory is now {factory_version()}.")

    if not results:
        print(f"Nothing to check: no files copied from Agent Factory found in {target}.")
        return 0

    for status, destination, _ in sorted(results):
        if status != "UP TO DATE":
            print(f"{status}: {destination} ({EXPLANATIONS[status]})")
    counts = {status: sum(1 for found, _, _ in results if found == status) for status, _, _ in results}
    print("Summary: " + ", ".join(f"{count} {status.lower()}" for status, count in sorted(counts.items())) + ".")
    return 1 if any(status in NEEDS_ACTION for status, _, _ in results) else 0


if __name__ == "__main__":
    sys.exit(main())
