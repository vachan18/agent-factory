"""The report of security_scan.py as SARIF 2.1.0, for GitHub's Security tab. See security_scan.py for the command.

GitHub uses only a part of SARIF, and needs some texts that SARIF does not:
https://docs.github.com/en/code-security/code-scanning/integrating-with-code-scanning/sarif-support-for-code-scanning
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from security_findings import plain, screen

# Low findings are mostly hints, such as "this imports subprocess". GitHub writes a comment about each new one, and they would
# hide the others. They are in the report.
LEVELS = {"critical": "error", "high": "error", "medium": "warning"}
# The number that stands for a severity, and the CVSS scores that GitHub shows as that severity.
NUMBERS = {"critical": (9.5, 9.1, 10.0), "high": (8.0, 7.0, 8.9), "medium": (5.5, 4.0, 6.9)}
MAX_TEXT = 1000


def number(problem: dict[str, Any]) -> float:
    """GitHub makes its own severity of this number, so a score that would give another one than the report is not used."""
    usual, lowest, highest = NUMBERS[problem["severity"]]
    score = problem["cvss"].get("score", 0)
    return float(score) if lowest <= score <= highest else usual


def rule_of(problem: dict[str, Any]) -> str:
    return problem["rules"][0].replace(": ", "/", 1)


def text(words: str) -> str:
    """In SARIF, [words](address) is a link."""
    return screen(words)[:MAX_TEXT].replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")


def as_rule(name: str, problem: dict[str, Any]) -> dict[str, Any]:
    title = screen(problem["title"])[:MAX_TEXT] or name
    advice = screen(problem["fix"]) or "Read the report of the scan."
    links = [address for address in problem["links"] if address.startswith("https://")]
    return {
        "id": name,
        "shortDescription": {"text": title},
        "fullDescription": {"text": title},
        "help": {"text": " ".join([advice, *links]), "markdown": "\n\n".join([plain(advice), *map(plain, links)])},
        "properties": {"tags": ["security", *(f"external/cwe/{cwe.lower()}" for cwe in problem["cwe"][:9])], "security-severity": "0"},
    }


def as_result(problem: dict[str, Any], index: int, prefix: str) -> dict[str, Any]:
    message = f"{(text(problem['title']) or rule_of(problem)).rstrip('.')}. Affected: {text(problem['component'])}."
    # GitHub needs a line.
    region = {"startLine": problem["line"], "endLine": max(problem["end"], problem["line"])} if problem["line"] else {"startLine": 1}
    result: dict[str, Any] = {
        "ruleId": rule_of(problem), "ruleIndex": index, "level": LEVELS[problem["severity"]],
        "message": {"text": message if problem["line"] else f"{message} This is about the whole file."},
        "locations": [{"physicalLocation": {"artifactLocation": {"uri": quote(prefix + problem["file"])}, "region": region}}],
        "partialFingerprints": {"primaryLocationLineHash": problem["id"]},
    }  # fmt: skip
    if accepted := problem["accepted"]:
        # GitHub does not use this, and shows the finding as open. Left out, it would look fixed.
        why = f"Accepted by {accepted['accepted_by']} until {accepted['until']}: {accepted['reason']}"
        result["suppressions"] = [{"kind": "external", "status": "accepted", "justification": screen(why)}]
    return result


def as_sarif(data: dict[str, Any]) -> dict[str, Any]:
    rules: dict[str, dict[str, Any]] = {}
    results = []
    for problem in data["problems"]:
        # The next scan in CI has no agent, and GitHub would close what an agent found as fixed.
        if problem["severity"] not in LEVELS or problem.get("agent"):
            continue
        name = rule_of(problem)
        about = rules.setdefault(name, as_rule(name, problem))["properties"]
        about["security-severity"] = str(max(float(about["security-severity"]), number(problem)))
        results.append(as_result(problem, list(rules).index(name), data["prefix"]))
    driver = {"name": "Agent Factory security scan", "informationUri": "https://github.com/vachan18/agent-factory", "rules": list(rules.values())}
    return {"$schema": "https://json.schemastore.org/sarif-2.1.0.json", "version": "2.1.0", "runs": [{"tool": {"driver": driver}, "results": results}]}
