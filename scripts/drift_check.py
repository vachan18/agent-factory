#!/usr/bin/env python3
"""Report documentation that points at files the project no longer has.

Reads the Markdown files that git does not ignore and reports, by line:
- a relative Markdown link whose target does not exist;
- a path in backticks, such as `src/cart.py`, that git history shows was deleted or renamed, with
  its current name when there is one. A missing path that was never committed is not reported: it
  can be an example or a planned file.
Agent Factory's own guides may name a stage document, such as `context-map.md`, that was deleted.
Changelogs, docs/adr/, docs/plans/, copied skills and templates/ are skipped, because they describe
the past or are not the project's own text. A line with <!-- drift-ignore --> is skipped too.
It cannot tell whether the text still describes the code correctly. Needs git, and full history for
paths in backticks. Reads only. Exit code 0 means no drift, 1 means drift, 2 means a usage error.
"""

from __future__ import annotations

import argparse
import io
import os
import posixpath
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

from adopt import TEMPLATES
from trace_check import read_document
from validate import without_fenced_code

SKIPPED_FOLDERS = ("docs/adr/", "docs/plans/", ".claude/skills/", ".agents/skills/", "templates/")
SHALLOW_NOTE = "this is a shallow clone, so deleted and renamed files can be missed. Fetch the full history"
# Agent Factory's guides name every document a project can have. One that the project deleted because
# it no longer needs it does not make them wrong.
GUIDES = ("docs/AI-SDLC.md", "docs/ARTIFACT-MATRIX.md")
OPTIONAL_DOCUMENTS = {destination for _, destination in TEMPLATES.values()}
IGNORE_MARK = "<!-- drift-ignore -->"
# The target may hold balanced parentheses, as in app/(auth)/page.tsx.
LINK = re.compile(r"!?\[[^\]]*\]\(((?:[^()]|\([^()]*\))*)\)")
LINK_DEFINITION = re.compile(r"^ {0,3}\[[^\]^][^\]]*\]:\s+(\S+)")
INLINE_CODE = re.compile(r"`([^`]+)`")
# What can follow a path: a line (:12, :12-20), an anchor (#L12) or a name in the file (::total).
LOCATION = re.compile(r"(::.*|:\d+(-\d+)?|#.*)$")


def git(target: Path, *arguments: str) -> str:
    try:
        result = subprocess.run(["git", "-C", str(target), *arguments], capture_output=True, check=False)
    except FileNotFoundError as error:
        raise ValueError("git is not installed, so documentation drift cannot be checked") from error
    if result.returncode:
        reason = result.stderr.decode("utf-8", "replace").strip().splitlines()
        raise ValueError(f"git could not read the project: {reason[0] if reason else 'unknown error'}")
    return result.stdout.decode("utf-8", "surrogateescape")


def documents(target: Path) -> list[str]:
    listed = git(target, "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", "*.md").split("\0")
    return sorted(
        name
        for name in set(listed)
        if name
        and not name.startswith(SKIPPED_FOLDERS)
        and not PurePosixPath(name).name.lower().startswith("changelog")
        and (target / name).is_file()
    )


def removed_files(target: Path) -> dict[str, str | None]:
    """Every path that was deleted (None) or renamed (its next name), newest change first."""
    options = ("-M", "--relative", "--diff-filter=DR", "--name-status", "-z")
    try:
        git(target, "rev-parse", "--verify", "HEAD")
    except ValueError:
        return {}  # no commits yet
    changes = git(target, "diff", *options, "HEAD") + git(target, "log", *options, "--format=")
    removed: dict[str, str | None] = {}
    fields = iter(changes.split("\0"))
    for status in fields:
        status = status.strip()
        if status:
            old = next(fields)
            removed.setdefault(old, next(fields) if status.startswith("R") else None)
    return removed


def current_name(target: Path, removed: dict[str, str | None], path: str) -> str | None:
    seen = set()
    new: str | None = path
    while new is not None and new not in seen and not os.path.exists(target / new):
        seen.add(new)
        new = removed.get(new)
    return None if new in seen else new


def candidates(document: str, mention: str) -> list[str]:
    """The project paths a mention can mean: from the project root, or from the document's folder."""
    path = LOCATION.sub("", mention.strip())
    if "/" not in path and "." not in path:  # a plain word, such as a command
        return []
    found = (posixpath.normpath(path.lstrip("/")), posixpath.normpath(posixpath.join(posixpath.dirname(document), path)))
    return [name for name in dict.fromkeys(found) if name != "." and not name.startswith(("../", "/"))]


def link_problem(target: Path, document: str, link: str) -> bool:
    try:
        parsed = urlsplit(link)
    except ValueError:
        return False
    if parsed.scheme or parsed.netloc or not parsed.path:
        return False
    path = unquote(parsed.path)
    base = "" if path.startswith("/") else posixpath.dirname(document)
    name = posixpath.normpath(posixpath.join(base, path.lstrip("/")))
    # A link that leaves the project, such as ../../issues on GitHub, is not a file to check.
    return name != ".." and not name.startswith("../") and not os.path.exists(target / name)


def link_targets(line: str) -> list[str]:
    text = INLINE_CODE.sub("", line)
    found = []
    for raw in [match.group(1).strip() for match in LINK.finditer(text)] + LINK_DEFINITION.findall(text):
        words = raw.split(maxsplit=1)
        if raw.startswith("<"):
            found.append(raw[1:].partition(">")[0])
        elif words:
            found.append(words[0])
    return found


def find_drift(target: Path) -> tuple[list[str], int, bool]:
    """Return (problems, documents checked, whether git history is incomplete)."""
    names = documents(target)
    shallow = git(target, "rev-parse", "--is-shallow-repository").strip() == "true"
    problems = []
    removed: dict[str, str | None] | None = None
    folders: set[str] = set()
    for name in names:
        try:
            text = read_document(target / name)
        except ValueError as error:
            problems.append(str(error))
            continue
        for number, line in enumerate(without_fenced_code(text).split("\n"), start=1):
            if IGNORE_MARK in line:
                continue
            for link in link_targets(line):
                if link_problem(target, name, link):
                    problems.append(f"{name}:{number}: link target does not exist: {link}")
            for mention in INLINE_CODE.findall(line):
                if name in GUIDES and mention in OPTIONAL_DOCUMENTS:
                    continue
                paths = candidates(name, mention)
                if not paths or any(os.path.exists(target / path) for path in paths):
                    continue
                if removed is None:  # reading the history can be slow, so only when it is needed
                    removed = removed_files(target)
                    folders = {parent.as_posix() for path in removed for parent in PurePosixPath(path).parents}
                gone = next((path for path in paths if path in removed or path in folders), None)
                if gone is not None:
                    new = current_name(target, removed, gone)
                    problems.append(f"{name}:{number}: `{mention}` was " + (f"renamed to {new}" if new else "deleted"))
    return problems, len(names), shallow


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Report documentation that links to missing files or names files that were deleted or "
            "renamed. Reads only; exits 1 when it finds any."
        ),
        epilog="Example: python scripts/drift_check.py C:\\work\\my-app",
    )
    parser.add_argument("target", type=Path, help="existing project directory in a git repository")
    args = parser.parse_args(argv)

    target = args.target.expanduser().resolve()
    if not target.is_dir():
        parser.error("target must be an existing project directory")
    # The report quotes project text, which a Windows console encoding may not have characters for.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(errors="replace")
    try:
        problems, count, shallow = find_drift(target)
    except ValueError as error:
        parser.error(str(error))

    for problem in problems:
        print(f"DRIFT: {problem}")
    if shallow:
        print(f"NOTE: {SHALLOW_NOTE}")
    print(f"Checked {count} document(s): " + (f"{len(problems)} problem(s)." if problems else "no drift."))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
