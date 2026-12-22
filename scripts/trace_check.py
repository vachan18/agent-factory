#!/usr/bin/env python3
"""Report traceability gaps in a project's requirements, specification and threat model.

Checks the documents adopt.py creates at the project root:
- every REQ-### and NFR-### in requirements.md has a row in spec.md naming a DES, an AC and a TEST;
- every REQ-### and NFR-### in spec.md's tables is defined in requirements.md, and only once;
- every DES-### a requirement names is defined in spec.md, in a table's first column or at the
  start of a line;
- no requirement row in either file still holds template text in brackets, such as
  "[observable behavior]"; every REQ-### has requirement text and every NFR-### has a target.
  A placeholder such as "TBD" on its own is not a target;
- every THR-### in security-threat-model.md has a control or an owner. A placeholder such as
  "[owner]" or "TBD" on its own does not count;
- requirements and threats are in tables, the only place their details are read. A document with no
  IDs, or with an ID that only starts a line of text, is reported instead of passing unchecked.
It reads only. Exit code 0 means no gaps, 1 means gaps were found, 2 means a usage error.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path


REQUIREMENTS = "requirements.md"
SPEC = "spec.md"
THREAT_MODEL = "security-threat-model.md"
REQ_ID = re.compile(r"^(REQ|NFR)-\d+$")  # functional and non-functional requirements
THR_ID = re.compile(r"^THR-\d+$")
SEPARATOR_ROW = re.compile(r"^\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?$")
LINKS = ("DES", "AC", "TEST")
# An ID that starts a line of text, after any heading, list or emphasis marks: "- **REQ-004**: ...".
LINE_ID = re.compile(r"^\s*(?:(?:[-+*>]|\d+[.)]|#{1,6})\s+)*(?:\[[ xX]\]\s+)?[*_`]*((?:REQ|NFR|THR|DES)-\d+)\b")
# A cell holding only a template placeholder ("[owner]") or a marker such as "TBD" is not an answer.
PLACEHOLDER = re.compile(r"^(\[[^\]]*\]|tbd|todo|unknown|\?+|-+|—)?[.!]?$", re.IGNORECASE)
# Template text in brackets, such as "[observable behavior]". A Markdown link, "[text](url)", is not.
TEMPLATE_TEXT = re.compile(r"\[[^\[\]]+\](?!\()")


def cell_under(header: list[str], cells: list[str], word: str) -> str | None:
    """The cell in the first column whose heading contains the word, without emphasis marks."""
    for name, cell in zip(header, cells):
        if word in name:
            return cell.strip().strip("*_`")
    return None


def unfilled(file_name: str, header: list[str], cells: list[str]) -> list[str]:
    """Report a requirement row that still holds template text, or has no requirement or target."""
    errors = []
    placeholder = TEMPLATE_TEXT.search(" | ".join(cells[1:]))
    if placeholder:
        errors.append(f"{cells[0]} in {file_name} still has template text ({placeholder.group(0)}).")
    if file_name != REQUIREMENTS or placeholder:
        return errors
    if cells[0].startswith("REQ"):
        text = cell_under(header, cells, "requirement")
        if text is not None and PLACEHOLDER.match(text):
            errors.append(f"{cells[0]} in {file_name} has no requirement text.")
    else:
        target = cell_under(header, cells, "target")
        if target is not None and PLACEHOLDER.match(target):
            errors.append(
                f"{cells[0]} in {file_name} has no target. Write a measurable target, or say that it is "
                "discovery work and who will set it (TBD on its own does not count)."
            )
    return errors


def read_document(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as error:
        raise ValueError(f"{path.name} is not UTF-8 text; save it as UTF-8 and run again") from error


def line_ids(path: Path, *kinds: str) -> set[str]:
    """IDs of these kinds that start a line of text outside tables and code blocks."""
    found = set()
    in_code = False
    for line in read_document(path).splitlines():
        if line.strip().startswith(("```", "~~~")):
            in_code = not in_code
        elif not in_code and (match := LINE_ID.match(line)) and match.group(1).startswith(kinds):
            found.add(match.group(1))
    return found


def table_rows(path: Path) -> list[tuple[list[str], list[str]]]:
    """Return (header, cells) for every body row of every Markdown table outside code blocks.

    Emphasis marks around the first cell, which holds the ID, are removed.
    """
    rows: list[tuple[list[str], list[str]]] = []
    header: list[str] = []
    in_code = False
    previous_was_table = False
    for line in read_document(path).splitlines():
        stripped = line.strip()
        if stripped.startswith(("```", "~~~")):
            in_code = not in_code
            previous_was_table = False
            continue
        if in_code or not stripped.startswith("|"):
            previous_was_table = False
            continue
        if SEPARATOR_ROW.match(stripped):
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if not previous_was_table:
            header = [cell.lower() for cell in cells]
            previous_was_table = True
            continue
        rows.append((header, [cells[0].strip("*_`"), *cells[1:]]))
    return rows


def requirement_order(identifier: str) -> tuple[bool, int]:
    """Sort REQ-### before NFR-###, each by number."""
    prefix, number = identifier.split("-")
    return prefix != "REQ", int(number)


def check_requirements(target: Path, errors: list[str]) -> int:
    requirements_path = target / REQUIREMENTS
    spec_path = target / SPEC
    if not requirements_path.is_file():
        if spec_path.is_file():
            listed = {cells[0] for _, cells in table_rows(spec_path) if REQ_ID.match(cells[0])}
            if listed:
                errors.append(f"{REQUIREMENTS} not found, so {len(listed)} requirement(s) in {SPEC} cannot be checked.")
        return 0

    requirement_rows = [(header, cells) for header, cells in table_rows(requirements_path) if REQ_ID.match(cells[0])]
    defined = {cells[0] for _, cells in requirement_rows}
    for header, cells in requirement_rows:
        errors.extend(unfilled(REQUIREMENTS, header, cells))
    # Other tables, such as a release plan, may list an ID again; only these columns define one.
    definitions = [
        cells[0]
        for header, cells in requirement_rows
        if cell_under(header, cells, "requirement" if cells[0].startswith("REQ") else "target") is not None
    ]
    for req in sorted(defined, key=requirement_order):
        if definitions.count(req) > 1:
            errors.append(f"{req} is defined more than once in {REQUIREMENTS}.")
    not_in_table = line_ids(requirements_path, "REQ", "NFR") - defined
    for req in sorted(not_in_table, key=requirement_order):
        errors.append(f"{req} in {REQUIREMENTS} is not in a table, so it was not checked. Give it a table row.")
    if not defined and not not_in_table:
        errors.append(f"{REQUIREMENTS} has no REQ-### or NFR-### rows, so nothing in it was checked.")
    if not spec_path.is_file():
        if defined:
            errors.append(f"{SPEC} not found, so {len(defined)} requirement(s) have no design, acceptance or test links.")
        return len(defined)

    linked: dict[str, set[str]] = {}
    spec_rows = table_rows(spec_path)
    decisions = {cells[0] for _, cells in spec_rows} | line_ids(spec_path, "DES")
    for header, cells in spec_rows:
        if REQ_ID.match(cells[0]):
            errors.extend(unfilled(SPEC, header, cells))
            row_text = " ".join(cells[1:])
            found = linked.setdefault(cells[0], set())
            found.update(kind for kind in LINKS if re.search(rf"\b{kind}-\d+", row_text))
            for decision in sorted(set(re.findall(r"\bDES-\d+", row_text)) - decisions):
                errors.append(f"{cells[0]} in {SPEC} names {decision}, which {SPEC} does not define.")

    for req in sorted(defined, key=requirement_order):
        if req not in linked:
            errors.append(f"{req} has no row in {SPEC} (needs DES, AC and TEST).")
            continue
        missing = [kind for kind in LINKS if kind not in linked[req]]
        if missing:
            errors.append(f"{req} in {SPEC} has no {', '.join(missing)}.")
    for req in sorted(set(linked) - defined, key=requirement_order):
        errors.append(f"{req} is not defined in {REQUIREMENTS} but appears in {SPEC}.")
    return len(defined)


def check_threats(target: Path, errors: list[str]) -> int:
    path = target / THREAT_MODEL
    if not path.is_file():
        return 0
    # A threat can have a row in several tables, such as residual risks; one answer is enough.
    threats: dict[str, tuple[bool, bool]] = {}  # ID: (answered, has a placeholder)
    for header, cells in table_rows(path):
        if not THR_ID.match(cells[0]):
            continue
        answers = [
            cell.strip().strip("*_`")
            for name, cell in zip(header, cells)
            if "control" in name or "owner" in name
        ]
        answered = any(not PLACEHOLDER.match(answer) for answer in answers)
        answered = answered or bool(re.search(r"\bCTRL-\d+", " ".join(cells)))
        before = threats.get(cells[0], (False, False))
        threats[cells[0]] = (before[0] or answered, before[1] or any(answers))
    for threat, (answered, placeholder) in threats.items():
        if not answered:
            hint = " (a placeholder such as TBD or [owner] does not count)" if placeholder else ""
            errors.append(f"{threat} has no control and no owner in {THREAT_MODEL}{hint}.")
    not_in_table = line_ids(path, "THR") - set(threats)
    for threat in sorted(not_in_table):
        errors.append(f"{threat} in {THREAT_MODEL} is not in a table, so it was not checked. Give it a table row.")
    if not threats and not not_in_table:
        errors.append(f"{THREAT_MODEL} has no THR-### rows, so nothing in it was checked.")
    return len(threats)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Report traceability gaps in a project's requirements.md, spec.md and "
            "security-threat-model.md. Reads only; exits 1 when gaps are found."
        ),
        epilog="Example: python scripts/trace_check.py C:\\work\\my-app",
    )
    parser.add_argument("target", type=Path, help="existing project directory")
    args = parser.parse_args(argv)

    target = args.target.expanduser().resolve()
    if not target.is_dir():
        parser.error("target must be an existing project directory")

    errors: list[str] = []
    try:
        requirements = check_requirements(target, errors)
        threats = check_threats(target, errors)
    except ValueError as problem:
        parser.error(str(problem))

    if not errors and not (target / REQUIREMENTS).is_file() and not (target / THREAT_MODEL).is_file():
        print(f"Nothing to check: no {REQUIREMENTS} or {THREAT_MODEL} in {target}.")
        return 0
    for error in errors:
        print(f"GAP: {error}")
    summary = f"Checked {requirements} requirements and {threats} threats"
    if errors:
        print(f"{summary}: {len(errors)} gap(s).")
        return 1
    print(f"{summary}: no gaps.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
