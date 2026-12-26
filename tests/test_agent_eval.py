from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "agent_eval"
SCRIPT = ROOT / "scripts" / "agent_eval.py"
SPEC = importlib.util.spec_from_file_location("agent_eval", SCRIPT)
agent_eval = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(agent_eval)


def transcript(name: str) -> list[str]:
    return (FIXTURES / name).read_text(encoding="utf-8").splitlines()


class ParseTranscriptTests(unittest.TestCase):
    def test_listed_but_not_activated(self) -> None:
        parsed = agent_eval.parse_transcript(transcript("not_activated.jsonl"))

        self.assertIn("api-design", parsed["skills_listed"])
        self.assertEqual(parsed["activated"], [])
        self.assertAlmostEqual(parsed["cost_usd"], 0.70)
        self.assertFalse(parsed["is_error"])

    def test_skill_tool_counts_as_activation(self) -> None:
        parsed = agent_eval.parse_transcript(transcript("activated_skill_tool.jsonl"))

        self.assertEqual(parsed["activated"], ["api-design"])

    def test_plugin_prefix_is_removed(self) -> None:
        parsed = agent_eval.parse_transcript(transcript("activated_plugin_prefix.jsonl"))

        self.assertEqual(parsed["activated"], ["api-design"])
        self.assertIn("api-design", parsed["skills_listed"])

    def test_reading_skill_file_counts_as_activation(self) -> None:
        parsed = agent_eval.parse_transcript(transcript("activated_read_file.jsonl"))

        self.assertEqual(parsed["activated"], ["api-design"])

    def test_error_result_is_reported(self) -> None:
        parsed = agent_eval.parse_transcript(transcript("error_result.jsonl"))

        self.assertTrue(parsed["is_error"])
        self.assertIn("Credit balance", parsed["result_text"])

    def test_missing_result_event_is_an_error(self) -> None:
        parsed = agent_eval.parse_transcript(transcript("not_activated.jsonl")[:2])

        self.assertTrue(parsed["is_error"])


class EvaluateTests(unittest.TestCase):
    def setUp(self) -> None:
        self._temporary = tempfile.TemporaryDirectory()
        self.project = Path(self._temporary.name)

    def tearDown(self) -> None:
        self._temporary.cleanup()

    def test_positive_case_passes_when_activated_and_checks_match(self) -> None:
        (self.project / "api.md").write_text("Returns 403. Idempotency-Key. Additive.", encoding="utf-8")
        case = {
            "id": "c",
            "skills": ["api-design"],
            "expect_skill": "api-design",
            "checks": [
                {"label": "auth", "file": "api.md", "pattern": "403"},
                {"label": "idem", "file": "api.md", "pattern": "idempoten"},
            ],
        }
        parsed = agent_eval.parse_transcript(transcript("activated_skill_tool.jsonl"))

        result = agent_eval.evaluate(case, parsed, self.project)

        self.assertTrue(result["discovered"])
        self.assertTrue(result["activated"])
        self.assertEqual(result["checks_passed"], 2)
        self.assertEqual(result["status"], "PASS")

    def test_not_activated_fails_even_if_output_is_good(self) -> None:
        (self.project / "api.md").write_text("403", encoding="utf-8")
        case = {
            "id": "c",
            "skills": ["api-design"],
            "expect_skill": "api-design",
            "checks": [{"label": "auth", "file": "api.md", "pattern": "403"}],
        }
        parsed = agent_eval.parse_transcript(transcript("not_activated.jsonl"))

        result = agent_eval.evaluate(case, parsed, self.project)

        self.assertFalse(result["activated"])
        self.assertEqual(result["status"], "FAIL")

    def test_missing_output_file_fails_its_check(self) -> None:
        case = {
            "id": "c",
            "skills": ["api-design"],
            "expect_skill": "api-design",
            "checks": [{"label": "auth", "file": "api.md", "pattern": "403"}],
        }
        parsed = agent_eval.parse_transcript(transcript("activated_skill_tool.jsonl"))

        result = agent_eval.evaluate(case, parsed, self.project)

        self.assertEqual(result["checks_passed"], 0)
        self.assertEqual(result["failed_checks"], ["auth (api.md missing)"])
        self.assertEqual(result["status"], "FAIL")

    def test_check_without_file_reads_final_reply(self) -> None:
        case = {
            "id": "c",
            "skills": ["api-design"],
            "expect_skill": "api-design",
            "checks": [{"label": "reply", "file": None, "pattern": "done"}],
        }
        parsed = agent_eval.parse_transcript(transcript("activated_skill_tool.jsonl"))

        result = agent_eval.evaluate(case, parsed, self.project)

        self.assertEqual(result["checks_passed"], 1)

    def test_ran_check_needs_a_command_that_really_ran(self) -> None:
        """A reply can name a test command that was refused, so a claim is not enough."""
        case = {"id": "x", "skills": [], "checks": [{"label": "ran the tests", "ran": r"unittest[\s\S]*FAILED"}]}

        def lines(denied: list[dict]) -> list[str]:
            return [json.dumps(event) for event in (
                {"type": "assistant", "message": {"content": [
                    {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "python -m unittest"}}]}},
                {"type": "user", "message": {"content": [
                    {"type": "tool_result", "tool_use_id": "t1", "is_error": True,
                     "content": [{"type": "text", "text": "Ran 1 test\nFAILED (failures=1)"}]}]}},
                {"type": "user", "message": {"content": "plain text"}},
                {"type": "result", "is_error": False, "permission_denials": denied,
                 "result": "python -m unittest FAILED"},
            )]

        for denied, passed in (([], 1), ([{"tool_use_id": "t1"}], 0)):
            with self.subTest(denied=denied):
                result = agent_eval.evaluate(case, agent_eval.parse_transcript(lines(denied)), self.project)
                self.assertEqual(result["checks_passed"], passed)

    def test_unrelated_case_fails_when_an_installed_skill_activates(self) -> None:
        case = {"id": "c", "skills": ["api-design"], "expect_none": True, "checks": []}
        parsed = agent_eval.parse_transcript(transcript("activated_skill_tool.jsonl"))

        result = agent_eval.evaluate(case, parsed, self.project)

        self.assertEqual(result["status"], "FAIL")

    def test_unrelated_case_passes_when_nothing_activates(self) -> None:
        case = {"id": "c", "skills": ["api-design"], "expect_none": True, "checks": []}
        parsed = agent_eval.parse_transcript(transcript("not_activated.jsonl"))

        result = agent_eval.evaluate(case, parsed, self.project)

        self.assertEqual(result["status"], "PASS")

    def test_plugin_run_does_not_count_the_built_in_skill_with_the_same_name(self) -> None:
        """Claude Code has a code-review skill too. Only the full name says which one was loaded."""
        case = {"id": "c", "skills": ["code-review"], "expect_skill": "code-review", "plugin": True, "checks": []}
        for name, expected in (("code-review", False), ("other:code-review", False), ("agent-factory:code-review", True)):
            lines = [json.dumps(event) for event in (
                {"type": "system", "subtype": "init", "skills": [name]},
                {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t1", "name": "Skill", "input": {"skill": name}}]}},
                {"type": "result", "is_error": False, "result": "done"},
            )]
            with self.subTest(name=name):
                result = agent_eval.evaluate(case, agent_eval.parse_transcript(lines), self.project)
                self.assertEqual((result["discovered"], result["activated"]), (expected, expected))
                self.assertEqual(result["status"], "PASS" if expected else "FAIL")

    def test_model_error_is_reported_as_error(self) -> None:
        case = {"id": "c", "skills": ["api-design"], "expect_skill": "api-design", "checks": []}
        parsed = agent_eval.parse_transcript(transcript("error_result.jsonl"))

        result = agent_eval.evaluate(case, parsed, self.project)

        self.assertEqual(result["status"], "ERROR")

    def test_baseline_status_depends_only_on_checks(self) -> None:
        (self.project / "api.md").write_text("403", encoding="utf-8")
        case = {
            "id": "c",
            "skills": ["api-design"],
            "expect_skill": "api-design",
            "checks": [{"label": "auth", "file": "api.md", "pattern": "403"}],
        }
        parsed = agent_eval.parse_transcript(transcript("not_activated.jsonl"))

        result = agent_eval.evaluate(case, parsed, self.project, baseline=True)

        self.assertEqual(result["variant"], "baseline")
        self.assertIsNone(result["discovered"])
        self.assertFalse(result["activated"])
        self.assertEqual(result["status"], "PASS")


def fake_result(case: str, variant: str, passed: int, status: str = "FAIL") -> dict:
    return {
        "case": case,
        "variant": variant,
        "status": status,
        "discovered": None,
        "activated": False,
        "checks_passed": passed,
        "checks_total": 4,
        "skills_loaded": 0,
        "cost_usd": 0.1,
    }


class BaselineTableTests(unittest.TestCase):
    def test_averages_repeats_and_shows_the_difference(self) -> None:
        results = [
            fake_result("c", "skill", 4, "PASS"),
            fake_result("c", "baseline", 1),
            fake_result("c", "skill", 3),
            fake_result("c", "baseline", 2),
        ]

        table = agent_eval.baseline_table(results)

        self.assertIn("| c | 3.5/4 | 1.5/4 | +2.0 | 0 and 0 |", table)

    def test_error_runs_are_left_out(self) -> None:
        results = [
            fake_result("c", "skill", 4, "PASS"),
            fake_result("c", "baseline", 0, "ERROR"),
        ]

        table = agent_eval.baseline_table(results)

        self.assertIn("| c | 4.0/4 | ?/4 | ? | 0 and 1 |", table)

    def test_total_is_right_when_the_first_run_was_not_scored(self) -> None:
        unscored = {**fake_result("c", "skill", 0, "ERROR"), "checks_total": 0}

        table = agent_eval.baseline_table([unscored, fake_result("c", "skill", 4), fake_result("c", "baseline", 2)])

        self.assertIn("| c | 4.0/4 | 2.0/4 | +2.0 | 1 and 0 |", table)

    def test_verdict_needs_enough_runs_and_a_clear_difference(self) -> None:
        for with_skill, without, expected in (
            ([10] * 4, [0] * 4, "too few runs"),
            ([10] * 5, [5] * 5, "helps"),
            ([5] * 5, [10] * 5, "worse"),
            ([10] * 5, [9] * 5, "no clear difference"),  # sure, but less than 15% of the checks
            ([10, 10, 10, 2, 2], [5, 5, 5, 5, 5], "no clear difference"),  # large, but may be luck
            ([7] * 5, [7] * 5, "no clear difference"),
            ([], [5] * 5, "too few runs"),
        ):
            with self.subTest(with_skill=with_skill, without=without):
                self.assertEqual(agent_eval.verdict(with_skill, without, 10), expected)

    def test_a_difference_of_exactly_the_minimum_is_enough(self) -> None:
        # 76 and 64 points in 20 runs differ by 0.6 of 4 checks: exactly 15%, but slightly less in floating point.
        self.assertEqual(agent_eval.verdict([4] * 16 + [3] * 4, [4] * 4 + [3] * 16, 4), "helps")
        self.assertEqual(agent_eval.verdict([4] * 15 + [3] * 5, [4] * 4 + [3] * 16, 4), "no clear difference")

    def test_chance_counts_every_way_to_split_the_runs(self) -> None:
        # Of the 252 ways to split ten runs, only the real one and its mirror differ this much.
        self.assertAlmostEqual(agent_eval.chance_of_difference([1] * 5, [0] * 5), 2 / 252)
        self.assertEqual(agent_eval.chance_of_difference([3] * 5, [3] * 5), 1)
        # Fast for many runs too: there are about 10**17 ways to split sixty.
        self.assertLess(agent_eval.chance_of_difference([9] * 30, [8] * 30), 1e-9)

    def test_table_shows_how_often_the_skill_loaded(self) -> None:
        """Without the skill loaded, a run compares Claude Code with itself. Only runs that count for the verdict count here."""
        loaded = {**fake_result("c", "skill", 4), "activated": True}
        cut_off = {**fake_result("c", "skill", 0, "ERROR"), "activated": True}

        table = agent_eval.baseline_table([loaded, fake_result("c", "skill", 4), cut_off, fake_result("c", "baseline", 2)])

        self.assertIn("| Skill loaded | Verdict |", table)
        self.assertIn("| 1 and 0 | 1 of 2 | too few runs |", table)

    def test_cases_without_a_baseline_are_not_listed(self) -> None:
        table = agent_eval.baseline_table([fake_result("only-skill", "skill", 4, "PASS")])

        self.assertNotIn("only-skill", table)


class CasesFileTests(unittest.TestCase):
    def test_cases_cover_every_skill_and_are_well_formed(self) -> None:
        cases = agent_eval.load_cases(ROOT / "tests" / "agent-evals" / "cases.json")
        all_skills = agent_eval.available_skills()
        ids = [case["id"] for case in cases]

        self.assertEqual(len(ids), len(set(ids)), "case ids must be unique")
        self.assertEqual({case.get("expect_skill") for case in cases} - {None}, set(all_skills))
        self.assertTrue(any(case.get("expect_none") for case in cases))
        for case in cases:
            with self.subTest(case=case["id"]):
                self.assertTrue(set(case["skills"]) <= set(all_skills))
                if case.get("expect_skill"):
                    self.assertIn(case["expect_skill"], case["skills"])
                for check in case["checks"]:
                    self.assertEqual("ran" in check, "file" not in check)
                    re.compile(check["ran"] if "ran" in check else check["pattern"])


class RunTests(unittest.TestCase):
    def test_dry_run_is_default_and_calls_nothing(self) -> None:
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--case", "api-design-positive"],
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Dry run", result.stdout)
        self.assertIn("api-design-positive", result.stdout)
        self.assertIn("at most $0.50", result.stdout)

    def test_dry_run_counts_baseline_runs_in_the_ceiling(self) -> None:
        result = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--case",
                "api-design-positive",
                "--case",
                "no-skill-unrelated",
                "--baseline",
            ],
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("api-design-positive (expects api-design) x1, plus x1 without skills", result.stdout)
        self.assertIn("no-skill-unrelated (expects no skill) x1\n", result.stdout)
        self.assertIn("3 run(s)", result.stdout)
        self.assertIn("at most $1.50", result.stdout)

    def test_baseline_runs_do_not_set_the_exit_code(self) -> None:
        calls = []

        def fake_run_case(case: dict, *, baseline: bool = False, **_: object) -> dict:
            calls.append(baseline)
            # The run with the skill passes; the baseline fails its checks.
            return fake_result(case["id"], "baseline" if baseline else "skill", 1 if baseline else 4,
                               "FAIL" if baseline else "PASS")

        original_run_case, original_which = agent_eval.run_case, agent_eval.shutil.which
        agent_eval.run_case = fake_run_case
        agent_eval.shutil.which = lambda name: "claude"
        os.environ["CLAUDE_CONFIG_DIR"] = "empty"
        try:
            with tempfile.TemporaryDirectory() as temporary:
                with contextlib.redirect_stdout(io.StringIO()):
                    code = agent_eval.main(
                        ["--case", "api-design-positive", "--baseline", "--run", "--out", temporary]
                    )
                summary = next(Path(temporary).glob("*/summary.md")).read_text(encoding="utf-8")
        finally:
            agent_eval.run_case, agent_eval.shutil.which = original_run_case, original_which
            del os.environ["CLAUDE_CONFIG_DIR"]

        self.assertEqual(calls, [False, True])
        self.assertEqual(code, 0)
        self.assertIn("| api-design-positive | 4.0/4 | 1.0/4 | +3.0 | 0 and 0 |", summary)

    def test_only_baseline_runs_just_the_side_without_skills(self) -> None:
        calls = []

        def fake_run_case(case: dict, *, baseline: bool = False, **_: object) -> dict:
            calls.append((case["id"], baseline))
            return fake_result(case["id"], "baseline", 1)

        output = io.StringIO()
        with (
            tempfile.TemporaryDirectory() as temporary,
            mock.patch.object(agent_eval, "run_case", fake_run_case),
            mock.patch.object(agent_eval.shutil, "which", return_value="claude"),
            mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": "empty"}),
            contextlib.redirect_stdout(output),
        ):
            code = agent_eval.main(
                ["--case", "api-design-positive", "--case", "no-skill-unrelated", "--only-baseline",
                 "--repeats", "2", "--run", "--out", temporary]
            )

        # A case that expects no skill has nothing to compare, as with --baseline.
        self.assertEqual(calls, [("api-design-positive", True)] * 2)
        self.assertEqual(code, 0)
        self.assertIn("Running 2 run(s), at most $1.00", output.getvalue())
        self.assertIn("| api-design-positive | ?/4 | 1.0/4 | ? |", output.getvalue())

    def test_only_baseline_preview_counts_one_side(self) -> None:
        with contextlib.redirect_stdout(io.StringIO()) as output:
            agent_eval.main(["--case", "api-design-positive", "--only-baseline", "--repeats", "3", "--max-budget-usd", "1"])

        self.assertIn("api-design-positive without skills x3", output.getvalue())
        self.assertIn("3 run(s)", output.getvalue())
        self.assertIn("at most $3.00", output.getvalue())

    def test_stops_before_a_run_that_could_pass_the_ceiling(self) -> None:
        """Claude Code can overshoot the cap of one run, so the total needs its own stop."""
        for cost, expected_runs in ((0.70, 2), (None, 3), (0.10, 3)):
            calls = []

            def fake_run_case(case: dict, **_: object) -> dict:
                calls.append(case["id"])
                return {**fake_result(case["id"], "skill", 4, "PASS"), "cost_usd": cost}

            output = io.StringIO()
            with (
                self.subTest(cost=cost),
                tempfile.TemporaryDirectory() as temporary,
                mock.patch.object(agent_eval, "run_case", fake_run_case),
                mock.patch.object(agent_eval.shutil, "which", return_value="claude"),
                contextlib.redirect_stdout(output),
            ):
                code = agent_eval.main(
                    ["--case", "api-design-positive", "--repeats", "3", "--run", "--out", temporary]
                )
                self.assertEqual(len(calls), expected_runs)
                self.assertEqual("STOPPED" in output.getvalue(), expected_runs < 3)
                self.assertEqual(code, 0 if expected_runs == 3 else 1)
                self.assertTrue(list(Path(temporary).glob("*/summary.md")), "results must be kept")

    def test_live_baseline_needs_a_separate_configuration_folder(self) -> None:
        """Personal skills and hooks would load on both sides and hide the difference."""
        errors = io.StringIO()
        with mock.patch.dict(os.environ), contextlib.redirect_stderr(errors):
            os.environ.pop("CLAUDE_CONFIG_DIR", None)
            for option in ("--baseline", "--only-baseline"):
                with mock.patch.object(agent_eval, "run_case") as run, self.assertRaises(SystemExit):
                    agent_eval.main(["--case", "api-design-positive", option, "--run"])
                run.assert_not_called()
        self.assertIn("CLAUDE_CONFIG_DIR", errors.getvalue())

    def test_default_output_folder_is_one_adopt_accepts(self) -> None:
        """adopt.py refuses a target inside the factory, so scratch projects must go elsewhere."""
        default = agent_eval.build_parser().parse_args([]).out

        self.assertFalse(default.resolve().is_relative_to(ROOT))

    def test_output_folder_inside_the_factory_is_rejected(self) -> None:
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--out", str(ROOT / "eval-results")],
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(result.returncode, 2)
        self.assertIn("--out must be outside", result.stderr)

    def test_prepare_builds_projects_without_skills_and_prints_the_prompts(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            result = subprocess.run(
                [sys.executable, str(SCRIPT), "--prepare", "--out", temporary],
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            manual = [case for case in agent_eval.load_cases(agent_eval.DEFAULT_CASES) if case.get("manual")]
            self.assertEqual(len(manual), 9)
            for case in manual:
                with self.subTest(case=case["id"]):
                    self.assertIn(case["prompt"], result.stdout)
                    project = next(Path(temporary).glob(f"*/{case['id']}"))
                    self.assertTrue((project / ".git").is_dir())
                    # The skills must come from the plugin, or each would be listed twice.
                    self.assertFalse((project / ".claude").exists())
            self.assertIn("--plugin-dir", result.stdout)
            self.assertTrue(next(Path(temporary).glob("*/debugging-positive/test_cart.py")).is_file())

    def test_project_has_its_own_claude_md_hidden_from_git(self) -> None:
        # Without one, Claude Code reads any AGENTS.md in a folder above, such as the user's home.
        case = {"id": "x", "skills": [], "commit_files": {"a.py": "a = 1\n"}, "files": {"a.py": "a = 2\n"}}
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary) / "x"
            agent_eval.prepare_project(case, project, install_skills=False)

            self.assertTrue((project / "CLAUDE.md").is_file())
            status = subprocess.run(
                ["git", "-C", str(project), "status", "--porcelain"], capture_output=True, text=True, check=True
            )
            self.assertEqual(status.stdout.split(), ["M", "a.py"])

    def test_prepare_with_a_case_builds_only_that_one(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            result = subprocess.run(
                [sys.executable, str(SCRIPT), "--prepare", "--case", "release-positive", "--out", temporary],
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual([path.name for path in Path(temporary).glob("*/*")], ["release-positive"])

    def test_prepare_cannot_be_combined_with_run_or_baseline(self) -> None:
        for option in ("--run", "--baseline", "--only-baseline"):
            with self.subTest(option=option), contextlib.redirect_stderr(io.StringIO()) as stderr:
                with self.assertRaises(SystemExit):
                    agent_eval.main(["--prepare", option])
                self.assertIn("--prepare cannot be combined", stderr.getvalue())

    def test_unknown_case_is_rejected(self) -> None:
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--case", "nope"],
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unknown case", result.stderr)

    def test_run_case_end_to_end_with_fake_claude(self) -> None:
        case = next(
            case
            for case in agent_eval.load_cases(ROOT / "tests" / "agent-evals" / "cases.json")
            if case["id"] == "pr-ticket-quality-positive"
        )
        os.environ["FAKE_TRANSCRIPT"] = str(FIXTURES / "not_activated.jsonl")
        os.environ["FAKE_FILES"] = json.dumps({"pr.md": "## Summary\nRoot cause: x\nTests: not run\nEnvironment: local"})
        try:
            with tempfile.TemporaryDirectory() as temporary:
                result = agent_eval.run_case(
                    case,
                    claude_command=[sys.executable, str(FIXTURES / "fake_claude.py")],
                    model="sonnet",
                    max_budget_usd=0.25,
                    work_root=Path(temporary),
                )
                project = Path(result["project_dir"])
                arguments = json.loads((project / "fake_claude_args.json").read_text(encoding="utf-8"))
                installed = (project / ".claude" / "skills" / "pr-ticket-quality" / "SKILL.md").is_file()
                committed = subprocess.run(
                    ["git", "-C", str(project), "status", "--porcelain"],
                    capture_output=True,
                    text=True,
                    check=True,
                ).stdout
        finally:
            del os.environ["FAKE_TRANSCRIPT"], os.environ["FAKE_FILES"]

        self.assertTrue(installed)
        self.assertIn("user_profile.py", committed, "the case's change must be left uncommitted")
        self.assertIn("--max-budget-usd", arguments)
        self.assertEqual(arguments[arguments.index("--max-budget-usd") + 1], "0.25")
        self.assertEqual(arguments[arguments.index("--model") + 1], "sonnet")
        self.assertEqual(arguments[arguments.index("--max-turns") + 1], "30")
        self.assertIn("--strict-mcp-config", arguments)
        for rule in ("Bash(python -m unittest *)", "Bash(python -m pytest *)"):
            self.assertIn(rule, arguments[arguments.index("--allowedTools") + 1])
        self.assertEqual(result["checks_passed"], 4)
        self.assertFalse(result["activated"])
        self.assertEqual(result["status"], "FAIL")

    def run_scored(self, scorer: str, **more: object) -> tuple[dict, list[str], str]:
        """Run a case that has folders and a hidden scorer; also give the arguments and the git status."""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name, text in {
                "app/a.py": "a = 1\n", "app/b.py": "b = 1\n", "app/__pycache__/a.pyc": "x",
                "commit/b.py": "b = 2\n", "work/a.py": "a = 2\n", "score.py": scorer,
            }.items():
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text(text, encoding="utf-8")
                # As in a fresh clone. Git misses a change in a file with the same size and time.
                os.utime(root / name, (1_700_000_000, 1_700_000_000))
            (root / "cases.json").write_text(json.dumps({"cases": [{
                "id": "c", "skills": [], "expect_skill": "api-design", "prompt": "p", "base": "app",
                "commit": "commit", "work": "work", "score": "score.py",
                "checks": [{"label": "reply", "file": None, "pattern": "."}], **more,
            }]}), encoding="utf-8")
            environment = {"FAKE_TRANSCRIPT": str(FIXTURES / "activated_skill_tool.jsonl"), "FAKE_FILES": "{}"}
            with mock.patch.dict(os.environ, environment):
                result = agent_eval.run_case(
                    agent_eval.load_cases(root / "cases.json")[0],
                    claude_command=[sys.executable, str(FIXTURES / "fake_claude.py")],
                    model="sonnet", max_budget_usd=0.25, work_root=root / "out", baseline=True,
                )
            project = Path(result["project_dir"])
            arguments = json.loads((project / "fake_claude_args.json").read_text(encoding="utf-8"))
            status = subprocess.run(
                ["git", "-C", str(project), "status", "--porcelain"], capture_output=True, text=True, check=True
            ).stdout
            self.assertFalse((project / "score.py").exists(), "the agent must not see the scoring")
            self.assertFalse((project / "__pycache__").exists())
        return result, arguments, status

    def test_case_with_folders_and_a_hidden_scorer(self) -> None:
        scorer = (
            "import json, pathlib, sys\n"
            "case, project = sys.argv[1], pathlib.Path(sys.argv[2])\n"
            "print(json.dumps({'id': case == 'c', 'work': 'a = 2' in (project / 'a.py').read_text(),"
            " 'commit': 'b = 2' in (project / 'b.py').read_text(), 'no': False}))\n"
        )

        result, arguments, status = self.run_scored(scorer, max_turns=60)

        self.assertEqual((result["checks_passed"], result["checks_total"]), (4, 5))
        self.assertEqual(result["failed_checks"], ["no"])
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(arguments[arguments.index("--max-turns") + 1], "60")
        self.assertIn(" M a.py", status)
        self.assertNotIn("b.py", status)

    def test_scorer_that_breaks_is_an_error_and_not_a_low_score(self) -> None:
        for scorer in ("raise SystemExit('broken')", "print('not json')", "print('{}')", "print('[1]')", "print('{\"a\": 1}')"):
            with self.subTest(scorer=scorer), contextlib.redirect_stderr(io.StringIO()) as stderr:
                result, _, _ = self.run_scored(scorer)
                self.assertEqual(result["status"], "ERROR")
                self.assertIn("scoring c failed", stderr.getvalue())
                self.assertEqual("broken" in stderr.getvalue(), "broken" in scorer, "the real error must be shown")

    def test_plugin_case_loads_a_copy_of_the_plugin_without_the_scoring(self) -> None:
        """The agent sees where a skill was loaded from, so the plugin must not come from this repository."""
        case = {"id": "c", "skills": ["debugging"], "expect_skill": "debugging", "plugin": True, "prompt": "p", "checks": []}
        environment = {"FAKE_TRANSCRIPT": str(FIXTURES / "not_activated.jsonl"), "FAKE_FILES": "{}"}
        for baseline in (False, True):
            with self.subTest(baseline=baseline), tempfile.TemporaryDirectory() as temporary, mock.patch.dict(os.environ, environment):
                for _ in range(2):  # the second run uses the same copy
                    result = agent_eval.run_case(
                        case, claude_command=[sys.executable, str(FIXTURES / "fake_claude.py")],
                        model="sonnet", max_budget_usd=0.25, work_root=Path(temporary), baseline=baseline,
                    )
                project = Path(result["project_dir"])
                arguments = json.loads((project / "fake_claude_args.json").read_text(encoding="utf-8"))
                self.assertFalse((project / ".claude").exists(), "the plugin already has the skills")
                self.assertEqual("--plugin-dir" in arguments, not baseline)
                if not baseline:
                    plugin = Path(arguments[arguments.index("--plugin-dir") + 1])
                    self.assertTrue(plugin.is_relative_to(temporary))
                    self.assertEqual({path.name for path in plugin.iterdir()}, {".claude-plugin", ".agents", "hooks"})
                    self.assertTrue((plugin / ".agents/skills/security-code-review/checklists/business-logic.md").is_file())
                    self.assertEqual(
                        json.loads((plugin / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))["name"],
                        agent_eval.PLUGIN_NAME,
                    )

    def test_baseline_run_installs_no_skills(self) -> None:
        case = next(
            case
            for case in agent_eval.load_cases(ROOT / "tests" / "agent-evals" / "cases.json")
            if case["id"] == "pr-ticket-quality-positive"
        )
        os.environ["FAKE_TRANSCRIPT"] = str(FIXTURES / "not_activated.jsonl")
        os.environ["FAKE_FILES"] = json.dumps({"pr.md": "## Summary\nRoot cause: x\nTests: not run\nEnvironment: local"})
        try:
            with tempfile.TemporaryDirectory() as temporary:
                result = agent_eval.run_case(
                    case,
                    claude_command=[sys.executable, str(FIXTURES / "fake_claude.py")],
                    model="sonnet",
                    max_budget_usd=0.25,
                    work_root=Path(temporary),
                    baseline=True,
                )
                project = Path(result["project_dir"])
                has_skills = (project / ".claude").exists()
                has_case_files = (project / "user_profile.py").is_file()
                transcript_saved = (Path(temporary) / "pr-ticket-quality-positive-baseline.jsonl").is_file()
        finally:
            del os.environ["FAKE_TRANSCRIPT"], os.environ["FAKE_FILES"]

        # The agent sees the path of its project, so that must not name the skill or the side of the comparison.
        self.assertRegex(project.relative_to(temporary).as_posix(), r"^project-[0-9a-f]{8}$")
        self.assertFalse(has_skills)
        self.assertTrue(has_case_files)
        self.assertTrue(transcript_saved)
        self.assertEqual(result["variant"], "baseline")
        self.assertEqual(result["checks_passed"], 4)
        self.assertEqual(result["status"], "PASS")


if __name__ == "__main__":
    unittest.main()
