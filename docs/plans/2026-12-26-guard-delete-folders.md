# Implementation plan: let a project allow the guard to delete named build folders

> Source: [issue #143](https://github.com/vachan18/agent-factory/issues/143). Owner: Vachan. Status: Approved on 2026-12-26
> Branch: `feat/guard-delete-folders`, from an updated `main`. Free: no API key, no paid model run

## 1. Context

The guard blocks every recursive delete, including `rm -rf dist` and `rm -r node_modules`. A project cannot make an exception without editing `guard.py`, and `update_adopted.py` no longer updates an edited copy. A guard that stops routine work gets switched off.

**Outcome:** a person lists folder names in `guard-delete.txt`, next to `guard.py`. The agent may then delete those folders. Without the file, nothing changes.

**The issue's root cause is correct.** The `rm` rule in `DESTRUCTIVE` never looks at what is deleted, and `check_text()` has no exception.

**The issue's diff is mostly right.** I applied it in memory and ran about 70 commands and lines through it. No dangerous delete got through. It needs two corrections:

| Problem with the proposed diff | Example | Correction |
|---|---|---|
| **The agent can add to its own list**, once the file exists, with a wildcard in the path. The issue says this is already protected; that holds only for the path written out | `echo src >> .cla*/hooks/guard-d*.txt` is allowed | Add the file to `HOOK_EXAMPLES`, for `.claude` and `.github`. Tried: both are then blocked, and `cat` still works |
| "One delete command" is not checked: a second line with a listed name passes. Harmless in practice, but not what the function says | `rm -rf dist⏎node_modules` is allowed | Refuse a line break |

**Checked, and needs no change:**
- `rm -rf hooks` from inside `.claude` or `.github` stays blocked, even if `hooks` is listed.
- A link `dist` that leads to `src` stays blocked (tried with a simulated link; Task 1 uses a real one).

## 2. Decisions to approve

| Decision | Value |
|---|---|
| File | `guard-delete.txt` next to `guard.py`; one name per line, `#` for comments. No built-in list |
| Allowed names | Letters, digits, `_` and `-`; with a dot in front only if it ends in `cache`, such as `.pytest_cache`. Exact upper and lower case |
| An unsafe line, or an unreadable file | The guard blocks every call and says why, as for `guard-paths.txt` |
| Allowed commands | One `rm` or `Remove-Item`, only listed folders, optional `./`, and only the options `-r -R -f -v` (also combined), `--recursive`, `--force`, `-Recurse`, `-Force` |

**Still blocked, although harmless.** This follows the issue's scope, and the README will say so: `dist/`, `'dist'`, `.\dist`, `dist, node_modules`, `remove-item` in lower case, `-Path`, `-ErrorAction`, `2>/dev/null`, `rmdir /s`, `rm -rf dist && npm run build`, and `packages/app/dist`.

**Found, not included:** `.github/hooks/guard-paths.txt` has the same wildcard gap today (`echo x >> .git*/hooks/guard-p*.txt` is allowed). It is one more entry on the same line of code. I leave it out unless you want it in this change.

## 3. Files

| File | Change |
|---|---|
| `examples/hooks/guard.py` | The feature |
| `tests/test_guard_hook.py` | New tests in `PathTests`, which has a scratch project, `check()` and `folder_link()` |
| `examples/hooks/README.md` | New section, table row, Limits |
| `docs/GETTING-STARTED.md` | One sentence next to `guard-paths.txt` (line 107); `AGENTS.md` asks for this |
| `CHANGELOG.md` | One entry under Unreleased, Added |
| `docs/plans/2026-12-26-guard-delete-folders.md` | A copy of this plan |

## 4. Tasks

### Task 1: the feature, test first (criteria 1 to 4)

- [x] `git checkout main`, `git pull --ff-only`, create the branch, copy this plan. Leave the untracked `agent-factory-launch.mp4` alone
- [x] Add a helper to `PathTests` that writes `.claude/hooks/guard-delete.txt` in the scratch project and patches `guard.DELETABLE_FOLDERS` to it, as `SecretFileTests` does for `PROJECT_PATHS`. Then add:

| Test | Checks |
|---|---|
| `test_listed_folders_can_be_deleted` | `rm -r`, `rm -rf`, `rm -Rfv`, `--recursive --force`, `./dist`, two folders, `.pytest_cache`; `Remove-Item -Recurse -Force dist` and `rm -Recurse dist` in PowerShell; `rm -rf dist` from an unknown tool. The same commands are **blocked** without the file, and with one that holds only comments |
| `test_other_deletes_stay_blocked` | `dist src`, `dist/..`, `../dist`, `/dist`, a full path, `~/dist`, `dist*`, `$dist`, `{dist,src}`, `.`; a second command after `;`, `&&`, `&`, `\|` and a line break; `dist⏎node_modules`; a continued line; `bash -c`, `sudo`; and `git push --force` |
| `test_a_listed_name_that_is_a_link_stays_blocked` | `dist` made with `folder_link()` to `src`; `dist` and `./dist` |
| `test_an_unsafe_line_blocks_every_call` | `..`, `.`, `/`, `*`, `~`, `C:`, `src/x`, `dist/`, `a b`, `!dist`, `-rf`, `.git`, `.claude`, `.github`, and bytes that are not UTF-8: `check()` raises `ValueError` naming the file. One case through `main()` exits 2 |
| `test_the_agent_cannot_change_the_list_of_folders` | For `.claude` and `.github`: Write, Edit, `echo >>`, `cp`, `tee -a`, `cd` first, and the wildcards `.cla*/hooks/guard-d*.txt` and `.git*/hooks/guard-delete.txt`. With `hooks` listed and `CLAUDE_PROJECT_DIR` set, `rm -rf hooks` from inside `.claude`. Reading with `cat` is allowed |

- [x] Run `python -m unittest tests.test_guard_hook`. Expect the new tests to **fail**, except `test_other_deletes_stay_blocked`
- [x] Change `guard.py`. Start from the issue's diff (`DELETABLE_FOLDERS`, `load_deletable_folders()`, the call in `check()`, the condition in `check_text()`), with these differences:

```python
# HOOK_EXAMPLES, after ".claude/hooks/guard-paths.txt"
".claude/hooks/guard-delete.txt", ".github/hooks/guard-delete.txt",

# load_deletable_folders(): the issue's pattern without a part that does nothing
if not re.fullmatch(r"\w[\w-]*|\.[\w-]*cache", name):

# deletes_only_listed_folders(): the first condition
return (
    "\n" not in command.strip()
    and name in ("rm", "Remove-Item")
    ...
```

- [x] Add the exception to the docstring at the top of `guard.py`, where it says "recursive delete"
- [x] Run the same tests. Expect **pass**, with no existing test changed
- [x] Commit: "Let a project allow the guard to delete named build folders"

### Task 2: documentation (criteria 5 and 6)

- [x] In the scratchpad, delete a folder that holds a junction to a second folder, with Git Bash `rm -rf` and with Windows PowerShell 5.1 `Remove-Item -Recurse -Force`. npm workspaces put such links in `node_modules`. **If the second folder loses files, stop and tell you before going on**
- [x] README: a section "Let the agent delete build folders" after "Let the agent change workflows", with the example file. It says:
  - which commands are allowed, and which harmless ones stay blocked (section 2)
  - **anything in a listed folder that is not in git is lost**, so list only folders that a build makes again
  - the agent cannot change the file, and the update scripts do not touch it; with both agents, put a copy in `.claude/hooks/` and `.github/hooks/`
  - an unsafe line blocks every call
- [x] README: link to it from the row "Ask before destructive actions" and from the `guard-paths.txt` section. In Limits: the guard checks the name, not the place, so after an earlier `cd`, `dist` can be another folder
- [x] GETTING-STARTED: one sentence with a link. CHANGELOG: one entry, which says to copy `guard.py` again
- [x] Run `python scripts/validate.py`. Expect pass
- [x] Commit: "Document guard-delete.txt"

## 5. Final checks

- [x] In a scratch project with the real `guard.py` in `.claude/hooks/`, send tool calls on stdin: `rm -rf dist` exits 2 without the file and 0 with it; `rm -rf src` exits 2 both times. The guard only reads text, so nothing is deleted
- [x] `python -m unittest discover -s tests`, `python scripts/validate.py`, `ruff check .` (0.17.8), `mypy` (2.5.0): all pass
- [x] Compare the diff with the six acceptance criteria
- [ ] **Push and pull request only after you say so.** It would use the repository's template, have `Closes #143`, be assigned to you, and explain the two differences from the issue's diff. CI then covers Linux and macOS

**Not covered:** a live Claude Code or Copilot session. The pull request will say so.

## 6. Progress log

| Date | Task | Result |
|---|---|---|
| 2026-12-26 | 1 | The five new tests failed before the change, because the setting they replace did not exist, and pass after it. No existing test changed |
| 2026-12-26 | 2 | Git Bash and Windows PowerShell 5.1 both removed only the junction; the linked folder kept its file. README, guide and changelog updated |
| 2026-12-26 | Final checks | The end-to-end check gave 2, 2, 0 and 2, as planned. Every test module passes on Windows with Python 3.14, some tests skipped. `validate.py`, ruff 0.17.8 and mypy 2.5.0 pass |

**Deviation:** `test_other_deletes_stay_blocked` also failed before the change, for the same reason. The test modules ran in parallel instead of with `unittest discover`.
