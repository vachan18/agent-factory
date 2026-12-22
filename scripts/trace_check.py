#!/usr/bin/env python3
"""Report traceability gaps in a project's requirements, specification and threat model.

Checks the documents adopt.py creates at the project root:
- every REQ-### and NFR-### in requirements.md has a row in spec.md naming a DES, an AC and a TEST;
- every REQ-### and NFR-### in spec.md's tables is defined in requirements.md;
- no requirement row in either file still holds template text in brackets, such as
  "[observable behavior]"; every REQ-### has requirement text and every NFR-### has a target.
  A placeholder such as "TBD" on its own is not a target;
- every THR-### in security-threat-model.md has a control or an owner. A placeholder such as
  "[owner]" or "TBD" on its own does not count.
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


def table_rows(path: Path) -> list[tuple[list[str], list[str]]]:
    """Return (header, cells) for every body row of every Markdown table outside code blocks."""
    rows: list[tuple[list[str], list[str]]] = []
    header: list[str] = []
    in_code = False
    previous_was_table = False
    for line in path.read_text(encoding="utf-8").splitlines():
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
        rows.append((header, cells))
    return rows


def requirement_order(identifier: str) -> tuple[bool, int]:
    """Sort REQ-### before NFR-###, each by number."""
    prefix, number = identifier.split("-")
    return prefix != "REQ", int(number)


def check_requirements(target: Path, errors: list[str]) -> int:
    requirements_path = target / REQUIREMENTS
    spec_path = target / SPEC
    if not requirements_path.is_file():
        return 0

    requirement_rows = [(header, cells) for header, cells in table_rows(requirements_path) if REQ_ID.match(cells[0])]
    defined = {cells[0] for _, cells in requirement_rows}
    for header, cells in requirement_rows:
        errors.extend(unfilled(REQUIREMENTS, header, cells))
    if not spec_path.is_file():
        if defined:
            errors.append(f"{SPEC} not found, so {len(defined)} requirement(s) have no design, acceptance or test links.")
        return len(defined)

    linked: dict[str, set[str]] = {}
    for header, cells in table_rows(spec_path):
        if REQ_ID.match(cells[0]):
            errors.extend(unfilled(SPEC, header, cells))
            row_text = " ".join(cells[1:])
            found = linked.setdefault(cells[0], set())
            found.update(kind for kind in LINKS if re.search(rf"\b{kind}-\d+", row_text))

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
    count = 0
    for header, cells in table_rows(path):
        if not THR_ID.match(cells[0]):
            continue
        count += 1
        answers = [
            cell.strip().strip("*_`")
            for name, cell in zip(header, cells)
            if "control" in name or "owner" in name
        ]
        answered = any(not PLACEHOLDER.match(answer) for answer in answers)
        if not (answered or re.search(r"\bCTRL-\d+", " ".join(cells))):
            hint = " (a placeholder such as TBD or [owner] does not count)" if any(answers) else ""
            errors.append(f"{cells[0]} has no control and no owner in {THREAT_MODEL}{hint}.")
    return count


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
    requirements = check_requirements(target, errors)
    threats = check_threats(target, errors)

    if not (target / REQUIREMENTS).is_file() and not (target / THREAT_MODEL).is_file():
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
