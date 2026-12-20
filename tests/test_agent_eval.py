from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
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

    def test_model_error_is_reported_as_error(self) -> None:
        case = {"id": "c", "skills": ["api-design"], "expect_skill": "api-design", "checks": []}
        parsed = agent_eval.parse_transcript(transcript("error_result.jsonl"))

        result = agent_eval.evaluate(case, parsed, self.project)

        self.assertEqual(result["status"], "ERROR")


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
                    re.compile(check["pattern"])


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
        self.assertEqual(result["checks_passed"], 4)
        self.assertFalse(result["activated"])
        self.assertEqual(result["status"], "FAIL")


if __name__ == "__main__":
    unittest.main()
