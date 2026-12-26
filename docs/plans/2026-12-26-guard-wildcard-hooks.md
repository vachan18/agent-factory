# Implementation plan: block changes to hook files through a wildcard folder

> Source: security advisory GHSA-cqp3-87xx-x6vf, found during #143. Owner: Vachan. Status: Approved on 2026-12-26
> Branch: `fix/guard-wildcard-hooks`, from `main` **after PR #151 is merged**, because both change `HOOK_EXAMPLES`. Free: no API key, no paid model run

## 1. Context

The guard must stop an agent from changing the hook files. `echo x >> .git*/hooks/guard-paths.txt` gets past it, and that file lists the project's protected secret files.

**The gap is wider than I first reported.** Adding `guard-paths.txt` to the list, as I suggested, would leave all of these open:

| Allowed today | What it changes |
|---|---|
| `echo x > .cla*/hooks/format.py` | Any hook of the project's own |
| `echo x > .gi*/hooks/pre-push` | Any git hook except `pre-commit` |
| `echo x > .github/cop*/settings.local.json` | A Copilot setting that can switch every hook off |
| `cd .cla* && rm settings.json` | The settings that run the guard |

**Root cause, in `examples/hooks/guard.py`:**

1. A path written out is checked against `HOOK_CONFIG`, which protects whole folders. A wildcard is checked against `HOOK_EXAMPLES`, a second list of single files kept by hand. Any name not on it gets through, and each new file can be forgotten.
2. `HookPaths.find_names()` looks for a wildcard only in the word itself, not in the folder that an earlier `cd` or `git -C` went to.

**Outcome:** a wildcard that can lead into a hook folder is treated like the folder written out.

**Tried in memory:** 21 bypasses, each as Bash, PowerShell and an unknown tool: all blocked. 25 harmless commands: none newly blocked in Bash (see section 2 for PowerShell). The 33 tests in `PathTests` and `test_guard_tampering` pass. No slower. **Not run:** the other tests, ruff, mypy, Linux, macOS.

## 2. Decisions to approve

| Decision | Value |
|---|---|
| One source | Build the wildcard lists from `HOOK_CONFIG`, so they cannot drift apart |
| Rule for folders | Anything below a wildcard that matches `.claude/hooks`, `.github/hooks`, `.git/hooks` or `.copilot/hooks` counts as a hook file |
| The part for `hooks` needs a letter | `h*` counts, `*` and `**` do not. Without this, `prettier --write .claude/**/*.md` is blocked, which an existing test forbids |
| Known names stay | `guard.py`, `guard-paths.txt`, `guard-delete.txt`, `copilot-guard.json` and `pre-commit` stay blocked below `*` too, as in `.claude/*/guard.py`, now in all four folders |
| Reading | Stays allowed: `cat .cla*/hooks/format.py`, `cd .cla* && cat settings.json` |
| PowerShell side effect | `cd .cla*/hooks; ls` becomes blocked. `cd .claude/hooks; ls` already is, so this is the same behavior |

**Not included, written down as limits in the README:**
- `rm .claude/*/format.py`: only `*` for the hooks folder, and a name the guard does not know.
- PowerShell's `*laude/hooks/...`: there, `*` also matches a name that starts with a dot. Blocking it would also block harmless commands such as `rm */hooks/x.ts` in tools whose shell is unknown.

## 3. Files

| File | Change |
|---|---|
| `examples/hooks/guard.py` | The fix |
| `tests/test_guard_tampering.py` | More cases in the two tests on wildcards and on the folder of a command |
| `tests/test_guard_hook.py` | The two limits, in `test_known_limits_are_still_as_documented` |
| `examples/hooks/README.md` | Row "Hide the path", and Limits |
| `CHANGELOG.md` | One entry under Unreleased, Fixed |
| `docs/plans/2026-12-26-guard-wildcard-hooks.md` | A copy of this plan |

`docs/GETTING-STARTED.md` needs no change: the purpose of the hook stays the same.

## 4. Tasks

### Task 0: issue and branch

- [ ] Create the issue with `pr-ticket-quality`: section 1, the acceptance criteria below, and the two limits. Label `bug`. **Approving this plan approves creating this public issue**
- [x] Check that #151 is merged. If it is not, stop and tell you
- [x] `git checkout main`, `git pull --ff-only`, create the branch, copy this plan with the issue number. Leave the untracked `agent-factory-launch.mp4` alone

**Acceptance criteria**
1. Every command in the table in section 1 is blocked, and so is `echo x >> .git*/hooks/guard-paths.txt`.
2. A hook folder reached with a wildcard in `cd`, `pushd` or `git -C` is protected too.
3. Reading these files, and wildcards that cannot match a hook folder, stay allowed. No existing test changes its expectation.
4. The wildcard lists come from `HOOK_CONFIG`.
5. The README and changelog describe the fix and the two limits.

### Task 1: the fix, test first (criteria 1 to 4)

- [x] `test_wildcards_that_match_a_hook_file_are_blocked`:
  - **Blocked:** `.git*/hooks/guard-paths.txt` and `guard-p*.txt`; `.cla*/hooks/format.py` and `/lib/util.py`; `.gi*/hooks/pre-push`; `.claude/h*/format.py`; `.claude/*/guard.py`; `.github/cop*/settings.local.json`; `~/.cop*/config.json` and `/hooks/a.json`
  - **Allowed:** `cat .cla*/hooks/format.py`, `ls .*/hooks/*`, `git add .cla*/hooks/format.py`, `rm .cla*/skills/x/a.md`, `rm -f */hooks/x.ts`, `rm .husky/pre*`, `rm .*/*/x.tmp`, `rm */*`, `eslint src/hooks/**/*.ts --fix`
- [x] `test_the_folder_of_the_command_counts`:
  - **Blocked:** `cd .cla* && rm settings.json`, `cd .cla* && echo x > hooks/format.py`, `cd .gith*/hooks && echo x > guard-paths.txt`, `cd .claude && echo x > h*/format.py`, `git -C .cla* checkout main -- settings.json`. With the workflow reason: `cd .gith*/workflows && echo x > ci.yml`
  - **Allowed:** `cd .cla* && cat settings.json`, `cd .cla*/hooks && ls`, `cd .cla*/skills && rm a.md`, `cd packages/* && rm settings.json`, `cd app/[id]/hooks && rm use.ts`
- [x] Run `python -m unittest tests.test_guard_tampering`. Expect the new blocked cases to **fail**, except `.claude/*/guard.py`
- [x] Change `guard.py`:

```python
# Files and folders to try a wildcard on. Only below a folder that starts with a dot: *.json would match managed-settings.json.
HOOK_FOLDERS = tuple(tuple(path.strip("/").split("/")) for path in HOOK_CONFIG if path.startswith("/.") and path[-1] == "/")
HOOK_EXAMPLES = (
    *(tuple(path.strip("/").split("/")) for path in HOOK_CONFIG if re.match(r"/\..+/", path)),
    *((*folder, name) for folder in HOOK_FOLDERS for name in ("guard.py", "guard-paths.txt", "guard-delete.txt", "copilot-guard.json", "pre-commit")),
)

def matches_hook(pattern: str) -> bool:  # next to matches_workflow()
    """True when a wildcard can match a hook file, or a path in a folder of hooks."""
    parts = pattern.split("/")
    return any(can_match(pattern, example) for example in HOOK_EXAMPLES) or any(
        # Not only wildcards: .claude/**/*.md is about other files.
        re.search(r"\w", name) and can_match(f"{parent}/{name}", folder)
        for parent, name in zip(parts, parts[1:])
        for folder in HOOK_FOLDERS
    )
```

| Place | Change |
|---|---|
| `Protected.can_match` | Use `matches_hook(pattern)` instead of the loop over `HOOK_EXAMPLES` |
| `HookPaths.find_names` | `GLOB_CHARACTERS.search(inner)` instead of `(part)`: `inner` includes the folder of the command |

- [x] Run the same tests. Expect **pass**
- [x] Commit: "Block changes to hook files through a wildcard folder"

### Task 2: documentation (criterion 5)

- [x] Add the two limits to `test_known_limits_are_still_as_documented`, and to Limits in the README
- [x] README row "Hide the path": wildcards in a folder, also after `cd`. CHANGELOG: one entry; say to copy `guard.py` again
- [x] Run `python scripts/validate.py`. Expect pass
- [x] Commit: "Document wildcards in the path of a hook file"

## 5. Final checks

- [x] In a scratch project with the real `guard.py` in `.github/hooks/`: `echo x >> .git*/hooks/guard-paths.txt` exits 2, and the same path with `cat` exits 0. The guard only reads text, so nothing is changed
- [x] Every test module, in parallel parts with at most 6 at a time; `python scripts/validate.py`, `ruff check .` (0.17.8), `mypy` (2.5.0): all pass
- [x] Compare the diff with the five acceptance criteria
- [x] **Push and pull request only after you say so.** It would use the template, close the new issue and be assigned to you

**Not covered:** a live Claude Code or Copilot session. The pull request will say so.

## 6. Progress log

| Date | Task | Result |
|---|---|---|
| 2026-12-26 | 0 | #151 merged after all its checks passed. No issue, see below |
| 2026-12-26 | 1 | 16 new cases failed before the fix and pass after it. No existing test changed |
| 2026-12-26 | 2 | README, changelog and known limits updated |
| 2026-12-26 | Final checks | 767 tests pass on Windows with Python 3.14, some skipped. `validate.py`, ruff 0.17.8 and mypy 2.5.0 pass. The end-to-end check gave 2 and 0, as planned |

**Deviation:** a draft security advisory replaces the public issue, because `SECURITY.md` asks for a private report of a command that the guard says it blocks but lets through. The owner approved the push and the pull request.
