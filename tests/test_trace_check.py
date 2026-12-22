from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TRACE_CHECK = ROOT / "scripts" / "trace_check.py"

REQUIREMENTS = """# Requirements

| ID | Requirement | Priority | Rationale/source | Acceptance check |
|---|---|---|---|---|
| REQ-001 | Users can sign in. | Must | | AC-001 |
| REQ-002 | Users can reset a password. | Must | | AC-002 |
"""

NFRS = """
| ID | Quality | Target/threshold | Workload or condition | Measurement |
|---|---|---|---|---|
| NFR-001 | Performance | p95 under 2 s | 10k orders | RUM over 7 days |
| NFR-002 | Availability | 99.9% monthly | all regions | uptime monitor |
"""

SPEC = """# Spec

## 3. Decisions

| ID | Decision/status | Rationale and evidence | Alternatives | Owner/date |
|---|---|---|---|---|
| DES-001 | Accepted | | | |
| DES-002 | Accepted | | | |

DES-003 (Accepted) Serve static files from a CDN.

### DES-004 Two regions

## 10. Acceptance criteria and traceability

| Requirement | Design decision/component | Acceptance criterion | Verification/test |
|---|---|---|---|
| REQ-001 | DES-001 / auth service | AC-001: valid login succeeds | TEST-001 |
| REQ-002 | DES-002 / mailer | AC-002: reset email arrives | TEST-002 |
"""

NFR_SPEC_ROWS = (
    "| NFR-001 | DES-003 / CDN | AC-003: p95 under 2 s | TEST-003 |\n"
    "| NFR-002 | DES-004 / two regions | AC-004: 99.9% monthly | TEST-004 |\n"
)

THREATS = """# Threat model

| ID | Asset/boundary | Threat or abuse case | Likelihood/impact | Existing control | Gap/owner |
|---|---|---|---|---|---|
| THR-001 | login | Credential stuffing | High | CTRL-001 | |
| THR-002 | mailer | Email abuse | Low | | Security team |
| THR-003 | tools | Prompt injection | | | N/A: no model in this service |
"""


class TraceCheckCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.target = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.target)

    def write(self, name: str, text: str) -> None:
        (self.target / name).write_text(text, encoding="utf-8")

    def run_check(self) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(TRACE_CHECK), str(self.target)],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_complete_project_passes(self) -> None:
        self.write("requirements.md", REQUIREMENTS)
        self.write("spec.md", SPEC)
        self.write("security-threat-model.md", THREATS)

        result = self.run_check()

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("2 requirements and 3 threats", result.stdout)

    def test_unfilled_factory_templates_report_requirements_and_threats(self) -> None:
        shutil.copy(ROOT / "templates" / "requirements.md", self.target / "requirements.md")
        shutil.copy(ROOT / "templates" / "specification.md", self.target / "spec.md")
        shutil.copy(ROOT / "templates" / "security-threat-model.md", self.target / "security-threat-model.md")

        result = self.run_check()

        self.assertEqual(result.returncode, 1)
        # The spec template's row names DES-001, AC-001 and TEST-001, but the rows are not filled in.
        self.assertIn("REQ-001 in requirements.md still has template text ([observable behavior])", result.stdout)
        self.assertIn("NFR-001 in requirements.md has no target", result.stdout)
        self.assertIn("REQ-001 in spec.md still has template text ([component])", result.stdout)
        self.assertIn("NFR-001 in spec.md still has template text ([component])", result.stdout)
        self.assertIn("THR-001 has no control and no owner", result.stdout)

    def test_requirement_row_with_template_text_is_reported(self) -> None:
        self.write("requirements.md", REQUIREMENTS.replace("Users can sign in.", "Users can [sign in somehow]."))
        self.write("spec.md", SPEC.replace("auth service", "[component]"))

        result = self.run_check()

        self.assertEqual(result.returncode, 1)
        self.assertIn("REQ-001 in requirements.md still has template text ([sign in somehow])", result.stdout)
        self.assertIn("REQ-001 in spec.md still has template text ([component])", result.stdout)
        self.assertNotIn("REQ-002", result.stdout)

    def test_markdown_link_is_not_template_text(self) -> None:
        self.write("requirements.md", REQUIREMENTS.replace("Users can sign in.", "Users can sign in ([policy](docs/auth.md))."))
        self.write("spec.md", SPEC)

        result = self.run_check()

        self.assertEqual(result.returncode, 0, result.stdout)

    def test_requirement_without_text_is_reported(self) -> None:
        self.write("requirements.md", REQUIREMENTS.replace("Users can reset a password.", "TBD"))
        self.write("spec.md", SPEC)

        result = self.run_check()

        self.assertEqual(result.returncode, 1)
        self.assertIn("REQ-002 in requirements.md has no requirement text.", result.stdout)

    def test_non_functional_requirement_without_target_is_reported(self) -> None:
        nfrs = NFRS.replace("p95 under 2 s", "").replace("99.9% monthly", "TBD")
        self.write("requirements.md", REQUIREMENTS + nfrs)
        self.write("spec.md", SPEC + NFR_SPEC_ROWS)

        result = self.run_check()

        self.assertEqual(result.returncode, 1)
        self.assertIn("NFR-001 in requirements.md has no target", result.stdout)
        self.assertIn("NFR-002 in requirements.md has no target", result.stdout)

    def test_non_functional_target_marked_as_discovery_work_passes(self) -> None:
        nfrs = NFRS.replace("p95 under 2 s", "Discovery: Platform team sets it after measuring, by sprint 3")
        self.write("requirements.md", REQUIREMENTS + nfrs)
        self.write("spec.md", SPEC + NFR_SPEC_ROWS)

        result = self.run_check()

        self.assertEqual(result.returncode, 0, result.stdout)

    def test_requirement_missing_from_spec_is_reported(self) -> None:
        self.write("requirements.md", REQUIREMENTS)
        self.write("spec.md", SPEC.replace("| REQ-002 | DES-002 / mailer | AC-002: reset email arrives | TEST-002 |\n", ""))

        result = self.run_check()

        self.assertEqual(result.returncode, 1)
        self.assertIn("REQ-002 has no row in spec.md", result.stdout)

    def test_requirement_missing_design_acceptance_or_test_is_reported(self) -> None:
        self.write("requirements.md", REQUIREMENTS)
        self.write("spec.md", SPEC.replace("| REQ-002 | DES-002 / mailer | AC-002: reset email arrives | TEST-002 |", "| REQ-002 | mailer | | |"))

        result = self.run_check()

        self.assertEqual(result.returncode, 1)
        self.assertIn("REQ-002 in spec.md has no DES, AC, TEST", result.stdout)
        self.assertNotIn("REQ-001", result.stdout)

    def test_spec_row_for_unknown_requirement_is_reported(self) -> None:
        self.write("requirements.md", REQUIREMENTS)
        self.write("spec.md", SPEC + "| REQ-009 | DES-009 | AC-009 | TEST-009 |\n")

        result = self.run_check()

        self.assertEqual(result.returncode, 1)
        self.assertIn("REQ-009 is not defined in requirements.md", result.stdout)

    def test_non_functional_requirements_are_traced_like_functional_ones(self) -> None:
        self.write("requirements.md", REQUIREMENTS + NFRS)
        self.write("spec.md", SPEC + NFR_SPEC_ROWS)

        result = self.run_check()

        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("Checked 4 requirements", result.stdout)

    def test_non_functional_requirement_gaps_are_reported(self) -> None:
        self.write("requirements.md", REQUIREMENTS + NFRS)
        self.write("spec.md", SPEC + "| NFR-001 | DES-003 / CDN | AC-003: p95 under 2 s | |\n| NFR-009 | DES-009 | AC-009 | TEST-009 |\n")

        result = self.run_check()

        self.assertEqual(result.returncode, 1)
        self.assertIn("NFR-001 in spec.md has no TEST", result.stdout)
        self.assertIn("NFR-002 has no row in spec.md", result.stdout)
        self.assertIn("NFR-009 is not defined in requirements.md", result.stdout)

    def test_missing_spec_is_reported_when_requirements_exist(self) -> None:
        self.write("requirements.md", REQUIREMENTS)

        result = self.run_check()

        self.assertEqual(result.returncode, 1)
        self.assertIn("spec.md not found", result.stdout)

    def test_threat_without_control_or_owner_is_reported(self) -> None:
        self.write("security-threat-model.md", THREATS + "| THR-004 | data | Leak | High | | |\n")

        result = self.run_check()

        self.assertEqual(result.returncode, 1)
        self.assertIn("THR-004 has no control and no owner", result.stdout)
        self.assertNotIn("THR-003", result.stdout)

    def test_placeholder_control_or_owner_is_not_an_answer(self) -> None:
        rows = (
            "| THR-004 | data | Leak | High | [control] | [owner] |\n"
            "| THR-005 | data | Leak | High | | TBD |\n"
            "| THR-006 | data | Leak | High | ? | **TODO** |\n"
            "| THR-007 | data | Leak | High | - | Unknown. |\n"
            "| THR-008 | data | Leak | High | | TBD: security team decides by May |\n"
            "| THR-009 | data | Leak | High | [control] | Security team |\n"
        )
        self.write("security-threat-model.md", THREATS + rows)

        result = self.run_check()

        self.assertEqual(result.returncode, 1)
        for threat in ("THR-004", "THR-005", "THR-006", "THR-007"):
            with self.subTest(threat=threat):
                self.assertIn(f"{threat} has no control and no owner", result.stdout)
        self.assertIn("a placeholder such as TBD or [owner] does not count", result.stdout)
        for threat in ("THR-001", "THR-002", "THR-003", "THR-008", "THR-009"):
            with self.subTest(answered=threat):
                self.assertNotIn(threat, result.stdout)

    def test_ids_inside_code_blocks_are_ignored(self) -> None:
        self.write("requirements.md", REQUIREMENTS + "\n```text\n| REQ-777 | example only | | | |\n```\n")
        self.write("spec.md", SPEC)

        result = self.run_check()

        self.assertEqual(result.returncode, 0, result.stdout)

    def test_emphasized_ids_are_checked(self) -> None:
        self.write("requirements.md", REQUIREMENTS.replace("REQ-001", "**REQ-001**").replace("REQ-002", "`REQ-002`"))
        self.write("spec.md", SPEC.replace("| REQ-001", "| **REQ-001**"))

        result = self.run_check()

        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("Checked 2 requirements", result.stdout)

    def test_ids_outside_tables_are_reported(self) -> None:
        self.write("requirements.md", REQUIREMENTS + "\n- **REQ-005**: other\n\nREQ-006 The dashboard shows orders.\n\nSee REQ-777 in the old document.\n")
        self.write("spec.md", SPEC)
        self.write("security-threat-model.md", THREATS + "\n### THR-009 Data leak\n")

        result = self.run_check()

        self.assertEqual(result.returncode, 1, result.stdout)
        for identifier in ("REQ-005", "REQ-006", "THR-009"):
            self.assertIn(f"GAP: {identifier} in ", result.stdout)
        self.assertIn("not in a table", result.stdout)
        self.assertNotIn("REQ-777", result.stdout)

    def test_document_without_ids_is_reported(self) -> None:
        self.write("requirements.md", "# Requirements\n\n| ID | Requirement |\n|---|---|\n| FR-1 | Users can sign in. |\n")
        self.write("security-threat-model.md", "# Threats\n\nNone yet.\n")

        result = self.run_check()

        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("requirements.md has no REQ-### or NFR-###", result.stdout)
        self.assertIn("security-threat-model.md has no THR-###", result.stdout)

    def test_requirement_defined_twice_is_reported(self) -> None:
        mention = "\n| ID | Release |\n|---|---|\n| REQ-002 | 1.0 |\n"  # not a second definition
        self.write("requirements.md", REQUIREMENTS + "| REQ-001 | Users can sign out. | Must | | AC-009 |\n" + mention)
        self.write("spec.md", SPEC)

        result = self.run_check()

        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("REQ-001 is defined more than once", result.stdout)
        self.assertNotIn("REQ-002", result.stdout)

    def test_spec_without_requirements_is_reported(self) -> None:
        self.write("spec.md", SPEC)

        result = self.run_check()

        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("requirements.md not found", result.stdout)

    def test_design_decision_that_is_not_defined_is_reported(self) -> None:
        self.write("requirements.md", REQUIREMENTS)
        self.write("spec.md", SPEC.replace("| REQ-002 | DES-002", "| REQ-002 | DES-999"))

        result = self.run_check()

        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("REQ-002 in spec.md names DES-999, which spec.md does not define", result.stdout)
        self.assertNotIn("DES-001", result.stdout)

    def test_threat_listed_again_under_residual_risk_needs_one_answer(self) -> None:
        residual = "\n| Risk ID | Residual risk | Accepting authority |\n|---|---|---|\n| THR-001 | Low | CISO |\n"
        self.write("security-threat-model.md", THREATS + residual)

        result = self.run_check()

        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("3 threats", result.stdout)

    def test_file_that_is_not_utf8_is_a_clear_error(self) -> None:
        for encoding in ("cp1252", "utf-16"):
            with self.subTest(encoding=encoding):
                (self.target / "requirements.md").write_text(REQUIREMENTS + "caf\u00e9\n", encoding=encoding)

                result = self.run_check()

                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("requirements.md is not UTF-8", result.stderr)

    def test_project_without_trace_documents_reports_nothing_to_check(self) -> None:
        result = self.run_check()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Nothing to check", result.stdout)

    def test_target_must_exist(self) -> None:
        result = subprocess.run(
            [sys.executable, str(TRACE_CHECK), str(self.target / "missing")],
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(result.returncode, 2)
        self.assertIn("existing project directory", result.stderr)


if __name__ == "__main__":
    unittest.main()
