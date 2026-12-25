#!/usr/bin/env python3
"""Remember which code a security review has read, so that the next one reads only what changed.

    python scripts/review_coverage.py status <project>                                              what to read now
    python scripts/review_coverage.py record <project> --findings security-report/findings.json     after the review

findings.json comes from the security-code-review skill. Record only the review of a project or a part of it. The review of
one change judges only the changed lines, so it says nothing about the rest of those files.

The record is security-report/reviewed.json in the project. Git ignores it, and it must stay private: it shows which code
nobody has checked and which files had a finding. Without it, the next review reads everything.

The script knows what the agent says it read, not how well it read it. A file that did not change can become unsafe when
another one changes, so review everything again from time to time. "Reviewed" does not mean "secure".

Exit code 0: done. 2: something could not be read, and nothing was recorded.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

from security_findings import redact, screen
from security_scan import CannotTest, git, load

FOLDER = "security-report"
RECORD = f"{FOLDER}/reviewed.json"
THREAT_MODEL = "security-threat-model.md"
FIELDS = {"content": str, "commit": str, "date": str, "finding": bool, "threat_model": str}


def files_of(project: Path, commit: str) -> dict[str, str]:
    """The files of a commit, each with Git's ID of its content."""
    entries = [entry.partition(b"\t") for entry in git(project, "ls-tree", "-r", "-z", commit).split(b"\0") if entry]
    return {os.fsdecode(name): about.split()[2].decode() for about, _, name in entries}


def not_committed(project: Path) -> set[str]:
    """Files that are not as in the current commit: changed, deleted or new."""
    changed = git(project, "diff", "--name-only", "--no-renames", "--relative", "-z", "HEAD")
    new = git(project, "ls-files", "--others", "--exclude-standard", "-z")
    return {os.fsdecode(name) for name in (changed + new).split(b"\0") if name}


def threat_model(files: dict[str, str]) -> str:
    """One ID for all threat models of the project. A review follows them, so another one makes it old."""
    contents = sorted(content for name, content in files.items() if name.rpartition("/")[2] == THREAT_MODEL)
    return hashlib.sha256(" ".join(contents).encode()).hexdigest() if contents else ""


def is_text(path: Path) -> bool:
    if path.is_symlink() or not path.is_file():
        return False
    with path.open("rb") as file:
        return b"\0" not in file.read(8000)


def read_record(project: Path) -> dict[str, dict[str, Any]]:
    path = project / RECORD
    if path.parent.is_symlink() or path.is_symlink() or git(project, "ls-files", "-z", "--", RECORD):
        raise CannotTest(f"{RECORD} is in Git or is a link, so somebody else can have written it. Remove it")
    if not path.is_file():
        return {}
    try:
        data = load(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not all(isinstance(entry, dict) and all(isinstance(entry.get(name), kind) for name, kind in FIELDS.items()) for entry in data.values()):
            raise ValueError("it is not a record of this script")
        # Checked here, because the error of fromisoformat holds the text, which can be anything.
        if not all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", entry["date"], re.ASCII) for entry in data.values()):
            raise ValueError("a date in it is not like 2027-01-31")
    except ValueError as error:
        raise CannotTest(f"{RECORD} is damaged: {error}. Delete it to start again") from None
    return data


def read_findings(path: Path) -> tuple[str, list[str], set[str]]:
    """The commit, what the agent says it read, and the files that have a finding."""
    try:
        data = load(path.read_text(encoding="utf-8-sig"))
        commit, parts = data["commit"], data["read"]
        if not isinstance(data["findings"], list) or not isinstance(parts, list):
            raise ValueError("read and findings must be lists")
        found = [step["file"] for finding in data["findings"] for step in finding["path"]]
        if not all(isinstance(text, str) for text in (commit, *parts, *found)):
            raise ValueError("the commit and the names of files must be texts")
        if not re.fullmatch(r"[0-9a-f]{7,64}", commit):
            raise ValueError("the commit must be what \"git rev-parse HEAD\" prints")
    except (KeyError, OSError, TypeError, ValueError) as error:
        raise CannotTest(f"cannot read {path}: {type(error).__name__}: {error}") from None
    return commit, parts, set(found)


def record(project: Path, findings: Path) -> None:
    known = read_record(project)
    name_of_commit, parts, found = read_findings(findings)
    try:
        commit = git(project, "rev-parse", "--verify", "--quiet", f"{name_of_commit}^{{commit}}").decode().strip()
    except CannotTest:
        raise CannotTest(f"the project has no commit {name_of_commit}") from None
    files, open_work = files_of(project, commit), not_committed(project)
    read: set[str] = set()
    for part in parts:
        name = part.strip().replace("\\", "/").removeprefix("./").rstrip("/")
        names = {name} if name in files else {file for file in files if name not in ("", ".") and file.startswith(f"{name}/")}
        if not names:
            print(f"Not recorded: {screen(redact(part, []))[:200] or 'an empty name'}. Name each file or folder that was read, as it is in the commit")
        read |= names
    for name in sorted(read & open_work):
        print(f"Not recorded: {screen(name)}. It has changes that are not committed")
    read -= open_work
    model = threat_model(files)
    for name in read:
        known[name] = {"content": files[name], "commit": commit, "date": datetime.date.today().isoformat(), "finding": name in found, "threat_model": model}
    for name in found & known.keys():
        known[name]["finding"] = True
    path = project / RECORD
    path.parent.mkdir(exist_ok=True)
    (path.parent / ".gitignore").write_text("*\n", encoding="utf-8")
    path.write_text(json.dumps(known, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(f"Recorded {len(read)} file{'' if len(read) == 1 else 's'} in {RECORD}")


def by_folder(names: list[str], everything: list[str]) -> list[str]:
    """Names, with one line for a folder when all of its files belong to them."""
    lines, chosen = [], set(names)
    folders: dict[str, list[str]] = {}
    for name in everything:
        folders.setdefault(name.rpartition("/")[0], []).append(name)
    for folder, files in folders.items():
        if folder and len(files) > 1 and chosen.issuperset(files):
            lines.append(f"{folder}/ ({len(files)} files)")
        else:
            lines += [name for name in files if name in chosen]
    return sorted(lines)


def status(project: Path) -> None:
    known = read_record(project)
    files, open_work = files_of(project, "HEAD"), not_committed(project)
    there = {name for name in files.keys() | open_work if name not in open_work or (project / name).exists()}
    text = sorted(name for name in there if name not in open_work and name not in files or is_text(project / name))
    model = "not committed" if any(name.rpartition("/")[2] == THREAT_MODEL for name in open_work) else threat_model(files)
    parts: dict[str, list[str]] = {name: [] for name in ("changed", "never", "finding", "model", "same")}
    for name in text:
        entry = known.get(name)
        if not entry:
            parts["never"].append(name)
        elif name in open_work or entry["content"] != files[name]:
            parts["changed"].append(name)
        elif entry["finding"]:
            parts["finding"].append(name)
        else:
            parts["model" if entry["threat_model"] != model else "same"].append(name)
    dates = sorted(known[name]["date"] for name in parts["same"])
    for title, names in (
        ("Changed since their review. Read them, and the code that uses them", parts["changed"]),
        ("Never reviewed", by_folder(parts["never"], text)),
        ("Had a finding in the last review", parts["finding"]),
        ("The threat model changed since their review", by_folder(parts["model"], text)),
        ("Deleted since their review. Look for a check that went with them", sorted(known.keys() - there)),
        (f"Not changed since their review, the oldest of {screen(dates[0])}. If you skip them now, say so in the report" if dates else "", by_folder(parts["same"], text)),
    ):
        if names:
            print("\n".join([f"{title}:", *(f"- {screen(name)}" for name in names), ""]))
    if others := len(there) - len(text):
        print(f"Left out: {others} file{' that is' if others == 1 else 's that are'} not text, or are links")


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, words in (("status", "what the next review has to read"), ("record", "remember what a review of the project read")):
        part = commands.add_parser(name, help=words)
        part.add_argument("project", type=Path)
        if name == "record":
            part.add_argument("--findings", type=Path, required=True, help="findings.json of the security-code-review skill")
    options = parser.parse_args(arguments)
    project = options.project.resolve()
    try:
        if options.command == "record":
            record(project, options.findings)
        else:
            status(project)
    except (CannotTest, OSError) as error:
        print(f"COULD NOT READ: {screen(redact(str(error), []))}")
        return 2
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        getattr(stream, "reconfigure")(errors="replace")
    sys.exit(main())
