#!/usr/bin/env python3
"""Update the skills, instructions and guard hook a project copied from Agent Factory, with a rollback.

Uses the comparison from check_updates.py. Previews by default, showing a diff for each file it
would replace. With --apply it replaces outdated files and adds files new to adopted skills and instructions, after
backing up every file it replaces to .agent-factory-backup/<time>/, and updates .agent-factory.json.
Files changed on both sides (or that differ when there is no record) are kept unless
--replace-conflicts is given; guard hook files are kept even then, because they can hold the
project's own rules. .claude/settings.json is never changed. Files the project edited, deleted, or that the factory removed are
left alone. --keep-local marks files as the project's own, so they are no longer compared or
replaced. --rollback restores the most recent backup, including after an update that failed partway;
files changed since the update are saved to .agent-factory-backup/changed-<time>/ first.
"""

from __future__ import annotations

import argparse
import datetime
import difflib
import json
import shutil
import stat
import sys
from pathlib import Path

from adopt import (
    FACTORY_ROOT,
    HOOK_GUARD,
    RECORD_NAME,
    check_record,
    content_hash,
    factory_version,
    load_record,
    write_record,
)
from check_updates import HOOK_SOURCES, compare, hook_entries

BACKUP_DIR = ".agent-factory-backup"
BACKUP_INFO = "backup.json"
CHANGED_PREFIX = "changed-"  # folders of files rollback saved; not backups to roll back to


def project_path(target: Path, relative: str, parser: argparse.ArgumentParser) -> Path:
    """Resolve a project-relative path, refusing symlinks and paths that leave the project."""
    path = target / relative
    if path.is_symlink() or not path.resolve().is_relative_to(target):
        parser.error(f"refusing to touch {relative}: it is a symbolic link or outside the project")
    return path


def section(destination: str) -> str:
    """The part of the record that holds a file."""
    return "hooks" if destination in HOOK_SOURCES else "files"


def show_diff(local: Path, factory: Path, relative: str) -> None:
    old = local.read_text(encoding="utf-8").splitlines(keepends=True)
    new = factory.read_text(encoding="utf-8").splitlines(keepends=True)
    sys.stdout.writelines(difflib.unified_diff(old, new, f"project/{relative}", f"factory/{relative}"))
    print()


def new_backup_dir(target: Path) -> Path:
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = target / BACKUP_DIR / stamp
    counter = 2
    while backup.exists():
        backup = target / BACKUP_DIR / f"{stamp}-{counter}"
        counter += 1
    return backup


def update(target: Path, args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    try:
        record = load_record(target)
    except ValueError as error:
        parser.error(str(error))
    results = compare(target, record)
    recorded_files = {**({} if record is None else record["files"]), **hook_entries(record)}
    known = {destination: (status, source) for status, destination, source in results}
    keep_local = list(dict.fromkeys(Path(path).as_posix() for path in args.keep_local or []))
    for destination in keep_local:
        if destination not in known:
            parser.error(f"--keep-local {destination}: not a file copied from Agent Factory in this project")
    mark_local = [(destination, known[destination][1]) for destination in keep_local if known[destination][0] != "LOCAL"]

    replace, add, kept = [], [], []
    to_record: list[tuple[str, str, str | None]] = []
    for status, destination, source in sorted(results):
        if destination in keep_local:
            continue
        replace_conflict = args.replace_conflicts and destination not in HOOK_SOURCES
        if status == "OUTDATED" or (status in ("CONFLICT", "DIFFERS") and replace_conflict):
            replace.append((destination, source))
        elif status == "NEW IN FACTORY":
            add.append((destination, source))
        elif status in ("CONFLICT", "DIFFERS"):
            kept.append((status, destination))
            if destination not in recorded_files:
                # Keep it in the record so check_updates.py still reports it; its origin is unknown.
                to_record.append((destination, source, None))
        elif status == "UP TO DATE":
            entry = recorded_files.get(destination, {})
            factory_hash = content_hash(FACTORY_ROOT / source)
            if entry.get("sha256") != factory_hash or entry.get("source") != source:
                to_record.append((destination, source, factory_hash))

    for status, destination in kept:
        reason = "changed in both your project and the factory" if status == "CONFLICT" else (
            "differs from the factory and may hold your changes")
        if destination in HOOK_SOURCES:
            agent = "claude-code" if destination == HOOK_GUARD[1] else "copilot"
            option = f"delete it and run adopt.py --agent {agent} --hooks --apply for the factory's"
        else:
            option = "rerun with --replace-conflicts"
        print(f"KEPT ({reason}; merge by hand, {option}, or mark it as your own "
              f"with --keep-local): {destination}")
    for destination, _ in mark_local:
        print(f"{'MARKED LOCAL' if args.apply else 'WOULD MARK LOCAL'}: {destination}")
    if not (replace or add or to_record or mark_local):
        print("Nothing to update.")
        return 0
    check_record(target, parser, write=args.apply)

    for destination, source in replace:
        path = project_path(target, destination, parser)
        print(f"{'REPLACED' if args.apply else 'WOULD REPLACE'}: {destination}")
        if not args.apply:
            show_diff(path, FACTORY_ROOT / source, destination)
    for destination, _ in add:
        project_path(target, destination, parser)
        print(f"{'ADDED' if args.apply else 'WOULD ADD'}: {destination}")
    if to_record:
        print(f"{'RECORDED' if args.apply else 'WOULD RECORD'}: {len(to_record)} file(s) in {RECORD_NAME}")

    if not args.apply:
        print("Dry run only. Add --apply to make these changes; replaced files are backed up first.")
        return 0

    backup = new_backup_dir(target)
    backup.mkdir(parents=True)
    if record is not None:
        shutil.copy2(target / RECORD_NAME, backup / RECORD_NAME)
    # Finish the backup before changing any project file, so an update that fails partway can be undone.
    for destination, _ in replace:
        copy_to(target / destination, backup / destination)
        (backup / destination).chmod(stat.S_IREAD | stat.S_IWRITE)  # Windows cannot delete read-only files
    info = {
        "replaced": [destination for destination, _ in replace],
        "added": [destination for destination, _ in add],
        "had_record": record is not None,
        "installed": {destination: content_hash(FACTORY_ROOT / source) for destination, source in [*replace, *add]},
        "recorded": sorted({*recorded_files, *(entry[0] for entry in [*replace, *add, *to_record, *mark_local])}),
    }
    (backup / BACKUP_INFO).write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    try:
        for destination, source in [*replace, *add]:
            copy_to(FACTORY_ROOT / source, target / destination)
    except OSError as error:
        print(
            f"ERROR: the update stopped partway: {error}. Undo it with --rollback --apply, fix the "
            "cause, then run it again.",
            file=sys.stderr,
        )
        return 1

    new_record = record or {"files": {}}
    new_record["factory_version"] = factory_version()
    for destination, source in [*replace, *add]:
        new_record.setdefault(section(destination), {})[destination] = {
            "source": source, "sha256": content_hash(FACTORY_ROOT / source),
        }
    for destination, source, sha256 in to_record:
        new_record.setdefault(section(destination), {})[destination] = {"source": source, "sha256": sha256}
    for destination, source in mark_local:
        entry = recorded_files.get(destination) or {"source": source, "sha256": None}
        new_record.setdefault(section(destination), {})[destination] = {**entry, "local": True}
    try:
        write_record(target, new_record)
    except OSError as error:
        print(
            f"ERROR: the files were updated, but {RECORD_NAME} could not be written: {error}. Fix the "
            "cause, undo the update with --rollback --apply, then run it again.",
            file=sys.stderr,
        )
        return 1
    if any(destination == HOOK_GUARD[1] for destination, _ in replace):
        print("The guard hook changed. Run health_check.py to see whether its settings need changes too.")
    print(f"Backup: {backup.relative_to(target).as_posix()}. Undo with --rollback --apply.")
    return 0


def copy_to(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)


def changed_since_update(target: Path, backup: Path, info: dict) -> list[str]:
    """Files whose content is neither what the update installed nor what it replaced."""
    installed = info.get("installed", {})  # missing in older backups: then any difference counts
    return [
        destination
        for destination in [*info["replaced"], *info["added"]]
        if (target / destination).is_file()
        and content_hash(target / destination) != installed.get(destination)
        and not same_file(target / destination, backup / destination)
    ]


def same_file(first: Path, second: Path) -> bool:
    return first.is_file() and second.is_file() and first.read_bytes() == second.read_bytes()


def record_after_rollback(target: Path, backup: Path, info: dict) -> dict | None:
    """The record from before the update, plus what was adopted since. None if that leaves no record."""
    before = load_record(backup) or {"files": {}}
    current = load_record(target) or {"files": {}}
    undone = {*info.get("recorded", before["files"]), *info["replaced"], *info["added"]}
    since = {destination: entry for destination, entry in current["files"].items() if destination not in undone}
    # Updates change only HOOK_SOURCES under "hooks", so any other current entry there is right.
    hooks = {destination: entry for destination, entry in current.get("hooks", {}).items() if destination not in undone}
    if not info["had_record"] and not since and not hooks:
        return None
    record = {**current, **before, "files": {**before["files"], **since}}
    record.pop("hooks", None)
    if hooks or "hooks" in before:
        record["hooks"] = {**before.get("hooks", {}), **hooks}
    record.setdefault("factory_version", factory_version())
    return record


def rollback(target: Path, args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    root = target / BACKUP_DIR
    backups = sorted(
        path for path in root.iterdir() if path.is_dir() and not path.name.startswith(CHANGED_PREFIX)
    ) if root.is_dir() else []
    if not backups:
        parser.error(f"no backup to roll back in {BACKUP_DIR}")
    backup = backups[-1]
    try:
        info = json.loads((backup / BACKUP_INFO).read_text(encoding="utf-8"))
        info["replaced"], info["added"], info["had_record"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(f"cannot read {BACKUP_INFO} in {backup.relative_to(target).as_posix()}: {error}")

    for destination in [*info["replaced"], *info["added"]]:
        project_path(target, destination, parser)
    try:
        record = record_after_rollback(target, backup, info)
    except ValueError as error:
        parser.error(f"{error}; fix or remove it, then run again")
    if record is not None:
        check_record(target, parser, write=args.apply)
    changed = changed_since_update(target, backup, info)
    changed_dir = target / BACKUP_DIR / f"{CHANGED_PREFIX}{backup.name}"
    for destination in changed:
        print(f"{'SAVED' if args.apply else 'WOULD SAVE'} (changed since the update): {destination} "
              f"to {changed_dir.relative_to(target).as_posix()}/")
    for destination in info["replaced"]:
        print(f"{'RESTORED' if args.apply else 'WOULD RESTORE'}: {destination}")
    for destination in info["added"]:
        print(f"{'REMOVED' if args.apply else 'WOULD REMOVE'}: {destination}")
    print(f"{'RESTORED' if args.apply else 'WOULD RESTORE'}: {RECORD_NAME} from {backup.name}"
          if record is not None else f"{'REMOVED' if args.apply else 'WOULD REMOVE'}: {RECORD_NAME}")

    if not args.apply:
        print("Dry run only. Add --apply to roll back.")
        return 0
    try:
        for destination in changed:
            copy_to(target / destination, changed_dir / destination)
        for destination in info["replaced"]:
            # After a failed update some files were never replaced, and may be the ones that cannot be written.
            if not same_file(target / destination, backup / destination):
                copy_to(backup / destination, target / destination)
        for destination in info["added"]:
            (target / destination).unlink(missing_ok=True)
        if record is not None:
            write_record(target, record)
        else:
            (target / RECORD_NAME).unlink(missing_ok=True)
    except OSError as error:
        print(
            f"ERROR: the rollback stopped partway: {error}. The backup is kept. Fix the cause, then run "
            "the same command again.",
            file=sys.stderr,
        )
        return 1
    shutil.rmtree(backup)
    print(f"Rolled back the update from {backup.name}.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Update the skills, instructions and guard hook a project copied from Agent Factory. Previews by "
            "default; backs up every replaced file; --rollback undoes the last update."
        ),
        epilog="Example: python scripts/update_adopted.py C:\\work\\my-app --apply",
    )
    parser.add_argument("target", type=Path, help="existing project directory")
    parser.add_argument("--apply", action="store_true", help="make the changes (without it, only preview)")
    parser.add_argument(
        "--replace-conflicts",
        action="store_true",
        help="also replace files changed in both the project and the factory, except guard hook files (they are backed up)",
    )
    parser.add_argument(
        "--keep-local",
        nargs="+",
        metavar="PATH",
        help="mark these files as your project's own, so they are no longer compared or replaced",
    )
    parser.add_argument("--rollback", action="store_true", help="restore the most recent backup")
    args = parser.parse_args(argv)
    # Diffs can hold characters the console encoding lacks; print a replacement instead of failing.
    sys.stdout.reconfigure(errors="replace")  # type: ignore[union-attr]  # sys.stdout is a TextIOWrapper here

    if args.rollback and (args.replace_conflicts or args.keep_local):
        parser.error("--rollback cannot be combined with --replace-conflicts or --keep-local")
    target = args.target.expanduser().resolve()
    if not target.is_dir():
        parser.error("target must be an existing project directory")
    if target == FACTORY_ROOT or target.is_relative_to(FACTORY_ROOT):
        parser.error("target must not be the Agent Factory directory or one of its subdirectories")
    project_path(target, BACKUP_DIR, parser)
    project_path(target, RECORD_NAME, parser)

    return rollback(target, args, parser) if args.rollback else update(target, args, parser)


if __name__ == "__main__":
    sys.exit(main())
