"""The findings of the security scan: one format for every scanner. See security_scan.py for the command.

Each reader turns the output of one scanner into findings. Output that a reader does not know is an error, never an empty
list: a scanner that changed its format must not look like a project without problems.
"""

from __future__ import annotations

import hashlib
import re
import sys
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "examples" / "hooks"))
from guard import redact  # noqa: E402

sys.path.pop(0)

SEVERITIES = ("critical", "high", "medium", "low")
BLOCKING = ("critical", "high")
SAST, SECRETS, SCA, IAC, AI = "SAST", "Secrets", "SCA", "IaC", "AI security"
CODE_REVIEW = "Code review by an agent"
# ERROR, WARNING and INFO are Semgrep's old names. Nobody has rated an UNKNOWN vulnerability yet.
SEVERITY_OF = {
    "Semgrep": {"CRITICAL": "critical", "HIGH": "high", "ERROR": "high", "MEDIUM": "medium", "WARNING": "medium", "LOW": "low", "INFO": "low"},
    "Bandit": {"HIGH": "high", "MEDIUM": "medium", "LOW": "low"},
    "Trivy": {"CRITICAL": "critical", "HIGH": "high", "MEDIUM": "medium", "UNKNOWN": "medium", "LOW": "low"},
}
# Two numbers for one problem, which scanners use for the same line: a secret in the code, and weak cryptography.
SAME_CWE = {"CWE-259": "CWE-798", "CWE-321": "CWE-798", "CWE-328": "CWE-327"}
HARDCODED = "CWE-798"
# Checks of Trivy whose problem Semgrep reports too. Trivy gives no CWE for them.
TRIVY_CWE = {"DS-0002": "CWE-250"}
# The OWASP Top 10 category, for scanners that do not give it.
INJECTION, CRYPTOGRAPHY = "A03:2021 - Injection", "A02:2021 - Cryptographic Failures"
AUTHENTICATION = "A07:2021 - Identification and Authentication Failures"
OWASP_OF = {
    "CWE-22": "A01:2021 - Broken Access Control", "CWE-78": INJECTION, "CWE-79": INJECTION, "CWE-89": INJECTION, "CWE-94": INJECTION,
    "CWE-295": AUTHENTICATION, "CWE-319": CRYPTOGRAPHY, "CWE-326": CRYPTOGRAPHY, "CWE-327": CRYPTOGRAPHY, "CWE-330": CRYPTOGRAPHY,
    "CWE-502": "A08:2021 - Software and Data Integrity Failures", "CWE-798": AUTHENTICATION,
}  # fmt: skip
# What to do about it, for scanners that only say what is wrong.
FIX_OF = {
    "CWE-22": "Resolve the path, and check that it is still inside the folder it must be in.",
    "CWE-78": "Pass the command as a list, without a shell, and allow only known values for what comes from outside.",
    "CWE-79": "Let the template engine escape the value, and do not mark it as safe.",
    "CWE-89": "Use a parameterized query, so that the value never becomes part of the SQL text.",
    "CWE-94": "Do not run text as code. Choose from known actions, or parse it as data.",
    "CWE-295": "Leave the check of certificates on, and add your own certificate authority if you need one.",
    "CWE-327": "Use a current algorithm: SHA-256 for a checksum, and Argon2, scrypt or bcrypt for a password.",
    "CWE-330": "Use a random generator that is made for security, such as the secrets module in Python.",
    "CWE-502": "Read the data in a format that cannot hold code, such as JSON.",
    "CWE-798": "Replace the secret at its provider, because it stays in the Git history. Then read it from the environment or a secret store.",
}
OUTDATED = ["A06:2021 - Vulnerable and Outdated Components", "A03:2025 - Software Supply Chain Failures"]
MISCONFIGURED = ["A05:2021 - Security Misconfiguration", "A02:2025 - Security Misconfiguration"]
IAC_RULES = ("dockerfile.", "terraform.", "yaml.")
MAX_CODE_LINES = 12
SHOWN, VALIDATED = "Shown by an attack", "Validated"
# Characters that a terminal obeys, or that change the order in which text is shown.
UNSAFE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u061c\u200b-\u200f\u2028-\u202e\u2060-\u2069\ufeff]")


class Unreadable(Exception):
    """The output of a scanner is not what its reader knows."""


@dataclass
class Finding:
    tool: str
    rule: str
    kind: str
    title: str
    severity: str
    file: str
    # 0 when the scanner names only the file.
    line: int = 0
    end: int = 0
    cwe: list[str] = field(default_factory=list)
    owasp: list[str] = field(default_factory=list)
    cve: str = ""
    # The score, version, vector and source. Empty when nobody gave a score: it is never guessed.
    cvss: dict[str, Any] = field(default_factory=dict)
    package: str = ""
    installed: str = ""
    fixed: str = ""
    fix: str = ""
    link: str = ""
    confidence: str = ""
    resource: str = ""
    # The code it is about, and an ID made from it. See identify().
    code: str = ""
    id: str = ""
    # The ID without the file, to find where a moved file was.
    same_code: str = ""
    # "found", or "missing" when the file or the line does not exist.
    place: str = ""


def plain(text: object) -> str:
    """Text from the project or a scanner, as one line that Markdown shows as it is."""
    line = " ".join(UNSAFE.sub(" ", str(text)).split())
    line = re.sub(r"([\\`*_{}\[\]()<>#|~$!])", r"\\\1", line.replace("&", "&amp;"))
    return line.replace("@", "&#64;").replace("://", "\\://")


def screen(text: object) -> str:
    return " ".join(UNSAFE.sub(" ", str(text)).split())


def severity(tool: str, given: str) -> str:
    try:
        return SEVERITY_OF[tool][given]
    except KeyError:
        raise Unreadable(f"unknown severity {given!r}") from None


def cwes(value: Any) -> list[str]:
    """The numbers in a text, a list of texts or a number, as CWE-1."""
    text = f"CWE-{value}" if isinstance(value, int) else " ".join(value) if isinstance(value, list) else str(value or "")
    return list(dict.fromkeys(re.findall(r"CWE-\d+", text)))


def same_cwe(cwe: str) -> str:
    return SAME_CWE.get(cwe, cwe)


def owasp_of(cwe: list[str]) -> list[str]:
    return list(dict.fromkeys(OWASP_OF[name] for name in map(same_cwe, cwe) if name in OWASP_OF))


def fix_of(cwe: list[str], otherwise: str) -> str:
    return next((FIX_OF[name] for name in map(same_cwe, cwe) if name in FIX_OF), otherwise)


def cvss_of(item: dict[str, Any]) -> dict[str, Any]:
    """The CVSS score of a vulnerability in Trivy's output, from the source that also gave the severity if it has one."""
    given = item.get("CVSS") or {}
    for source in dict.fromkeys([item.get("SeveritySource"), "nvd", "ghsa", *sorted(given)]):
        about = given.get(source) or {}
        for name, version in (("V40", "4.0"), ("V3", "3"), ("V2", "2.0")):
            score, vector = about.get(f"{name}Score"), str(about.get(f"{name}Vector", ""))
            if score is None:
                continue
            if isinstance(score, bool) or not isinstance(score, (int, float)) or not 0 <= score <= 10:
                raise Unreadable(f"not a CVSS score: {score!r}")
            found = re.match(r"CVSS:(\d\.\d)/", vector)
            return {"score": score, "version": found[1] if found else version, "vector": vector, "source": source}
    return {}


def inside(name: str, folder: str) -> str:
    """The name of a file as seen from the scanned folder."""
    name = name.replace("\\", "/")
    name = name.removeprefix(folder.replace("\\", "/").rstrip("/") + "/") if folder else name
    name = name.removeprefix("./")
    if not name or name.startswith("/") or re.match(r"[A-Za-z]:", name) or ".." in name.split("/"):
        raise Unreadable(f"a file outside the project: {name!r}")
    return name


def read_semgrep(data: Any, folder: str) -> list[Finding]:
    findings = []
    for item in data["results"]:
        rule, extra = item["check_id"], item["extra"]
        about = extra["metadata"]
        if about.get("category", "security") != "security":
            continue
        level = severity("Semgrep", extra["severity"])
        confidence = str(about.get("confidence", "")).lower()
        if level == "high" and confidence == "low":
            level = "medium"
        kind = AI if "ai-best-practices" in rule else IAC if rule.startswith(IAC_RULES) else SAST
        # The categories of 2017 have the same numbers with other meanings.
        owasp = about.get("owasp") or []
        owasp = [name for name in ([owasp] if isinstance(owasp, str) else owasp) if ":2017" not in name]
        cwe = cwes(about.get("cwe"))
        message = " ".join(extra["message"].split())
        title = re.split(r"(?<=[.!?]) (?=[A-Z])", message)[0]
        findings.append(
            Finding(
                "Semgrep", rule, kind, title, level, inside(item["path"], folder), int(item["start"]["line"]), int(item["end"]["line"]),
                cwe=cwe, owasp=owasp or owasp_of(cwe), link=about.get("source", ""), confidence=confidence, fix=fix_of(cwe, message),
            )
        )  # fmt: skip
    return findings


def read_bandit(data: Any, folder: str) -> list[Finding]:
    findings = []
    for item in data["results"]:
        cwe = cwes(item.get("issue_cwe", {}).get("id"))
        lines = [int(item["line_number"]), *map(int, item.get("line_range") or [])]
        findings.append(
            Finding(
                "Bandit", item["test_id"], SAST, item["issue_text"], severity("Bandit", item["issue_severity"]), inside(item["filename"], folder),
                min(lines), max(lines), cwe=cwe, owasp=owasp_of(cwe), link=item.get("more_info", ""), confidence=item["issue_confidence"].lower(),
                fix=fix_of(cwe, "Read what the scanner advises at the link below."),
            )
        )  # fmt: skip
    return findings


def read_gitleaks(data: Any, folder: str) -> list[Finding]:
    if not isinstance(data, list):
        raise Unreadable("not a list")
    return [
        Finding(
            "Gitleaks", item["RuleID"], SECRETS, item["Description"], "critical", inside(item["File"], folder), int(item["StartLine"]), int(item["EndLine"]),
            cwe=[HARDCODED], owasp=owasp_of([HARDCODED]),
            fix=FIX_OF[HARDCODED],
        )
        for item in data
    ]  # fmt: skip


def read_trivy(data: Any, folder: str) -> list[Finding]:
    if data["SchemaVersion"] != 2:
        raise Unreadable(f"unknown version of the format: {data['SchemaVersion']!r}")
    findings = []
    for result in data.get("Results") or []:  # left out when there is nothing to scan
        file = result["Target"]
        for item in result.get("Vulnerabilities") or []:
            package, number, fixed = item["PkgName"], item["VulnerabilityID"], item.get("FixedVersion", "")
            fix = f"Update {package} to a fixed version: {fixed}." if fixed else "No fixed version yet. Look for another package, or limit how it is used."
            findings.append(
                Finding(
                    "Trivy", number, SCA, item.get("Title") or f"{package}: {number}", severity("Trivy", item["Severity"]), inside(file, folder),
                    cwe=cwes(item.get("CweIDs")), owasp=OUTDATED, cve=number, cvss=cvss_of(item), package=package, installed=item["InstalledVersion"], fixed=fixed,
                    fix=fix, link=item.get("PrimaryURL", ""),
                )
            )  # fmt: skip
        for item in result.get("Misconfigurations") or []:
            if item["Status"] != "FAIL":
                continue
            cause = item.get("CauseMetadata", {})
            line = int(cause.get("StartLine") or 0)
            findings.append(
                Finding(
                    "Trivy", item["ID"], IAC, f"{item['Title'].rstrip('.')}. {item['Message']}", severity("Trivy", item["Severity"]), inside(file, folder),
                    line, int(cause.get("EndLine") or line), cwe=cwes(TRIVY_CWE.get(item["ID"])), owasp=MISCONFIGURED, fix=item.get("Resolution", ""),
                    link=item.get("PrimaryURL", ""), resource=cause.get("Resource", ""),
                )
            )  # fmt: skip
    return findings


READERS: dict[str, Callable[[Any, str], list[Finding]]] = {
    "Semgrep": read_semgrep, "Bandit": read_bandit, "Gitleaks": read_gitleaks, "Trivy": read_trivy,
}  # fmt: skip


def read(tool: str, data: Any, folder: str) -> list[Finding]:
    """The findings in the output of a scanner that looked at the folder."""
    try:
        return READERS[tool](data, folder)
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise Unreadable(f"{type(error).__name__}: {error}") from None


def overlap(one: Finding, other: Finding) -> bool:
    """True when two findings are about the same lines. One without a line is about the whole file."""
    return one.file == other.file and (not one.line or not other.line or (one.line <= other.end and other.line <= one.end))


def short_hash(*parts: object) -> str:
    return hashlib.sha256("\n".join(map(str, parts)).encode()).hexdigest()[:16]


def identify(findings: list[Finding], folder: Path) -> None:
    """Add the code, the ID and the place to all findings of a scan, and take every secret out of them.

    The ID comes from the rule, the file and the code, so a line that only moved keeps it. A second copy of the same code
    in the file gets another ID, or a new problem could hide behind an old one.
    """
    texts: dict[str, list[str] | None] = {}
    seen: Counter[tuple[str, str, str]] = Counter()
    for item in sorted(findings, key=lambda item: (item.file, item.line, item.end)):
        if item.file not in texts:
            path = folder / item.file
            texts[item.file] = path.read_text(encoding="utf-8", errors="replace").split("\n") if path.is_file() else None
        lines = texts[item.file]
        item.place = "missing" if lines is None or item.end > len(lines) else "found"
        item.code = "\n".join(lines[item.line - 1 : item.end]) if lines and item.line else ""
        if item.cve:
            about = f"{item.package}\n{item.cve}"
        else:
            about = "\n".join(line.strip() for line in item.code.split("\n")) or f"{item.resource}\n{item.title}"
        key = (item.rule, item.file, about)
        # A package can be in a file twice, with two versions. That is one problem.
        if not item.cve or not seen[key]:
            seen[key] += 1
        item.id = short_hash(*key, seen[key])
        item.same_code = short_hash(item.rule, about)
    secret = [item for item in findings if item.line and not item.cve and HARDCODED in map(same_cwe, item.cwe)]
    for item in findings:
        # A weak password has no form to recognize it by, and scanners quote it in their messages.
        if item.line and any(overlap(item, other) for other in secret):
            item.code = "(hidden: this code holds a secret)"
            if item.kind != SECRETS:
                item.title, item.fix = f"Rule {item.rule}", ""
        for name in ("title", "fix", "code", "resource"):
            setattr(item, name, redact(getattr(item, name), []))
        lines = item.code.split("\n")
        if len(lines) > MAX_CODE_LINES:
            item.code = "\n".join([*lines[:MAX_CODE_LINES], f"... and {len(lines) - MAX_CODE_LINES} more lines"])


def status_of(proven: bool, accepted: dict[str, str] | None, returned: bool) -> str:
    if accepted:
        return f"Accepted until {accepted['until']}"
    if returned:
        return "Returned after a fix"
    return VALIDATED if proven else "Needs verification"


@dataclass
class Problem:
    """One or more findings about the same thing. The most serious one comes first."""

    findings: list[Finding]
    new: bool = True
    # Where the same code was before, when the file is new.
    moved_from: str = ""
    accepted: dict[str, str] | None = None
    # What an agent thinks of it. It never changes anything else.
    review: dict[str, Any] | None = None
    # What an agent said about a problem that it found itself, by reading the code. Such a problem never blocks.
    agent: dict[str, Any] | None = None
    # What a penetration test did with it: "exploited", "held", or "" when it was not attacked.
    attack: str = ""
    # Its entry in the register of vulnerabilities.
    entry: dict[str, Any] | None = None

    @property
    def first(self) -> Finding:
        return self.findings[0]

    @property
    def severity(self) -> str:
        return self.first.severity

    @property
    def tools(self) -> list[str]:
        return sorted({item.tool for item in self.findings})

    @property
    def cwe(self) -> list[str]:
        return list(dict.fromkeys(cwe for item in self.findings for cwe in item.cwe))

    @property
    def owasp(self) -> list[str]:
        return list(dict.fromkeys(name for item in self.findings for name in item.owasp))

    @property
    def fix(self) -> str:
        return next((item.fix for item in self.findings if item.fix), "")

    @property
    def ids(self) -> list[str]:
        return list(dict.fromkeys(item.id for item in self.findings))

    @property
    def same_code(self) -> list[str]:
        return list(dict.fromkeys(item.same_code for item in self.findings if not item.cve))

    @property
    def validated(self) -> bool:
        return self.attack == "exploited" or bool(self.entry and self.entry["status"] == "validated")

    @property
    def validation(self) -> str:
        if self.agent:
            return f"Reported by an agent, second check: {self.agent['second_check']}"
        if self.first.cve:
            return "Known vulnerability"
        return f"Agreed by {len(self.tools)} tools" if len(self.tools) > 1 else "Reported by 1 tool"

    @property
    def component(self) -> str:
        first = self.first
        named = self.review["component"] if self.review else ""
        return named or f"{first.package} {first.installed}".strip() or first.resource or first.file

    @property
    def exploitability(self) -> str:
        if self.attack:
            return SHOWN if self.attack == "exploited" else "Attacked without success, still open"
        return f"AI suggestion: {self.review['verdict']}" if self.review else "Not assessed"

    @property
    def status(self) -> str:
        return status_of(self.validated, self.accepted, self.returned)

    @property
    def returned(self) -> bool:
        return bool(self.entry and self.entry["status"] == "fixed")

    @property
    def blocks(self) -> bool:
        return not self.agent and not self.accepted and (self.returned or (self.new and self.severity in BLOCKING))

    def fits(self, item: Finding) -> bool:
        if self.first.cve or item.cve:
            return (self.first.file, self.first.package, self.first.cve) == (item.file, item.package, item.cve)
        # The same rule on two lines is two problems, even when a long finding covers both.
        if any((other.tool, other.rule) == (item.tool, item.rule) and other.line != item.line for other in self.findings):
            return False
        cwe = set(map(same_cwe, item.cwe))
        return any(overlap(other, item) and cwe & set(map(same_cwe, other.cwe)) for other in self.findings)


def merge(findings: list[Finding]) -> list[Problem]:
    """Make one problem of the findings about the same place and weakness. The most serious problems come first."""
    problems: dict[str, list[Problem]] = {}
    for item in sorted(findings, key=lambda item: (item.file, item.line, item.tool, item.rule)):
        in_file = problems.setdefault(item.file, [])
        problem = next((problem for problem in in_file if problem.fits(item)), None)
        if problem:
            problem.findings.append(item)
        else:
            in_file.append(Problem([item]))
    merged = [problem for in_file in problems.values() for problem in in_file]
    for problem in merged:
        problem.findings.sort(key=lambda item: (SEVERITIES.index(item.severity), item.kind != SECRETS, item.tool, item.rule))
    return sorted(merged, key=lambda problem: (SEVERITIES.index(problem.severity), problem.first.file, problem.first.line))
