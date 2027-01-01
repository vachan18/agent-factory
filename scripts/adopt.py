#!/usr/bin/env python3
"""Safely copy selected Agent Factory artifacts into an existing project."""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TypeGuard


FACTORY_ROOT = Path(__file__).resolve().parents[1]
RECORD_NAME = ".agent-factory.json"
TEMPLATES = {
    "requirements": ("templates/requirements.md", "requirements.md"),
    "specification": ("templates/specification.md", "spec.md"),
    "context-map": ("templates/context-map.md", "context-map.md"),
    "handoff": ("templates/handoff.md", "handoff.md"),
    "agent-execution": ("templates/agent-execution.md", "agent-execution.md"),
    "test-evaluation": ("templates/test-evaluation.md", "test-evaluation.md"),
    "security-threat-model": (
        "templates/security-threat-model.md",
        "security-threat-model.md",
    ),
    "adr": ("templates/adr.md", "docs/adr/template.md"),
    # One plan per change, so like adr it goes next to the plans made from it.
    "implementation-plan": ("templates/implementation-plan.md", "docs/plans/template.md"),
    # Not .claude/agents/: Claude Code would load the unfilled template there as an agent.
    "subagent": ("templates/subagent.md", "docs/agents/subagent-template.md"),
}
AGENTS = ("copilot", "claude-code")
# The project-facing AGENTS.md and CLAUDE.md live in instructions/: the files at the factory root
# are for agents working on Agent Factory itself.
INSTRUCTION_BUNDLE = (
    ("instructions/AGENTS.md", "AGENTS.md"),
    ("docs/AI-SDLC.md", "docs/AI-SDLC.md"),
    ("docs/ARTIFACT-MATRIX.md", "docs/ARTIFACT-MATRIX.md"),
    ("templates/requirements.md", "templates/requirements.md"),
    ("templates/specification.md", "templates/specification.md"),
    ("templates/context-map.md", "templates/context-map.md"),
    ("templates/handoff.md", "templates/handoff.md"),
    ("templates/agent-execution.md", "templates/agent-execution.md"),
    ("templates/test-evaluation.md", "templates/test-evaluation.md"),
    ("templates/security-threat-model.md", "templates/security-threat-model.md"),
    ("templates/adr.md", "templates/adr.md"),
    ("templates/implementation-plan.md", "templates/implementation-plan.md"),
    ("templates/subagent.md", "templates/subagent.md"),
)
AGENT_INSTRUCTIONS = {
    "copilot": (".github/copilot-instructions.md", ".github/copilot-instructions.md"),
    "claude-code": ("instructions/CLAUDE.md", "CLAUDE.md"),
}
# Sources that versions before 0.5.0 recorded for AGENTS.md and CLAUDE.md, still valid in a record.
LEGACY_SOURCES = ("AGENTS.md", "CLAUDE.md")
# The example guard hook for Claude Code. Existing settings are never changed: the block is printed.
HOOK_GUARD = ("examples/hooks/guard.py", ".claude/hooks/guard.py")
HOOK_SETTINGS = ("examples/hooks/claude-settings.json", ".claude/settings.json")
# The example guard hook for Copilot.
COPILOT_HOOK = (
    ("examples/hooks/guard.py", ".github/hooks/guard.py"),
    ("examples/hooks/copilot-guard.json", ".github/hooks/copilot-guard.json"),
)
# Example path-scoped rules for Claude Code. Like templates they are not recorded: projects are
# expected to change their paths, so updates must not replace them.
RULES_DIR = "examples/rules"
RULES_DESTINATION = ".claude/rules"


@dataclass(frozen=True)
class Artifact:
    source: Path
    destination: Path
    is_directory: bool = False
    # Skills and instructions are recorded so check_updates.py can compare them with the factory
    # later. Templates copied with --templates are not: they become the project's own documents.
    recorded: bool = True
    # Hooks are recorded under "hooks". check_updates.py and update_adopted.py do not read
    # .claude/settings.json from there: that file is the project's, so updates never change it.
    record_section: str = "files"


def build_parser() -> argparse.ArgumentParser:
    skill_names = sorted(
        path.name
        for path in (FACTORY_ROOT / ".agents" / "skills").iterdir()
        if path.is_dir()
    )
    rule_names = sorted(
        path.stem
        for path in (FACTORY_ROOT / RULES_DIR).glob("*.md")
        if path.name != "README.md"
    )
    parser = argparse.ArgumentParser(
        description=(
            "Copy selected templates, skills, or agent instructions into an existing "
            "project. This command previews changes by default and never overwrites "
            "existing destinations."
        ),
        epilog=(
            "Example: python scripts/adopt.py C:\\work\\my-app --agent copilot "
            "--skills api-design --templates requirements specification --apply"
        ),
    )
    parser.add_argument("target", type=Path, help="existing project directory")
    parser.add_argument(
        "--agent",
        action="append",
        choices=AGENTS,
        help="agent destination for skills/instructions; repeat for multiple agents",
    )
    parser.add_argument(
        "--skills",
        nargs="+",
        choices=skill_names,
        metavar="SKILL",
        help="skill names to copy",
    )
    parser.add_argument(
        "--templates",
        nargs="+",
        choices=sorted(TEMPLATES),
        metavar="TEMPLATE",
        help="template names to copy into the project (most go to the project root; adr, implementation-plan and subagent go under docs/)",
    )
    parser.add_argument(
        "--instructions",
        action="store_true",
        help="copy shared instructions, the selected agent adapter, and their guidance bundle",
    )
    parser.add_argument(
        "--hooks",
        action="store_true",
        help=(
            "install the example guard hook for the selected agents (.claude/hooks/ for Claude Code, "
            ".github/hooks/ for Copilot); an existing .claude/settings.json is not changed, the block "
            "to add is printed"
        ),
    )
    parser.add_argument(
        "--rules",
        nargs="+",
        choices=rule_names,
        metavar="RULE",
        help=(
            "example path-scoped rules to copy into .claude/rules/ for Claude Code; "
            "change their paths to match the project"
        ),
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="perform the copies (without this flag, only preview them)",
    )
    return parser


def build_artifacts(args: argparse.Namespace) -> list[Artifact]:
    artifacts: list[Artifact] = []
    agents = list(dict.fromkeys(args.agent or []))

    if args.instructions:
        for source, destination in INSTRUCTION_BUNDLE:
            artifacts.append(Artifact(FACTORY_ROOT / source, Path(destination)))
        for agent in agents:
            source, destination = AGENT_INSTRUCTIONS[agent]
            artifacts.append(Artifact(FACTORY_ROOT / source, Path(destination)))

    if args.skills:
        for agent in agents:
            base = ".agents/skills" if agent == "copilot" else ".claude/skills"
            for name in args.skills:
                artifacts.append(
                    Artifact(
                        FACTORY_ROOT / ".agents" / "skills" / name,
                        Path(base) / name,
                        is_directory=True,
                    )
                )

    if args.templates:
        for name in args.templates:
            source, destination = TEMPLATES[name]
            artifacts.append(Artifact(FACTORY_ROOT / source, Path(destination), recorded=False))

    if args.hooks:
        for agent in agents:
            for source, destination in COPILOT_HOOK if agent == "copilot" else (HOOK_GUARD, HOOK_SETTINGS):
                artifacts.append(Artifact(FACTORY_ROOT / source, Path(destination), record_section="hooks"))

    if args.rules:
        for name in args.rules:
            artifacts.append(
                Artifact(
                    FACTORY_ROOT / RULES_DIR / f"{name}.md",
                    Path(RULES_DESTINATION) / f"{name}.md",
                    recorded=False,
                )
            )

    return artifacts


def content_hash(path: Path) -> str:
    """SHA-256 of a file with line endings normalized, so a CRLF checkout is not an edit."""
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def factory_version() -> str:
    return (FACTORY_ROOT / "VERSION").read_text(encoding="utf-8").strip()


def load_record(target: Path) -> dict | None:
    """Return the project's adoption record, None if there is none; raise ValueError if unreadable."""
    path = target / RECORD_NAME
    if not path.is_file():
        return None
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"{RECORD_NAME} is not valid JSON: {error}") from error
    if not isinstance(record, dict) or not isinstance(record.get("files"), dict):
        raise ValueError(f"{RECORD_NAME} has no 'files' object")
    if not isinstance(record.get("hooks", {}), dict):
        raise ValueError(f"{RECORD_NAME} has a 'hooks' entry that is not an object")
    # The record comes from the project, which may not be trusted: its paths decide which files
    # are read from the factory and written in the project.
    for destination, entry in record["files"].items():
        source = entry.get("source") if isinstance(entry, dict) else None
        if not is_plain_relative(destination):
            raise ValueError(f"{RECORD_NAME} lists a path outside the project: {destination!r}")
        if not (is_plain_relative(source) and is_known_source(source)):
            raise ValueError(
                f"{RECORD_NAME} lists {destination!r} with a source that is not an Agent Factory "
                f"skill or instruction file: {source!r}"
            )
    return record


def is_plain_relative(value: object) -> TypeGuard[str]:
    """True for a relative POSIX path that cannot leave the directory it is joined to."""
    if not isinstance(value, str) or not value or "\\" in value or ":" in value:
        return False
    path = PurePosixPath(value)
    return not path.is_absolute() and ".." not in path.parts


def is_known_source(source: str) -> bool:
    """True for a source adopt.py records: a file in a factory skill folder, or an instruction file."""
    parts = PurePosixPath(source).parts
    in_skill = len(parts) >= 4 and parts[:2] == (".agents", "skills")
    instructions = {path for path, _ in (*INSTRUCTION_BUNDLE, *AGENT_INSTRUCTIONS.values())}
    known = in_skill or source in instructions or source in LEGACY_SOURCES
    return known and (FACTORY_ROOT / source).resolve().is_relative_to(FACTORY_ROOT)


def record_copies(target: Path, copied: list[Artifact]) -> None:
    """Add the copied files, with their source and hash, to the project's adoption record."""
    record = load_record(target) or {"files": {}}
    record["factory_version"] = factory_version()
    for artifact in copied:
        sources = sorted(p for p in artifact.source.rglob("*") if p.is_file()) if artifact.is_directory else [artifact.source]
        for source in sources:
            relative = source.relative_to(artifact.source) if artifact.is_directory else Path()
            destination = (artifact.destination / relative).as_posix()
            record.setdefault(artifact.record_section, {})[destination] = {
                "source": source.relative_to(FACTORY_ROOT).as_posix(),
                "sha256": content_hash(source),
            }
    write_record(target, record)


def write_record(target: Path, record: dict) -> None:
    """Write the adoption record with the version first and files sorted.

    It replaces the old record in one step, so an interruption cannot leave half a record.
    """
    ordered = {"factory_version": record.pop("factory_version"), **record}
    ordered["files"] = dict(sorted(record["files"].items()))
    if "hooks" in record:
        ordered["hooks"] = dict(sorted(record["hooks"].items()))
    temporary = target / f"{RECORD_NAME}.tmp"
    temporary.unlink(missing_ok=True)
    try:
        # "x" creates a new file, so a link that the project planted here is never written through.
        with temporary.open("x", encoding="utf-8") as file:
            file.write(json.dumps(ordered, indent=2) + "\n")
        os.replace(temporary, target / RECORD_NAME)
    except OSError:
        temporary.unlink(missing_ok=True)
        raise


def check_record(target: Path, parser: argparse.ArgumentParser, *, write: bool) -> None:
    """Stop if the record is damaged or cannot be replaced. Call it before changing any project file.

    With write, also create and remove the temporary file of write_record: on Windows, only an
    attempt shows whether a folder can be written.
    """
    path = target / RECORD_NAME
    if path.is_symlink() or not path.resolve().is_relative_to(target):
        parser.error(f"{RECORD_NAME} must be a regular file inside the target directory")
    if path.exists() and not path.is_file():
        parser.error(f"{RECORD_NAME} must be a regular file, but it is a folder or something else")
    if path.exists() and not os.access(path, os.W_OK):
        parser.error(f"{RECORD_NAME} cannot be written; change its permissions, then run again")
    try:
        load_record(target)
    except ValueError as error:
        parser.error(f"{error}; fix or remove it, then run again")
    if write:
        temporary = target / f"{RECORD_NAME}.tmp"
        try:
            temporary.unlink(missing_ok=True)
            temporary.open("x").close()
            temporary.unlink()
        except OSError as error:
            parser.error(
                f"{RECORD_NAME} cannot be written, because its temporary file cannot be created: {error}. "
                "Nothing was changed. Fix the cause, then run again"
            )


def validate_source(source_path: Path, parser: argparse.ArgumentParser) -> Path:
    if source_path.is_symlink():
        parser.error(f"factory source must not be a symbolic link: {source_path}")
    has_nested_symlink = source_path.is_dir() and any(
        path.is_symlink() for path in source_path.rglob("*")
    )
    if has_nested_symlink:
        parser.error(f"factory directory contains a symbolic link: {source_path}")

    source = source_path.resolve()
    if not source.is_relative_to(FACTORY_ROOT):
        parser.error(f"factory source escapes the repository: {source_path}")
    if not source.exists():
        raise FileNotFoundError(f"Factory source artifact is missing: {source_path}")
    return source


def skip_warning(artifact: Artifact, destination: Path) -> str | None:
    """What looks wrong with an existing destination that is skipped, if anything does."""
    if not destination.exists():
        return "is a link to something that does not exist"
    if artifact.is_directory:
        if not destination.is_dir():
            return "is not a folder, but Agent Factory has a folder here"
        return None if (destination / "SKILL.md").is_file() else "has no SKILL.md"
    if destination.is_dir():
        return "is a folder, but Agent Factory has a file here"
    return "is empty" if destination.stat().st_size == 0 else None


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if not (args.skills or args.templates or args.instructions or args.hooks or args.rules):
        parser.error(
            "select at least one of --skills, --templates, --instructions, --hooks, or --rules"
        )
    if args.instructions and not args.agent:
        parser.error("--instructions requires at least one --agent")
    if args.skills and not args.agent:
        parser.error("--skills requires at least one --agent")
    if args.agent and not (args.skills or args.instructions or args.hooks):
        parser.error("--agent requires --skills, --instructions, or --hooks")
    if args.hooks and not args.agent:
        parser.error("--hooks requires at least one --agent")

    target = args.target.expanduser().resolve()
    if not target.is_dir():
        parser.error("target must be an existing project directory")
    if target == FACTORY_ROOT or target.is_relative_to(FACTORY_ROOT):
        parser.error(
            "target must not be the Agent Factory directory or one of its subdirectories"
        )

    # Check every artifact before copying the first one. Stopping between two copies would leave the
    # earlier ones without a record, and later runs skip them, so updates would never find them.
    artifacts: list[tuple[Artifact, Path]] = []
    for artifact in build_artifacts(args):
        source = validate_source(artifact.source, parser)
        if not (target / artifact.destination).resolve().is_relative_to(target):
            parser.error(
                f"destination escapes the target directory: {artifact.destination}"
            )
        artifacts.append((artifact, source))
    check_record(target, parser, write=args.apply)

    recorded: list[Artifact] = []
    copied = 0
    skipped = 0
    planned = 0
    failed = False

    for artifact, source in artifacts:
        destination = target / artifact.destination
        if os.path.lexists(destination):  # also true for a broken link, including a Windows junction
            print(f"SKIP (already exists): {artifact.destination}")
            warning = skip_warning(artifact, destination)
            if warning:
                print(f"WARNING: {artifact.destination} {warning}.")
            skipped += 1
            if args.hooks and artifact.destination == Path(HOOK_SETTINGS[1]):
                print(f"Merge these settings (deny rules and hooks) into {artifact.destination} by hand:")
                print(source.read_text(encoding="utf-8").rstrip())
            continue

        if not args.apply:
            print(f"WOULD COPY: {artifact.destination}")
            planned += 1
            continue

        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
            if artifact.is_directory:
                shutil.copytree(source, destination)
            else:
                shutil.copy2(source, destination)
        except OSError as error:  # shutil.Error, from copytree, is an OSError
            # The destination did not exist before, so a partial copy is ours. Left there, the next
            # run would skip it as already adopted.
            if artifact.is_directory:
                shutil.rmtree(destination, ignore_errors=True)
            else:
                with contextlib.suppress(OSError):
                    destination.unlink()
            print(
                f"ERROR: could not copy {artifact.destination}: {error}. Fix the cause and run the "
                "same command again; files already copied are skipped.",
                file=sys.stderr,
            )
            failed = True
            break
        print(f"COPIED: {artifact.destination}")
        copied += 1
        if artifact.recorded:
            recorded.append(artifact)

    if not args.apply:
        print("Dry run only. Add --apply to copy the listed artifacts.")
        print(f"Summary: {planned} planned, {skipped} skipped.")
    else:
        if recorded:
            try:
                record_copies(target, recorded)
            except OSError as error:
                print(
                    f"ERROR: could not write {RECORD_NAME}: {error}. The files above were copied but not "
                    f"recorded, so updates would miss them. Fix the cause, move any {RECORD_NAME} out of the "
                    f"project, and run update_adopted.py {target} --apply to record them.",
                    file=sys.stderr,
                )
                failed = True
            else:
                print(f"RECORDED: {RECORD_NAME}")
        print(f"Summary: {copied} copied, {skipped} skipped.")
    if failed:
        return 1
    if args.rules:
        print(
            "Change each rule's paths to match the project; see examples/rules/README.md in "
            "Agent Factory."
        )
    if args.hooks and "claude-code" in args.agent:
        print(
            "Before relying on the hook, check that python3 runs in Claude Code's hook shell and "
            "run /hooks; see examples/hooks/README.md in Agent Factory."
        )
    if args.hooks and "copilot" in args.agent:
        print(
            "Before relying on the Copilot hook, check that python3 runs (python on Windows) and trust "
            "the project folder in Copilot CLI, which skips the hook in a folder that is not trusted; "
            "see examples/hooks/README.md in Agent Factory."
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
