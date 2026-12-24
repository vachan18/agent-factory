"""Writes a small project with one planted problem or more for each kind of scan. The files are made at run time, so that a
scan of Agent Factory itself does not find them. Also a command, for CI:

    python tests/planted.py --test <new folder>

It scans that project with the real scanners, and checks that each one finds its problem and that only new ones fail."""

from __future__ import annotations

import json
import os
import random
import string
import subprocess
import sys
from pathlib import Path

APP = '''import hashlib
import sqlite3
import subprocess

from flask import Flask, request

app = Flask(__name__)


@app.route("/ping")
def ping():
    host = request.args.get("host")
    return subprocess.check_output("ping -c 1 " + host, shell=True)


@app.route("/user")
def user():
    name = request.args.get("name")
    rows = sqlite3.connect("app.db").execute("SELECT * FROM users WHERE name = '" + name + "'")
    return str(rows.fetchall())


def digest(password):
    return hashlib.md5(password.encode()).hexdigest()
'''
TERRAFORM = '''resource "aws_security_group" "open" {
  name        = "open"
  description = "planted"

  ingress {
    description = "ssh"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
}
'''


def token() -> str:
    """A made-up GitHub token. Always the same, so that two runs find the same thing."""
    return "ghp_" + "".join(random.Random(7).choices(string.ascii_letters + string.digits, k=36))


def files() -> dict[str, str]:
    return {
        "app.py": APP,
        "settings.py": f'GITHUB_TOKEN = "{token()}"\n',
        "requirements.txt": "flask==3.1.0\ndjango==3.2.0\n",
        "main.tf": TERRAFORM,
        "Dockerfile": "FROM python:3.12-slim\nCOPY . /app\nCMD [\"python\", \"/app/app.py\"]\n",
        ".claude/settings.json": json.dumps({"permissions": {"defaultMode": "bypassPermissions"}, "enableAllProjectMcpServers": True}, indent=2) + "\n",
    }


def plant(folder: Path) -> None:
    for name, text in files().items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")


def test_scan(folder: Path) -> None:
    project, output = folder / "project", folder / "report"
    project.mkdir(parents=True)

    def git(*arguments: str) -> None:
        subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=test@example.com", *arguments], cwd=project, check=True)

    def scan(title: str, wanted: int, *options: str, **variables: str) -> dict:
        print(f"--- {title}", flush=True)
        script = Path(__file__).resolve().parents[1] / "scripts" / "security_scan.py"
        code = subprocess.run([sys.executable, str(script), str(project), "--output", str(output), *options], env={**os.environ, **variables}, check=False).returncode
        if code != wanted:
            sys.exit(f"{title}: exit code {code} instead of {wanted}")
        text = "".join(path.read_text(encoding="utf-8") for path in output.iterdir())
        if token() in text:
            sys.exit(f"{title}: the report holds the secret")
        return json.loads((output / "report.json").read_text(encoding="utf-8"))

    git("init", "-q")
    (project / "README.md").write_text("A clean project\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-q", "-m", "Clean")
    scan("A clean project passes", 0)
    plant(project)
    found = scan("The planted problems fail", 1, "--base", "HEAD", "--sbom")["problems"]
    tools = {tool for item in found for tool in item["tools"]}
    kinds = {item["kind"] for item in found}
    places = {(item["file"], item["line"]) for item in found if item["blocks"]}
    wanted = {("app.py", 13), ("app.py", 19), ("settings.py", 1), ("requirements.txt", 0), ("main.tf", 10), (".claude/settings.json", 3)}
    if tools != {"Semgrep", "Bandit", "Gitleaks", "Trivy"} or kinds != {"SAST", "AI security", "Secrets", "SCA", "IaC"} or not places >= wanted:
        sys.exit(f"Not everything was found: {tools}, {kinds}, {places}")
    alerts = json.loads((output / "report.sarif").read_text(encoding="utf-8"))["runs"][0]["results"]
    sbom = json.loads((output / "sbom.cdx.json").read_text(encoding="utf-8"))
    packages = {(item["name"], item.get("version")) for item in sbom["components"]}
    if len(alerts) != sum(item["severity"] != "low" for item in found) or ("django", "3.2.0") not in packages or sbom["metadata"]["component"]["name"] != "project":
        sys.exit(f"The SARIF file or the SBOM is wrong: {len(alerts)} alerts for {len(found)} findings, {packages}")
    git("add", "-A", "-f")
    git("commit", "-q", "-m", "Planted")
    (project / "app.py").write_text("import os\n\n" + APP, encoding="utf-8")
    scan("Old problems on other lines pass", 0, "--base", "HEAD")
    (project / "app.py").write_text(APP + '\n\ndef run(name):\n    return subprocess.check_output("ls " + name, shell=True)\n', encoding="utf-8")
    scan("A new problem fails", 1, "--base", "HEAD")

    def follow(command: str, *options: str) -> None:
        print(f"--- vulnerabilities.py {command}", flush=True)
        script = Path(__file__).resolve().parents[1] / "scripts" / "vulnerabilities.py"
        if code := subprocess.run([sys.executable, str(script), command, str(project), *options], check=False).returncode:
            sys.exit(f"vulnerabilities.py {command}: exit code {code} instead of 0")

    def commit(title: str) -> str:
        git("add", "-A", "-f")
        git("commit", "-q", "-m", title)
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=project, check=True, capture_output=True, text=True).stdout.strip()

    follow("record", "--scan", str(output / "report.json"))
    entries = json.loads((project / ".security" / "vulnerabilities.json").read_text(encoding="utf-8"))
    ping = next(item for item in found if (item["file"], item["line"]) == ("app.py", 13))
    number = next(entry["id"] for entry in entries if set(entry["fingerprints"]) & set(ping["ids"]))
    (project / "app.py").write_text(APP.replace('"ping -c 1 " + host, shell=True', '["ping", "-c", "1", "--", host]'), encoding="utf-8")
    (project / "test_app.py").write_text("def test_ping_uses_no_shell():\n    pass\n", encoding="utf-8")
    fix = commit("Fix")
    scan("The fixed project passes", 0, "--base", "HEAD~1")
    follow("fixed", number, "--scan", str(output / "report.json"), "--commit", fix, "--test", "test_app.py::test_ping_uses_no_shell", "--summary", "A shell ran text of a user", "--component", "Ping page", "--cwe", "CWE-78")
    follow("check")
    commit("Register")
    (project / "app.py").write_text(APP, encoding="utf-8")
    back = [item for item in scan("A fixed problem that is back fails", 1, "--base", "HEAD")["problems"] if item["number"] == number]
    if not back or back[0]["status"] != "Returned after a fix" or not back[0]["blocks"]:
        sys.exit(f"The fixed problem is not shown as returned: {back}")
    print("Every scanner found its problems, and a fixed one that came back was noticed.")


if __name__ == "__main__":
    test_scan(Path(sys.argv[2]))
