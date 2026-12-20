#!/usr/bin/env python3
"""Check whether Claude Code loads and follows Agent Factory skills on real tasks.

Each case builds a fresh scratch project, installs skills with adopt.py, runs
`claude -p` on a prompt, and records whether the expected skill was listed
(discovered), loaded (activated), and whether the output passed the case's
checks. Previews by default; live runs cost model usage and need --run.
"""

from __future__ import annotations

import argparse
import datetime
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path


FACTORY_ROOT = Path(__file__).resolve().parents[1]
ADOPT = FACTORY_ROOT / "scripts" / "adopt.py"
DEFAULT_CASES = FACTORY_ROOT / "tests" / "agent-evals" / "cases.json"
SKILL_FILE_PATTERN = re.compile(r"skills[\\/]([^\\/]+)[\\/]SKILL\.md$", re.IGNORECASE)
GIT_IDENTITY = ["-c", "user.name=agent-eval", "-c", "user.email=agent-eval@example.invalid"]


def available_skills() -> list[str]:
    return sorted(path.parent.name for path in (FACTORY_ROOT / ".agents" / "skills").glob("*/SKILL.md"))


def load_cases(path: Path) -> list[dict]:
    cases = json.loads(path.read_text(encoding="utf-8"))["cases"]
    for case in cases:
        if case["skills"] == "all":
            case["skills"] = available_skills()
    return cases


def bare_skill_name(name: str) -> str:
    """Plugin skills appear as 'plugin:skill'; compare on the skill part."""
    return name.rsplit(":", 1)[-1]


def parse_transcript(lines: list[str]) -> dict:
    """Read a `claude -p --output-format stream-json` transcript."""
    listed: list[str] = []
    activated: list[str] = []
    result = None
    for line in lines:
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") == "system" and event.get("subtype") == "init":
            listed = [bare_skill_name(name) for name in event.get("skills") or []]
        elif event.get("type") == "assistant":
            for block in event.get("message", {}).get("content", []):
                if block.get("type") != "tool_use":
                    continue
                tool_input = block.get("input") or {}
                if block.get("name") == "Skill" and tool_input.get("skill"):
                    activated.append(bare_skill_name(tool_input["skill"]))
                elif block.get("name") == "Read":
                    match = SKILL_FILE_PATTERN.search(str(tool_input.get("file_path", "")))
                    if match:
                        activated.append(match.group(1))
        elif event.get("type") == "result":
            result = event
    return {
        "skills_listed": listed,
        "activated": list(dict.fromkeys(activated)),
        "cost_usd": (result or {}).get("total_cost_usd"),
        # No result event means the run was cut off, which is not a usable result.
        "is_error": result is None or bool(result.get("is_error")),
        "result_text": str((result or {}).get("result") or ""),
    }


def evaluate(case: dict, parsed: dict, project_dir: Path) -> dict:
    failed: list[str] = []
    passed = 0
    for check in case["checks"]:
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
    if case.get("expect_none"):
        unwanted = sorted(set(parsed["activated"]) & set(case["skills"]))
        activation_ok = not unwanted
        activated = bool(unwanted)
    else:
        activated = expected in parsed["activated"]
        activation_ok = activated

    if parsed["is_error"]:
        status = "ERROR"
    elif activation_ok and not failed:
        status = "PASS"
    else:
        status = "FAIL"
    return {
        "case": case["id"],
        "status": status,
        "discovered": None if expected is None else expected in parsed["skills_listed"],
        "activated": activated,
        "activated_skills": parsed["activated"],
        "checks_passed": passed,
        "checks_total": len(case["checks"]),
        "failed_checks": failed,
        "skills_loaded": len(parsed["skills_listed"]),
        "cost_usd": parsed["cost_usd"],
    }


def write_files(project_dir: Path, files: dict[str, str]) -> None:
    for name, content in files.items():
        path = project_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def prepare_project(case: dict, project_dir: Path) -> None:
    project_dir.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(project_dir)], check=True)
    if case.get("commit_files"):
        write_files(project_dir, case["commit_files"])
        subprocess.run(["git", "-C", str(project_dir), "add", "-A"], check=True)
        subprocess.run(
            ["git", "-C", str(project_dir), *GIT_IDENTITY, "commit", "-q", "-m", "Base for eval"],
            check=True,
        )
    write_files(project_dir, case.get("files", {}))
    adopt = [sys.executable, str(ADOPT), str(project_dir), "--agent", "claude-code", "--apply"]
    adopt += ["--skills", *case["skills"]]
    if case.get("templates"):
        adopt += ["--templates", *case["templates"]]
    subprocess.run(adopt, check=True, capture_output=True, text=True)


def run_case(
    case: dict,
    *,
    claude_command: list[str],
    model: str,
    max_budget_usd: float,
    work_root: Path,
    timeout_seconds: int = 600,
) -> dict:
    project_dir = work_root / case["id"]
    prepare_project(case, project_dir)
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
        "10",
        "--permission-mode",
        "acceptEdits",
        # Aim to load only the scratch project's settings and skills, not the user's own.
        # Unverified: check skills_loaded in the results to see what actually loaded.
        "--setting-sources",
        "project,local",
    ]
    try:
        completed = subprocess.run(
            command,
            cwd=project_dir,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
        )
        output = completed.stdout
    except subprocess.TimeoutExpired as error:
        output = error.stdout if isinstance(error.stdout, str) else ""
    (work_root / f"{case['id']}.jsonl").write_text(output, encoding="utf-8")
    result = evaluate(case, parse_transcript(output.splitlines()), project_dir)
    result["project_dir"] = str(project_dir)
    return result


def summary_table(results: list[dict]) -> str:
    rows = [
        "| Case | Status | Discovered | Activated | Checks | Skills loaded | Cost (USD) |",
        "|---|---|---|---|---|---|---|",
    ]
    for result in results:
        cost = "?" if result["cost_usd"] is None else f"{result['cost_usd']:.2f}"
        rows.append(
            f"| {result['case']} | {result['status']} | {result['discovered']} | {result['activated']} "
            f"| {result['checks_passed']}/{result['checks_total']} | {result['skills_loaded']} | {cost} |"
        )
    return "\n".join(rows)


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
        default=FACTORY_ROOT / "eval-results",
        help="folder for scratch projects, transcripts and results (default: eval-results/)",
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

    cases = load_cases(args.cases)
    if args.case:
        known = {case["id"] for case in cases}
        unknown = sorted(set(args.case) - known)
        if unknown:
            parser.error(f"unknown case: {', '.join(unknown)}")
        cases = [case for case in cases if case["id"] in args.case]

    runs = len(cases) * args.repeats
    ceiling = runs * args.max_budget_usd
    if not args.run:
        for case in cases:
            expected = case.get("expect_skill") or "no skill"
            print(f"WOULD RUN: {case['id']} (expects {expected}) x{args.repeats}")
        print(
            f"Dry run: {runs} run(s) with {args.model}, each capped at ${args.max_budget_usd:.2f}; "
            f"at most ${ceiling:.2f} in total. Add --run to call Claude Code."
        )
        return 0

    claude = shutil.which("claude")
    if claude is None:
        parser.error("the claude CLI was not found on PATH")
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir = args.out / stamp
    out_dir.mkdir(parents=True)
    print(f"Running {runs} run(s), at most ${ceiling:.2f}. Output: {out_dir}")

    results = []
    for case in cases:
        for repeat in range(1, args.repeats + 1):
            work_root = out_dir / f"run{repeat}"
            work_root.mkdir(exist_ok=True)
            result = run_case(
                case,
                claude_command=[claude],
                model=args.model,
                max_budget_usd=args.max_budget_usd,
                work_root=work_root,
            )
            result["repeat"] = repeat
            results.append(result)
            print(f"{result['status']}: {case['id']} (run {repeat})")

    (out_dir / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    table = summary_table(results)
    (out_dir / "summary.md").write_text(table + "\n", encoding="utf-8")
    print(table)
    spent = sum(result["cost_usd"] or 0 for result in results)
    print(f"Reported cost: ${spent:.2f}")
    return 0 if all(result["status"] == "PASS" for result in results) else 1


if __name__ == "__main__":
    sys.exit(main())
