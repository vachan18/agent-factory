"""The register of vulnerabilities in .security/vulnerabilities.json. See vulnerabilities.py for the commands.

An open entry says only that something was found and how serious it is, because the file is public in a public repository.
What it is and how it was fixed are added when it is fixed.
"""

from __future__ import annotations

import datetime
import json
import re
from pathlib import Path
from typing import Any

from security_findings import SEVERITIES

REGISTER = ".security/vulnerabilities.json"
OPEN = {"id", "source", "fingerprints", "same_code", "severity", "status", "found"}
VALIDATED_BY = {"validated", "validated_by"}
FIXED = {"fixed", "summary", "component", "cwe", "cve", "commit", "test"}
MAY_BE_EMPTY = {"cwe", "cve"}
DATES = ("found", "validated", "fixed")


class BadRegister(Exception):
    """The register cannot be used. It is never read in part: a vulnerability would then be missing without a word."""


def problem_with(entry: Any) -> str:
    if not isinstance(entry, dict):
        return "it is not an entry"
    status = entry.get("status")
    if status not in ("detected", "validated", "fixed"):
        return "its status must be detected, validated or fixed"
    needed = OPEN | (FIXED if status == "fixed" else VALIDATED_BY if status == "validated" else set())
    if missing := sorted(needed - entry.keys()):
        return f"it has no {', '.join(missing)}"
    if unknown := sorted(entry.keys() - needed - (VALIDATED_BY if status == "fixed" else set())):
        return f"it has {', '.join(unknown)}, which does not belong in an entry that is {status}"
    for name, value in entry.items():
        if name in ("fingerprints", "same_code"):
            if not isinstance(value, list) or not all(isinstance(item, str) and item for item in value) or (name == "fingerprints" and not value):
                return f"{name} must be a list of texts"
        elif not isinstance(value, str) or (not value.strip() and name not in MAY_BE_EMPTY):
            return f"{name} must be a text"
    if not re.fullmatch(r"AF-VULN-\d{3,}", entry["id"]):
        return "its ID must look like AF-VULN-001"
    if entry["severity"] not in SEVERITIES or entry["source"] not in ("scan", "pentest", "review"):
        return "its severity or its source is unknown"
    for name in DATES:
        try:
            datetime.date.fromisoformat(entry.get(name, "2000-01-01"))
        except ValueError:
            return f"{name} is not a date such as 2027-01-31"
    return ""


def parse(text: str) -> list[dict[str, Any]]:
    try:
        entries = json.loads(text)
    except (RecursionError, ValueError) as error:
        raise BadRegister(f"{REGISTER} is not valid JSON: {error}") from None
    if not isinstance(entries, list):
        raise BadRegister(f"{REGISTER} must hold a list")
    seen = set()
    for number, entry in enumerate(entries, 1):
        if wrong := problem_with(entry):
            raise BadRegister(f"Entry {number} in {REGISTER} cannot be used: {wrong}")
        if entry["id"] in seen:
            raise BadRegister(f"{REGISTER} has {entry['id']} twice. Two branches took the same number: give one of them the next free one")
        seen.add(entry["id"])
    return entries


def read_register(project: Path) -> list[dict[str, Any]]:
    path = project / REGISTER
    return parse(path.read_text(encoding="utf-8-sig")) if path.is_file() else []


def assign(entries: list[dict[str, Any]], found: list[tuple[list[str], list[str]]]) -> list[dict[str, Any] | None]:
    """The entry of each finding, which is given by its fingerprints and the hashes of its code without the file name."""
    by_print = {name: entry for entry in entries for name in entry["fingerprints"]}
    result = [next((by_print[name] for name in names if name in by_print), None) for names, _ in found]
    # An open one whose place is gone, with the same code in another file: the file was renamed.
    used = {entry["id"] for entry in result if entry}
    moved = {code: entry for entry in entries if entry["id"] not in used and entry["status"] != "fixed" for code in entry["same_code"]}
    for index, (_, codes) in enumerate(found):
        if not result[index]:
            entry = next((moved[code] for code in codes if code in moved), None)
            if entry:
                result[index] = entry
                moved = {code: other for code, other in moved.items() if other is not entry}
    return result
