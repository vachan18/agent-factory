#!/usr/bin/env python3
"""Check whether Claude Code loads and follows Agent Factory skills on real tasks.

Each case builds a fresh scratch project, installs skills with adopt.py, runs
`claude -p` on a prompt, and records whether the expected skill was listed
(discovered), loaded (activated), and whether the output passed the case's
checks. With --baseline, each case that expects a skill also runs once more
with no skills installed, to show what the skill changes. A case with
"plugin": true loads the whole plugin instead of single skills. Previews by default;
live runs cost model usage and need --run. --prepare only builds the projects
and prints the prompts, for a manual run in an interactive session.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
from fractions import Fraction
from pathlib import Path


FACTORY_ROOT = Path(__file__).resolve().parents[1]
ADOPT = FACTORY_ROOT / "scripts" / "adopt.py"
PLUGIN_NAME = "agent-factory"
PLUGIN_FOLDERS = (".claude-plugin", ".agents/skills", "hooks")
DEFAULT_CASES = FACTORY_ROOT / "tests" / "agent-evals" / "cases.json"
# Outside the factory: adopt.py refuses a target inside it, and Claude Code would load the factory's
# own CLAUDE.md in a scratch project below it.
DEFAULT_OUT = Path(tempfile.gettempdir()) / "agent-factory-evals"
SKILL_FILE_PATTERN = re.compile(r"skills[\\/]([^\\/]+)[\\/]SKILL\.md$", re.IGNORECASE)
# Nobody can approve a command in a headless run, so without these the agent cannot run tests.
ALLOWED_TOOLS = ",".join(
    f"{tool}({command})"
    for tool in ("Bash", "PowerShell")
    for command in (
        "python -m unittest",
        "python -m unittest *",
        "python -B -m unittest *",
        "python -m pytest",
        "python -m pytest *",
        "python -B -m pytest *",
        "python test_*",
    )
)
SCORE_TIMEOUT_SECONDS = 300
# The rule for a verdict, set before any result was seen; see tests/skill-benchmark/README.md.
MIN_RUNS = 5
MIN_DIFFERENCE = Fraction(15, 100)  # exact, because a difference of exactly 15% counts
MAX_CHANCE = 0.05
GIT_IDENTITY = ["-c", "user.name=agent-eval", "-c", "user.email=agent-eval@example.invalid"]


def available_skills() -> list[str]:
    return sorted(path.parent.name for path in (FACTORY_ROOT / ".agents" / "skills").glob("*/SKILL.md"))


def load_cases(path: Path) -> list[dict]:
    cases = json.loads(path.read_text(encoding="utf-8"))["cases"]
    for case in cases:
        for key in ("base", "commit", "work", "score"):
            if key in case:
                case[key] = path.resolve().parent / case[key]
        if case["skills"] == "all":
            case["skills"] = available_skills()
    return cases


def bare_skill_name(name: str) -> str:
    """Plugin skills appear as 'plugin:skill'; compare on the skill part."""
    return name.rsplit(":", 1)[-1]


def parse_transcript(lines: list[str]) -> dict:
    """Read a `claude -p --output-format stream-json` transcript."""
    listed: list[str] = []
    listed_names: list[str] = []
    activated: list[str] = []
    called: list[str] = []
    commands: dict[str, str] = {}
    outputs: dict[str, str] = {}
    result = None
    for line in lines:
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") == "system" and event.get("subtype") == "init":
            listed_names = list(event.get("skills") or [])
            listed = [bare_skill_name(name) for name in listed_names]
        elif event.get("type") == "assistant":
            for block in event.get("message", {}).get("content", []):
                if block.get("type") != "tool_use":
                    continue
                tool_input = block.get("input") or {}
                if tool_input.get("command"):
                    commands[block.get("id", "")] = tool_input["command"]
                if block.get("name") == "Skill" and tool_input.get("skill"):
                    activated.append(bare_skill_name(tool_input["skill"]))
                    called.append(tool_input["skill"])
                elif block.get("name") == "Read":
                    match = SKILL_FILE_PATTERN.search(str(tool_input.get("file_path", "")))
                    if match:
                        activated.append(match.group(1))
        elif event.get("type") == "user":
            content = event.get("message", {}).get("content")
            for block in content if isinstance(content, list) else []:
                if block.get("type") == "tool_result":
                    output = block.get("content")
                    if isinstance(output, list):
                        output = "\n".join(part.get("text", "") for part in output)
                    outputs[block.get("tool_use_id", "")] = output or ""
        elif event.get("type") == "result":
            result = event
    denied = {denial.get("tool_use_id") for denial in (result or {}).get("permission_denials") or []}
    return {
        "skills_listed": listed,
        "activated": list(dict.fromkeys(activated)),
        # The names as Claude Code gives them, with the plugin's name in front.
        "listed_names": listed_names,
        "called": called,
        # Each command that ran, with its output. A refused command did not run.
        "ran": [
            f"{command}\n{outputs[call]}"
            for call, command in commands.items()
            if call in outputs and call not in denied
        ],
        "cost_usd": (result or {}).get("total_cost_usd"),
        # No result event means the run was cut off, which is not a usable result.
        "is_error": result is None or bool(result.get("is_error")),
        "result_text": str((result or {}).get("result") or ""),
    }


def hidden_checks(case: dict, project_dir: Path) -> dict[str, bool] | None:
    """Score a project with the script of its case, which the agent never sees. None if the script broke."""
    try:
        completed = subprocess.run(
            [sys.executable, "-B", str(case["score"]), case["id"], str(project_dir)],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=SCORE_TIMEOUT_SECONDS,
            check=False,
        )
        problem = completed.stderr or completed.stdout
        if completed.returncode == 0:
            checks = json.loads(completed.stdout)
            if isinstance(checks, dict) and checks and all(isinstance(value, bool) for value in checks.values()):
                return checks
    except (subprocess.TimeoutExpired, json.JSONDecodeError) as error:
        problem = str(error)
    print(f"scoring {case['id']} failed: {problem.strip()[-2000:]}", file=sys.stderr)
    return None


def evaluate(case: dict, parsed: dict, project_dir: Path, *, baseline: bool = False) -> dict:
    # A run that was cut off is left out of the comparison, so there is nothing to score.
    scored = hidden_checks(case, project_dir) if case.get("score") and not parsed["is_error"] else {}
    failed = [label for label, ok in (scored or {}).items() if not ok]
    passed = len(scored or {}) - len(failed)
    for check in case["checks"]:
        if "ran" in check:
            if any(re.search(check["ran"], text, re.IGNORECASE | re.MULTILINE) for text in parsed["ran"]):
                passed += 1
            else:
                failed.append(check["label"])
            continue
        if check["file"] is None:
            text = parsed["result_text"]
        else:
            output = project_dir / check["file"]
            if not output.is_file():
                failed.append(f"{check['label']} ({check['file']} missing)")
                continue
            text = output.read_text(encoding="utf-8", errors="replace")
        if re.search(check["pattern"], text, re.IGNORECASE | re.MULTILINE):
            passed += 1
        else:
            failed.append(check["label"])

    expected = case.get("expect_skill")
    listed, loaded = parsed["skills_listed"], parsed["activated"]
    if case.get("plugin"):
        # Claude Code has a code-review skill of its own, so only the full name counts.
        full_name = f"{PLUGIN_NAME}:{expected}"
        listed = [expected] if full_name in parsed["listed_names"] else []
        loaded = [expected] if full_name in parsed["called"] else []
    if baseline:
        # No skills are installed, so only the checks decide the status.
        activated = bool(parsed["activated"])
        activation_ok = True
    elif case.get("expect_none"):
        unwanted = sorted(set(parsed["activated"]) & set(case["skills"]))
        activation_ok = not unwanted
        activated = bool(unwanted)
    else:
        activated = expected in loaded
        activation_ok = activated

    if parsed["is_error"] or scored is None:
        status = "ERROR"
    elif activation_ok and not failed:
        status = "PASS"
    else:
        status = "FAIL"
    return {
        "case": case["id"],
        "variant": "baseline" if baseline else "skill",
        "status": status,
        "discovered": None if expected is None or baseline else expected in listed,
        "activated": activated,
        "activated_skills": parsed["activated"],
        "checks_passed": passed,
        "checks_total": len(case["checks"]) + len(scored or {}),
        "failed_checks": failed,
        "skills_loaded": len(parsed["skills_listed"]),
        "cost_usd": parsed["cost_usd"],
    }


def write_files(project_dir: Path, files: dict[str, str]) -> None:
    for name, content in files.items():
        path = project_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def copy_folder(source: Path, project_dir: Path) -> None:
    # copyfile gives each copy a new time. With the old one, Git can miss a change in a file of the same size.
    shutil.copytree(
        source,
        project_dir,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("__pycache__"),
        copy_function=shutil.copyfile,
    )


def prepare_project(case: dict, project_dir: Path, *, install_skills: bool = True) -> None:
    project_dir.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(project_dir)], check=True)
    # Without a CLAUDE.md, Claude Code reads any AGENTS.md in a folder above, such as the user's home.
    # Git ignores this one, so it is not part of the change a case asks about.
    write_files(project_dir, {"CLAUDE.md": "This is a scratch project.\n"})
    with (project_dir / ".git" / "info" / "exclude").open("a", encoding="utf-8") as exclude:
        exclude.write("/CLAUDE.md\n")
    folders = [case[key] for key in ("base", "commit") if key in case]
    for folder in folders:
        copy_folder(folder, project_dir)
    if folders or case.get("commit_files"):
        write_files(project_dir, case.get("commit_files", {}))
        subprocess.run(["git", "-C", str(project_dir), "add", "-A"], check=True, capture_output=True)
        subprocess.run(
            ["git", "-C", str(project_dir), *GIT_IDENTITY, "commit", "-q", "-m", "Base for eval"],
            check=True,
        )
    if "work" in case:
        copy_folder(case["work"], project_dir)
    write_files(project_dir, case.get("files", {}))
    adopt = [sys.executable, str(ADOPT), str(project_dir), "--agent", "claude-code", "--apply"]
    if install_skills:
        adopt += ["--skills", *case["skills"]]
    if case.get("templates"):
        adopt += ["--templates", *case["templates"]]
    # A baseline project with no templates needs no adopt.py run at all.
    if install_skills or case.get("templates"):
        subprocess.run(adopt, check=True, capture_output=True, text=True)


def copy_plugin(folder: Path) -> None:
    """Copy only what the plugin needs. The agent sees this path, and the repository also has the scoring."""
    for name in PLUGIN_FOLDERS:
        copy_folder(FACTORY_ROOT / name, folder / name)


def run_case(
    case: dict,
    *,
    claude_command: list[str],
    model: str,
    max_budget_usd: float,
    work_root: Path,
    baseline: bool = False,
) -> dict:
    name = f"{case['id']}-baseline" if baseline else case["id"]
    # The agent sees this path, so it must not name the skill or say which side of the comparison this is.
    project_dir = work_root / f"project-{secrets.token_hex(4)}"
    use_plugin = bool(case.get("plugin")) and not baseline
    prepare_project(case, project_dir, install_skills=not baseline and not use_plugin)
    command = [
        *claude_command,
        "-p",
        case["prompt"],
        "--output-format",
        "stream-json",
        "--verbose",
        "--model",
        model,
        "--max-budget-usd",
        str(max_budget_usd),
        "--max-turns",
        # A run cut off here is left out of the comparison, and loading a skill takes turns too.
        str(case.get("max_turns", 30)),
        "--permission-mode",
        "acceptEdits",
        "--allowedTools",
        ALLOWED_TOOLS,
        # Aim to load only the scratch project's settings and skills, not the user's own.
        # Unverified: check skills_loaded in the results to see what actually loaded.
        "--setting-sources",
        "project,local",
        # A .mcp.json in a folder above the scratch project, such as the user's home, would load too.
        "--strict-mcp-config",
    ]
    if use_plugin:
        plugin_dir = work_root / "plugin"
        if not plugin_dir.exists():
            copy_plugin(plugin_dir)
        command += ["--plugin-dir", str(plugin_dir)]
    try:
        completed = subprocess.run(
            command,
            cwd=project_dir,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=case.get("timeout_seconds", 600),
            check=False,
        )
        output = completed.stdout
    except subprocess.TimeoutExpired as error:
        output = error.stdout if isinstance(error.stdout, str) else ""
    (work_root / f"{name}.jsonl").write_text(output, encoding="utf-8")
    result = evaluate(case, parse_transcript(output.splitlines()), project_dir, baseline=baseline)
    result["project_dir"] = str(project_dir)
    return result


def summary_table(results: list[dict]) -> str:
    rows = [
        "| Case | Variant | Status | Discovered | Activated | Checks | Skills loaded | Cost (USD) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for result in results:
        cost = "?" if result["cost_usd"] is None else f"{result['cost_usd']:.2f}"
        rows.append(
            f"| {result['case']} | {result['variant']} | {result['status']} | {result['discovered']} "
            f"| {result['activated']} | {result['checks_passed']}/{result['checks_total']} "
            f"| {result['skills_loaded']} | {cost} |"
        )
    return "\n".join(rows)


def chance_of_difference(with_skill: list[int], without: list[int]) -> float:
    """How often splitting the same runs at random gives a difference at least this large (permutation test)."""
    runs = with_skill + without
    size, rest, total = len(with_skill), len(without), sum(runs)

    def difference(first: int) -> int:
        return abs(first * rest - (total - first) * size)

    # How many ways there are to pick a number of runs with a given sum.
    ways = {(0, 0): 1}
    for score in runs:
        for (count, first), number in list(ways.items()):
            ways[count + 1, first + score] = ways.get((count + 1, first + score), 0) + number
    splits = {first: number for (count, first), number in ways.items() if count == size}
    observed = difference(sum(with_skill))
    return sum(number for first, number in splits.items() if difference(first) >= observed) / sum(splits.values())


def verdict(with_skill: list[int], without: list[int], total: int) -> str:
    if min(len(with_skill), len(without)) < MIN_RUNS:
        return "too few runs"
    difference = Fraction(sum(with_skill), len(with_skill)) - Fraction(sum(without), len(without))
    if abs(difference) < MIN_DIFFERENCE * total or chance_of_difference(with_skill, without) > MAX_CHANCE:
        return "no clear difference"
    return "helps" if difference > 0 else "worse"


def baseline_table(results: list[dict]) -> str:
    """Compare checks passed with and without skills, averaged over repeats.

    Runs that ended in an error are left out, since their checks say nothing.
    """
    rows = [
        "| Case | Checks with skill | Checks without skills | Difference | Left out (with and without) | Skill loaded | Verdict |",
        "|---|---|---|---|---|---|---|",
    ]
    cases = dict.fromkeys(result["case"] for result in results if result["variant"] == "baseline")
    for case in cases:
        means = {}
        counted = {}
        left_out = {}
        for variant in ("skill", "baseline"):
            scores = [
                result["checks_passed"]
                for result in results
                if result["case"] == case and result["variant"] == variant and result["status"] != "ERROR"
            ]
            left_out[variant] = sum(
                result["case"] == case and result["variant"] == variant and result["status"] == "ERROR"
                for result in results
            )
            counted[variant] = scores
            means[variant] = sum(scores) / len(scores) if scores else None
        # A run that was not scored has a lower total.
        total = max(result["checks_total"] for result in results if result["case"] == case)
        # Without the skill loaded, a run compares Claude Code with itself.
        loaded = sum(
            result["case"] == case and result["variant"] == "skill" and result["status"] != "ERROR" and result["activated"]
            for result in results
        )
        with_skill, without = means["skill"], means["baseline"]
        difference = "?" if with_skill is None or without is None else f"{with_skill - without:+.1f}"
        rows.append(
            f"| {case} | {'?' if with_skill is None else f'{with_skill:.1f}'}/{total} "
            f"| {'?' if without is None else f'{without:.1f}'}/{total} | {difference} "
            f"| {left_out['skill']} and {left_out['baseline']} "
            f"| {loaded} of {len(counted['skill'])} "
            f"| {verdict(counted['skill'], counted['baseline'], total)} |"
        )
    return "\n".join(rows)


def prepare_manual_run(cases: list[dict], out_dir: Path) -> None:
    """Build each case's project without skills, and print what to type in it."""
    for number, case in enumerate(cases, start=1):
        project_dir = out_dir / case["id"]
        # The session loads the skills from the plugin; copies in the project would list each twice.
        prepare_project(case, project_dir, install_skills=False)
        print(f"=== {number}/{len(cases)}: {case['id']} (expects {case.get('expect_skill') or 'no skill'})")
        print(f'cd "{project_dir}"')
        print(f'claude --plugin-dir "{FACTORY_ROOT}"')
        print(f"Prompt:\n{case['prompt']}\n")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Test whether Claude Code loads and follows Agent Factory skills. Previews by "
            "default; add --run to call Claude Code, which uses your model usage."
        )
    )
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES, help="cases JSON file")
    parser.add_argument("--case", action="append", help="run only this case id; repeatable")
    parser.add_argument("--model", default="sonnet", help="model for each run (default: sonnet)")
    parser.add_argument(
        "--max-budget-usd",
        type=float,
        default=0.50,
        help="spending cap passed to Claude Code for each run (default: 0.50)",
    )
    parser.add_argument("--repeats", type=int, default=1, help="runs per case (default: 1)")
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT,
        help=(
            "folder outside Agent Factory for scratch projects, transcripts and results "
            "(default: agent-factory-evals in the system's temporary folder)"
        ),
    )
    sides = parser.add_mutually_exclusive_group()
    sides.add_argument(
        "--baseline",
        action="store_true",
        help=(
            "also run each case that expects a skill with no skills installed, and compare "
            "the checks passed; roughly doubles the runs and the cost"
        ),
    )
    sides.add_argument(
        "--only-baseline",
        action="store_true",
        help="run only the side without skills, to find cases that are too easy before a comparison",
    )
    parser.add_argument(
        "--prepare",
        action="store_true",
        help=(
            "build the scratch projects and print the prompts for a manual run; calls no model. "
            "Uses the cases marked manual, unless --case is given"
        ),
    )
    parser.add_argument("--run", action="store_true", help="actually call Claude Code")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.repeats < 1:
        parser.error("--repeats must be at least 1")
    if args.max_budget_usd <= 0:
        parser.error("--max-budget-usd must be positive")
    if args.out.resolve().is_relative_to(FACTORY_ROOT):
        parser.error("--out must be outside the Agent Factory directory")
    if args.prepare and (args.run or args.baseline or args.only_baseline):
        parser.error("--prepare cannot be combined with --run, --baseline or --only-baseline")

    cases = load_cases(args.cases)
    if args.case:
        known = {case["id"] for case in cases}
        unknown = sorted(set(args.case) - known)
        if unknown:
            parser.error(f"unknown case: {', '.join(unknown)}")
        cases = [case for case in cases if case["id"] in args.case]
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir = args.out / stamp

    if args.prepare:
        prepare_manual_run([case for case in cases if args.case or case.get("manual")], out_dir)
        return 0

    # A case that expects no skill has nothing to compare against, so it gets no baseline.
    baselined = [case for case in cases if (args.baseline or args.only_baseline) and case.get("expect_skill")]
    if args.only_baseline:
        cases = baselined
    runs = (len(baselined) + (0 if args.only_baseline else len(cases))) * args.repeats
    ceiling = runs * args.max_budget_usd
    if not args.run:
        for case in cases:
            if args.only_baseline:
                print(f"WOULD RUN: {case['id']} without skills x{args.repeats}")
                continue
            expected = case.get("expect_skill") or "no skill"
            extra = f", plus x{args.repeats} without skills" if case in baselined else ""
            print(f"WOULD RUN: {case['id']} (expects {expected}) x{args.repeats}{extra}")
        print(
            f"Dry run: {runs} run(s) with {args.model}, each capped at ${args.max_budget_usd:.2f}; "
            f"at most ${ceiling:.2f} in total. Add --run to call Claude Code."
        )
        return 0

    if (args.baseline or args.only_baseline) and not os.environ.get("CLAUDE_CONFIG_DIR"):
        parser.error(
            "comparing with a baseline needs CLAUDE_CONFIG_DIR set to a separate folder, so that your own "
            "skills and hooks do not load on both sides; see docs/COMPATIBILITY-TESTS.md"
        )
    claude = shutil.which("claude")
    if claude is None:
        parser.error("the claude CLI was not found on PATH")
    out_dir.mkdir(parents=True)
    print(f"Running {runs} run(s), at most ${ceiling:.2f}. Output: {out_dir}")

    planned = [
        (case, repeat, baseline)
        for case in cases
        for repeat in range(1, args.repeats + 1)
        for baseline in ((True,) if args.only_baseline else (False, True) if case in baselined else (False,))
    ]
    results: list[dict] = []
    committed = 0.0
    for case, repeat, baseline in planned:
        # Claude Code can go over the cap of a run, so check the total before each one.
        if committed + args.max_budget_usd > ceiling + 1e-9:
            print(f"STOPPED: {len(planned) - len(results)} run(s) not started, to stay under ${ceiling:.2f}.")
            break
        work_root = out_dir / f"run{repeat}"
        work_root.mkdir(exist_ok=True)
        result = run_case(
            case,
            claude_command=[claude],
            model=args.model,
            max_budget_usd=args.max_budget_usd,
            work_root=work_root,
            baseline=baseline,
        )
        result["repeat"] = repeat
        results.append(result)
        # A run that reported no cost may have used its whole cap.
        committed += args.max_budget_usd if result["cost_usd"] is None else result["cost_usd"]
        label = " without skills" if baseline else ""
        print(f"{result['status']}: {case['id']}{label} (run {repeat})")

    (out_dir / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    table = summary_table(results)
    if baselined:
        table += "\n\n" + baseline_table(results)
    (out_dir / "summary.md").write_text(table + "\n", encoding="utf-8")
    print(table)
    spent = sum(result["cost_usd"] or 0 for result in results)
    print(f"Reported cost: ${spent:.2f}")
    # Baseline runs are measurements, not tests: only the runs with skills set the exit code.
    skill_runs = [result for result in results if result["variant"] == "skill"]
    complete = len(results) == len(planned)
    return 0 if complete and all(result["status"] == "PASS" for result in skill_runs) else 1


if __name__ == "__main__":
    sys.exit(main())
