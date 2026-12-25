#!/usr/bin/env python3
"""Follow each vulnerability from found to fixed, with a number that stays: AF-VULN-001.

    python scripts/vulnerabilities.py record <project> --scan security-report/report.json      give new findings a number
    python scripts/vulnerabilities.py validate <project> AF-VULN-001 --by "Name"               a person says that it is real
    python scripts/vulnerabilities.py fixed <project> AF-VULN-001 --scan security-report/report.json --commit <sha>
        --test tests/test_users.py::test_name_is_a_parameter --summary "..." --component "User search" --cwe CWE-89
    python scripts/vulnerabilities.py check <project>                                          for CI

The register is .security/vulnerabilities.json. Commit it. An open entry holds no title, file or detail, because everyone can
read it in a public repository. "fixed" writes SECURITY-CHANGELOG.md too. Findings of low severity get no number, and what an
agent found by reading the code (security_scan.py --findings) gets one only when its second check confirmed it.

Nothing is called fixed because a scan no longer finds it: changed code can still be unsafe. "fixed" needs a complete scan of
the current commit without the finding, the commit of the fix, and a regression test. It checks that the test exists, and does
not run it: your own test run does. What an agent found also needs a person or an attack that validated it, and a new review.
From then on, security_scan.py fails when the vulnerability is back.

Exit code 0: done. 1: refused, or check found a problem. 2: a file could not be read, or the scan was incomplete.
"""

from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
from pathlib import Path
from typing import Any

from security_findings import plain, redact, screen
from security_register import REGISTER, BadRegister, assign, read_register
from security_scan import CannotTest, git, load

CHANGELOG = "SECURITY-CHANGELOG.md"
MARK = "<!-- Written by vulnerabilities.py of Agent Factory. Do not change it by hand. -->"
ATTACK = "penetration test"


class Refused(Exception):
    pass


def today() -> str:
    return datetime.date.today().isoformat()


def read_report(path: Path, *needed: str) -> dict[str, Any]:
    try:
        data = load(path.read_text(encoding="utf-8-sig"))
        if not all(isinstance(data[name], list) for name in needed):
            raise ValueError("it is not a report")
    except (OSError, KeyError, TypeError, ValueError) as error:
        raise CannotTest(f"cannot read {path}: {type(error).__name__}: {error}") from None
    return data


def read_scan(path: Path) -> dict[str, Any]:
    data = read_report(path, "problems", "scanners")
    if failed := [scan["tool"] for scan in data["scanners"] if scan["error"]]:
        raise CannotTest(f"the scan was incomplete: {', '.join(failed)} failed")
    return data


def names_of(problems: list[dict[str, Any]]) -> list[tuple[list[str], list[str]]]:
    return [(item["ids"], item["same_code"]) for item in problems]


def write_register(project: Path, entries: list[dict[str, Any]]) -> None:
    path = project / REGISTER
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(entries, indent=2) + "\n", encoding="utf-8", newline="\n")


def find(entries: list[dict[str, Any]], name: str) -> dict[str, Any]:
    entry = next((entry for entry in entries if entry["id"] == name), None)
    if not entry:
        raise Refused(f"{REGISTER} has no {name}")
    return entry


def record(project: Path, scan: Path, pentest: Path | None) -> None:
    entries = read_register(project)
    report = read_scan(scan)
    problems = report["problems"]
    attacks = [item for item in read_report(pentest, "weaknesses")["weaknesses"] if item["exploited"]] if pentest else []

    def add(source: str, severity: str, names: list[str], codes: list[str]) -> dict[str, Any]:
        number = max((int(entry["id"].rpartition("-")[2]) for entry in entries), default=0) + 1
        entry = {"id": f"AF-VULN-{number:03d}", "source": source, "fingerprints": names, "same_code": codes, "severity": severity, "status": "detected", "found": today()}
        entries.append(entry)
        print(f"New: {entry['id']}, {severity}")
        return entry

    def validate(entry: dict[str, Any]) -> None:
        if entry["status"] == "detected":
            entry.update(status="validated", validated=today(), validated_by=ATTACK)

    known = list(entries)
    seen = set()
    of_finding = {}
    for problem, entry in zip(problems, assign(known, names_of(problems))):
        if entry and entry["status"] == "fixed":
            print(f"{entry['id']} is back: {screen(problem['file'])}:{problem['line']}. Fix it, and run \"fixed\" again with the new commit")
        elif entry:
            for name, values in (("fingerprints", problem["ids"]), ("same_code", problem["same_code"])):
                entry[name] = list(dict.fromkeys([*entry[name], *values]))
            entry["severity"] = problem["severity"]
        elif (agent := problem.get("agent")) and (problem["severity"] == "low" or agent["second_check"] != "confirmed"):
            print(f"No number for {problem['id']}, which an agent found: its severity is {problem['severity']}, and its second check says {agent['second_check']}")
        elif problem["severity"] != "low":
            entry = add("review" if agent else "scan", problem["severity"], problem["ids"], problem["same_code"])
        if entry:
            seen.add(entry["id"])
            of_finding.update(dict.fromkeys(problem["ids"], entry))
            if problem["status"] == "Validated":
                validate(entry)
    for attack, entry in zip(attacks, assign(known, [([item["id"]], []) for item in attacks])):
        entry = of_finding.get(attack["scan_id"]) or entry
        if entry and entry["status"] == "fixed":
            print(f"{entry['id']} is back: an attack worked again")
        elif entry or attack["severity"] != "low":
            validate(entry or add("pentest", attack["severity"], [attack["id"]], []))
    looked = {"scan", "review"} if report.get("agent_review") else {"scan"}
    for entry in known:
        if entry["source"] in looked and entry["status"] != "fixed" and entry["id"] not in seen:
            print(f'{entry["id"]} was not found any more. If it was fixed, run "fixed". If the code only changed, it may have a new number above')
    write_register(project, entries)
    print(f"{REGISTER} has {len(entries)} entries")


def validate(project: Path, name: str, by: str) -> None:
    entries = read_register(project)
    entry = find(entries, name)
    if entry["status"] == "fixed" or not by.strip():
        raise Refused("it is fixed already" if by.strip() else "--by must name the person")
    entry.update(status="validated", validated=today(), validated_by=redact(by.strip(), []))
    write_register(project, entries)
    print(f"{name} is validated")


def has_test(project: Path, test: str) -> bool:
    """True when the file is in the project and holds the name of the test."""
    file, _, name = test.partition("::")
    path = (project / file).resolve()
    if not name.strip() or not path.is_relative_to(project) or not path.is_file():
        return False
    return bool(re.search(rf"(?<!\w){re.escape(name)}(?!\w)", path.read_text(encoding="utf-8", errors="replace")))


def commit_of(project: Path, name: str) -> str:
    """The full SHA of a commit that the current one holds."""
    try:
        commit = git(project, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{name}^{{commit}}").decode().strip()
        git(project, "merge-base", "--is-ancestor", commit, "HEAD")
    except CannotTest:
        raise Refused(f"{name} is not a commit of the current branch") from None
    return commit


def check_retest(project: Path, entry: dict[str, Any], options: argparse.Namespace) -> None:
    """Refuse unless a new scan or attack no longer finds it."""
    if entry["source"] == "pentest":
        if not options.pentest or not options.category:
            raise Refused("a penetration test found it, so --pentest and --category are needed")
        data = read_report(options.pentest, "weaknesses", "categories")
        if {"name": options.category, "status": "tested"} not in data["categories"]:
            raise Refused(f"the penetration test did not completely test {options.category!r}")
        if any(item["exploited"] and item["id"] in entry["fingerprints"] for item in data["weaknesses"]):
            raise Refused("the attack still works")
        return
    if not options.scan:
        raise Refused("a scan found it, so --scan is needed")
    data = read_scan(options.scan)
    if data.get("commit") != git(project, "rev-parse", "HEAD").decode().strip():
        raise Refused("the scan is not of the current commit. Scan again")
    if data.get("changed", True):
        raise Refused("the scan had changes that were not committed. Commit them, and scan again")
    if entry["source"] == "review":
        review = data.get("agent_review")
        if "validated" not in entry:
            raise Refused('an agent found it, and nobody has confirmed that it was real. A person runs "validate" first')
        if not review:
            raise Refused("an agent found it, so the scan needs --findings from a new review. This one has no review")
        if review["commit"] != data["commit"]:
            raise Refused("the review is of another commit. Have the agent review the code again")
        if not review["read"]:
            raise Refused("the review does not say what was read, so it may have read nothing")
        if review["refused"]:
            raise Refused("some findings of the review were refused, and this one can be among them. Correct them, and scan again")
    # As if it were open, so that a renamed file does not count as fixed.
    for problem, same in zip(data["problems"], assign([{**entry, "status": "detected"}], names_of(data["problems"]))):
        if same:
            raise Refused(f"it is still found in {problem['file']}:{problem['line']}")


def fixed(project: Path, options: argparse.Namespace) -> None:
    entries = read_register(project)
    entry = find(entries, options.id)
    check_retest(project, entry, options)
    if options.cwe and not re.fullmatch(r"CWE-\d+", options.cwe) or options.cve and not re.fullmatch(r"CVE-\d{4}-\d+", options.cve):
        raise Refused("--cwe must look like CWE-89, and --cve like CVE-2027-12345")
    if not options.summary.strip() or not options.component.strip():
        raise Refused("--summary and --component must say something")
    if options.test == "scan":
        if not options.cve or entry["source"] != "scan":
            raise Refused("only a vulnerable package, which has a --cve, is tested by the next scan. Name a test")
    elif not has_test(project, options.test):
        raise Refused(f"there is no test {options.test}. Write it as path/to/file::name")
    changelog_may_be_written(project)
    entry.update(
        status="fixed", fixed=today(), summary=redact(options.summary.strip(), []), component=redact(options.component.strip(), []), cwe=options.cwe, cve=options.cve,
        commit=commit_of(project, options.commit), test=options.test,
    )  # fmt: skip
    write_register(project, entries)
    write_changelog(project, entries)
    print(f"{options.id} is fixed. Commit {REGISTER} and {CHANGELOG}")


def as_changelog(entries: list[dict[str, Any]]) -> str:
    lines = [MARK, "", "# Security changelog", "", "Vulnerabilities that were fixed, the newest first."]
    done = [entry for entry in entries if entry["status"] == "fixed"]
    for entry in sorted(done, key=lambda entry: (entry["fixed"], int(entry["id"].rpartition("-")[2])), reverse=True):
        rows = [
            ("Fixed", f"{entry['fixed']}, in commit {plain(entry['commit'][:12])}"), ("Severity", entry["severity"]), ("Component", plain(entry["component"])),
            ("Weakness", plain(" ".join(filter(None, (entry["cwe"], entry["cve"]))))),
            ("Regression test", "each security scan" if entry["test"] == "scan" else plain(entry["test"])),
        ]  # fmt: skip
        lines += ["", f"## {entry['id']}: {plain(entry['summary'])}", "", *(f"- **{name}:** {value}" for name, value in rows if value)]
    return "\n".join(lines) + "\n"


def changelog_may_be_written(project: Path) -> None:
    path = project / CHANGELOG
    if path.is_file() and not path.read_text(encoding="utf-8", errors="replace").startswith(MARK):
        raise Refused(f"{CHANGELOG} was not written by this script, so it is not replaced. Rename it first")


def write_changelog(project: Path, entries: list[dict[str, Any]]) -> None:
    changelog_may_be_written(project)
    (project / CHANGELOG).write_text(as_changelog(entries), encoding="utf-8", newline="\n")


def check(project: Path) -> None:
    entries = read_register(project)
    done = [entry for entry in entries if entry["status"] == "fixed"]
    wrong = [f"{entry['id']} is fixed, but its regression test {entry['test']} is gone" for entry in done if entry["test"] != "scan" and not has_test(project, entry["test"])]
    path = project / CHANGELOG
    if done and (not path.is_file() or path.read_text(encoding="utf-8") != as_changelog(entries)):
        wrong.append(f'{CHANGELOG} does not match {REGISTER}. Run "changelog"')
    if wrong:
        raise Refused(". ".join(wrong))
    print(f"{len(entries) - len(done)} open, {len(done)} fixed. Every fixed one has its regression test")


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    parts = {name: commands.add_parser(name, help=words) for name, words in (
        ("record", "give new findings a number"), ("validate", "a person says that it is real"), ("fixed", "close one that was fixed"),
        ("check", "check the regression tests and the changelog"), ("changelog", f"write {CHANGELOG} again"),
    )}  # fmt: skip
    for name, part in parts.items():
        part.add_argument("project", type=Path)
        if name in ("validate", "fixed"):
            part.add_argument("id", help="such as AF-VULN-001")
        if name in ("record", "fixed"):
            part.add_argument("--scan", type=Path, required=name == "record", help="report.json of security_scan.py")
            part.add_argument("--pentest", type=Path, help="report.json of pentest.py")
    parts["validate"].add_argument("--by", required=True, help="the person")
    for option, words in (("--commit", "the commit with the fix"), ("--test", 'the regression test, as path::name, or "scan" for a vulnerable package'), ("--summary", "what was wrong, for the changelog"), ("--component", "the affected part")):
        parts["fixed"].add_argument(option, required=True, help=words)
    for option, words in (("--cwe", "such as CWE-89"), ("--cve", "such as CVE-2027-12345"), ("--category", "of the penetration test, such as Injection")):
        parts["fixed"].add_argument(option, default="", help=words)
    options = parser.parse_args(arguments)
    project = options.project.resolve()
    try:
        if options.command == "record":
            record(project, options.scan, options.pentest)
        elif options.command == "validate":
            validate(project, options.id, options.by)
        elif options.command == "fixed":
            fixed(project, options)
        elif options.command == "check":
            check(project)
        else:
            write_changelog(project, read_register(project))
            print(f"Wrote {CHANGELOG}")
    except Refused as error:
        print(f"REFUSED: {screen(error)}" if options.command != "check" else f"FAIL: {screen(error)}")
        return 1
    except (BadRegister, CannotTest, OSError, KeyError, TypeError, AttributeError) as error:
        print(f"COULD NOT READ: {screen(error)}")
        return 2
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        getattr(stream, "reconfigure")(errors="replace")
    sys.exit(main())
