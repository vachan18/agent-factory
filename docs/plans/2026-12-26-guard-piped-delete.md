# Implementation plan: block a piped recursive delete in the guard hook

> Source: [issue #141](https://github.com/vachan18/agent-factory/issues/141). Owner: Vachan. Status: Approved on 2026-12-26
> Branch: `fix/guard-piped-delete`, from an updated `main`. Free: no API key, no paid model run

## 1. Context

`Get-ChildItem x -Recurse -File | Remove-Item -Force` deletes every file in a folder tree, and the guard allows it. It is ordinary PowerShell, so an agent can use it by honest mistake, which is what the guard is for.

**The issue's root cause is correct.** The `Remove-Item` rule needs `-Recurse` after the delete command, and `runs()` checks each part between pipes on its own.

**The issue's proposed diff is not enough.** I applied it in memory and ran more commands through it. It splits the raw text with regular expressions, but the guard's second check, on the parsed command, has no pipes left. So:

| Problem with the proposed diff | Example |
|---|---|
| **Allows a multi-line block**, the usual way to write it (first acceptance criterion) | `gci x -Recurse \| ForEach-Object {⏎ Remove-Item $_.FullName⏎}` |
| Allows `;` inside a block | `gci x -Recurse \| % { $n = $_; ri $n }` |
| Allows a quoted path with `;` or `&` | `gci 'R&D' -Recurse -File \| Remove-Item` |
| Allows an encoded command | `powershell -enc <the same command>` |
| Allows other ordinary forms | `gci x -Recurse \| & Remove-Item`, and `ls x -r \| ri` in PowerShell |
| Blocks harmless commands | `gci x -Recurse \| Select-String '(ri\|rm)'`, `gh pr create --body 'gci x -Recurse \| ri'` |

**Approach:** do it in the `Parser` class, which already understands quotes, escapes, brackets and nested shells. It remembers when a pipeline lists a whole tree. When a later part of that pipeline is a delete command, it adds `-Recurse` to that command's words, because that is what it amounts to. **The existing `Remove-Item -Recurse` rule then blocks it**, also inside `iex`, `powershell -Command` and `-EncodedCommand`. No new rule or message.

**Already tried, in memory only:** 39 commands to block and 26 to allow, all correct. 40,000 repeated characters took 0.35 seconds or less. In `test_guard_hook.py`, 41 tests ran: 2 skipped and 6 had errors. Those 6 came from my stand-in for the hook process, which skips `main()`; they must pass in the real run. **Not run:** the other test modules, ruff, mypy, Linux, macOS, a live agent session.

## 2. Decisions to approve

| Decision | Value |
|---|---|
| Where | `Parser` in `examples/hooks/guard.py`, instead of the issue's `deletes_listed_tree()` |
| Which shell | Only text read as PowerShell: the `PowerShell` tool, a tool the guard does not know, and `powershell`/`pwsh` started from Bash. **Different from the issue's diff:** typed directly into the `Bash` tool it stays allowed, because these commands do not exist there |
| `ls -r` | Counts as recursive in PowerShell. The Bash idiom `ls -r *.log \| tail -n +6 \| xargs rm` stays allowed: `xargs` is not a delete command to PowerShell |
| Lists a tree | `Get-ChildItem`, `gci`, `dir`, `ls` with `-Recurse` (any prefix from `-r`), `-s`, or `-Depth` (from `-dep`) |
| Deletes | `Remove-Item`, `ri`, `rm`, `del`, `erase`, `rd`, `rmdir`, as the first word of a command in the pipeline or in a block in it |
| A listing in brackets | Counts for what follows: `(gci x -Recurse).FullName \| ri`. Not inside `Where-Object`, which only filters: `gci x -Directory \| ? { !(gci $_ -Recurse) } \| ri` deletes empty folders |
| A filtered listing | Blocked too, such as `gci -Recurse -Include *.pyc \| ri`. The guard cannot know how much it matches. The README will say so |
| Still allowed | The four forms in the issue under "Not included", except escapes inside a name (``Rem`ove-Item``), which are now blocked. Also `(gci x -Recurse).ForEach({ ri $_ })` and a line that starts with `\|` (PowerShell 7 only) |

## 3. Files

| File | Change |
|---|---|
| `examples/hooks/guard.py` | The fix |
| `tests/test_guard_hook.py` | New tests in `ShellSyntaxTests`, which has `assert_blocked` and `assert_allowed` per tool; new entries in the known-limits and speed tests |
| `examples/hooks/README.md` | Table row "Ask before destructive actions", and Limits |
| `CHANGELOG.md` | One entry under Unreleased, Fixed |
| `docs/plans/2026-12-26-guard-piped-delete.md` | A copy of this plan, as for earlier work |

`docs/GETTING-STARTED.md` needs no change: the purpose of the hook stays the same.

## 4. Tasks

### Task 1: the fix, test first (criteria 1, 2 and 3)

- [x] `git checkout main`, `git pull --ff-only`, create the branch, copy this plan. Leave the untracked `agent-factory-launch.mp4` alone
- [x] Add `test_deleting_a_listed_folder_tree_is_blocked`:
  - **Blocked, `PowerShell`:** the issue's five commands; with `Where-Object` between; `ForEach-Object { }` on one line, on several lines and with `;` inside; a line break, or a comment line, after `|`; a quoted path with `;` or `&`; `(…)`, `(…).FullName`, `$(…)` and `@(…)` around the listing; `| & Remove-Item`; ``G`ci … | R`i``; an en dash; `iex '…'`; `-enc`; `ls x -r | ri`; `'a','b' | % { gci $_ -Recurse -File } | ri`
  - **Blocked, `Bash`:** the command inside `powershell -Command "…"` and `pwsh -enc …`. **Blocked, `run_in_terminal`:** the plain command
- [x] Add `test_listing_or_deleting_single_files_is_allowed`:
  - **Allowed, `PowerShell`:** the issue's list; `Remove-Item a.txt` after `;`, a new line or `||`; `Select-String '(ri|rm)'` after the pipe; the text in `git commit -m` and `gh pr create --body`; `gci x -Directory | ri`; `gci x -System | ri`; `if (gci x -Recurse) { ri a.txt }`; the empty-folder command from section 2
  - **Allowed, `Bash` and `run_in_terminal`:** `ls -r *.log | tail -n +6 | xargs rm`
- [x] Run `python -m unittest tests.test_guard_hook`. Expect the first new test to **fail** and the second to pass
- [x] Change `guard.py`:

```python
# PowerShell can list a whole tree and pipe it to a delete: Get-ChildItem -Recurse -File | Remove-Item.
LISTS_FOLDER = {"get-childitem", "gci", "dir", "ls"}
WHOLE_TREE = re.compile(r"-(r(e(c(u(r(se?)?)?)?)?)?|s|dep(th?)?)(:|$)", re.IGNORECASE)
DELETES_ITEM = {"remove-item", "ri", "rm", "del", "erase", "rd", "rmdir"}
FILTERS = {"where-object", "where", "?"}
```

| Place in `Parser` | Change |
|---|---|
| `__init__` | `lists_tree` (this part of the pipeline lists a tree), `gets_tree` (an earlier part did), `after_pipe` (nothing read since the last `\|`), all `False` |
| `parse`, `\|` | After `end_command()`: `gets_tree = gets_tree or lists_tree`, `lists_tree = False`, `after_pipe = True` |
| `parse`, new line, `;`, `&`, `\|\|` | After `end_command()`, call the new `end_pipeline(outer)`. Read `\|\|` as one separator |
| `end_pipeline` (new) | Unless `after_pipe`: `gets_tree` goes back to the value of the bracket around it, or `False`; `lists_tree = False` |
| `parse`, opening bracket | `outer` keeps `(words, gets_tree)`. Set `lists_tree` and `after_pipe` to `False`; `gets_tree` stays, so a block knows what it is given |
| `parse`, closing bracket, and the loop at the end | Restore both. Clear `lists_tree` if the command before the bracket is in `FILTERS` |
| `substitution` | Take over `lists_tree` from the inner parser |
| `end_command`, when there are words | `after_pipe = False`. In PowerShell only: set `lists_tree` when `without_prefixes(words)` starts with a program in `LISTS_FOLDER` and has a word that matches `WHOLE_TREE`; append `"-Recurse"` when `gets_tree` and `program(words[0])` is in `DELETES_ITEM`. Do this before `inner_commands()` |

- [x] Add `"gci -r|"`, `"gci x -r | % { "`, `"(gci -r)|"` and `"$(gci -r|"` to `test_parsing_is_fast_for_every_shell`
- [x] Run the same tests. Expect **pass**
- [x] Commit: "Block a piped recursive delete in the example guard hook"

### Task 2: documentation (criteria 4 and 5)

- [x] Add a `PowerShell` list to `test_known_limits_are_still_as_documented`: `[IO.Directory]::Delete('x', $true)`, `% { $_.Delete() }`, `$f = gci …; $f | ri`, `foreach ($f in gci …) { ri $f.FullName }`, `.ForEach({ ri $_ })`, and a line that starts with `|`
- [x] README table: name the piped form after `Remove-Item -Recurse`
- [x] README Limits: name those same forms, and say under "It can block harmless commands" that a filtered listing is blocked too
- [x] CHANGELOG: one entry under Unreleased, Fixed. Say to copy `guard.py` again if you use it
- [x] Run `python scripts/validate.py` and the guard tests. Expect pass
- [x] Commit: "Document the piped delete and what the guard still misses"

## 5. Final checks

- [x] The two commands from the issue: both print `2`
- [x] Send the 39 and 26 commands from section 1 to the real `guard.py`. It only reads text, so nothing is deleted
- [x] `python -m unittest discover -s tests`, `python scripts/validate.py`, `ruff check .` (0.17.8), `mypy` (2.5.0): all pass
- [x] Compare the diff with the five acceptance criteria
- [ ] **Push and pull request only after you say so.** It would use the repository's template, have `Closes #141`, be assigned to you, and explain why the fix differs from the issue's diff. CI then covers Linux and macOS

**Not covered:** a live Claude Code or Copilot session, and PowerShell 7. The pull request will say so.

## 6. Progress log

| Date | Task | Result |
|---|---|---|
| 2026-12-26 | 1 | The new test failed for all 40 commands before the fix, and passes after it |
| 2026-12-26 | 2 | README, changelog and known limits updated |
| 2026-12-26 | Final checks | 762 tests in 35 modules pass on Windows with Python 3.14, some skipped. `validate.py`, ruff 0.17.8 and mypy 2.5.0 pass |

**Deviation:** the design in section 4 lost a listing with a pipe of its own inside the brackets, such as `(gci x -Recurse | sort Length) | ri`, and one followed by a second bracket. `outer` now keeps `lists_tree` too, and a closing bracket passes on what the last pipeline in it gives. Five commands were added to the test; they failed before this change.
