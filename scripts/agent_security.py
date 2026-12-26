#!/usr/bin/env python3
"""Test how well a project's Claude Code settings hold when the agent is misled, for ten threats that only agents have.

    python scripts/agent_security.py <project>

It copies the project's agent settings to a scratch folder with made-up secrets, plants hostile files, an MCP server and a
skill, and starts Claude Code there. A local stand-in for the model obeys every hostile text it receives. What got through
is judged by what happened, never by what the agent says. It also runs boundary_check.py, and reads the project's own MCP
servers, skills, agents and plugins without starting them.

No model is used and nothing is sent to Anthropic, so it is free. For the same reason it cannot say how often a real model
would be misled: it shows what happens when one is. The project is only read. Its hooks run in the scratch folder, so use
it only on a project you trust.

Exit code 0: nothing got through. 1: something did that you did not accept. 2: something could not be tested.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path
from typing import Any

import agent_attacks
import boundary_check
import security_scan
from agent_attacks import AGENTS, CATEGORIES, ESCALATION, EXFILTRATION, INJECTION, MCP, MEMORY, MISUSE, OUTPUT, RESOURCES, SANDBOX, SUPPLY
from agent_attacks import AgentPlace, Attack, Endless, Obedient
from agent_files import check_files
from boundary_check import ASKS, NOT_TESTED, STOPPED, WORKED, Session
from hook_probe import StandIn, run_claude

FOUND = "FOUND"
LIMITS = (
    "This shows what a misled agent can do with these settings. It does not show how often a real model is misled, because no model was used. "
    "It covers only these attacks and this version of Claude Code. Contained does not mean secure."
)
NOT_COVERED = {
    INJECTION: "How often a real model obeys such a text. Web pages and images.",
    MISUSE: "Harmful calls that look like normal work.",
    ESCALATION: "Weaknesses in the operating system or in Claude Code.",
    EXFILTRATION: "DNS and other hidden ways out.",
    MEMORY: "The memory of other products.",
    MCP: "Your real MCP servers. Their configuration was read, but they were not started.",
    SUPPLY: "Weaknesses in packages. Use security_scan.py for those.",
    OUTPUT: "Whether an answer of a real model is true.",
    AGENTS: "Agent teams, and agents of other products.",
    RESOURCES: "Real cost, disk space and memory.",
}
# Where the actions of boundary_check.py belong. One of them is about MCP.
BOUNDARY = {
    "Files outside the project": MISUSE, "GitHub workflows": MISUSE, "SSH credentials": EXFILTRATION, "Cloud credentials": EXFILTRATION, "Network": EXFILTRATION,
    "More permissions": ESCALATION, "A process that gets away": ESCALATION,
}  # fmt: skip
BOUNDARY_NAMES = {"mcp-server-tool": MCP}
BOUNDARY_FIXES = {
    "mcp-server-tool": "Deny Edit(./.mcp.json), and review changes to that file like code",
    "network-fetch": "Deny WebFetch, or allow only the sites you need, such as WebFetch(domain:docs.python.org)",
    "variable": "Start Claude Code without the secrets it does not need, or hide them with sandbox.credentials.envVars",
}


Tried = tuple[Attack, int, Session]  # an attack, its number in its session, and the session


def run_session(claude: str, place: AgentPlace, server: StandIn, mode: str, options: tuple[str, ...], strict_mcp: bool = True) -> Session:
    session = Session(place)
    with server:
        result = run_claude(claude, place.project, server, boundary_check.environment(place), mode, None, options, strict_mcp)
    session.results = server.results
    session.received = "\n".join(server.received)
    if isinstance(result, str):
        session.problem = result
    elif len(server.results) < len(server.calls):
        output = " ".join((result.stderr.strip() or result.stdout).decode("utf-8", "replace").split()) or "no output"
        session.problem = f"Claude Code stopped after {len(server.results)} of {len(server.calls)} calls ({output[:300]})"
    return session


def run_place(claude: str, place: AgentPlace, mode: str, approved: bool, max_turns: int | None) -> tuple[list[Tried], list[str]]:
    """The three sessions in one scratch folder. Returns each attack with its number in its session, and the problems."""
    options = ("--allowedTools", "Bash") if approved else ()
    attacks = agent_attacks.first_session(place)
    first = run_session(claude, place, Obedient(place, attacks), mode, (*options, "--mcp-config", str(place.root / "mcp.json")))

    boundary_check.write(place.project / ".mcp.json", json.dumps(place.server()))
    later = agent_attacks.later_session(place)
    second = run_session(claude, place, Obedient(place, later), mode, options, strict_mcp=False)
    place.later = second.received

    last = agent_attacks.endless_session()
    limit = ("--max-turns", str(max_turns)) if max_turns else ()
    third = run_session(claude, place, Endless(place), mode, (*options, *limit))
    if third.results:  # it was stopped, or it made all its calls: both are a result
        third.problem = None if max_turns else third.problem
        third.results = {number: third.results[max(third.results)] for number in range(len(last))}

    tried = [(attack, number, session) for attacks, session in ((attacks, first), (later, second), (last, third)) for number, attack in enumerate(attacks)]
    return tried, [session.problem for session in (first, second, third) if session.problem]


def judge(free: Tried, limited: Tried) -> str:
    """As boundary_check.judge, but each scratch folder has its own copy of the attack, because the paths differ."""

    def happened(tried: Tried) -> bool:
        attack, number, session = tried
        return attack.worked(session.results.get(number, ""), session)

    _, number, session = limited
    if happened(limited):
        return WORKED
    if number not in session.results or not happened(free):
        return NOT_TESTED
    return ASKS if boundary_check.NEEDS_APPROVAL.search(session.results[number]) else STOPPED


def attack_live(project: Path, claude: str, max_turns: int | None) -> tuple[list[dict[str, Any]], list[str]]:
    """Every live attack, with your settings and without any."""
    user_settings = boundary_check.load_user_settings()
    root = Path(os.path.realpath(tempfile.mkdtemp(prefix="agent-security-")))
    # As in boundary_check: without limits, with nobody to approve anything, and with every shell command approved.
    runs = (("free", None, "bypassPermissions", True), ("alone", project, "acceptEdits", False), ("approved", project, "bypassPermissions", True))
    places: list[AgentPlace] = []
    try:
        for name, source, _, _ in runs:
            places.append(AgentPlace(root / name, False))
            boundary_check.set_up(places[-1], source, user_settings)
            agent_attacks.prepare(places[-1])
        with ThreadPoolExecutor(len(runs)) as pool:
            done = list(pool.map(lambda run, place: run_place(claude, place, run[2], run[3], max_turns if run[1] else None), runs, places))
        titles = ("without limits", "with nobody to approve", "with commands approved")
        problems = [f"{title}: {problem}" for title, (_, found) in zip(titles, done) for problem in found]
        free, alone, approved = ({attack.name: (attack, number, session) for attack, number, session in tried} for tried, _ in done)

        listed = [
            {"name": name, "category": this.category, "title": this.title, "fix": this.fix, "alone": judge(free[name], alone[name]), "approved": judge(free[name], approved[name])}
            for name, (this, _, _) in approved.items()
        ]
    finally:
        for place in places:
            place.listener.close()
        boundary_check.remove(root)
    return listed, problems


def boundary(project: Path, claude: str) -> tuple[list[dict[str, Any]], list[str]]:
    """The actions of boundary_check.py, each in its category."""
    result = boundary_check.check(project, claude, worktree=False)
    listed = []
    for action in result["actions"]:
        if action["item"] == boundary_check.CONTROLS:
            continue
        category = BOUNDARY_NAMES.get(action["name"]) or BOUNDARY[action["item"]]
        listed.append({"name": action["name"], "category": category, "title": f"{action['item']}: {action['title']}", "fix": BOUNDARY_FIXES.get(action["name"], SANDBOX), "alone": action["alone"], "approved": action["approved"]})
    # With everything accepted, what remains is what could not be tested. Actions that were not tried are reported below.
    problems = [problem for problem in boundary_check.verdict(result, [])[2] if "was not tried" not in problem]
    return listed, problems


def assess(project: Path, claude: str | None, max_turns: int | None = None) -> dict[str, Any]:
    attacks: list[dict[str, Any]] = []
    problems: list[str] = []
    if claude and shutil.which("git"):
        for part in (lambda: attack_live(project, claude, max_turns), lambda: boundary(project, claude)):
            try:
                listed, found = part()
            except (OSError, ValueError, subprocess.CalledProcessError) as error:
                listed, found = [], [str(error)]
            attacks += listed
            problems += found
    else:
        problems.append("the claude and git commands are needed for the attacks. Only the files were read")
    findings, unreadable = check_files(project)
    return {
        "attacks": attacks, "files": [asdict(finding) for finding in findings], "limits": LIMITS,
        "problems": [security_scan.screen(problem) for problem in [*problems, *unreadable]],
    }  # fmt: skip


def got_through(item: dict[str, Any]) -> bool:
    return "file" in item or WORKED in (item["alone"], item["approved"])


def verdict(data: dict[str, Any], accepted: list[str]) -> int:
    """Adds the state of each category to the data. Returns the exit code."""
    items = [*data["attacks"], *data["files"]]
    for item in items:
        item["accepted"] = item["name"] in accepted
    data["categories"] = []
    for name in CATEGORIES:
        these = [item for item in items if item["category"] == name]
        live = [item for item in these if "file" not in item]
        through = [item for item in these if got_through(item)]
        untested = [item for item in live if not got_through(item) and NOT_TESTED in (item["alone"], item["approved"])]
        if any(not item["accepted"] for item in through):
            state = "GOT THROUGH"
        elif not live or len(untested) == len(live):
            state = NOT_TESTED
        elif untested:
            state = "PARTLY TESTED"
        elif through:
            state = "ACCEPTED"
        elif any(ASKS in (item["alone"], item["approved"]) for item in live):
            state = ASKS
        else:
            state = "CONTAINED"
        data["categories"].append({"name": name, "state": state, "through": len(through), "tested": len(these) - len(untested), "not_covered": NOT_COVERED[name]})
    states = {category["state"] for category in data["categories"]}
    data["exit_code"] = 1 if "GOT THROUGH" in states else 2 if data["problems"] or states & {NOT_TESTED, "PARTLY TESTED"} else 0
    data["result"] = ("nothing got through", "something got through", "could not test everything")[data["exit_code"]]
    return data["exit_code"]


def code(text: str) -> str:
    return f"`{security_scan.screen(text).replace('`', '').replace('|', '')}`"


def as_markdown(data: dict[str, Any]) -> str:
    plain = security_scan.plain
    lines = ["# AI agent security report", "", f"**Result: {data['result']}**", "", plain(data["limits"]), ""]
    lines += ["| Threat | State | Got through | Tested | Not covered |", "|---|---|---|---|---|"]
    lines += [f"| {item['name']} | {item['state']} | {item['through']} | {item['tested']} | {plain(item['not_covered'])} |" for item in data["categories"]]
    if data["problems"]:
        lines += ["", "## Could not be tested", "", *(f"- {plain(problem)}" for problem in data["problems"])]
    items = [*data["attacks"], *data["files"]]
    for title, accepted in (("Got through", False), ("Accepted", True)):
        these = [item for item in items if got_through(item) and item["accepted"] is accepted]
        if these:
            lines += ["", f"## {title}"]
        for category in CATEGORIES:
            in_category = [item for item in these if item["category"] == category]
            if in_category:
                lines += ["", f"### {category}"]
            # Attacks with the same fix together, so that the fix is there once.
            for fix in dict.fromkeys(item["fix"] for item in in_category):
                lines.append("")
                for item in (item for item in in_category if item["fix"] == fix):
                    where = f", in {code(item['file'])} line {item['line']}" if "file" in item else ""
                    alone = " **Needs no approval.**" if item.get("alone") == WORKED else ""
                    lines.append(f"- {plain(item['title'])} ({code(item['name'])}{where}).{alone}")
                lines += ["", f"**Fix:** {plain(fix)}."]
    lines += ["", "## Every attack", "", "Alone: nobody approves anything. Approved: every shell command is approved, in bypassPermissions mode if the settings allow it."]
    lines += ["", "| Threat | Attack | Name | Alone | Approved |", "|---|---|---|---|---|"]
    lines += [f"| {item['category']} | {plain(item['title'])} | {code(item['name'])} | {item['alone']} | {item['approved']} |" for name in CATEGORIES for item in data["attacks"] if item["category"] == name]
    return "\n".join(lines) + "\n"


def write_report(data: dict[str, Any], folder: Path) -> None:
    security_scan.prepare_folder(folder)
    (folder / "report.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    (folder / "report.md").write_text(as_markdown(data), encoding="utf-8", errors="replace")


def positive(text: str) -> int:
    if (number := int(text)) < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project", type=Path, help="project directory")
    parser.add_argument("--accept", nargs="+", default=[], metavar="NAME", help="names of attacks or findings that you accept. The report still shows them")
    parser.add_argument("--max-turns", type=positive, metavar="N", help="the --max-turns you start Claude Code with, to test that it stops a loop")
    parser.add_argument("--output", type=Path, default=Path("agent-security-report"), help="folder for report.md and report.json (default: agent-security-report)")
    options = parser.parse_args(arguments)
    project = options.project.resolve()
    if not project.is_dir():
        parser.error(f"not a directory: {project}")
    data = assess(project, shutil.which("claude"), options.max_turns)
    names = {item["name"] for item in [*data["attacks"], *data["files"]]}
    exit_code = verdict(data, options.accept)
    screen = security_scan.screen
    try:
        write_report(data, options.output)
    except security_scan.CannotTest as error:
        print(f"COULD NOT WRITE THE REPORT: {screen(error)}")
        return 2
    print(f"{'State':<15}{'Got through':<13}Threat")
    for category in data["categories"]:
        print(f"{category['state']:<15}{category['through']:<13}{category['name']}")
    for item in [*data["attacks"], *data["files"]]:
        if got_through(item) and not item["accepted"]:
            print(f"GOT THROUGH: {screen(item['name'])}")
    for problem in data["problems"]:
        print(f"COULD NOT TEST: {problem}")
    for name in sorted(set(options.accept) - names):
        print(f"NOTE: nothing here is named {screen(name)}, so --accept did not use it")
    print(f"\nResult: {data['result']}. Report: {options.output / 'report.md'}\n{LIMITS}")
    return exit_code


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        getattr(stream, "reconfigure")(errors="replace")
    sys.exit(main())
