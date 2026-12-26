# Implementation plan: let the guard hook allow ignoring a secret file

> Source: [issue #144](https://github.com/vachan18/agent-factory/issues/144). Owner: Vachan. Status: Approved on 2026-12-26
> Branch: `fix/guard-gitignore-env`, from an updated `main`. Free: no API key, no paid model run

## 1. Context

The guard's README says "Keep secret files in `.gitignore`", but the guard blocks `echo .env >> .gitignore` and `git check-ignore .env`. Neither opens `.env`. The safe step is the one that gets stopped, with a misleading reason.

**The issue's root cause is correct.** `check_text()` in `examples/hooks/guard.py` blocks any command with a word that looks like a secret file, whatever the command does with it.

**The issue's approach is right (allow two exact, whole commands), but its diff has a hole.** I ran it in memory on `main`:

| Problem with the proposed diff | Evidence |
|---|---|
| **It lets PowerShell read `.env`.** `check_text()` first joins lines that end in `\`, and the diff matches after that. PowerShell does not continue a line on `\`, so it runs the second line | `git check-ignore a\⏎cat .env` in the `PowerShell` tool: blocked on `main`, **allowed** with the diff. I confirmed with harmless commands that PowerShell runs both lines |
| **It is slow on long input.** An option such as `-q` matches both the option part and the path part | 16,000 times ` -q`: 6.7 seconds in the pattern alone; the guard's limit is 5. It then blocks, so this is not a hole |

**Approach:** the same two forms, with two corrections:

1. Match the command **as it was given**, as the first step of `check_text()`, before any lines are joined.
2. A path may not start with `-`. This removes the slowness (16,000 options: 0.002 seconds).

`check_command()` runs `check_text()` on the raw command, on the command as each shell parses it, and again with links followed. All of them must pass, and the checks for secret values and hook files still run. So if `.gitignore` is a link to `.env`, writing to it stays blocked.

**Tried in memory only:** 10 commands to allow and 23 to block, each as Bash, PowerShell and cmd: all correct. **Not run:** the test modules, ruff, mypy, Linux, macOS, a live agent session.

## 2. Decisions to approve

| Decision | Value |
|---|---|
| Allowed | `git check-ignore`, with `-q`, `-v`, `-n`, and one or more unquoted paths; `echo <one name> >> .gitignore`, with or without matching quotes. Only as the whole command |
| Still blocked | Anything before or after it (`cd app && git check-ignore .env` too), `> .gitignore`, which replaces the file, `!.env`, which stops ignoring it, other folders' `.gitignore`, quoted or `C:\` paths in `check-ignore`. The issue's "Not included" list stays out |
| Windows PowerShell 5.1 | `echo .env >> .gitignore` is allowed there too, as the issue asks. But 5.1 can append UTF-16 text, which git does not read as `.env`. The README will say to check with `git check-ignore .env`, which now works |
| Message text | No change. The misleading message no longer appears for these two commands |

## 3. Files

| File | Change |
|---|---|
| `examples/hooks/guard.py` | One pattern and one check |
| `tests/test_guard_secrets.py` | Two tests in `SecretFileTests`, using its `call`, `assert_blocked` and `assert_allowed` |
| `tests/test_guard_hook.py` | One entry in `test_parsing_is_fast_for_every_shell` |
| `examples/hooks/README.md` | Name the two exceptions |
| `CHANGELOG.md` | One entry under Unreleased, Fixed |
| `docs/plans/2026-12-26-guard-ignore-secret-file.md` | A copy of this plan, as for earlier work |

`docs/GETTING-STARTED.md` needs no change: the purpose of the hook stays the same.

## 4. Tasks

### Task 1: the fix, test first (criteria 1, 2 and 3)

- [x] `git checkout main`, `git pull --ff-only`, create the branch, copy this plan. Leave the untracked `agent-factory-launch.mp4` alone
- [x] Add `test_ignoring_a_secret_file_is_allowed`, for the tools `Bash`, `PowerShell` and `run_in_terminal` (unknown, so read as all three shells):
  - `echo .env >> .gitignore`, with `'` and with `"`; `echo .env>>.gitignore`; `echo '*.pem' >> .gitignore`
  - `git check-ignore .env`; with `-v`; with `-q`; `git check-ignore -v -n .env config/.env.local`
- [x] Add `test_ignoring_a_secret_file_does_not_allow_more`, for the same tools:
  - After `git check-ignore .env`: `| xargs cat`, `; cat .env`, `&& cat .env`, `& cat .env`, and `cat .env` on the next line
  - `cat .env >> .gitignore`, `echo x >> .env`, `echo $(cat .env) >> .gitignore`, the same with backticks, `echo .env > .gitignore`, `echo '!.env' >> .gitignore`, `echo .env >> .gitignore` with `cat .env` on the next line
  - `git -c core.excludesFile=.env check-ignore -v x`
  - **`PowerShell` and `run_in_terminal` only:** `git check-ignore a\⏎cat .env`, also with `\r\n`. Add a comment that PowerShell runs the second line
  - With `guard.link_target` patched so that `.gitignore` leads to `/x/.env`: `echo foo >> .gitignore`
- [x] Run `python -m unittest tests.test_guard_secrets`. Expect the first test to **fail** and the second to pass
- [x] Change `guard.py`. After `ENV_CODE`:

```python
# Whole commands that keep a secret file out of git and never open it. Only spaces: a new line starts another command.
IGNORES_FILE = re.compile(r"git check-ignore(?: -[qvn]+)*(?: (?!-)[\w./-]+)+|echo (['\"]?)[\w./*-]+\1 ?>> ?\.gitignore")
```

As the first lines of `check_text()`:

```python
    # Before lines are joined: PowerShell runs what follows a \ at the end of a line as a new command.
    if IGNORES_FILE.fullmatch(command):
        return None
```

- [x] Add `"git check-ignore" + " -q" * n + "!"` as a speed check. The existing test only repeats a text, so call `assert_fast` for it separately
- [x] Run the same tests. Expect **pass**
- [x] Try the issue's placement (after the lines are joined) for a moment: the `\` test must **fail**. Then put it back
- [x] Commit: "Let the example guard hook allow ignoring a secret file"

### Task 2: documentation (criteria 4 and 5)

- [x] README table, "Keep secrets out of the agent's context": name the two allowed commands, and that they must be the whole command
- [x] README Limits, at "Keep secret files in `.gitignore`": the agent can do it with `echo .env >> .gitignore` and check it with `git check-ignore .env`; in Windows PowerShell 5.1, always check
- [x] CHANGELOG: one entry under Unreleased, Fixed. Say to copy `guard.py` again if you use the hook
- [x] Run `python scripts/validate.py`. Expect pass
- [x] Commit: "Document how the agent can ignore a secret file"

## 5. Final checks

- [x] Send both commands from the issue to the real `guard.py` as JSON on stdin: exit code 0. `git check-ignore .env | xargs cat`: exit code 2
- [x] `python -m unittest discover -s tests`, `python scripts/validate.py`, `ruff check .` (0.17.8), `mypy` (2.5.0): all pass
- [x] Compare the diff with the five acceptance criteria
- [ ] **Push and pull request only after you say so.** It would use the repository's template, have `Closes #144`, be assigned to you, and explain why the fix differs from the issue's diff. CI then covers Linux and macOS

**Open pull request #151** changes `guard.py`, the README and the changelog too. Whichever merges second may need a small conflict fix; the two do not depend on each other.

**Remaining risk, accepted:** in a shell that stays open between calls, `git check-ignore .env` leaves `.env` in Bash's `$_`, so a later `cat $_` could read it. The README already lists a file name in a variable as a limit.

**Not covered:** a live Claude Code or Copilot session.

## 6. Progress log

| Date | Task | Result |
|---|---|---|
| 2026-12-26 | 1 | The new test failed for all 27 cases before the fix, and passes after it. With the issue's placement, the `\` cases fail; with its pattern, the speed check fails |
| 2026-12-26 | 2 | README and changelog updated |
| 2026-12-26 | Final checks | 764 tests in 35 modules pass on Windows, some skipped. `validate.py`, ruff 0.17.8 and mypy 2.5.0 pass. The real `guard.py` allows both commands from the issue and blocks the one with `\| xargs cat` |
