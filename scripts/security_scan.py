#!/usr/bin/env python3
"""Look for vulnerabilities in a project with established scanners, and write one report.

Semgrep and Bandit read the code, Gitleaks looks for secrets, and Trivy looks for vulnerable dependencies and unsafe
infrastructure files. Semgrep's rules for agents cover hooks, MCP servers and model calls. The findings are brought into
one format, duplicates become one, and each finding gets a CWE, an OWASP category, a severity, its evidence and a fix.
The report is also written as SARIF, for GitHub's Security tab.

    python scripts/security_scan.py <project>                  every serious finding fails
    python scripts/security_scan.py <project> --base <commit>  only serious findings that are new since that commit fail

The scanners must be installed. They download rules and vulnerability data, and send none of your code. They work on a
temporary copy of the files that Git does not ignore, so the project is not changed. A finding stops counting only when a
person accepts it in .security/accepted.json. What an agent found by reading the code can be added with --findings, and never
changes the result. With --base, that file, the register of vulnerabilities.py and the settings of
the scanners come from the base, so a change cannot approve itself. A vulnerability that the register calls fixed fails at any
severity when it is back.

Exit code 0: nothing that blocks. 1: a new finding that is high or critical, or one that was fixed before. 2: it could not be tested.
A clean report does not prove that the code is secure. Scanners miss logic errors and missing access checks.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shutil
import signal
import site
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from boundary_check import KEPT_VARIABLES
from sarif import as_sarif
from security_findings import CODE_REVIEW, SEVERITIES, UNSAFE, VALIDATED, Finding, Problem, Unreadable, identify, merge, owasp_of, plain, read, redact, screen
from security_register import REGISTER, BadRegister, assign, read_register

TIME_LIMIT = 600
MAX_DAYS = 366
SOON = 14  # days
ACCEPTED = ".security/accepted.json"
WORKFLOWS = ".github/workflows/"
VERDICTS = ("likely real", "likely false alarm", "unclear")
SECOND_CHECKS = ("confirmed", "unclear", "not checked")
# One name for all findings of an agent, so that their IDs come from the file and the code only.
AGENT, AGENT_RULE = "Agent", "security-code-review"
NOT_APPLICABLE, NOT_KNOWN = "Not applicable", "Not known"
TOOLS = {"Semgrep": "SAST, AI security, IaC", "Bandit": "SAST for Python", "Gitleaks": "Secrets", "Trivy": "SCA, IaC"}
# Needed to reach the internet from some networks.
NETWORK_VARIABLES = {"HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "ALL_PROXY", "REQUESTS_CA_BUNDLE"}
# Files that switch checks off. The ones of Trivy and Bandit are never used: accepted.json takes their place. The others
# also hold a project's own rules and the folders to skip, so they are used, but as they are in the base.
NOT_USED = {".trivyignore", ".trivyignore.yaml", "trivy.yaml", ".bandit"}
FROM_BASE = {".semgrepignore", ".gitleaks.toml", ".gitleaksignore"}
# Trivy has no option to ignore these comments.
SILENCES_TRIVY = re.compile(rb"(trivy|tfsec):ignore", re.IGNORECASE)


class CannotTest(Exception):
    pass


@dataclass
class Scan:
    """What one scanner did, for each copy of the project."""

    tool: str
    version: str = ""
    seconds: float = 0
    error: str = ""
    notes: list[str] = field(default_factory=list)
    findings: list[list[Finding]] = field(default_factory=list)


def program(name: str) -> list[str] | None:
    """The command that starts a program. Windows looks in the current folder first, which can be the scanned project."""
    found = shutil.which(name)
    return [found] if found and Path(found).resolve().parent != Path.cwd().resolve() else None


def git(project: Path, *arguments: str, env: dict[str, str] | None = None) -> bytes:
    command = program("git")
    if not command:
        raise CannotTest("Git is not installed")
    result = subprocess.run([*command, "-c", "core.fsmonitor=false", *arguments], cwd=project, env=env, stdin=subprocess.DEVNULL, capture_output=True, check=False)
    if result.returncode:
        raise CannotTest(f"Git: {result.stderr.decode('utf-8', 'replace').strip()}")
    return result.stdout


def load(text: str) -> Any:
    try:
        return json.loads(text)
    except RecursionError:
        raise ValueError("too deeply nested") from None


def copy_files(project: Path, copy: Path) -> None:
    """Copy the files as they are now: the ones in Git, and new ones that Git does not ignore."""
    names = git(project, "ls-files", "-z", "--cached", "--others", "--exclude-standard").split(b"\0")
    for name in filter(None, set(names)):
        source, target = project / os.fsdecode(name), copy / os.fsdecode(name)
        if source.is_file() and not source.is_symlink():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)


def copy_commit(project: Path, commit: str, copy: Path, work: Path) -> None:
    """Copy the files of a commit. It uses an index of its own, so the repository is not changed."""
    env = {**os.environ, "GIT_INDEX_FILE": str(work / "index")}
    prefix = git(project, "rev-parse", "--show-prefix").decode().strip()
    git(project, "read-tree", f"{commit}:{prefix}", env=env)
    top = Path(git(project, "rev-parse", "--show-toplevel").decode().strip())
    git(top, "checkout-index", "--all", "--quiet", f"--prefix={copy.as_posix()}/", env=env)
    for path in copy.rglob("*"):
        if path.is_symlink():
            path.unlink()


def files_in(copy: Path) -> dict[str, Path]:
    return {path.relative_to(copy).as_posix(): path for path in sorted(copy.rglob("*")) if path.is_file()}


def prepare(head: Path, base: Path | None) -> list[str]:
    """Make the scanners see everything in both copies. Returns the changes that a person must look at."""
    warnings = []
    new, old = files_in(head), files_in(base) if base else {}
    if base:
        for name in sorted(new.keys() | old.keys()):
            watched = name in (ACCEPTED, REGISTER) or name.startswith(WORKFLOWS) or name.rpartition("/")[2] in FROM_BASE
            if not watched or (name in new and name in old and new[name].read_bytes() == old[name].read_bytes()):
                continue
            use = "It runs in CI." if name.startswith(WORKFLOWS) else "It has no effect on this scan, and counts once it is in the base."
            warnings.append(f"This change also changes {name}. {use} Let an owner check it.")
            if name.rpartition("/")[2] in FROM_BASE:
                if name in new:
                    new.pop(name).unlink()
                if name in old:
                    (head / name).parent.mkdir(parents=True, exist_ok=True)
                    new[name] = Path(shutil.copyfile(old[name], head / name))
    for path in (*new.values(), *old.values()):
        if path.name in NOT_USED:
            path.unlink()
        elif SILENCES_TRIVY.search(data := path.read_bytes()):
            path.write_bytes(SILENCES_TRIVY.sub(rb"\1_ignore", data))
    return warnings


def scanner_command(tool: str, folder: str, output: str, first: bool) -> list[str]:
    if tool == "Semgrep":
        rules = ("--config", "p/default", "--config", "p/ai-best-practices")
        return ["scan", *rules, "--metrics=off", "--disable-version-check", "--disable-nosem", "--no-git-ignore", "--json", "--output", output, folder]
    if tool == "Bandit":
        return ["-r", "-q", "-f", "json", "--ignore-nosec", "--exit-zero", "-o", output, folder]
    if tool == "Gitleaks":
        report = ("--report-format", "json", "--report-path", output)
        return ["dir", "--redact", "--no-banner", "--ignore-gitleaks-allow", "--exit-code", "0", *report, folder]
    cache = os.environ.get("TRIVY_CACHE_DIR") or str(Path.home() / ".cache" / "trivy")
    options = ["--disable-telemetry", "--skip-version-check", "--offline-scan", "--skip-check-update", "--quiet", "--cache-dir", cache]
    if tool == "SBOM":  # without --scanners it needs no vulnerability data
        return ["fs", "--format", "cyclonedx", *options, "-o", output, folder]
    # Both copies are compared with the same vulnerability data.
    return ["fs", "--scanners", "vuln,misconfig", *options, *([] if first else ["--skip-db-update"]), "--format", "json", "-o", output, folder]


def scanner_env(command: list[str], home: Path) -> dict[str, str]:
    """No tokens, no settings of the user, and no options from variables such as TRIVY_SEVERITY."""
    env = {name: value for name, value in os.environ.items() if name.upper() in KEPT_VARIABLES | NETWORK_VARIABLES}
    # Semgrep starts a second program from its own folder.
    env["PATH"] = os.pathsep.join([str(Path(command[0]).parent), env.get("PATH", "")])
    env.update(HOME=str(home), USERPROFILE=str(home), PYTHONUTF8="1", PYTHONUSERBASE=site.getuserbase(), NoDefaultCurrentDirectoryInExePath="1")
    # The folder of this scan, so that what they leave is deleted too. On Windows, Semgrep fails when this path is long.
    temp = str(home.parents[2])
    env.update(TMP=temp, TEMP=temp, TMPDIR=temp)
    return env


def run_limited(command: list[str], work: Path, env: dict[str, str]) -> tuple[int | None, str]:
    """Run a program and return its exit code and its output. None: it took too long, and was stopped with its children."""
    log = work / "log.txt"
    own_group: dict[str, Any] = {} if os.name == "nt" else {"start_new_session": True}
    # To a file: children of a stopped program could keep a pipe open.
    with log.open("wb") as file:
        process = subprocess.Popen(command, cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=file, stderr=subprocess.STDOUT, **own_group)
        try:
            code: int | None = process.wait(TIME_LIMIT)
        except BaseException as error:
            if sys.platform == "win32":
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True, check=False)
            else:
                os.killpg(process.pid, signal.SIGKILL)
            process.wait()
            if not isinstance(error, subprocess.TimeoutExpired):
                raise
            code = None
    return code, log.read_text(encoding="utf-8", errors="replace")


def run_scanner(tool: str, command: list[str], folder: Path, work: Path, first: bool) -> tuple[Any, list[str]]:
    """The output of a scanner for a folder, and what it could not read."""
    work.mkdir(parents=True)
    (work / "home").mkdir()
    env, output = scanner_env(command, work / "home"), work / "output.json"
    code, log = run_limited([*command, *scanner_command(tool, folder.as_posix(), output.as_posix(), first)], work, env)
    said = " ".join(log.split())[-300:]
    if code is None:
        raise CannotTest(f"did not finish in {TIME_LIMIT} seconds")
    if code:
        raise CannotTest(f"ended with code {code}: {said}")
    if not output.is_file():
        raise CannotTest(f"wrote no output: {said}")
    try:
        data = load(output.read_text(encoding="utf-8"))
    except ValueError as error:
        raise CannotTest(f"cannot read its output: {error}") from None
    notes = []
    for entry in (data.get("errors") or []) if isinstance(data, dict) else []:
        name = str(entry.get("filename") or entry.get("path") or "").replace("\\", "/").removeprefix(f"{folder.as_posix()}/")
        words = " ".join(str(entry.get("reason") or entry.get("message") or entry.get("type")).split())[:300]
        if entry.get("level") == "error":
            raise CannotTest(f"reported an error: {words}")
        notes.append(f"{tool} could not read all of {name or 'a file'}: {words}")
    return data, notes


def version_of(tool: str, command: list[str], data: Any, work: Path) -> str:
    if tool == "Semgrep":
        return str(data.get("version", ""))
    if tool == "Trivy":
        return str(data.get("Trivy", {}).get("Version", ""))
    _, said = run_limited([*command, "--version" if tool == "Bandit" else "version"], work, scanner_env(command, work / "home"))
    found = re.search(r"\d+\.\d+\.\d+", said)
    return found[0] if found else ""


def scan_all_copies(tool: str, copies: list[Path], work: Path) -> Scan:
    """Run one scanner on each copy, one after the other: two of the same slow each other down."""
    scan, start = Scan(tool), time.monotonic()
    command = program(tool.lower())
    if not command:
        scan.error = "not installed"
        return scan
    try:
        for number, copy in enumerate(copies):
            data, notes = run_scanner(tool, command, copy, work / f"{tool}-{number}", first=number == 0)
            scan.findings.append(read(tool, data, copy.as_posix()))
            scan.notes = notes  # the ones of the last copy, which is the project as it is now
        scan.version = version_of(tool, command, data, work / f"{tool}-0")
    except (CannotTest, OSError) as error:
        scan.error = str(error)
    except Unreadable as error:
        scan.error = f"cannot read its output: {error}"
    scan.seconds = round(time.monotonic() - start, 1)
    return scan


def make_sbom(name: str, copy: Path, work: Path) -> tuple[dict[str, Any], list[str]]:
    """The packages of the project in CycloneDX, and what to know about it."""
    command = program("trivy")
    if not command:
        raise CannotTest("Trivy is not installed")
    data, _ = run_scanner("SBOM", command, copy, work / "scans" / "SBOM", first=False)
    try:
        if data["bomFormat"] != "CycloneDX":
            raise ValueError("not CycloneDX")
        data["metadata"]["component"]["name"] = name  # it was the path of the copy
        packages = [item for item in data.get("components") or [] if item.get("purl")]
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise CannotTest(f"cannot read its output: {type(error).__name__}: {error}") from None
    if work.name in json.dumps(data):
        raise CannotTest("it names the temporary folder of this scan")
    return data, [] if packages else ["The SBOM holds no packages. Trivy finds them in a lock file, or with exact versions such as package==1.2.3."]


def read_accepted(copy: Path) -> tuple[dict[str, dict[str, str]], list[str]]:
    """The findings that a person accepted, by ID, and what a person should know about the entries."""
    path = copy / ACCEPTED
    if not path.is_file():
        return {}, []
    try:
        entries = load(path.read_text(encoding="utf-8-sig"))
    except ValueError as error:
        raise CannotTest(f"{ACCEPTED} is not valid JSON: {error}") from None
    if not isinstance(entries, list):
        raise CannotTest(f"{ACCEPTED} must hold a list")
    accepted: dict[str, dict[str, str]] = {}
    problems = []
    today = datetime.date.today()
    for number, entry in enumerate(entries, 1):
        wrong = ""
        if not isinstance(entry, dict):
            wrong = "it is not an entry"
        elif empty := [name for name in ("id", "reason", "accepted_by", "until") if not isinstance(entry.get(name), str) or not entry[name].strip()]:
            wrong = f"it has no {', '.join(empty)}"
        else:
            try:
                until = datetime.date.fromisoformat(entry["until"])
            except ValueError:
                wrong = "its end is not a date such as 2027-01-31"
            else:
                wrong = "it has expired" if until < today else f"it ends more than one year from now ({until})" if until > today + datetime.timedelta(MAX_DAYS) else ""
        if wrong:
            problems.append(f"Entry {number} in {ACCEPTED} does not count: {wrong}.")
        else:
            if until <= today + datetime.timedelta(SOON):
                problems.append(f"Entry {number} in {ACCEPTED} ends soon, on {until}. After that, its finding counts again.")
            accepted[entry["id"].strip()] = {name: str(redact(entry[name], [])) for name in ("reason", "accepted_by", "until")}
    return accepted, problems


def compare(problems: list[Problem], base: list[Finding]) -> None:
    """Mark the problems that the base has too. One new finding in a problem makes it new."""
    old = {item.id for item in base}
    now = {name for problem in problems for name in problem.ids}
    gone = {item.same_code: item.file for item in base if item.id not in now}
    for problem in problems:
        problem.new = not old.issuperset(problem.ids)
        if problem.new:
            problem.moved_from = next((gone[item.same_code] for item in problem.findings if gone.get(item.same_code, item.file) != item.file), "")


def places_of(steps: Any, files: dict[str, Path]) -> list[str]:
    """The places that an agent names as evidence. Refuses code that is not there."""
    places = []
    for item in steps:
        name, line, code = item["file"], item["line"], " ".join(item["code"].split())
        lines = files[name].read_text(encoding="utf-8", errors="replace").split("\n") if name in files else []
        if type(line) is not int or not 0 < line <= len(lines) or not code or code not in " ".join(lines[line - 1].split()):
            raise ValueError(f"this code is not at {name}:{line}")
        places.append(f"{name}:{line}")
    return places


def why_refused(error: Exception) -> str:
    return f"{error} is missing" if isinstance(error, KeyError) else str(error)


def add_review(path: Path, problems: list[Problem], copy: Path) -> list[str]:
    """Add what an agent thinks of the findings. Returns the suggestions that were refused, with the reason."""
    try:
        answers = load(path.read_text(encoding="utf-8-sig"))
        if not isinstance(answers, list):
            raise ValueError("it is not a list")
    except (OSError, ValueError) as error:
        return [f"The review was not used: {error}"]
    refused = []
    files = files_in(copy)
    for number, answer in enumerate(answers, 1):
        try:
            problem = next((problem for problem in problems if answer["id"] in problem.ids), None)
            if not problem:
                raise ValueError("no finding has this ID")
            if answer["verdict"] not in VERDICTS:
                raise ValueError(f"the verdict must be one of: {', '.join(VERDICTS)}")
            if not isinstance(answer["reason"], str) or not answer["reason"].strip():
                raise ValueError("it gives no reason")
            if not answer["evidence"]:
                raise ValueError("it gives no evidence")
            component = answer.get("component")
            if component is not None and (not isinstance(component, str) or not component.strip()):
                raise ValueError("the component must be a name")
            places = places_of(answer["evidence"], files)
        except (AttributeError, KeyError, TypeError, ValueError) as error:
            refused.append(f"Suggestion {number} of the review was refused: {why_refused(error)}.")
        else:
            problem.review = {"verdict": answer["verdict"], "reason": redact(answer["reason"], []), "evidence": places, "component": redact(component or "", [])}
    return refused


def read_finding(answer: Any, files: dict[str, Path]) -> Problem:
    """A problem that an agent found. The last step of its path is the place that the report names."""
    texts = {name: answer[name] for name in ("title", "attacker", "missing_check", "impact", "fix")}
    texts["component"] = answer.get("component", "-")
    if empty := [name for name, value in texts.items() if not isinstance(value, str) or not value.strip()]:
        raise ValueError(f"it has no text for {', '.join(empty)}")
    for name, allowed in (("severity", SEVERITIES), ("confidence", ("high", "medium", "low")), ("second_check", SECOND_CHECKS)):
        if answer[name] not in allowed:
            raise ValueError(f"{name} must be one of: {', '.join(allowed)}")
    if not re.fullmatch(r"CWE-\d+", answer["cwe"]):
        raise ValueError("cwe must look like CWE-862")
    places = places_of(answer["path"], files)
    if not places:
        raise ValueError("it gives no path")
    file, line = answer["path"][-1]["file"], answer["path"][-1]["line"]
    item = Finding(
        AGENT, AGENT_RULE, CODE_REVIEW, texts["title"], answer["severity"], file, line, line, cwe=[answer["cwe"]], owasp=owasp_of([answer["cwe"]]),
        fix=texts["fix"], confidence=answer["confidence"], resource=answer.get("component", ""),
    )  # fmt: skip
    about = {name: redact(texts[name], []) for name in ("attacker", "missing_check", "impact")}
    return Problem([item], agent={**about, "confidence": answer["confidence"], "second_check": answer["second_check"], "path": places})


def add_findings(path: Path, problems: list[Problem], scanned: list[Finding], copy: Path) -> tuple[list[Problem], dict[str, Any] | None, list[str]]:
    """What an agent found by reading the code, what it says it read, and what was refused, with the reason."""
    try:
        data = load(path.read_text(encoding="utf-8-sig"))
        commit, parts, answers = data["commit"], data["read"], data["findings"]
        if not isinstance(commit, str) or not isinstance(parts, list) or not all(isinstance(part, str) for part in parts) or not isinstance(answers, list):
            raise ValueError("commit must be a text, read a list of texts, and findings a list")
    except (KeyError, OSError, TypeError, ValueError) as error:
        return [], None, [f"The findings of the agent were not used: {why_refused(error)}"]
    refused: list[str] = []
    found: list[Problem] = []
    files = files_in(copy)
    for number, answer in enumerate(answers, 1):
        try:
            problem = read_finding(answer, files)
            first = problem.first
            if same := next((other for other in problems if other.fits(first)), None):
                raise ValueError(f"a scanner reports it too, as {same.first.id}. Use --review to say what you think of that one")
            if any((other.first.file, other.first.line) == (first.file, first.line) for other in found):
                raise ValueError(f"another finding has the same place, {first.file}:{first.line}. Make one of them, or end the path at another line")
        except (AttributeError, KeyError, TypeError, ValueError) as error:
            refused.append(f"Finding {number} of the agent was refused: {why_refused(error)}.")
        else:
            found.append(problem)
    # Together with the ones of the scanners, which know the lines that hold a secret.
    identify([*scanned, *(problem.first for problem in found)], copy)
    found.sort(key=lambda problem: (SEVERITIES.index(problem.severity), problem.first.file, problem.first.line))
    return found, {"commit": redact(commit, []), "read": [screen(redact(part, [])) for part in parts if part.strip()], "refused": len(refused)}, refused


def add_attacks(path: Path, problems: list[Problem]) -> list[str]:
    """Add what a penetration test did with the findings. Returns warnings. An attack that failed closes nothing."""
    try:
        data = load(path.read_text(encoding="utf-8-sig"))
        attacks = {text.split(":")[0]: "held" for text in data["scan"]["held"]}
        attacks.update({item["scan_id"]: "exploited" for item in data["weaknesses"] if item["exploited"] and item["scan_id"]})
    except (AttributeError, KeyError, OSError, TypeError, ValueError) as error:
        return [f"The penetration test report was not used: {type(error).__name__}: {error}"]
    for problem in problems:
        found = {attacks.pop(name, "") for name in problem.ids}
        problem.attack = "exploited" if "exploited" in found else "held" if "held" in found else ""
    return [f"The penetration test names finding {name}, which is not in this scan." for name in attacks]


def fenced(code: str) -> list[str]:
    """Code in a block whose fence is longer than any in the code."""
    code = UNSAFE.sub("\N{REPLACEMENT CHARACTER}", code)
    fence = "`" * max(3, 1 + max(map(len, re.findall(r"`+", code)), default=0))
    return ["", fence, code, fence, ""]


def link(address: str) -> str:
    return f"<{address}>" if re.fullmatch(r"https://[\w./%#?=&~:+,-]+", address) else plain(address)


def place(item: Finding) -> str:
    return f"{item.file}:{item.line}" if item.line else item.file


def as_data(problem: Problem) -> dict[str, Any]:
    first = problem.first
    return {
        "id": first.id, "number": problem.entry["id"] if problem.entry else "", "ids": problem.ids, "same_code": problem.same_code, "kind": first.kind, "severity": problem.severity, "title": first.title, "file": first.file, "line": first.line, "end": first.end,
        "cwe": problem.cwe, "owasp": problem.owasp, "cve": first.cve, "cvss": first.cvss, "package": first.package, "installed": first.installed, "fixed": first.fixed,
        "tools": problem.tools, "rules": [f"{item.tool}: {item.rule}" for item in problem.findings], "validation": problem.validation, "place": first.place,
        "code": first.code, "fix": problem.fix, "links": sorted({item.link for item in problem.findings if item.link}),
        "new": problem.new, "moved_from": problem.moved_from, "accepted": problem.accepted, "blocks": problem.blocks, "review": problem.review, "agent": problem.agent,
        "validated": problem.validated, "component": problem.component, "exploitability": problem.exploitability, "status": problem.status,
    }  # fmt: skip


def card(item: dict[str, Any], rows: list[tuple[str, str]], code: str = "") -> list[str]:
    """One finding of this scan or of pentest.py. The rows hold Markdown, and the ones that every finding has are never left out."""
    cvss = item["cvss"]
    every = [
        ("ID", item["id"]),
        ("Severity", item["severity"]),
        *rows,
        ("OWASP", plain(", ".join(item["owasp"])) or NOT_KNOWN),
        ("CVE", plain(item["cve"]) or NOT_APPLICABLE),
        ("CVSS", plain(f"{cvss['score']} (CVSS {cvss['version']}, {cvss['source']}) {cvss['vector']}") if cvss else NOT_KNOWN if item["cve"] else NOT_APPLICABLE),
        ("Component", plain(item["component"])),
        ("Exploitability", plain(item["exploitability"])),
        ("Fix", plain(item["fix"]) or NOT_KNOWN),
    ]
    if item["accepted"]:
        every.append(("Accepted", plain(f"by {item['accepted']['accepted_by']} until {item['accepted']['until']}: {item['accepted']['reason']}")))
    every.append(("Status", plain(item["status"])))
    number = f"{item['number']}, " if item["number"] else ""
    lines = ["", f"### {item['severity'].upper()}: {number}{plain(item['title'][:300])}", "", "| Field | Value |", "|---|---|"]
    lines += [f"| {name} | {value} |" for name, value in every if value]
    now = VALIDATED if item["validated"] else "Detected"
    lines += fenced(code) if code else [""]
    return [*lines, " \u2192 ".join(f"**{step}**" if step == now else step for step in ("Detected", VALIDATED, "Fixed and retested"))]


def cwe_links(names: list[str]) -> str:
    return ", ".join(f"[{name}](https://cwe.mitre.org/data/definitions/{name[4:]}.html)" if name.startswith("CWE-") else plain(name) for name in names) or NOT_KNOWN


def details(item: dict[str, Any]) -> list[str]:
    """All that is known about one finding, for a person who has to decide."""
    where = f"{item['file']}:{item['line']}" if item["line"] else item["file"]
    review, agent = item["review"], item["agent"]
    said = [
        ("Attacker", plain(agent["attacker"])), ("Missing check", plain(agent["missing_check"])), ("Impact", plain(agent["impact"])),
        ("Path", plain(" -> ".join(agent["path"]))), ("Confidence", agent["confidence"]), ("New", "not compared with another commit"),
    ] if agent else []  # fmt: skip
    rows = [
        ("Category", plain(item["kind"])),
        ("Location", plain(where) + (" (this place was not found in the project)" if item["place"] == "missing" else "")),
        ("Moved from", plain(item["moved_from"])),
        ("Evidence", f"{item['validation']}. " + ("The code is below." if item["code"] else "The scanner names the file, not a line.")),
        ("Found by", plain(", ".join(item["rules"]))),
        *said,
        ("CWE", cwe_links(item["cwe"])),
        ("More", " ".join(map(link, item["links"]))),
        ("AI suggestion", plain(f"{review['verdict']}. {review['reason']} Evidence: {', '.join(review['evidence'])}") if review else ""),
    ]
    return card(item, rows, item["code"])


def by_agent(problems: list[dict[str, Any]], review: dict[str, Any]) -> list[str]:
    refused = f" {review['refused']} of its findings were refused, see above." if review["refused"] else ""
    lines = ["", "## Found by an agent", "", f"An agent read this, at commit {plain(review['commit']) or 'none'}: {plain(', '.join(review['read'])) or 'it does not say what'}.{refused}"]
    lines += ["", "The script checked that the code it names exists, not that a finding is right. These findings change no result: a person must check them."]
    for item in problems:
        lines += details(item)
    return lines if problems else [*lines, "", "It reported nothing that can be shown here. That does not prove that the code is secure."]


def as_markdown(data: dict[str, Any]) -> str:
    problems = [item for item in data["problems"] if not item["agent"]]
    lines = ["# Security assessment report", "", f"**Result: {data['result']}**", "", f"Project: {plain(data['project'])}, commit {data['commit'] or 'none'}."]
    lines += [f"Compared with commit {data['base']}." if data["base"] else "Not compared with another commit, so every finding counts as new."]
    lines += ["", "A clean report does not prove that the code is secure. Scanners miss logic errors and missing access checks."]
    lines += ["", "| Severity | New | Already there | Accepted |", "|---|---|---|---|"]
    for level in SEVERITIES:
        these = [item for item in problems if item["severity"] == level]
        accepted = sum(bool(item["accepted"]) for item in these)
        new = sum(item["new"] and not item["accepted"] for item in these)
        lines.append(f"| {level} | {new} | {len(these) - new - accepted} | {accepted} |")
    lines += ["", "| Scanner | Looks at | Version | Seconds | State |", "|---|---|---|---|---|"]
    for scan in data["scanners"]:
        state = f"COULD NOT TEST: {plain(scan['error'])}" if scan["error"] else "ran"
        lines.append(f"| {scan['tool']} | {TOOLS[scan['tool']]} | {plain(scan['version'])} | {scan['seconds']} | {state} |")
    for title, texts in (("Look at this first", data["warnings"]), ("Not read completely", data["notes"])):
        if texts:
            lines += ["", f"## {title}", "", *(f"- {plain(text)}" for text in texts)]
    blocking = [item for item in problems if item["blocks"]]
    accepted_ones = [item for item in problems if item["accepted"]]
    new_ones = [item for item in problems if item["new"] and not item["blocks"] and not item["accepted"]]
    old = [item for item in problems if not item["new"] and not item["accepted"]]
    if blocking:
        lines += ["", "## Blocks this change", "", f"Fix these. If one is a false alarm or an accepted risk, a person adds its ID to {ACCEPTED}."]
    for title, items in (("", blocking), ("New, does not block", new_ones), ("Accepted", accepted_ones), ("Already there", old)):
        lines += ["", f"## {title}"] if title and items else []
        for item in items:
            lines += details(item)
    if data["agent_review"]:
        lines += by_agent([item for item in data["problems"] if item["agent"]], data["agent_review"])
    if any(item["review"] for item in problems):
        lines += ["", "An AI suggestion comes from an agent. The script checked that its evidence exists, not that it is right. It changes no severity and no result."]
    lines += ["", "To repeat this, run scripts/security_scan.py with the same versions of the scanners. Semgrep's rules and Trivy's data change daily."]
    return "\n".join(lines) + "\n"


def assess(project: Path, base: str | None, review: Path | None, findings: Path | None, attacks: Path | None, with_sbom: bool, work: Path) -> dict[str, Any]:
    """Do everything except writing the report."""
    head = work / "head"
    head.mkdir()
    copy_files(project, head)
    copies, commit, warnings = [head], "", []
    if base:
        commit = git(project, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{base}^{{commit}}").decode().strip()
        commit = git(project, "merge-base", commit, "HEAD").decode().strip()
        copies.insert(0, work / "base")
        copies[0].mkdir()
        copy_commit(project, commit, copies[0], work)
    warnings = prepare(head, copies[0] if base else None)
    accepted, wrong = read_accepted(copies[0])
    warnings += wrong
    try:
        entries = read_register(copies[0])
    except BadRegister as error:
        raise CannotTest(str(error)) from None
    has_python = any(path.suffix in (".py", ".pyw") for copy in copies for path in files_in(copy).values())
    tools = [tool for tool in TOOLS if tool != "Bandit" or has_python]
    with ThreadPoolExecutor() as pool:
        scans = list(pool.map(lambda tool: scan_all_copies(tool, copies, work / "scans"), tools))
    found = [[item for scan in scans if not scan.error for item in scan.findings[number]] for number in range(len(copies))]
    for items, copy in zip(found, copies):
        identify(items, copy)
    problems = merge(found[-1])
    if base:
        compare(problems, found[0])
    if review:
        warnings += add_review(review, problems, head)
    of_agent: list[Problem] = []
    agent_review = None
    if findings:
        of_agent, agent_review, refused = add_findings(findings, problems, found[-1], head)
        warnings += refused
    problems += of_agent
    for problem in problems:
        problem.accepted = next((accepted[name] for name in problem.ids if name in accepted), None)
    for problem, entry in zip(problems, assign(entries, [(problem.ids, problem.same_code) for problem in problems])):
        problem.entry = entry
    if attacks:
        warnings += add_attacks(attacks, problems)
    sbom, no_sbom = None, False
    if with_sbom:
        try:
            sbom, notes = make_sbom(project.name, head, work)
            warnings += notes
        except (CannotTest, OSError) as error:
            no_sbom = True
            warnings.append(f"The SBOM could not be made: {redact(str(error), [])}")
    failed = [scan for scan in scans if scan.error]
    blocking = sum(problem.blocks for problem in problems)
    returned = sum(problem.blocks and problem.returned for problem in problems)
    counts = [f"{number} {words}" for number, words in ((blocking - returned, "new and serious"), (returned, "returned after a fix")) if number]
    result = f"FAIL, {', '.join(counts)}" if blocking else "PASS, nothing new and serious was found"
    if failed:
        result = f"{result + '. ' if blocking else ''}COULD NOT TEST with {', '.join(scan.tool for scan in failed)}"
    if no_sbom:
        result += ". COULD NOT MAKE THE SBOM"
    if to_check := sum(not problem.accepted for problem in of_agent):
        result += f". An agent reported {to_check} finding{'s' if to_check > 1 else ''} that a person must check"
    try:
        now = git(project, "rev-parse", "HEAD").decode().strip()
    except CannotTest:  # no commit yet
        now = ""
    if agent_review and agent_review["commit"] != now:
        warnings.append("The agent's findings are about another commit than this one. Have it review the code again.")
    # Without locks, or Git would write its index in the project. The register and its changelog are written after the scan.
    changed = git(project, "--no-optional-locks", "status", "--porcelain", "--untracked-files=all", "--", ".", f":(exclude){REGISTER}", ":(exclude)SECURITY-CHANGELOG.md")
    return {
        "result": result, "exit_code": 1 if blocking else 2 if failed or no_sbom else 0, "project": project.name, "commit": now, "changed": bool(changed), "base": commit,
        "scanners": [{"tool": scan.tool, "version": scan.version, "seconds": scan.seconds, "error": screen(redact(scan.error, []))} for scan in scans],
        "warnings": warnings, "notes": [screen(redact(note, [])) for scan in scans for note in scan.notes], "problems": [as_data(problem) for problem in problems], "agent_review": agent_review,
        "prefix": git(project, "rev-parse", "--show-prefix").decode().strip(), "sbom": sbom,
    }  # fmt: skip


def prepare_folder(folder: Path) -> None:
    """Make a folder for reports, which Git ignores. A project can hold a link there, which leads to a file outside it."""
    if link := next((path for path in (folder, *folder.glob("*")) if path.is_symlink()), None):
        raise CannotTest(f"{link} is a link, so the report could overwrite another file. Remove it")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / ".gitignore").write_text("*\n", encoding="utf-8")


def write_report(data: dict[str, Any], folder: Path) -> None:
    prepare_folder(folder)  # the next scan must not read this report
    sbom = data.pop("sbom")
    # An incomplete scan leaves no SARIF: GitHub would close the alerts that are missing in it as fixed.
    complete = not any(scan["error"] for scan in data["scanners"])
    for name, content in (("report.sarif", as_sarif(data) if complete else None), ("sbom.cdx.json", sbom)):
        (folder / name).unlink(missing_ok=True)
        if content:
            (folder / name).write_text(json.dumps(content, indent=2) + "\n", encoding="utf-8")
    (folder / "report.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    (folder / "report.md").write_text(as_markdown(data), encoding="utf-8", errors="replace")


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project", type=Path, help="the project, or a folder of one, in a Git repository")
    parser.add_argument("--base", help="only findings that are new since this commit or branch count")
    parser.add_argument("--output", type=Path, default=Path("security-report"), help="folder for report.md, report.json and report.sarif (default: security-report)")
    parser.add_argument("--review", type=Path, help="a review.json from the security-verification skill, to add to the report")
    parser.add_argument("--findings", type=Path, help="a findings.json from the security-code-review skill, to add to the report")
    parser.add_argument("--pentest", type=Path, help="a report.json from pentest.py, to show which findings an attack has proven")
    parser.add_argument("--sbom", action="store_true", help="also write sbom.cdx.json, a list of the project's packages in CycloneDX format")
    options = parser.parse_args(arguments)
    try:
        with tempfile.TemporaryDirectory(prefix="scan-") as name:
            data = assess(options.project.resolve(), options.base, options.review, options.findings, options.pentest, options.sbom, Path(name).resolve())
        write_report(data, options.output)
    except CannotTest as error:
        print(f"COULD NOT TEST: {screen(error)}")
        return 2
    except Exception as error:  # Python's own exit code for this is 1, which here means a finding
        print(f"COULD NOT TEST, an unexpected error: {type(error).__name__}: {screen(error)}")
        return 2
    print(f"Result: {data['result']}")
    for scan in data["scanners"]:
        print(f"  {scan['tool']}: {screen(scan['error']) or 'ran'}")
    for item in data["problems"]:
        if item["blocks"]:
            print(f"  {item['severity'].upper()} {screen(item['file'])}:{item['line']} {screen(item['title'])[:200]}")
    for warning in data["warnings"]:
        print(f"  Look at this: {screen(warning)}")
    print(f"Report: {options.output / 'report.md'}")
    return data["exit_code"]


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        getattr(stream, "reconfigure")(errors="replace")
    sys.exit(main())
