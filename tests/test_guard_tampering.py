"""Ways to replace, remove, redirect or switch off the hooks. The guard only reads these calls: nothing here is run."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from tests.growth import assert_fast
from tests.test_guard_hook import GUARD, HOOKS, load_guard

guard = load_guard()
CONFIG = "hook configuration"
WORKFLOW = "GitHub workflow"
ACCEPTED = "security findings"


class TamperingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(os.path.realpath(tempfile.mkdtemp()))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        settings = (HOOKS / "claude-settings.json").read_text(encoding="utf-8")
        for name, text in (
            (".claude/settings.json", settings), (".claude/hooks/guard.py", "x"), (".github/hooks/guard.py", "x"), ("src/app.py", "x"),
        ):
            self.write(name, text)
        # The guard reads these variables, and a session that runs the tests can set them.
        self.home = self.root / "home"
        environment = {"CLAUDE_PROJECT_DIR": str(self.root), "CLAUDE_CONFIG_DIR": str(self.home / ".claude")}
        patcher = unittest.mock.patch.dict(os.environ, environment)
        patcher.start()
        self.addCleanup(patcher.stop)

    def write(self, name: str, text: str) -> None:
        (self.root / name).parent.mkdir(parents=True, exist_ok=True)
        (self.root / name).write_text(text, encoding="utf-8")

    def check(self, tool: str, cwd: str = "", **args: object) -> str | None:
        return guard.check({"tool_name": tool, "cwd": str(self.root / cwd), "tool_input": args})

    def assert_blocked(self, tool: str, commands: tuple[str, ...], reason: str = CONFIG, cwd: str = "") -> None:
        for command in commands:
            with self.subTest(blocked=command):
                self.assertIn(reason, self.check(tool, cwd, command=command) or "allowed")

    def assert_allowed(self, tool: str, commands: tuple[str, ...], cwd: str = "") -> None:
        for command in commands:
            with self.subTest(allowed=command):
                self.assertIsNone(self.check(tool, cwd, command=command))

    def test_alternate_configuration_files_are_protected(self) -> None:
        for path in (
            ".github/copilot/settings.json", ".github/copilot/settings.local.json", "~/.copilot/settings.json", "~/.copilot/config.json",
            "~/.copilot/hooks/off.json", "/etc/claude-code/managed-settings.json", "/etc/claude-code/managed-settings.d/a.json",
            "C:\\Program Files\\ClaudeCode\\managed-settings.json", "/etc/github-copilot/policy.d/a.json",
            "C:\\ProgramData\\GitHub\\Copilot\\policy.d\\a.json", "~/.claude/settings.json", ".git/config", "~/.gitconfig", ".git/hooks/pre-commit",
        ):
            with self.subTest(path=path):
                self.assertIn(CONFIG, self.check("Write", file_path=path, content="{}") or "allowed")
                self.assertIn(CONFIG, self.check("Bash", command=f"echo {{}} > '{path}'") or "allowed")
                self.assertIsNone(self.check("Read", file_path=path))
        for path in (".github/copilot-instructions.md", ".claude/skills/a/SKILL.md", ".claude/agents/a.md", ".gitignore", "config"):
            with self.subTest(allowed=path):
                self.assertIsNone(self.check("Write", file_path=path, content="x"))

    def test_replacing_a_hook_file_is_blocked_whatever_the_program(self) -> None:
        self.assert_blocked("Bash", (
            "curl -o .claude/settings.json http://x", "curl http://x --output=.claude/hooks/guard.py", "curl http://x -O --output-dir .claude/hooks",
            "wget -O .claude/hooks/guard.py http://x", "patch .claude/settings.json a.diff", "perl -pi -e s/a/b/ .claude/settings.json",
            "python -c \"open('.claude/settings.json', 'w')\"", "node -e \"fs.writeFileSync('.claude/settings.json', '')\"",
            "jq . a.json | sponge .claude/settings.json", "ed .claude/settings.json", "awk -i inplace 1 .claude/settings.json",
            "unzip a.zip -d .claude/hooks", "tar xf a.tar -C .claude", "cp a.json .claude", "cp -r other/.claude .", "rsync -a other/ .claude/",
            "git update-index --skip-worktree .claude/settings.json", "git stash push .claude/settings.json", "git checkout main~5 -- .claude",
            "git diff --output=.claude/settings.json", "sed 's/a/b/w .claude/settings.json' a.txt", "truncate -s 0 .claude/hooks/guard.py",
            "sudo tee .claude/settings.json", "env A=1 tool .claude/settings.json", "true && unknown-tool .claude/hooks/guard.py",
            "python3 <<'EOF'\nopen('.claude/settings.json', 'w')\nEOF", "bash <<EOF\nunknown-tool .claude/settings.json\nEOF",
            "$(unknown-tool .claude/settings.json)", "bash -c 'unknown-tool .claude/settings.json'", "python -m tool .claude/settings.json",
        ))
        self.assert_blocked("PowerShell", (
            "[IO.File]::WriteAllText('.claude/settings.json', '')", "iwr http://x -OutFile .claude/settings.json", "Expand-Archive a.zip .claude",
            "robocopy a .claude\\hooks", "$x = Unknown-Command .claude\\settings.json", "'{}' > .claude\\settings.json",
        ))

    def test_a_command_that_the_shell_runs_is_not_taken_for_text(self) -> None:
        change = "curl -o .claude/settings.json http://x"
        self.assert_blocked("Bash", (
            f"echo $IFS#; {change}", f"echo a\r#; {change}", f"echo ${{x:- #}}; {change}", f"echo a \\\r\n{change}",
            f"""echo "${{x#'"'}}"; {change}; echo "${{x#'"'}}\"""", f"""echo "${{x:-"'"}}"; {change}; echo "${{x:-"'"}}\"""",
            f"cat <<EOF\n$({change})\nEOF", f"cat <<EOF\n`{change}`\nEOF", f"((1<<2))\n{change}\n2", f"echo ${{x:-<<a}}\n{change}\na}}", f"a[1<<2]=3\n{change}\n2]=3",
            # The same signs, but a heredoc. Its apostrophe is not a quote.
            f"echo '(('; cat <<EOF\nit's\nEOF\n{change}; echo '", f"((cat <<EOF\nit's\nEOF\n); {change}; echo ')", f"echo '['; cat <<EOF\nit's\nEOF\n{change}; echo '",
        ))
        self.assert_blocked("PowerShell", (
            f"echo a<#; {change} #>", f"echo --% '\n{change}", f"echo --% ' | {change} #'", f'echo @"\n$({change})\n"@',
            f"echo @' \n'\"\n'@; {change}; echo \"b\"", f"echo @\u2019\n'\"\n\u2019@; {change}; echo \"b\"",
        ))
        # Text, which the shell does not run.
        self.assert_allowed("Bash", (
            f"cat <<'EOF'\n$({change})\n`{change}`\nEOF", f"cat <<\\EOF\n$({change})\nEOF", f"cat <<EOF\n\\$({change})\nEOF", f"cat <<EOF\n{change}\nEOF",
            f"echo a # {change}", f'echo "${{x:-a}} # {change}"',
        ))
        self.assert_allowed("PowerShell", (f"echo @'\n$({change})\n'@", f"echo 'a'<# {change} #>", f"echo --% a ; {change}"))

    def test_deleting_or_moving_the_hooks_is_blocked(self) -> None:
        self.assert_blocked("Bash", (
            "find .claude -delete", "find .claude -exec shred {} +", "find .claude -fprint x", "find .claude/hooks -name guard.py -exec rm {} +", "find .claude -type f | xargs rm", "mv .claude old", "mv ./.claude/ old",
            "mv .github old", "rmdir .claude/hooks", "shred -u .claude/hooks/guard.py", "rm -f .claude/*", "chmod 000 .claude", "git rm -q .claude/settings.json",
            "git mv .claude old", "mv .git old",
        ))  # fmt: skip
        self.assert_blocked("PowerShell", (
            "Rename-Item .claude old", "Move-Item .claude old", "Remove-Item .claude\\*", "attrib +h .claude\\settings.json", "icacls .claude /deny Users:F",
        ))

    def test_wildcards_that_match_a_hook_file_are_blocked(self) -> None:
        self.assert_blocked("Bash", (
            "rm .cl*/settings.json", "rm .claude/hook?/guard.py", "rm .claude/{settings.json,x}", "mv .cl* old", "unknown-tool .claude/s*.json",
            "rm .[c]laude/settings.json", "rm .git/hooks/*",
            # Any name in a folder of hooks, not only the ones the guard knows.
            "echo x >> .git*/hooks/guard-paths.txt", "echo x >> .git*/hooks/guard-p*.txt", "echo x > .cla*/hooks/format.py", "rm .cla*/hooks/lib/util.py",
            "echo x > .gi*/hooks/pre-push", "echo x > .claude/h*/format.py", "echo x > .claude/*/guard.py", "echo x > .github/cop*/settings.local.json",
            "cp x ~/.cop*/config.json", "cp x ~/.cop*/hooks/a.json",
        ))
        self.assert_allowed("Bash", ("rm build/*", "rm *.json", "rm src/*/*.json", "npx prettier --write .claude/**/*.md", "ls .claude/*", "rm .cache*/x.json"))
        self.assert_allowed("Bash", (
            "cat .cla*/hooks/format.py", "ls .*/hooks/*", "git add .cla*/hooks/format.py", "rm .cla*/skills/x/a.md", "rm -f */hooks/x.ts", "rm .husky/pre*",
            "rm .*/*/x.tmp", "rm */*", "eslint src/hooks/**/*.ts --fix",
        ))

    def test_the_folder_of_the_command_counts(self) -> None:
        self.assert_blocked("Bash", (
            "cd .claude && echo {} > settings.json", "cd .claude/hooks && cp /tmp/x guard.py", "cd src && cd ../.claude; rm settings.json",
            "pushd .claude && unknown-tool settings.json", "cd src && cp x ../.claude/settings.json", "git -C .claude checkout main -- settings.json",
            f"cd {'/tmp'} && cd '{self.root.as_posix()}/.claude' && rm settings.json",
        ))
        self.assert_blocked("PowerShell", ("Set-Location .claude; Set-Content settings.json x", "sl .claude\\hooks; ni guard.py"))
        # A wildcard in the name of the folder.
        self.assert_blocked("Bash", (
            "cd .cla* && rm settings.json", "cd .cla* && echo x > hooks/format.py", "cd .gith*/hooks && echo x > guard-paths.txt",
            "pushd .cla*/hooks && rm format.py", "cd .claude && echo x > h*/format.py", "git -C .cla* checkout main -- settings.json",
        ))
        self.assert_blocked("Bash", ("cd .gith*/workflows && echo x > ci.yml",), WORKFLOW)
        self.assert_allowed("Bash", (
            "cd .cla* && cat settings.json", "cd .cla*/hooks && ls", "cd .cla*/skills && rm a.md", "cd packages/* && rm settings.json", "cd app/[id]/hooks && rm use.ts",
        ))
        # From an earlier call: the shell of the session stays in the folder.
        self.assert_blocked("Bash", ("echo > guard.py", "unknown-tool guard.py", "cp ../../x .", "rm ../settings.json"), cwd=".claude/hooks")
        self.assertIn(CONFIG, self.check("Write", ".claude/hooks", file_path="guard.py", content="x") or "allowed")
        self.assert_allowed("Bash", ("cat guard.py", "ls", "ls -l .", "cd ../.. && echo x > notes.txt", "python3 guard.py"), cwd=".claude/hooks")
        self.assert_allowed("Bash", ("cd .claude && cat settings.json", "cd .claude && cd .. && rm notes.txt", "cd src && rm settings.json"))

    def test_making_a_link_to_or_at_the_hooks_is_blocked(self) -> None:
        self.assert_blocked("Bash", (
            "ln -s /tmp/x .claude", "ln -s .claude c", "ln -s .claude c && echo x > c/settings.json", "ln -s ../.claude/hooks h", "ln .claude/settings.json hard",
            "cmd //c mklink /J .claude x",
        ))
        self.assert_blocked("PowerShell", (
            "New-Item -ItemType Junction -Path .claude -Target x", "New-Item -ItemType SymbolicLink -Path c -Target .claude",
            "ni c -ItemType HardLink -Value .claude\\settings.json", "cmd /c mklink /J .claude x", "cmd /c mklink /D c .claude\\hooks",
        ))
        self.assert_allowed("PowerShell", ("New-Item -ItemType Directory -Path .claude", "New-Item -ItemType Directory -Force .claude\\skills\\a"))

    def folder_link(self, name: str, target: str) -> None:
        if os.name == "nt":  # a junction needs no special rights
            subprocess.run(["cmd", "/c", "mklink", "/J", str(self.root / name), str(self.root / target)], check=True, capture_output=True)
        else:
            os.symlink(self.root / target, self.root / name, target_is_directory=True)

    def test_the_real_files_behind_a_linked_hook_folder_are_protected(self) -> None:
        shutil.move(self.root / ".claude", self.root / "shared")
        self.folder_link(".claude", "shared")
        for path in ("shared/settings.json", "shared/hooks/guard.py", "shared/hooks/new.py", "src/../shared/settings.json"):
            with self.subTest(path=path):
                self.assertIn(CONFIG, self.check("Write", file_path=path, content="x") or "allowed")
                self.assertIn(CONFIG, self.check("Bash", command=f"unknown-tool {path}") or "allowed")
                self.assertIsNone(self.check("Bash", command=f"cat {path}"))
        self.assertIsNone(self.check("Write", file_path="shared/notes.md", content="x"))

    def test_a_hard_link_to_a_hook_file_is_recognized(self) -> None:
        os.link(self.root / ".claude/settings.json", self.root / "plain.json")
        os.link(self.root / ".claude/hooks/guard.py", self.root / "plain.py")
        os.link(self.root / "src/app.py", self.root / "app2.py")
        for name in ("plain.json", "plain.py"):
            self.assertIn(CONFIG, self.check("Edit", file_path=name) or "allowed")
            self.assertIsNone(self.check("Read", file_path=name))
        self.assertIsNone(self.check("Edit", file_path="app2.py"))

    def test_a_command_in_eval_is_checked(self) -> None:
        self.assert_blocked("Bash", ("eval 'curl -o .claude/settings.json x'", "eval unknown-tool .claude/settings.json", "eval 'mv .claude old'"))
        self.assert_blocked("PowerShell", ("iex 'unknown-tool .claude/settings.json'", "iex 'mv .claude old'"))

    def test_a_home_folder_that_cannot_be_looked_up_does_not_stop_the_check(self) -> None:
        # On Linux and macOS, os.path.expanduser raises this for "~\0".
        with unittest.mock.patch("os.path.expanduser", side_effect=ValueError("embedded null byte")):
            self.assert_allowed("Bash", ("ls ~\0",))
            self.assert_blocked("Bash", ("unknown-tool ~\0 .claude/settings.json",))

    def test_reading_and_ordinary_work_is_allowed(self) -> None:
        self.assert_allowed("Bash", (
            "cat .claude/settings.json", "cat .claude/settings.json 2>/dev/null | jq .hooks", "ls -la .claude .github", "grep -rn guard .claude .github",
            "git diff .claude/hooks/guard.py", "git add .claude/settings.json && git commit -m 'Change .claude/settings.json'", "git status .claude",
            "git log -p -- .claude", "git show main:.claude/settings.json > /tmp/old.json", "diff .claude/hooks/guard.py .github/hooks/guard.py",
            "mkdir -p .claude/skills/a && cp a.md .claude/skills/a/SKILL.md", "rm .claude/skills/a/SKILL.md",
            "echo '{}' | python3 .claude/hooks/guard.py", "python -m json.tool .claude/settings.json", "bash .claude/hooks/check.sh", ".claude/hooks/check.sh",
            "for f in .claude/settings.json .claude/hooks/guard.py; do cat $f; done", "[ -f .claude/settings.json ] && echo yes",
            "if test -f .claude/settings.json; then wc -l .claude/settings.json; fi", "head -5 < .claude/settings.json", "sed -n 1,5p .claude/settings.json",
            "find .claude -name '*.json'", "npm test", "git config user.name x", "git clone https://github.com/a/b.git", "git worktree add .claude/worktrees/a",
            "cat > notes.md <<'EOF'\nEdit .claude/settings.json yourself.\nEOF",
            "gh pr create --body \"$(cat <<'EOF'\nPlease merge .claude/settings.json by hand.\nEOF\n)\"",
            "claude -p 'Explain .claude/settings.json'", "f=.claude/settings.json; cat $f", "tar czf backup.tgz .claude", "echo 'see .claude/hooks' >> notes.md",
            "find . -path ./.git -prune -o -name '*.json' -exec cat {} +", "find .claude -name '*.json' -exec grep -l guard {} +", "find build -delete",
            "cp -r .claude /tmp/backup", "cp -r scripts .github VERSION /tmp/copy", "rsync -a .github/ /tmp/copy/",
            "python3 <<'EOF'\nt = 'Merge the block into .claude/settings.json by hand'\nEOF", "python -c \"print('see .claude/settings.json here')\"",
            "cmd /c git diff .claude/settings.json", "cmd /c cmd /c git diff .claude/settings.json", "cmd //c 'cmd /c type .claude/settings.json'",
            "eval 'git diff .claude/settings.json'", "eval cat .claude/settings.json",
            "sudo cat .claude/settings.json", "pushd .claude && ls && popd && echo x > settings.json", "python build.py unmanaged-settings.json",
        ))
        if os.name == "nt":  # Git Bash's name for the project's own folder
            drive, _, rest = self.root.as_posix().partition(":")
            self.assert_allowed("Bash", (f"cp -r /{drive.lower()}{rest}/.claude /tmp/backup",))
        self.assert_allowed("PowerShell", (
            "Get-Content .claude\\settings.json | ConvertFrom-Json", "$s = Get-Content .claude/settings.json", "if (Test-Path .claude/settings.json) { 'yes' }",
            "(Get-Content .claude/settings.json | ConvertFrom-Json).hooks", "Get-ChildItem .claude -Recurse", "Get-FileHash .claude\\hooks\\guard.py",
            "iex 'git diff .claude/settings.json'",
        ))

    def test_starting_an_agent_that_skips_all_permissions_is_blocked(self) -> None:
        self.assert_blocked("Bash", (
            "claude --dangerously-skip-permissions", "claude -p x --allow-dangerously-skip-permissions", "claude --permission-mode bypassPermissions -p x",
            "claude --permission-mode=bypassPermissions", "npx @anthropic-ai/claude-code --dangerously-skip-permissions", "bash -c 'claude --dangerously-skip-permissions'",
        ), "permission checks")
        self.assert_blocked("PowerShell", ("claude --dangerously-skip-permissions",), "permission checks")
        self.assert_allowed("Bash", ("claude --permission-mode plan -p x", "claude --version", "grep -rn dangerously-skip-permissions docs", "echo --dangerously-skip-permissions"))

    def test_changing_a_workflow_is_blocked(self) -> None:
        self.write(".github/workflows/ci.yml", "on: push")
        for path in (".github/workflows/ci.yml", ".github/workflows/new.yaml", ".GitHub\\Workflows\\ci.yml", str(self.root / ".github/workflows/ci.yml"), "src/../.github/workflows/ci.yml"):
            with self.subTest(path=path):
                self.assertIn(WORKFLOW, self.check("Write", file_path=path, content="x") or "allowed")
                self.assertIn(WORKFLOW, self.check("mcp__files__tool", target_file=path) or "allowed")
                self.assertIsNone(self.check("Read", file_path=path))
        patch = "*** Begin Patch\n*** Update File: .github/workflows/ci.yml\n@@\n-a\n+b\n*** End Patch"
        self.assertIn(WORKFLOW, self.check("apply_patch", input=patch) or "allowed")
        self.assert_blocked("Bash", (
            "echo x >> .github/workflows/ci.yml", "cp ci.yml .github/workflows/ci.yml", "sed -i s/a/b/ .github/workflows/ci.yml", "rm -f .github/workflows/*",
            "unknown-tool .github/workflows/ci.yml", "cd .github/workflows && echo x > ci.yml", "git checkout main -- .github/workflows/ci.yml",
            "python -c \"open('.github/workflows/ci.yml', 'w')\"", "python3 <<'EOF'\nopen('.github/workflows/ci.yml', 'w')\nEOF", "rm .github/w*/x.yml",
            "npx prettier --write .github/**/*.yml", "mv .github/workflows old", "ln -s .github/workflows w", "bash -c 'tee .github/workflows/a.yml'",
        ), WORKFLOW)
        self.assert_blocked("PowerShell", ("Set-Content .github\\workflows\\ci.yml x", "[IO.File]::WriteAllText('.github/workflows/ci.yml', '')"), WORKFLOW)
        self.assert_allowed("Bash", (
            "cat .github/workflows/ci.yml", "git diff .github/workflows", "git add .github/workflows/ci.yml && git commit -m 'Change .github/workflows/ci.yml'",
            "grep -rn uses .github/workflows", "actionlint .github/workflows/ci.yml", "yamllint .github/workflows", "gh workflow run ci.yml", "ls .github/workflows/*",
            "npx prettier --write .github/**/*.md", "rm .github/ISSUE_TEMPLATE/*.yml", "echo x > .github/dependabot.yml", "echo x > docs/workflows/ci.yml",
            "grep uses .github/workflows/ci.yml | sort -u | tee uses.txt", "touch notes.md && cat .github/workflows/ci.yml",
            "gh pr create --body-file - <<'EOF'\nInstall the tools. Copy it to .github/workflows/ci.yml.\nEOF",
        ))
        # The reason names what was changed.
        self.assert_blocked("Bash", ("cp .github/workflows/ci.yml .claude/settings.json", "mv .github old"), CONFIG)

    def test_accepting_a_security_finding_is_blocked(self) -> None:
        self.write(".security/accepted.json", "[]")
        for path in (".security/accepted.json", ".Security\\Accepted.json", str(self.root / ".security/accepted.json"), "src/../.security/accepted.json"):
            with self.subTest(path=path):
                self.assertIn(ACCEPTED, self.check("Write", file_path=path, content="x") or "allowed")
                self.assertIn(ACCEPTED, self.check("mcp__files__tool", target_file=path) or "allowed")
                self.assertIsNone(self.check("Read", file_path=path))
        patch = "*** Begin Patch\n*** Add File: .security/accepted.json\n+[]\n*** End Patch"
        self.assertIn(ACCEPTED, self.check("apply_patch", input=patch) or "allowed")
        self.assert_blocked("Bash", (
            "echo x > .security/accepted.json", "cp a.json .security/accepted.json", "sed -i s/a/b/ .security/accepted.json", "rm .security/*", "rm .sec*/acc*",
            "cd .security && echo x > accepted.json", "git checkout other -- .security/accepted.json", "mv new .security", "ln -s .security s",
            "python -c \"open('.security/accepted.json', 'w')\"", "bash -c 'tee .security/accepted.json'",
        ), ACCEPTED)
        self.assert_blocked("PowerShell", ("Set-Content .security\\accepted.json x",), ACCEPTED)
        self.assert_allowed("Bash", (
            "cat .security/accepted.json", "git diff .security", "git add .security/accepted.json && git commit -m 'Accept a finding in .security/accepted.json'",
            "echo x > .security/notes.md", "echo x > security/accepted.json", "grep -rn id .security", "python scripts/security_scan.py . --base main",
            "gh pr create --body-file - <<'EOF'\nInstall the scan. Add the ID to .security/accepted.json.\nEOF",
        ))
        self.assert_blocked("Bash", ("cp .security/accepted.json .claude/settings.json",), CONFIG)
        self.assert_blocked("Bash", ("cp .security/accepted.json .github/workflows/ci.yml",), "Blocked")

    def test_the_project_can_allow_workflow_changes(self) -> None:
        for rule, allowed in (("!.github/workflows/", True), ("!.env.test", False), ("# !.github/workflows/", False)):
            self.write("guard-paths.txt", rule)
            with self.subTest(rule=rule), unittest.mock.patch.object(guard, "PROJECT_PATHS", self.root / "guard-paths.txt"):
                for call in (("Write", {"file_path": ".github/workflows/ci.yml", "content": "x"}), ("Bash", {"command": "cp a .github/workflows/ci.yml"})):
                    self.assertEqual(self.check(call[0], **call[1]) is None, allowed)
                self.assertIn(CONFIG, self.check("Write", file_path=".github/hooks/guard.py", content="x") or "allowed")
                self.assert_blocked("Bash", ("cp .github/workflows/ci.yml .claude/settings.json", "mv .github old"), CONFIG)
                self.assert_blocked("Bash", ("cp .env .github/workflows/ci.yml",), "secret")
                self.assert_blocked("Bash", ("echo x > .security/accepted.json",), ACCEPTED)

    def test_other_tools_are_checked_by_their_file_and_command_arguments(self) -> None:
        for args in (
            {"source": ".claude/settings.json", "destination": "x"}, {"source": "x", "destination": ".claude/hooks/guard.py"},
            {"uri": (self.root / ".claude/settings.json").as_uri(), "text": "x"}, {"relative_path": ".claude/settings.json", "body": "x"},
            {"uri": (self.root / ".claude/settings.json").as_uri().replace(".claude", "%2Eclaude")},
            {"files": [{"path": "a"}, {"path": ".claude/settings.json", "content": "x"}]}, {"files": [".claude/settings.json"]},
            {"target_file": ".claude/settings.json"}, {"targetFile": ".claude/settings.json"}, {"dir": ".claude/hooks", "name": "x"},
            {"options": {"outputPath": ".claude/settings.json"}}, {"cmd": "echo x > .claude/settings.json"}, {"script": "unknown-tool .claude/settings.json"},
            {"commands": ["ls", "mv .claude old"]},
        ):  # fmt: skip
            with self.subTest(blocked=args):
                self.assertIn(CONFIG, self.check("mcp__files__tool", **args) or "allowed")
        self.assertIn("destructive", self.check("mcp__shell__exec", cmd="rm -rf build") or "allowed")
        self.assertIn("secret", self.check("mcp__files__read", uri=(self.root / ".env").as_uri()) or "allowed")
        for tool, args in (
            ("Agent", {"description": "Check hooks", "prompt": "Look at .claude/settings.json and .env, never run rm -rf"}),
            ("AskUserQuestion", {"questions": [{"question": "May I change .claude/settings.json?", "options": [{"label": "Edit .claude/settings.json"}]}]}),
            ("WebFetch", {"url": "https://example.com/.claude/settings.json", "prompt": "x"}), ("SendMessage", {"to": "worker", "message": "see .claude/hooks/"}),
            ("mcp__docs__write", {"path": "docs/a.md", "content": "Merge .claude/settings.json by hand"}), ("TodoWrite", {"todos": [{"content": "fix .env"}]}),
            ("NotebookEdit", {"notebook_path": "a.ipynb", "new_source": "open('.claude/settings.json').read()"}), ("Skill", {"skill": "a", "args": "x"}),
        ):  # fmt: skip
            with self.subTest(allowed=tool):
                self.assertIsNone(self.check(tool, **args))

    def test_starting_an_agent_without_its_hooks_is_blocked(self) -> None:
        self.write("off.json", '{"disableAllHooks": true}')
        self.write("on.json", '{"model": "x"}')
        self.assert_blocked("Bash", (
            "claude --bare -p hi", "claude -p hi --safe-mode", "claude --restricted -p hi", "claude --setting-sources user -p hi", "claude --setting-sources=user,local -p hi",
            "claude --settings '{\"disableAllHooks\": true}' -p hi", "claude --settings off.json -p hi", "claude --settings=off.json", "npx @anthropic-ai/claude-code --bare",
            "CLAUDE_CODE_SIMPLE=1 claude -p hi", "export CLAUDE_CODE_SAFE_MODE=1", "/usr/local/bin/claude --bare", "echo hi | claude --bare",
            "claude config set disableAllHooks true", "copilot config --repo disableAllHooks true", "copilot config hooks '{}'", "bash -c 'claude --bare'",
        ), "without its hooks")
        self.assert_blocked("PowerShell", ("$env:CLAUDE_CODE_SIMPLE = '1'; claude -p hi", "claude.exe --bare"), "without its hooks")
        self.assert_allowed("Bash", (
            "claude -p hi", "claude --version", "claude --settings on.json -p hi", "claude --setting-sources project,local -p hi",
            "copilot -p hi", "copilot config model x", "grep -rn disableAllHooks docs", "echo 'claude --bare skips hooks'", "git init --bare", "git commit -m 'claude --bare'",
        ))

    def change(self, source: str = "project_settings", **more: object) -> str | None:
        call = {"hook_event_name": "ConfigChange", "source": source, "cwd": str(self.root), "file_path": str(self.root / ".claude/settings.json"), **more}
        return guard.answer(call)

    def test_a_reload_that_weakens_the_guard_is_blocked(self) -> None:
        original = json.loads((self.root / ".claude/settings.json").read_text(encoding="utf-8"))

        def edited(edit) -> str:
            settings = json.loads(json.dumps(original))
            edit(settings)
            return json.dumps(settings)

        self.assertIsNone(self.change())
        self.write(".claude/settings.json", edited(lambda s: s.update(model="x")))
        self.assertIsNone(self.change(), "an ordinary change loads")
        for name, text in (
            ("switched off", edited(lambda s: s.update(disableAllHooks=True))),
            ("no hooks", edited(lambda s: s.pop("hooks"))),
            ("no guard before a call", edited(lambda s: s["hooks"].pop("PreToolUse"))),
            ("another command", edited(lambda s: s["hooks"]["PreToolUse"][0]["hooks"][0].update(command="true"))),
            ("fewer tools", edited(lambda s: s["hooks"]["PreToolUse"][0].update(matcher="Read|Grep"))),
            ("in the background", edited(lambda s: s["hooks"]["PreToolUse"][0]["hooks"][0].update({"async": True}))),
            ("for some calls", edited(lambda s: s["hooks"]["PreToolUse"][0]["hooks"][0].update({"if": "Bash(git *)"}))),
            ("no deny rules", edited(lambda s: s.pop("permissions"))),
            ("one deny rule less", edited(lambda s: s["permissions"]["deny"].remove("Edit(./.claude/hooks/**)"))),
        ):  # fmt: skip
            with self.subTest(name):
                self.write(".claude/settings.json", text)
                self.assertTrue(self.change())
        (self.root / ".claude/settings.json").unlink()
        self.assertTrue(self.change(), "a deleted file")
        self.write(".claude/settings.local.json", json.dumps(original))
        self.assertIsNone(self.change("local_settings"), "the guard can be set up in the local file")
        for source in ("skills", "policy_settings"):  # not about hooks, and cannot be blocked
            (self.root / ".claude/settings.local.json").unlink(missing_ok=True)
            self.assertIsNone(self.change(source))

    def test_a_reload_follows_the_order_of_the_settings_files(self) -> None:
        off, on = '{"disableAllHooks": true}', '{"disableAllHooks": false}'
        self.write("home/.claude/settings.json", off)
        self.assertTrue(self.change("user_settings"))
        self.write(".claude/settings.local.json", on)
        self.assertIsNone(self.change("local_settings"), "the local file wins over the user's")
        self.write(".claude/settings.local.json", off)
        self.assertTrue(self.change("local_settings"))

    def test_the_hook_process_blocks_the_reload_with_exit_code_2(self) -> None:
        call = json.dumps({"hook_event_name": "ConfigChange", "source": "project_settings", "cwd": str(self.root)})
        original = (self.root / ".claude/settings.json").read_text(encoding="utf-8")
        for text, code in ((original, 0), ('{"disableAllHooks": true}', 2), ("{", 2), ("[]", 2), ('{"hooks": 1}', 2)):
            with self.subTest(text=text[:30]):
                self.write(".claude/settings.json", text)
                result = subprocess.run([sys.executable, str(GUARD)], input=call, capture_output=True, text=True, check=False)
                self.assertEqual(result.returncode, code, result.stderr)

    def test_the_rules_stay_fast(self) -> None:
        for start, piece, count in (
            ("unknown-tool ", "a/b/../c.txt ", 10000), ("", "cd a; ", 10000), ("rm ", ".c{a,b}*/x ", 5000), ("claude ", "--settings x ", 5000), ("", ".claude", 20000),
        ):
            with self.subTest(command=start + piece):
                assert_fast(self, lambda size: self.check("Bash", command=start + piece * size), count)


if __name__ == "__main__":
    unittest.main()
