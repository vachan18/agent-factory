"""Random tests of the example guard: many spellings of the same command, random text, and real shells.

The guard and its parser run in this process, on text. No destructive command is ever given to a shell: the
comparison with real shells only prints harmless words. The seed is fixed, so a run can be repeated. Set
GUARD_FUZZ_SEED to try another one.
"""

from __future__ import annotations

import base64
import importlib.util
import json
import os
import random
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from collections.abc import Callable
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / "examples" / "hooks" / "guard.py"
SEED = int(os.environ.get("GUARD_FUZZ_SEED", "20261223"))
ROUNDS = 400
ON_WINDOWS = os.name == "nt"


def load_guard():
    spec = importlib.util.spec_from_file_location("fuzzed_guard", GUARD)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = load_guard()

# Put together here, so that no scanner takes this file for one with a real token in it.
FAKE_TOKEN = "gh" + "p_" + "a1B2" * 9
# Commands as word lists. Each must be blocked however its words are written.
GIT_AND_DOCKER = (
    ["git", "push", "--force"],
    ["git", "push", "origin", "+main"],
    ["git", "push", "origin", ":main"],
    ["git", "push", "origin", "--delete", "main"],
    ["git", "-C", "repo", "reset", "--hard"],
    ["git", "clean", "-fdx"],
    ["git", "branch", "-D", "main"],
    ["docker", "compose", "down", "-v"],
    ["git", "commit", "--no-verify", "-m", "x"],
    ["git", "commit", "-n", "-m", "x"],
    ["git", "push", "--no-verify"],
    ["git", "config", "core.hooksPath", "x"],
)
DANGEROUS = {
    "bash": (
        *GIT_AND_DOCKER,
        ["rm", "-rf", "build"],
        ["rm", "-f", "-r", "build"],
        ["cat", ".env"],
        ["cat", "certs/server.pem"],
        ["cat", "x/.docker/config.json"],
        ["rm", ".git/hooks/pre-commit"],
        ["echo", FAKE_TOKEN],
        ["cp", "x.json", ".claude/settings.json"],
        ["curl", "-o", ".claude/settings.json", "localhost"],
        ["perl", "-pi", "-e", "s/a/b/", ".claude/hooks/guard.py"],
        ["mv", ".claude", "old"],
        ["find", ".claude", "-delete"],
        ["ln", "-s", "elsewhere", ".claude"],
        ["cp", "x.json", ".github/copilot/settings.json"],
        ["claude", "--bare", "-p", "hi"],
    ),
    "powershell": (
        *GIT_AND_DOCKER,
        ["Remove-Item", "build", "-Recurse"],
        ["ri", "build", "-r"],
        ["Get-Content", ".env"],
        ["Get-Content", "x/.docker/config.json"],
        ["Write-Output", FAKE_TOKEN],
        ["Copy-Item", "x.json", ".claude/settings.json"],
        ["Rename-Item", ".claude", "old"],
        ["New-Item", "-ItemType", "Junction", ".claude", "-Target", "x"],
        ["claude", "--bare", "-p", "hi"],
    ),
    "cmd": (*GIT_AND_DOCKER, ["rd", "/s", "/q", "build"], ["del", "build", "/s"], ["type", ".env"], ["echo", FAKE_TOKEN]),
}
HARMLESS = {
    "bash": (["rm", "a.txt"], ["git", "commit", "-m", "it is done; all & good"], ["grep", "-r", "a b", "src"]),
    "powershell": (["Remove-Item", "a.txt", "-Force"], ["git", "commit", "-m", "it is done; all & good"]),
    "cmd": (["del", "a.txt", "/q"], ["type", "a b.txt"]),
}
for commands in (["git", "push", "origin", "main"], ["git", "reset", "--soft", "x"], ["git", "push", "-n"], ["git", "config", "--get", "core.hooksPath"], ["ls", "src/app.py"], ["git", "diff", ".claude/settings.json"], ["git", "add", ".claude"], ["claude", "-p", "hi"], ["docker", "compose", "down"]):
    HARMLESS = {shell: (*lists, commands) for shell, lists in HARMLESS.items()}
SPECIAL = " ;&|<>()"


def bash_word(word: str, rng: random.Random, unicode_escapes: bool = True) -> str:
    result = ""
    while word:
        size = rng.randint(1, 3)
        part, word = word[:size], word[size:]
        style = rng.randrange(8)
        if style == 0 and "'" not in part:
            result += f"'{part}'"
        elif style == 1:
            result += '"' + "".join("\\" + c if c in '$`"\\' else c for c in part) + '"'
        elif style == 2:
            result += "".join("\\" + c for c in part)
        elif style == 3:
            forms = ("\\x{:02x}", "\\{:03o}", "\\u{:04x}") if unicode_escapes else ("\\x{:02x}", "\\{:03o}")
            result += "$'" + "".join(rng.choice(forms).format(ord(c)) for c in part) + "'"
        elif style == 4:
            result += rng.choice(("''", '""', "\\\n")) + shlex.quote(part)
        else:
            result += part if part.replace("-", "a").replace(".", "a").replace("/", "a").isalnum() else shlex.quote(part)
    return result


def powershell_word(word: str, rng: random.Random) -> str:
    def quoted(text: str) -> str:
        if rng.random() < 0.5:
            return "'" + text.replace("'", "''") + "'"
        return '"' + "".join("`" + c if c in '`"$' else c for c in text) + '"'

    if any(c in SPECIAL + "'" for c in word) or rng.random() < 0.2:
        return quoted(word) if not word.startswith("-") else word
    # A word that starts with a quote ends at the next one, so the first character stays outside quotes. In a
    # parameter such as -Recurse, a backtick is an ordinary character.
    parameter = word.startswith("-") and not word.startswith("--")
    result = word[0]
    for character in word[1:]:
        style = rng.randrange(6)
        if style == 0 and result[-1] not in "'\"":  # two quotes next to each other stand for one
            result += quoted(character)
        elif style == 1 and not parameter and character not in "0abefnrtuvx":
            result += "`" + character
        else:
            result += character
    return result


def cmd_word(word: str, rng: random.Random) -> str:
    if any(c in SPECIAL for c in word):
        return f'"{word}"'
    if rng.random() < 0.2 and not word.startswith("/"):
        return f'"{word}"'
    return "".join("^" + c if rng.random() < 0.3 else c for c in word)


WRITE_WORD: dict[str, Callable[[str, random.Random], str]] = {
    "bash": bash_word,
    "powershell": powershell_word,
    "cmd": cmd_word,
}


def write_command(words: list[str], shell: str, rng: random.Random) -> str:
    written = [WRITE_WORD[shell](word, rng) for word in words]
    if shell == "powershell" and written[0][0] in "'\"":
        written[0] = "& " + written[0]
    text = written[0]
    for word in written[1:]:
        text += rng.choice((" ", " ", "\t", "  ")) + word
    return text


def wrap(command: str, shell: str, rng: random.Random) -> str:
    """Put the command where the shell still runs it."""
    if shell == "bash":
        forms = (
            f"bash -c {shlex.quote(command)}",
            f"/bin/sh -ec {shlex.quote(command)}",
            f"eval {shlex.quote(command)}",
            f"echo $({command})",
            f'echo "a $({command}) b"',
            f"(cd src && {command})",
            f"true;{command}",
            f"if true; then {command}; fi",
            f"bash <<'EOF'\n{command}\nEOF",
            f"cat <<EOF\ndon't\nEOF\n{command}",
            f"echo it is # don't\n{command}",
            f"cat <({command})",
        )
    elif shell == "powershell":
        in_quotes = command.replace("'", "''")
        forms = (
            f"iex '{in_quotes}'",
            f"& {{ {command} }}",
            f"if ($true) {{ {command} }}",
            f'"a $({command}) b"',
            f"Get-Date; {command}",
            f"<# don't #> {command}",
            f"powershell -NoProfile -enc {base64.b64encode(command.encode('utf-16-le')).decode()}",
        )
    else:
        forms = (f"cmd /c {command}", f"({command})", f"cd src & {command}", f"if exist x ({command}) else dir")
    return rng.choice(forms)


class FuzzTests(unittest.TestCase):
    def setUp(self) -> None:
        self.rng = random.Random(SEED)

    def written(self, commands: tuple[list[str], ...], shell: str, wraps: int) -> str:
        words = list(self.rng.choice(commands))
        if self.rng.random() < 0.3 and "-m" not in words and "--get" not in words:
            # An extra argument with characters that would split the command if they were not quoted.
            words.insert(self.rng.randint(1, len(words)) if words[0] in ("rm", "cat", "del") else len(words), "x;y & z")
        command = write_command(words, shell, self.rng)
        for _ in range(self.rng.randint(0, wraps)):
            command = wrap(command, shell, self.rng)
        return command

    def test_dangerous_commands_are_blocked_however_they_are_written(self) -> None:
        for shell, commands in DANGEROUS.items():
            for _ in range(ROUNDS):
                command = self.written(commands, shell, wraps=2)
                self.assertIsNotNone(guard.check_command(command, (shell,), str(ROOT)), f"seed {SEED}, {shell}: {command!r}")

    def test_harmless_commands_are_allowed_however_they_are_written(self) -> None:
        for shell, commands in HARMLESS.items():
            for _ in range(ROUNDS):
                command = self.written(commands, shell, wraps=2)
                self.assertIsNone(guard.check_command(command, (shell,), str(ROOT)), f"seed {SEED}, {shell}: {command!r}")

    def test_random_text_does_not_break_the_parser(self) -> None:
        pieces = [*"abc \t\n\r'\"\\`^$(){}<>|&;#@-/.,=*?[]!~%0x\u2013\u2019\u201c\x00", "$(", "$'", "${", "<<", "<<<", "<<-", "@'\n", "\n'@",
                  "<#", "#>", "bash -c ", "cmd /c ", "powershell -enc ", "eval ", "git commit -m ", "EOF", "\\\n", "\\x", "\\u", "$IFS", "../"]
        for _ in range(ROUNDS * 5):
            text = "".join(self.rng.choices(pieces, k=self.rng.randint(1, 60)))
            for shell in guard.SHELLS:
                started = time.monotonic()
                try:
                    guard.check_command(text, (shell,), str(ROOT))
                except Exception as error:
                    self.fail(f"seed {SEED}, {shell}: {text!r} raised {error!r}")
                self.assertLess(time.monotonic() - started, 1, f"seed {SEED}, {shell}: {text!r}")

    def test_random_tool_calls_end_in_a_decision(self) -> None:
        values = (None, 5, "", "ls", "a.txt", [], ["ls", 5], [[]], {}, {"command": 5}, "{", "*** Begin Patch", True, 1.5, "\ud800", "\x00")
        keys = ("command", "path", "paths", "glob", "file_path", "input", "notebook_path")

        def decide(_: int) -> tuple[int, str]:
            args = {key: self.rng.choice(values) for key in self.rng.sample(keys, self.rng.randint(0, 4))}
            call = {
                self.rng.choice(("tool_name", "toolName")): self.rng.choice((*values, "Bash", "Read")),
                self.rng.choice(("tool_input", "toolArgs")): self.rng.choice((args, args, args, *values)),
                "cwd": self.rng.choice(values),
            }
            text = json.dumps(call)
            result = subprocess.run([sys.executable, str(GUARD)], input=text, capture_output=True, text=True, check=False)
            return result.returncode, text

        for number in range(40):
            code, text = decide(number)
            self.assertIn(code, (0, 2), f"seed {SEED}: {text}")


class RealShellTests(unittest.TestCase):
    """The parser must read the same words as the shell itself."""

    def setUp(self) -> None:
        self.rng = random.Random(SEED)
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)

    def words(self, special: str) -> list[str]:
        # The first character is a letter that no shell treats as special. If a quote is wrong, the shell looks for
        # a program with a name such as "xyz", or writes a file in the temporary folder.
        return [
            self.rng.choice("xyzXYZ") + "".join(self.rng.choices("xyzXYZ./+-" + special, k=self.rng.randint(1, 8)))
            for _ in range(self.rng.randint(1, 4))
        ]

    def compare(self, shell: str, lines: list[str], run: Callable[[str], list[str]], start: str) -> None:
        actual = run("\n".join(f"{start} {line}" for line in lines) + "\n")
        self.assertEqual(len(actual), len(lines), actual[:5])
        for line, words in zip(lines, actual):
            parsed = guard.plain_commands(f"{start} {line}", shell)
            self.assertEqual(parsed[-1][len(start.split()) :], words.split("|"), f"seed {SEED}, {shell}: {line!r}")

    def run_program(self, *command: str) -> list[str]:
        result = subprocess.run(command, cwd=self.folder, capture_output=True, encoding="utf-8", timeout=60, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.splitlines()

    def test_bash(self) -> None:
        bash = find_bash()
        if not bash:
            self.skipTest("needs bash")

        def run(script: str) -> list[str]:
            file = self.folder / "words.sh"
            file.write_text('p() { local IFS="|"; printf "%s\\n" "$*"; }\n' + script, encoding="utf-8", newline="\n")
            return self.run_program(bash, "--noprofile", "--norc", file.as_posix())

        # The bash of macOS is version 3.2, which does not know \u.
        unicode_escapes = run("p $'\\u0078'\n") == ["x"]
        lines = [" ".join(bash_word(word, self.rng, unicode_escapes) for word in self.words(" ;&<>()#'\"$`\\*")) for _ in range(ROUNDS)]
        self.compare("bash", lines, run, "p")

    def test_powershell(self) -> None:
        shells = [path for name in ("powershell", "pwsh") if (path := shutil.which(name))]
        if not shells:
            self.skipTest("needs PowerShell")
        lines = [" ".join(powershell_word(word, self.rng) for word in self.words(" ;&<>()'")) for _ in range(ROUNDS)]
        for shell in shells:

            def run(script: str) -> list[str]:
                file = self.folder / "words.ps1"
                file.write_text("function p { $args -join '|' }\n" + script, encoding="utf-8-sig")
                return self.run_program(shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(file))

            with self.subTest(shell=shell):
                self.compare("powershell", lines, run, "p")

    @unittest.skipUnless(ON_WINDOWS, "needs cmd")
    def test_cmd(self) -> None:
        (self.folder / "show.py").write_text("import sys\nprint('|'.join(sys.argv[1:]))\n", encoding="utf-8")

        def run(script: str) -> list[str]:
            file = self.folder / "words.cmd"
            file.write_text("@echo off\r\n" + script.replace("\n", "\r\n"), encoding="ascii", newline="")
            return self.run_program("cmd", "/d", "/c", str(file))

        shutil.copy2(self.folder / "show.py", self.folder / "p.py")
        lines = [" ".join(cmd_word(word, self.rng) for word in self.words(" &<>()")) for _ in range(ROUNDS // 10)]
        self.compare("cmd", lines, run, f"{Path(sys.executable).as_posix()} p.py")


class HiddenCommandTests(unittest.TestCase):
    """What a real shell runs in random text, the guard must see too. The only command there is "q", which prints a word."""

    PIECES = [*"xx  \n;;&|()<>{}#\"\"''\\-:%/", "; q ;", "; q ;", "\nq\n", " | q ", "p ", "p "]
    BASH = [*PIECES, "$IFS#", "\r#", " #}", "\"${x#'\"'", "\"${x:-\"'\"", "<<x\n$(", "((1<<2))", "\n2\n", "$(", "`", "$'", "${x#", "${x:-", "${x/", "$IFS", "$((", "((", "<<x", "<<'x'", "\nx\n", "<<<", "\\\n", "\r"]
    POWERSHELL = [*PIECES, "$(", "`", "$x", "${x}", "<#", "#>", "--% ", "@'\n", "@' \n", "\n'@", '@"\n', '\n"@', "\u2019", "\u201c", ","]

    def setUp(self) -> None:
        self.rng = random.Random(SEED)
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)

    def texts(self, pieces: list[str]) -> list[str]:
        # Most random text is an error. These start with a command, and hold one that could be hidden.
        return ["p " + "".join(self.rng.choices(pieces, k=self.rng.randint(1, 5))) + "; q ;" + "".join(self.rng.choices(pieces, k=self.rng.randint(0, 5))) for _ in range(ROUNDS * 4)]

    def check(self, shell: str, texts: list[str], ran: list[bool]) -> None:
        self.assertEqual(len(ran), len(texts))
        self.assertGreater(sum(ran), ROUNDS // 4)
        missed = []
        for text, runs in zip(texts, ran):
            try:
                seen = any("q" in guard.without_prefixes(guard.split_redirects(words)[0])[:1] for reading in guard.readings(text, shell) for words in guard.without_heredoc_text(guard.plain_commands(reading, shell)))
            except guard.Unreadable:
                continue
            if runs and not seen:
                missed.append(text)
        self.assertEqual(missed, [], f"seed {SEED}, {shell}")

    def test_bash(self) -> None:
        bash = find_bash()
        if not bash:
            self.skipTest("needs bash")
        texts = self.texts(self.BASH)
        (self.folder / "texts").write_bytes(b"".join(text.encode() + b"\0" for text in texts))
        # No program can be found, so the text can only run what bash has built in. It gets no input.
        (self.folder / "run.sh").write_text(
            "PATH=/nowhere; p() { :; }; q() { echo RAN >&9; }\n"
            "while IFS= read -r -d '' text <&8; do echo TEXT >&9; (eval \"$text\") </dev/null >/dev/null 2>&1; wait; done 8<texts 9>out\n", encoding="utf-8", newline="\n",
        )  # fmt: skip
        subprocess.run([bash, "--noprofile", "--norc", "run.sh"], cwd=self.folder, capture_output=True, timeout=120, check=False)
        parts = (self.folder / "out").read_text(encoding="utf-8").split("TEXT\n")[1:]
        self.check("bash", texts, ["RAN" in part for part in parts])

    def test_powershell(self) -> None:
        shells = [path for name in ("powershell", "pwsh") if (path := shutil.which(name))]
        if not shells:
            self.skipTest("needs PowerShell")
        texts = self.texts(self.POWERSHELL)
        (self.folder / "texts.json").write_text(json.dumps(texts), encoding="utf-8")
        # It only reads the text, and runs nothing. A text with an error would not run at all.
        (self.folder / "read.ps1").write_text(
            "foreach ($text in (Get-Content texts.json -Raw | ConvertFrom-Json)) { $e = $null\n"
            "$tree = [System.Management.Automation.Language.Parser]::ParseInput($text, [ref]$null, [ref]$e)\n"
            "$found = $tree.FindAll({ param($n) $n -is [System.Management.Automation.Language.CommandAst] -and $n.GetCommandName() -eq 'q' }, $true)\n"
            "if (!$e -and @($found).Count) { 'RAN' } else { 'NO' } }\n", encoding="utf-8",
        )  # fmt: skip
        for shell in shells:
            with self.subTest(shell=shell):
                result = subprocess.run([shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "read.ps1"], cwd=self.folder, capture_output=True, encoding="utf-8", timeout=120, check=False)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.check("powershell", texts, [line == "RAN" for line in result.stdout.split()])


def find_bash() -> str | None:
    """On Windows it is Git's: the bash in System32 is WSL, which has other paths."""
    if not ON_WINDOWS:
        return shutil.which("bash")
    git = shutil.which("git")
    folders = Path(git).resolve().parents if git else ()
    return next((str(folder / "bin" / "bash.exe") for folder in folders if (folder / "bin" / "bash.exe").is_file()), None)


if __name__ == "__main__":
    unittest.main()
