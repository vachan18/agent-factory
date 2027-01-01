"""The security scan. The scanners are stand-ins that look for marks in the files they are given, so that the tests need no
network. The real ones run in .github/workflows/security-scan.yml, and their real output is in test_security_findings.py."""

from __future__ import annotations

import contextlib
import datetime
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import planted  # noqa: E402
import security_scan  # noqa: E402
del sys.path[:2]

FAKE = r'''
import json, os, pathlib, subprocess, sys, time
here = pathlib.Path(__file__).parent
tool, arguments = sys.argv[1], sys.argv[2:]
if arguments in (["--version"], ["version"]):
    print(tool, "1.2.3")
    sys.exit()
behaviour = json.loads((here / "behaviour.json").read_text()).get(tool, "")
with open(here / f"calls-{tool}.txt", "a") as file:  # one each: they run at the same time
    file.write(json.dumps([tool, arguments, dict(os.environ), os.listdir()]) + "\n")
output = next(arguments[i + 1] for i, word in enumerate(arguments) if word in ("-o", "--output", "--report-path"))
folder = pathlib.Path(arguments[-1])
if behaviour == "crash":
    print("cannot load the rules")
    sys.exit(3)
if behaviour == "hang":
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    (here / "child.txt").write_text(str(child.pid))
    time.sleep(60)
if behaviour == "silent":
    sys.exit()
if behaviour == "nonsense":
    pathlib.Path(output).write_text("Segmentation fault")
    sys.exit()
pathlib.Path(os.environ["TEMP"], "left-behind").mkdir(exist_ok=True)
hits = []
for path in sorted(folder.rglob("*")):
    if path.is_file():
        for number, line in enumerate(path.read_text(errors="replace").split("\n"), 1):
            hits.append((str(path), number, line))
if "cyclonedx" in arguments:
    if behaviour == "no sbom":
        print("cannot make it")
        sys.exit(4)
    packages = [{"type": "library", "name": line.split("==")[0], "purl": "pkg:pypi/" + line} for _, _, line in hits if "==" in line]
    where = str(folder) if behaviour == "leaks" else "requirements.txt"
    pathlib.Path(output).write_text(json.dumps({"bomFormat": "CycloneDX", "metadata": {"component": {"name": str(folder)}}, "components": [{"type": "application", "name": where}, *packages]}))
    sys.exit()
def marked(mark): return [hit for hit in hits if mark in hit[2]]
levels = ("HIGH", "MEDIUM", "LOW")
if tool == "Bandit":
    data = {"errors": [{"filename": path, "reason": "syntax error"} for path, _, _ in marked("BROKEN")], "results": [
        {"test_id": "B602", "issue_text": "shell", "issue_severity": level, "issue_confidence": "HIGH", "filename": path, "line_number": number,
         "issue_cwe": {"id": 78}, "more_info": "https://bandit.example/B602"} for level in levels for path, number, _ in marked("BANDIT-" + level)]}
elif tool == "Semgrep":
    data = {"version": "1.2.3", "paths": {"scanned": []}, "errors": [{"level": "error", "message": "rule failed"}] if behaviour == "error" else [], "results": [
        {"check_id": "python.shell", "path": path, "start": {"line": number}, "end": {"line": number}, "extra": {"message": "message for " + line, "severity": level,
         "metadata": {"cwe": ["CWE-78: x"], "source": "https://semgrep.dev/r/python.shell"}}} for level in levels for path, number, line in marked("SEMGREP-" + level) + (marked("SINK") if level == "HIGH" and marked("SOURCE") else [])]}
elif tool == "Gitleaks":
    data = [{"RuleID": "github-pat", "Description": "A token", "StartLine": number, "EndLine": number, "File": path} for path, number, _ in marked("ghp_")]
else:
    data = {"SchemaVersion": 2, "Trivy": {"Version": "1.2.3"}, "Results": [{"Target": path[len(str(folder)) + 1:], "Vulnerabilities": [
        {"VulnerabilityID": "CVE-1-1", "PkgName": line.split("==")[0], "InstalledVersion": "1", "FixedVersion": "2", "Severity": "CRITICAL",
         "SeveritySource": "ghsa", "CVSS": {"ghsa": {"V3Score": 9.8, "V3Vector": "CVSS:3.1/AV:N"}}}]}
        for path, _, line in marked("bad==")]}
pathlib.Path(output).write_text(json.dumps(data))
if behaviour == "partial":
    print("ran out of memory")
    sys.exit(3)
'''
SCANNERS = ("semgrep", "bandit", "gitleaks", "trivy")


class ScanTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.project, self.report = self.root / "project", self.root / "report"
        self.temp, self.fake = self.root / "temp", self.root / "fake"
        for path in (self.project, self.temp, self.fake):
            path.mkdir()
        (self.fake / "fake.py").write_text(FAKE, encoding="utf-8")
        self.missing: set[str] = set()
        self.behave()
        self.git("init", "-q", "-b", "main")
        self.commit({"app.py": "x = 1\n"})
        self.base = self.git("rev-parse", "HEAD")

    def git(self, *arguments: str) -> str:
        options = ("-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.autocrlf=false", "-c", "commit.gpgsign=false")
        return subprocess.run(["git", *options, *arguments], cwd=self.project, check=True, capture_output=True, text=True).stdout.strip()

    def write(self, files: dict[str, str]) -> None:
        for name, text in files.items():
            path = self.project / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8", newline="\n")

    def commit(self, files: dict[str, str]) -> str:
        self.write(files)
        self.git("add", "-A", "-f")
        self.git("commit", "-q", "-m", "x")
        return self.git("rev-parse", "HEAD")

    def behave(self, **tools: str) -> None:
        (self.fake / "behaviour.json").write_text(json.dumps(tools))

    def program(self, name: str) -> list[str] | None:
        if name == "git":
            return ["git"]
        return None if name in self.missing else [sys.executable, str(self.fake / "fake.py"), name.capitalize()]

    def scan(self, *options: str) -> int:
        self.printed = io.StringIO()
        with (
            unittest.mock.patch.object(security_scan, "program", self.program), unittest.mock.patch.object(tempfile, "tempdir", str(self.temp)),
            contextlib.redirect_stdout(self.printed), contextlib.redirect_stderr(self.printed),
        ):  # fmt: skip
            code = security_scan.main([str(self.project), "--output", str(self.report), *options])
        self.assertEqual(list(self.temp.iterdir()), [], "a temporary folder was left behind")
        return code

    def against_base(self, *options: str) -> int:
        return self.scan("--base", self.base, *options)

    @property
    def data(self) -> dict:
        return json.loads((self.report / "report.json").read_text(encoding="utf-8"))

    @property
    def markdown(self) -> str:
        return (self.report / "report.md").read_text(encoding="utf-8")

    def calls(self) -> list:
        return [json.loads(line) for path in self.fake.glob("calls-*.txt") for line in path.read_text().splitlines()]


class RunnerTests(ScanTest):
    def test_nothing_found(self) -> None:
        self.assertEqual(self.scan(), 0, self.printed.getvalue())
        self.assertEqual(self.data["problems"], [])
        self.assertEqual([(item["tool"], item["version"], item["error"]) for item in self.data["scanners"]], [(name, "1.2.3", "") for name in ("Semgrep", "Bandit", "Gitleaks", "Trivy")])
        self.assertIn("does not prove", self.markdown)

    def test_a_missing_scanner_is_not_a_clean_result(self) -> None:
        for name in SCANNERS:
            with self.subTest(name):
                self.missing = {name}
                self.assertEqual(self.scan(), 2)
                self.assertIn(f"{name.capitalize()}: not installed", self.printed.getvalue())
                self.assertIn("COULD NOT TEST", self.markdown)

    def test_a_scanner_that_fails_is_not_a_clean_result(self) -> None:
        for name in SCANNERS:
            for behaviour, words in (("crash", "cannot load the rules"), ("partial", "ran out of memory"), ("silent", "no output"), ("nonsense", "cannot read")):
                with self.subTest(name, behaviour=behaviour):
                    self.behave(**{name.capitalize(): behaviour})
                    self.assertEqual(self.scan(), 2)
                    self.assertIn(words, self.markdown)

    def test_an_error_that_semgrep_reports_is_not_a_clean_result(self) -> None:
        self.behave(Semgrep="error")
        self.assertEqual(self.scan(), 2)
        self.assertIn("rule failed", self.markdown)

    def test_a_scanner_that_hangs_is_stopped_with_its_children(self) -> None:
        self.behave(Bandit="hang")
        start = time.monotonic()
        with unittest.mock.patch.object(security_scan, "TIME_LIMIT", 3):
            self.assertEqual(self.scan(), 2)
        self.assertLess(time.monotonic() - start, 30)
        self.assertIn("did not finish in 3 seconds", self.markdown)
        child = int((self.fake / "child.txt").read_text())
        time.sleep(0.5)
        if os.name == "nt":
            self.assertNotIn(f" {child} ", subprocess.run(["tasklist", "/FI", f"PID eq {child}"], capture_output=True, text=True, check=False).stdout)
        else:
            state = Path(f"/proc/{child}/stat")
            self.assertTrue(not state.exists() or state.read_text().rpartition(")")[2].split()[0] == "Z")

    def test_a_finding_blocks_even_when_another_scanner_fails(self) -> None:
        self.write({"app.py": "BANDIT-HIGH\n"})
        self.behave(Trivy="crash")
        self.assertEqual(self.scan(), 1)
        self.assertIn("Trivy", self.markdown)

    def test_bandit_runs_only_when_there_is_python(self) -> None:
        self.git("rm", "-q", "app.py")
        self.commit({"app.js": "x\n"})
        self.missing = {"bandit"}
        self.assertEqual(self.scan(), 0, self.printed.getvalue())

    def test_a_file_that_a_scanner_cannot_read_is_named(self) -> None:
        self.write({"app.py": "BROKEN\n"})
        self.assertEqual(self.scan(), 0)
        self.assertIn("app.py: syntax error", self.markdown.replace("\\", ""))

    def test_the_scanners_get_no_secrets_and_do_not_start_in_the_project(self) -> None:
        with unittest.mock.patch.dict(os.environ, {"MY_API_KEY": "made-up", "SEMGREP_APP_TOKEN": "made-up", "TRIVY_SEVERITY": "LOW"}):
            self.scan()
        for tool, _, variables, files in self.calls():
            with self.subTest(tool):
                self.assertFalse({"MY_API_KEY", "SEMGREP_APP_TOKEN", "TRIVY_SEVERITY"} & set(variables))
                self.assertNotIn("made-up", variables.values())
                self.assertNotIn("app.py", files)  # neither the project nor the copy

    def test_reports_to_the_makers_are_off(self) -> None:
        self.scan()
        options = {tool: arguments for tool, arguments, _, _ in self.calls()}
        self.assertIn("--metrics=off", options["Semgrep"])
        self.assertIn("--disable-telemetry", options["Trivy"])
        self.assertIn("--offline-scan", options["Trivy"])

    def test_the_project_is_not_changed(self) -> None:
        self.write({"app.py": "BANDIT-HIGH\n", "new.py": "x\n"})

        def state() -> dict[str, tuple[bytes, int]]:
            return {str(path): (path.read_bytes(), path.stat().st_mtime_ns) for path in self.project.rglob("*") if path.is_file()}

        before = state()
        self.against_base()
        self.assertEqual(state(), before)

    def test_files_that_git_ignores_are_not_scanned_and_new_ones_are(self) -> None:
        self.write({".gitignore": "build/\n.env\n", "build/a.py": "BANDIT-HIGH\n", ".env": planted.token(), "new.py": "BANDIT-HIGH\n"})
        self.assertEqual(self.scan(), 1)
        self.assertEqual([item["file"] for item in self.data["problems"]], ["new.py"])

    def test_a_link_is_not_followed(self) -> None:
        (self.root / "outside.py").write_text("BANDIT-HIGH\n")
        try:
            (self.project / "link.py").symlink_to(self.root / "outside.py")
        except OSError:
            self.skipTest("links need a permission on this computer")
        self.assertEqual(self.scan(), 0)
        self.commit({})
        self.base = self.git("rev-parse", "HEAD")
        self.assertEqual(self.against_base(), 0)

    def test_the_report_is_not_written_through_a_link(self) -> None:
        for name in (".gitignore", "report.json", "report.md"):
            with self.subTest(name):
                outside = self.root / f"outside-{name}"
                outside.write_text("mine\n")
                self.report.mkdir(exist_ok=True)
                try:
                    (self.report / name).symlink_to(outside)
                except OSError:
                    self.skipTest("links need a permission on this computer")
                self.assertEqual(self.scan(), 2)
                self.assertIn("is a link", self.printed.getvalue())
                self.assertEqual(outside.read_text(), "mine\n")
                (self.report / name).unlink()

    def test_the_report_folder_is_not_a_link(self) -> None:
        outside = self.root / "outside"
        outside.mkdir()
        try:
            self.report.symlink_to(outside, target_is_directory=True)
        except OSError:
            self.skipTest("links need a permission on this computer")
        self.assertEqual(self.scan(), 2)
        self.assertEqual(list(outside.iterdir()), [])
        outside.rmdir()  # now the link leads nowhere
        self.assertEqual(self.scan(), 2)
        self.assertIn("is a link", self.printed.getvalue())

    def test_a_folder_that_is_not_a_repository_cannot_be_tested(self) -> None:
        self.project = self.root / "plain"
        self.project.mkdir()
        with unittest.mock.patch.dict(os.environ, {"GIT_CEILING_DIRECTORIES": str(self.root)}):
            self.assertEqual(self.scan(), 2)
        self.assertIn("Git", self.printed.getvalue())

    def test_an_unknown_base_cannot_be_tested(self) -> None:
        for base in ("0" * 40, "nothing", "--output=x"):
            self.assertEqual(self.scan(f"--base={base}"), 2, base)

    def test_an_unexpected_error_is_not_a_finding(self) -> None:
        """Python ends with code 1 after an error, which here means a finding."""
        with unittest.mock.patch.object(security_scan, "merge", side_effect=RuntimeError("bug")):
            self.assertEqual(self.scan(), 2)

    def test_a_subfolder_of_a_repository(self) -> None:
        self.base = self.commit({"sub/a.py": "BANDIT-HIGH\n", "other.py": "BANDIT-HIGH\n"})
        self.write({"sub/b.py": "BANDIT-HIGH\n"})
        self.project /= "sub"
        self.assertEqual(self.against_base(), 1)
        self.assertEqual([(item["file"], item["new"]) for item in self.data["problems"]], [("a.py", False), ("b.py", True)])


class GateTests(ScanTest):
    def test_without_a_base_every_serious_finding_blocks(self) -> None:
        for mark, code in (("BANDIT-HIGH", 1), ("BANDIT-MEDIUM", 0), ("BANDIT-LOW", 0), ("SEMGREP-HIGH", 1), ("bad==1", 1), (planted.token(), 1)):
            self.write({"app.py": f"{mark}\n"})
            self.assertEqual(self.scan(), code, mark)
            self.assertEqual(len(self.data["problems"]), 1, mark)

    def test_an_old_finding_passes(self) -> None:
        self.base = self.commit({"app.py": "BANDIT-HIGH\n"})
        self.write({"app.py": "import os\n\n    BANDIT-HIGH\n"})
        self.assertEqual(self.against_base(), 0)
        self.assertEqual([item["new"] for item in self.data["problems"]], [False])

    def test_a_new_serious_finding_fails(self) -> None:
        self.base = self.commit({"app.py": "BANDIT-HIGH\n"})
        self.write({"app.py": "BANDIT-HIGH\nBANDIT-HIGH again\n"})
        self.assertEqual(self.against_base(), 1)
        self.assertEqual([item["new"] for item in self.data["problems"]], [False, True])

    def test_a_copy_of_an_old_finding_fails(self) -> None:
        self.base = self.commit({"app.py": "BANDIT-HIGH\n"})
        self.write({"app.py": "BANDIT-HIGH\nBANDIT-HIGH\n"})
        self.assertEqual(self.against_base(), 1)

    def test_a_new_medium_finding_passes(self) -> None:
        self.write({"app.py": "BANDIT-MEDIUM\n"})
        self.assertEqual(self.against_base(), 0)
        self.assertEqual([(item["new"], item["severity"]) for item in self.data["problems"]], [(True, "medium")])

    def test_a_second_scanner_on_an_old_line_is_new(self) -> None:
        """The line did not change, but a change in another file made it reachable."""
        self.base = self.commit({"app.py": "BANDIT-HIGH SINK\n"})
        self.write({"input.py": "SOURCE\n"})
        self.assertEqual(self.against_base(), 1)
        self.assertEqual([item["tools"] for item in self.data["problems"]], [["Bandit", "Semgrep"]])

    def test_a_renamed_file_is_new_and_its_old_name_is_shown(self) -> None:
        self.base = self.commit({"app.py": "BANDIT-HIGH\n"})
        self.git("mv", "app.py", "main.py")
        self.assertEqual(self.against_base(), 1)
        self.assertEqual([item["moved_from"] for item in self.data["problems"]], ["app.py"])
        self.assertIn("app.py", self.markdown)

    def test_a_copied_file_has_not_moved(self) -> None:
        self.base = self.commit({"app.py": "BANDIT-HIGH\n"})
        self.write({"main.py": "BANDIT-HIGH\n"})
        self.assertEqual(self.against_base(), 1)
        self.assertEqual([item["moved_from"] for item in self.data["problems"]], ["", ""])

    def test_work_on_the_base_branch_after_the_split_does_not_count(self) -> None:
        self.commit({"app.py": "BANDIT-HIGH\n"})
        self.git("switch", "-q", "-c", "work")
        self.commit({"b.py": "x\n"})
        self.git("switch", "-q", "main")
        self.commit({"app.py": "fixed\n"})
        self.git("switch", "-q", "work")
        self.assertEqual(self.scan("--base", "main"), 0)

    def test_marks_that_silence_a_scanner_do_not_work(self) -> None:
        self.write({"main.tf": "x #trivy:ignore:AWS-0107\ny #tfsec:ignore:x\n", ".trivyignore": "CVE-1-1\n", "sub/.bandit": "[bandit]\nskips: B602\n", "trivy.yaml": "severity: LOW\n"})
        found = {}
        real = security_scan.run_scanner

        def look(tool, program, folder, *rest, **options):
            found[tool] = {path.relative_to(folder).as_posix(): path.read_text() for path in folder.rglob("*") if path.is_file()}
            return real(tool, program, folder, *rest, **options)

        with unittest.mock.patch.object(security_scan, "run_scanner", look):
            self.scan()
        self.assertEqual(set(found["Trivy"]), {"app.py", "main.tf"})
        self.assertIsNone(re.search(r"(trivy|tfsec):ignore", found["Trivy"]["main.tf"]))
        options = {tool: arguments for tool, arguments, _, _ in self.calls()}
        self.assertIn("--disable-nosem", options["Semgrep"])
        self.assertIn("--no-git-ignore", options["Semgrep"])
        self.assertIn("--ignore-nosec", options["Bandit"])
        self.assertIn("--ignore-gitleaks-allow", options["Gitleaks"])

    def test_a_change_cannot_bring_its_own_scanner_settings(self) -> None:
        self.base = self.commit({".gitleaks.toml": "old\n", ".github/workflows/scan.yml": "old\n"})
        self.write({".gitleaks.toml": "new\n", "sub/.semgrepignore": "*\n", ".github/workflows/scan.yml": "new\n"})
        seen = []
        real = security_scan.run_scanner

        def look(tool, program, folder, *rest, **options):
            if tool == "Gitleaks":
                seen.append({path.relative_to(folder).as_posix(): path.read_text() for path in folder.rglob("*") if path.is_file()})
            return real(tool, program, folder, *rest, **options)

        with unittest.mock.patch.object(security_scan, "run_scanner", look):
            self.assertEqual(self.against_base(), 0)
        self.assertEqual([files[".gitleaks.toml"] for files in seen], ["old\n", "old\n"])
        self.assertNotIn("sub/.semgrepignore", seen[1])
        warnings = " ".join(self.data["warnings"])
        for name in (".gitleaks.toml", "sub/.semgrepignore", ".github/workflows/scan.yml"):
            self.assertIn(name, warnings)


class AcceptTests(ScanTest):
    def setUp(self) -> None:
        super().setUp()
        self.write({"app.py": "BANDIT-HIGH\n"})
        self.assertEqual(self.scan(), 1)
        self.id = self.data["problems"][0]["id"]
        self.git("checkout", "-q", "app.py")

    def entry(self, days: int = 30, **values) -> dict:
        until = (datetime.date.today() + datetime.timedelta(days=days)).isoformat()
        return {"id": self.id, "reason": "Only a test", "accepted_by": "A person", "until": until, **values}

    def accept(self, *entries) -> None:
        self.base = self.commit({".security/accepted.json": json.dumps(entries)})

    def test_an_accepted_finding_passes_and_is_shown(self) -> None:
        self.accept(self.entry())
        self.write({"app.py": "BANDIT-HIGH\n"})
        for options in ((), ("--base", self.base)):
            self.assertEqual(self.scan(*options), 0, self.markdown)
            self.assertEqual(self.data["problems"][0]["accepted"]["accepted_by"], "A person")
            self.assertEqual(self.data["problems"][0]["status"], f"Accepted until {self.entry()['until']}")
            self.assertIn("Only a test", self.markdown)

    def test_other_findings_still_block(self) -> None:
        self.accept(self.entry())
        self.write({"app.py": "BANDIT-HIGH\nBANDIT-HIGH other\n"})
        self.assertEqual(self.against_base(), 1)

    def test_an_entry_that_is_incomplete_or_too_old_does_not_count(self) -> None:
        cases = {
            "expired": self.entry(days=-1), "one year": self.entry(days=400), "date": self.entry(until="soon"), "reason": self.entry(reason=" "),
            "accepted_by": self.entry(accepted_by=""), "until": {key: value for key, value in self.entry().items() if key != "until"}, "not an entry": "x",
        }  # fmt: skip
        self.write({"app.py": "BANDIT-HIGH\n"})
        for words, entry in cases.items():
            with self.subTest(words):
                self.write({".security/accepted.json": json.dumps([entry])})
                self.assertEqual(self.scan(), 1)
                self.assertIn(words, " ".join(self.data["warnings"]))

    def test_the_last_day_counts(self) -> None:
        self.accept(self.entry(days=0))
        self.write({"app.py": "BANDIT-HIGH\n"})
        self.assertEqual(self.against_base(), 0)

    def test_an_end_in_the_next_two_weeks_is_announced(self) -> None:
        for days, soon in ((0, True), (14, True), (15, False)):
            self.accept(self.entry(days=days))
            self.against_base()
            self.assertEqual("ends soon" in " ".join(self.data["warnings"]), soon, days)

    def test_a_change_cannot_accept_its_own_findings(self) -> None:
        self.write({"app.py": "BANDIT-HIGH\n", ".security/accepted.json": json.dumps([self.entry()])})
        self.assertEqual(self.against_base(), 1)
        self.assertIn(".security/accepted.json", " ".join(self.data["warnings"]))

    def test_a_broken_file_cannot_be_tested(self) -> None:
        for text in ("{", "{}", "[" * 100_000):
            self.write({".security/accepted.json": text})
            self.assertEqual(self.scan(), 2, text[:5])
            self.assertIn("accepted.json", self.printed.getvalue())


class ReportTests(ScanTest):
    def test_everything_about_a_finding(self) -> None:
        self.write({"app.py": "x\nBANDIT-HIGH SEMGREP-HIGH\n", "requirements.txt": "bad==1\n"})
        self.assertEqual(self.against_base(), 1)
        text = self.markdown.replace("\\", "")
        for words in (
            "CWE-78", "A03:2021 - Injection", "CVE-1-1", "Known vulnerability", "Agreed by 2 tools", "HIGH", "CRITICAL", "app.py:2", "BANDIT-HIGH SEMGREP-HIGH",
            "Update bad to a fixed version: 2", "https://semgrep.dev/r/python.shell", "B602", self.data["problems"][0]["id"],
        ):  # fmt: skip
            self.assertIn(words, text)
        problem = next(item for item in self.data["problems"] if item["file"] == "app.py")
        self.assertEqual((problem["tools"], problem["cwe"], problem["line"], problem["blocks"]), (["Bandit", "Semgrep"], ["CWE-78"], 2, True))

    def rows(self, words: str) -> dict[str, str]:
        """The table of the finding whose part of the report holds these words."""
        part = next(part for part in re.split(r"^### ", self.markdown, flags=re.MULTILINE)[1:] if words in part.replace("\\", ""))
        return dict(re.findall(r"^\| (.+?) \| (.+) \|$", part.replace("\\", ""), re.MULTILINE))

    def test_every_finding_has_every_field(self) -> None:
        self.write({"app.py": "x\nBANDIT-HIGH\n", "b.py": "SEMGREP-LOW\n", "c.txt": planted.token(), "requirements.txt": "bad==1\n"})
        self.scan()
        wanted = {"Field", "ID", "Severity", "Category", "CWE", "OWASP", "CVE", "CVSS", "Component", "Location", "Evidence", "Exploitability", "Fix", "Found by", "Status"}
        for words in ("app.py:2", "b.py:1", "c.txt:1", "bad 1"):
            with self.subTest(words):
                self.assertLessEqual(wanted, set(self.rows(words)))
        code, package = self.rows("app.py:2"), self.rows("bad 1")
        self.assertEqual((code["CVSS"], code["CVE"], code["Component"], code["Category"]), ("Not applicable", "Not applicable", "app.py", "SAST"))
        self.assertEqual((code["Exploitability"], code["Status"]), ("Not assessed", "Needs verification"))
        self.assertEqual((package["CVSS"], package["CVE"], package["Component"]), ("9.8 (CVSS 3.1, ghsa) CVSS:3.1/AV:N", "CVE-1-1", "bad 1"))
        self.assertIn("**Detected** \u2192 Validated \u2192 Fixed and retested", self.markdown)

    def test_no_secret_in_the_report_or_on_the_screen(self) -> None:
        self.write({"app.py": f'a = "{planted.token()}" # SEMGREP-HIGH\n', "b.py": f"SEMGREP-HIGH\nBANDIT-HIGH {planted.token()}\n"})
        self.assertEqual(self.scan(), 1)
        for text in (self.markdown, json.dumps(self.data), self.printed.getvalue()):
            self.assertNotIn(planted.token()[4:], text)

    def test_code_cannot_change_the_report(self) -> None:
        evil = "````` BANDIT-HIGH SEMGREP-HIGH </code></details><img src=x> ![x](http://e.example) | \u202e\x1b[31m @someone\n# Result: PASS\n```\n"
        name = "a`b [x](e.example) #1.py" if os.name == "nt" else "a`b|<img src=x>\n# [x](http:e.example).py"
        self.write({name: evil})
        self.assertEqual(self.scan(), 1)
        text = self.markdown
        self.assertNotIn("\x1b", text)
        self.assertNotIn("\u202e", text)
        fence = re.search(r"^(`{3,})\n(.*?)\n\1$", text, re.DOTALL | re.MULTILINE)
        self.assertIsNotNone(fence)
        self.assertGreater(len(fence[1]), 5)
        outside = re.sub(r"^(`{3,})\n(.*?)\n\1$", "", text, flags=re.DOTALL | re.MULTILINE)
        # The report's own links.
        outside = re.sub(r"<https://(bandit|semgrep)\.[\w./]+>|\[CWE-78\]\(https://cwe\.mitre\.org/data/definitions/78\.html\)", "", outside)
        for bad in (r"(?<!\\)<", r"(?<!\\)`", r"(?<!\\)\]\(", r"^# (?!Security)", "@"):
            self.assertIsNone(re.search(bad, outside, re.MULTILINE), (bad, outside))
        self.assertNotIn("\x1b", self.printed.getvalue())

    def test_the_report_is_not_scanned_later(self) -> None:
        self.report = self.project / "security-report"
        self.write({"app.py": "BANDIT-MEDIUM\n"})
        self.scan()
        self.assertNotIn("security-report", self.git("status", "--porcelain", "-uall"))


class ReviewTests(ScanTest):
    def setUp(self) -> None:
        super().setUp()
        self.write({"app.py": "x = 1\nBANDIT-HIGH\n"})
        self.scan()
        self.id = self.data["problems"][0]["id"]
        self.review = self.root / "review.json"

    def answer(self, **values) -> dict:
        evidence = [{"file": "app.py", "line": 1, "code": "x = 1"}]
        return {"id": self.id, "verdict": "likely false alarm", "reason": "x is a constant", "evidence": evidence, **values}

    def give(self, data) -> int:
        self.review.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
        return self.scan("--review", str(self.review))

    def test_a_suggestion_is_shown_and_changes_nothing(self) -> None:
        for verdict in ("likely real", "likely false alarm", "unclear"):
            self.assertEqual(self.give([self.answer(verdict=verdict)]), 1)
            problem = self.data["problems"][0]
            self.assertEqual((problem["review"]["verdict"], problem["severity"], problem["blocks"], problem["accepted"]), (verdict, "high", True, None))
            self.assertIn("x is a constant", self.markdown)
            self.assertIn("suggestion", self.markdown)

    def test_a_suggestion_without_real_evidence_is_refused(self) -> None:
        def evidence(**values) -> dict:
            return self.answer(evidence=[{"file": "app.py", "line": 1, "code": "x = 1", **values}])

        cases = (
            self.answer(evidence=[]), self.answer(verdict="safe"), self.answer(reason=""), self.answer(id="unknown"), evidence(file="gone.py"), evidence(line=99),
            evidence(line=0), evidence(line=-1), evidence(code="y = 2"), evidence(code=" "), evidence(file="../fake/fake.py", code="import json"), evidence(line="1"), {}, "x",
        )  # fmt: skip
        for case in cases:
            with self.subTest(case):
                self.assertEqual(self.give([case]), 1)
                self.assertIsNone(self.data["problems"][0]["review"])
                self.assertIn("refused", " ".join(self.data["warnings"]))

    def test_a_broken_review_changes_nothing(self) -> None:
        for data in ("{", {}, "[" * 100_000):
            self.assertEqual(self.give(data), 1)
            self.assertIn("review", " ".join(self.data["warnings"]))
        self.write({"app.py": "x\n"})
        self.assertEqual(self.give("{"), 0)
        self.review.unlink()
        self.assertEqual(self.scan("--review", str(self.review)), 0)

    def test_a_secret_in_a_suggestion_is_redacted(self) -> None:
        self.give([self.answer(reason=f"It uses {planted.token()}")])
        self.assertNotIn(planted.token(), self.markdown + json.dumps(self.data))


    def test_a_suggestion_can_name_the_component(self) -> None:
        self.give([self.answer(component=f"User | search {planted.token()}")])
        self.assertIn("User | search", self.data["problems"][0]["component"])
        self.assertIn("| Component | User \\| search", self.markdown)
        self.assertNotIn(planted.token(), self.markdown + json.dumps(self.data))
        self.assertEqual(self.data["problems"][0]["status"], "Needs verification")
        for component in ("", " ", 1, []):
            self.give([self.answer(component=component)])
            self.assertIn("refused", " ".join(self.data["warnings"]), component)

    def test_a_suggestion_does_not_validate(self) -> None:
        self.give([self.answer(verdict="likely real")])
        problem = self.data["problems"][0]
        self.assertEqual((problem["exploitability"], problem["status"]), ("AI suggestion: likely real", "Needs verification"))


class FindingsTests(ScanTest):
    """What an agent found by reading the code, from the security-code-review skill."""

    CODE = "def cancel(order_id):\n    update(order_id)\n"

    def setUp(self) -> None:
        super().setUp()
        self.head = self.commit({"orders.py": self.CODE})
        self.file = self.root / "findings.json"

    def finding(self, **values) -> dict:
        path = [{"file": "orders.py", "line": 1, "code": "def cancel(order_id):"}, {"file": "orders.py", "line": 2, "code": "update(order_id)"}]
        return {
            "title": "Any customer can cancel an order", "severity": "critical", "confidence": "high", "cwe": "CWE-862", "attacker": "A signed-in customer",
            "missing_check": "The owner of the order", "impact": "Orders of others are cancelled", "fix": "Update by id and customer", "path": path, "second_check": "confirmed", **values,
        }  # fmt: skip

    def give(self, *findings, options: tuple[str, ...] = (), **values) -> int:
        self.file.write_text(json.dumps({"commit": self.head, "read": ["orders.py"], "findings": list(findings), **values}), encoding="utf-8")
        return self.scan("--findings", str(self.file), *options)

    def test_a_finding_is_shown_and_blocks_nothing(self) -> None:
        self.assertEqual(self.give(self.finding(component="Order | page")), 0)
        (problem,) = self.data["problems"]
        self.assertEqual((problem["file"], problem["line"], problem["severity"], problem["cwe"], problem["blocks"]), ("orders.py", 2, "critical", ["CWE-862"], False))
        self.assertEqual((problem["agent"]["path"], problem["agent"]["second_check"], problem["component"]), (["orders.py:1", "orders.py:2"], "confirmed", "Order | page"))
        self.assertEqual(self.data["agent_review"], {"commit": self.head, "read": ["orders.py"], "refused": 0})
        self.assertTrue(self.data["result"].startswith("PASS"))
        self.assertIn("An agent reported 1 finding that a person must check", self.data["result"])
        self.assertIn("## Found by an agent", self.markdown)
        self.assertIn("| critical | 0 | 0 | 0 |", self.markdown)
        for words in ("A signed-in customer", "The owner of the order", "Orders of others are cancelled", "Update by id and customer", "not compared"):
            self.assertIn(words, self.markdown)

    def test_true_is_not_a_line(self) -> None:
        # In Python, True is the number 1.
        steps = [{"file": "orders.py", "line": True, "code": "def cancel(order_id):"}]
        self.assertEqual(self.give(self.finding(path=steps)), 0)
        self.assertEqual((self.data["problems"], self.data["agent_review"]["refused"]), ([], 1))
        with self.assertRaises(ValueError):
            security_scan.places_of(steps, {"orders.py": self.project / "orders.py"})

    def test_the_scanners_still_block(self) -> None:
        self.write({"app.py": "BANDIT-HIGH\n"})
        self.assertEqual(self.give(self.finding()), 1)
        self.assertEqual([(item["blocks"], bool(item["agent"])) for item in self.data["problems"]], [(True, False), (False, True)])
        self.assertIn("| high | 1 | 0 | 0 |", self.markdown)

    def test_it_blocks_nothing_with_a_base_either(self) -> None:
        self.assertEqual(self.give(self.finding(), options=("--base", self.base)), 0)
        self.assertIn("## Found by an agent", self.markdown)

    def test_nothing_reported_is_not_called_secure(self) -> None:
        self.assertEqual(self.give(), 0)
        self.assertNotIn("An agent reported", self.data["result"])
        self.assertIn("## Found by an agent", self.markdown)
        self.assertIn("orders.py", self.markdown)

    def test_what_is_refused(self) -> None:
        def step(**values) -> dict:
            return self.finding(path=[{"file": "orders.py", "line": 2, "code": "update(order_id)", **values}])

        cases = [
            {name: value for name, value in self.finding().items() if name != missing} for missing in self.finding()
        ] + [self.finding(**{name: " "}) for name in ("title", "attacker", "missing_check", "impact", "fix", "component")] + [
            self.finding(severity="bad"), self.finding(confidence="sure"), self.finding(cwe="862"), self.finding(cwe=["CWE-862"]), self.finding(second_check="refuted"), self.finding(title=1),
            self.finding(path=[]), self.finding(path="orders.py"), step(file="gone.py"), step(file="../fake/fake.py", code="import json"), step(line=99), step(line=0), step(line="2"),
            step(code="delete(order_id)"), step(code=" "), {}, "x", None,
        ]  # fmt: skip
        self.assertEqual(self.give(*cases), 0)
        self.assertEqual(self.data["problems"], [])
        self.assertEqual(self.data["agent_review"]["refused"], len(cases))
        self.assertEqual(sum("was refused" in text for text in self.data["warnings"]), len(cases))

    def test_a_wrong_one_does_not_hide_the_others(self) -> None:
        self.give(self.finding(severity="bad"), self.finding())
        self.assertEqual((len(self.data["problems"]), self.data["agent_review"]["refused"]), (1, 1))

    def test_two_in_one_place_are_refused(self) -> None:
        self.give(self.finding(), self.finding(title="Another one"))
        self.assertEqual((len(self.data["problems"]), self.data["agent_review"]["refused"]), (1, 1))

    def test_what_a_scanner_reports_too_is_there_once(self) -> None:
        self.write({"app.py": "BANDIT-HIGH\n"})
        same = self.finding(cwe="CWE-78", path=[{"file": "app.py", "line": 1, "code": "BANDIT-HIGH"}])
        self.assertEqual(self.give(same), 1)
        (problem,) = self.data["problems"]
        self.assertIsNone(problem["agent"])
        self.assertIn(problem["id"], " ".join(self.data["warnings"]))

    def test_the_id_depends_on_the_code_only(self) -> None:
        self.give(self.finding())
        name = self.data["problems"][0]["id"]
        self.give(self.finding(title="Another title", cwe="CWE-639", severity="low"))
        self.assertEqual(self.data["problems"][0]["id"], name)
        self.write({"orders.py": "\n" + self.CODE})
        self.give(self.finding(path=[{"file": "orders.py", "line": 3, "code": "update(order_id)"}]))
        self.assertEqual(self.data["problems"][0]["id"], name)

    def test_a_broken_file_changes_no_result(self) -> None:
        for text in ("{", "[]", "{}", "[" * 100_000, '{"commit": 1, "read": [], "findings": []}', '{"commit": "", "read": [1], "findings": []}', '{"commit": "", "read": [], "findings": {}}'):
            with self.subTest(text[:50]):
                self.file.write_text(text, encoding="utf-8")
                self.assertEqual(self.scan("--findings", str(self.file)), 0)
                self.assertIsNone(self.data["agent_review"])
                self.assertIn("findings of the agent were not used", " ".join(self.data["warnings"]))
        self.file.unlink()
        self.assertEqual(self.scan("--findings", str(self.file)), 0)
        self.assertIsNone(self.data["agent_review"])

    def test_a_review_of_another_commit_is_named(self) -> None:
        self.give(self.finding())
        self.assertEqual(self.data["warnings"], [])
        self.give(self.finding(), commit=self.base)
        self.assertIn("another commit", " ".join(self.data["warnings"]))

    def test_no_secret_is_shown(self) -> None:
        token = planted.token()
        self.write({"key.py": f"key = '{token}'\n"})
        words = dict.fromkeys(("title", "attacker", "missing_check", "impact", "fix", "component"), f"It uses {token}")
        self.give(self.finding(**words), self.finding(path=[{"file": "key.py", "line": 1, "code": f"key = '{token}'"}]), read=[token])
        self.assertEqual(sum(bool(item["agent"]) for item in self.data["problems"]), 2)
        self.assertNotIn(token, self.markdown + json.dumps(self.data) + self.printed.getvalue())

    def test_a_person_can_accept_it(self) -> None:
        self.give(self.finding())
        until = (datetime.date.today() + datetime.timedelta(60)).isoformat()
        self.write({".security/accepted.json": json.dumps([{"id": self.data["problems"][0]["id"], "reason": "Internal tool", "accepted_by": "A person", "until": until}])})
        self.assertEqual(self.give(self.finding()), 0)
        self.assertEqual(self.data["problems"][0]["status"], f"Accepted until {until}")
        self.assertNotIn("An agent reported", self.data["result"])

    def test_it_is_not_in_the_file_for_github(self) -> None:
        self.give(self.finding())
        self.assertEqual(json.loads((self.report / "report.sarif").read_text(encoding="utf-8"))["runs"][0]["results"], [])


class PentestTests(ScanTest):
    """What a report of pentest.py adds."""

    def setUp(self) -> None:
        super().setUp()
        self.write({"app.py": "x = 1\nBANDIT-HIGH\n"})
        self.scan()
        self.id = self.data["problems"][0]["id"]
        self.attacks = self.root / "attacks.json"

    def give(self, data) -> dict:
        self.attacks.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
        self.assertEqual(self.scan("--pentest", str(self.attacks)), 1)
        problem = self.data["problems"][0]
        self.assertEqual((problem["severity"], problem["blocks"]), ("high", True))
        return problem

    def make(self, exploited: bool = True, held: tuple = (), **values) -> dict:
        return {"weaknesses": [{"scan_id": self.id, "exploited": exploited, **values}], "scan": {"held": list(held)}}

    def test_a_proven_attack_validates(self) -> None:
        problem = self.give(self.make())
        self.assertEqual((problem["exploitability"], problem["status"]), ("Shown by an attack", "Validated"))
        self.assertIn("Detected \u2192 **Validated** \u2192", self.markdown)

    def test_an_attack_that_failed_closes_nothing(self) -> None:
        problem = self.give({"weaknesses": [], "scan": {"held": [f"{self.id}: shell"]}})
        self.assertEqual((problem["exploitability"], problem["status"]), ("Attacked without success, still open", "Needs verification"))
        self.assertEqual(self.give(self.make(exploited=False))["status"], "Needs verification")

    def test_a_proven_attack_counts_more_than_one_that_failed(self) -> None:
        self.assertEqual(self.give(self.make(held=(f"{self.id}: shell",)))["status"], "Validated")

    def test_an_attack_on_another_finding_is_named(self) -> None:
        self.assertEqual(self.give(self.make(scan_id="0123456789abcdef"))["status"], "Needs verification")
        self.assertIn("0123456789abcdef", " ".join(self.data["warnings"]))
        self.give(self.make(scan_id=""))
        self.assertEqual(self.data["warnings"], [])

    def test_a_broken_report_changes_nothing(self) -> None:
        for data in ("{", [], {}, {"weaknesses": [1], "scan": {"held": []}}, {"weaknesses": [], "scan": {"held": [1]}}, "[" * 100_000):
            with self.subTest(str(data)[:30]):
                self.assertEqual(self.give(data)["status"], "Needs verification")
                self.assertIn("penetration test", " ".join(self.data["warnings"]))
        self.assertEqual(self.scan("--pentest", str(self.root / "none.json")), 1)


class FileTests(ScanTest):
    """The files for other tools: SARIF and the SBOM."""

    def read(self, name: str) -> dict:
        return json.loads((self.report / name).read_text(encoding="utf-8"))

    def results(self) -> list[dict]:
        return self.read("report.sarif")["runs"][0]["results"]

    def test_sarif_holds_old_and_new_findings_and_no_secret(self) -> None:
        self.commit({"app.py": "x\nBANDIT-HIGH\n"})
        self.write({"b.py": f"SEMGREP-MEDIUM {planted.token()}\n"})
        self.against_base()
        self.assertEqual({item["locations"][0]["physicalLocation"]["artifactLocation"]["uri"] for item in self.results()}, {"app.py", "b.py"})
        self.assertNotIn(planted.token()[4:], (self.report / "report.sarif").read_text(encoding="utf-8"))

    def test_sarif_names_files_from_the_top_of_the_repository(self) -> None:
        self.write({"sub/app.py": "BANDIT-HIGH\n"})
        self.project = self.project / "sub"
        self.scan()
        self.assertEqual(self.results()[0]["locations"][0]["physicalLocation"]["artifactLocation"]["uri"], "sub/app.py")

    def test_an_incomplete_scan_leaves_no_sarif(self) -> None:
        """GitHub would close the alerts that are missing in it as fixed."""
        self.write({"app.py": "BANDIT-HIGH\n"})
        self.assertEqual(self.scan(), 1)
        self.assertTrue((self.report / "report.sarif").is_file())
        self.behave(Semgrep="crash")
        self.assertEqual(self.scan(), 1)
        self.assertFalse((self.report / "report.sarif").exists())

    def test_the_sbom_lists_packages_under_the_name_of_the_project(self) -> None:
        self.write({"requirements.txt": "flask==3.1.0\n"})
        self.assertEqual(self.scan("--sbom"), 0)
        data = self.read("sbom.cdx.json")
        self.assertEqual(data["metadata"]["component"]["name"], "project")
        self.assertIn("flask", [item["name"] for item in data["components"]])
        self.assertNotIn(self.temp.name + "/", json.dumps(data).replace("\\\\", "/"))
        self.assertNotIn("sbom", self.data)

    def test_without_the_option_there_is_no_sbom(self) -> None:
        self.write({"requirements.txt": "flask==3.1.0\n"})
        self.scan("--sbom")
        self.assertEqual(self.scan(), 0)
        self.assertFalse((self.report / "sbom.cdx.json").exists(), "an old SBOM was left")

    def test_an_sbom_that_fails_is_not_a_pass(self) -> None:
        for behaviour in ("no sbom", "leaks"):
            with self.subTest(behaviour):
                self.behave(Trivy=behaviour)
                self.write({"requirements.txt": "flask==3.1.0\n"})
                self.assertEqual(self.scan("--sbom"), 2)
                self.assertFalse((self.report / "sbom.cdx.json").exists())
                self.assertIn("SBOM", self.data["result"])
                self.assertTrue((self.report / "report.sarif").is_file())
        self.write({"app.py": "BANDIT-HIGH\n"})
        self.assertEqual(self.scan("--sbom"), 1)
        self.missing = {"trivy"}
        self.assertEqual(self.scan("--sbom"), 1)

    def test_an_sbom_without_packages_says_so(self) -> None:
        self.assertEqual(self.scan("--sbom"), 0)
        self.assertIn("lock file", " ".join(self.data["warnings"]))


class ProgramTests(unittest.TestCase):
    def test_a_program_in_the_current_folder_is_not_used(self) -> None:
        """Windows looks there first, and that folder can be the project that is scanned."""
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name).resolve()
            path = folder / ("semgrep.exe" if os.name == "nt" else "semgrep")
            path.write_bytes(b"")
            path.chmod(0o755)
            with unittest.mock.patch.object(security_scan.shutil, "which", return_value=str(path)):
                self.assertEqual(security_scan.program("semgrep"), [str(path)])
                before = os.getcwd()
                os.chdir(folder)
                try:
                    self.assertIsNone(security_scan.program("semgrep"))
                finally:
                    os.chdir(before)


if __name__ == "__main__":
    unittest.main()
