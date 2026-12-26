# Implementation plan: run the skill benchmark and record whether the skills help

> Source: [issue #147](https://github.com/vachan18/agent-factory/issues/147). Owner: Vachan. Status: Done, apart from deleting the login folder and the worktree
> Branch: `docs/skill-benchmark-results`, from an updated `main`, in its own worktree
> Uses your Claude subscription's usage limits. No API key, no extra usage

## 1. Context

Nothing shows yet that the skills improve an agent's work. The one comparison so far found no benefit. The benchmark that should answer the question exists, but no model has run it, and the 9-case manual test is also "Not run". The outcome is a measured verdict per task. "No benefit" is a valid result.

**The issue is correct, and no code change is needed.** This is a measuring and recording job. Checked on 2026-12-26:

| Claim | Result |
|---|---|
| Two commands, 12 runs for $12 and 60 for $60 | True, both previewed. The model is `sonnet` |
| No option for runs without skills only | True. Keep both sides in the pilot: the skill side also shows whether the skill loads |
| The three files say that nothing has run | True. The 9 manual rows also say "Not run" |

**What the issue misses, and how the plan handles it:**

| Gap | Handling |
|---|---|
| **The runner does not stop at a usage limit.** From reading the code, the remaining runs would all fail quickly as `ERROR` | One task (10 runs) per batch, checked before the next |
| `results.json` is written only at the end, so an interrupted batch has no table | Small batches; repeat an interrupted one |
| **A verdict says nothing about the skill if the skill never loaded.** The verdict table does not show this | Record how often it loaded, next to each verdict |
| **`code-review` is also the name of a built-in skill.** The runner compares names only, so it could count the wrong one as loaded | Check in the pilot transcript which folder it came from |
| Starting from a Claude Code session passes on variables such as `CLAUDE_EFFORT` | Remove all `CLAUDE*` and `ANTHROPIC*` variables first |
| Skills could change between batches | A separate worktree, fixed at one commit |
| `README.md` line 72 and `docs/GETTING-STARTED.md` line 27 also state the old result | Update them too |

## 2. Decisions

| Decision | Value | Source |
|---|---|---|
| Payment | Subscription login, in batches, extra usage off | You, today |
| Task too easy (every point without the skill in the pilot) | Drop it and record why. Do not replace it | You, today |
| Where | Directly on Windows. **Nothing isolates the code that the model writes** | You, today |
| Verdict rule | Unchanged: 5 usable runs per side, 15% of the checks, 5% chance | Benchmark README |
| Pilot runs | Only for choosing tasks; never added to the full test | This plan |
| Repeating failed runs | Only for a usage limit, login or network error. A run cut off by its turn, time or $1 limit stays left out | This plan |
| Which runs count after a repeat | The first 5 usable per side, by time | This plan |
| Versions | Auto-update off. Claude Code version and model must match in every batch | This plan |

**Approving this plan approves** up to 72 runs on your subscription, plus repeats of runs that failed for the reasons above. I ask again before I open tickets. You merge the pull request.

## 3. Files

| File | Change |
|---|---|
| `docs/COMPATIBILITY-TESTS.md` | New "Skill benchmark results" section after "Skill-vs-baseline results"; line 30; the 9 manual rows |
| `tests/skill-benchmark/README.md` | Replace "No model has run these tasks yet" with a summary and link. The rules stay as they are |
| `CHANGELOG.md` | The benchmark entry under "Unreleased" |
| `README.md`, `docs/GETTING-STARTED.md` | The sentence about measured results |
| `docs/plans/2026-12-26-skill-benchmark.md` | This plan, with its progress log |

Not changed: skills, `agent_eval.py`, `score.py`, `cases.json`, tests.

## 4. Tasks

### Task 1: Prepare (free)

- [x] Update `main`, then create the worktree `%LOCALAPPDATA%\agent-factory-bench\repo` on the new branch. Copy this plan into it. Note the commit.
- [x] Run `python -m unittest tests.test_skill_benchmark tests.test_agent_eval`. Expect: pass.
- [x] **You:** turn off extra usage in your Claude settings. In a new PowerShell window, log in to the separate folder:
  ```powershell
  $env:CLAUDE_CONFIG_DIR = "$env:LOCALAPPDATA\agent-factory-bench\config"
  claude auth login
  ```
- [x] I check `claude auth status` with that folder. Expect: a subscription login, not an API key.

### Task 2: Pilot, 12 runs (criterion 1)

- [x] Run in the worktree, in the background:
  ```powershell
  Get-ChildItem Env: | Where-Object Name -match '^(CLAUDE|ANTHROPIC)' | Remove-Item
  $env:CLAUDE_CONFIG_DIR = "$env:LOCALAPPDATA\agent-factory-bench\config"
  $env:DISABLE_AUTOUPDATER = "1"
  python scripts/agent_eval.py --cases tests/skill-benchmark/cases.json --baseline --max-budget-usd 1 --out "$env:LOCALAPPDATA\agent-factory-bench\runs" --run
  ```
  Exit code 1 is normal: it means that a run with a skill missed a point.
- [x] Check every transcript: no `ERROR`; same version and model; no personal skills, plugins or hooks; one more skill on the skill side.
- [x] For `bench-code-review`, check that the loaded skill came from the project's `.claude/skills/`. **If it is the built-in one, stop that task and ask you.** Its result would not measure our skill.
- [x] Read the lost points on both sides. A right answer that was scored as wrong is a scorer mistake: stop and ask you before any full run.
- [x] Drop each task with every point without the skill. Log its name, score and reason.
- [x] Report scores, cost and usage to you, with an estimate for the full test.

Done when: each task is marked "keep" or "drop", with a reason.

### Task 3: Full test, one task at a time (criterion 2)

- [x] For each kept task, use the setup from task 2 and run:
  ```powershell
  python scripts/agent_eval.py --cases tests/skill-benchmark/cases.json --case <id> --baseline --repeats 5 --max-budget-usd 1 --out "$env:LOCALAPPDATA\agent-factory-bench\runs" --run
  ```
- [x] After each batch, repeat the transcript checks and add a progress-log row. At a usage limit, stop and continue after it resets.
- [x] If a batch needs repeats, combine its `results.json` files with a throwaway script that calls the existing `baseline_table()` in `agent_eval.py`.
- [ ] Repeat a surprising verdict ("worse", or "helps" where the skill did not load) once, if you agree to 10 more runs. Report both results.

Done when: each kept task has 5 usable runs per side, or is recorded as "too few runs".

### Task 4: Manual skill selection, 9 cases (criterion 4)

Independent of task 3. The test needs interactive sessions, so **you type the prompts**.

- [x] I run `python scripts/agent_eval.py --prepare --out "$env:LOCALAPPDATA\agent-factory-bench\manual"` and give you the 9 folders, commands and prompts.
- [x] **You:** run each one in a new session, in the window from task 1, with `--model sonnet` added so that it matches the benchmark.
- [x] I read the transcripts, and fill in the skills that loaded and Pass or Fail. A Fail is recorded, not retried until it passes.

### Task 5: Record the results (criteria 3 and 5)

- [x] Add the results section: scores, verdict, how often the skill loaded, runs left out, cost on each side, dropped tasks, date, model, version, system and commit. Say that the cost is Claude Code's estimate, not money paid.
- [x] State the limits: small differences do not show with 5 runs, and a task whose score without the skill is above 85% had no room to reach "helps".
- [x] Update the other files in section 3. Keep the old results.
- [x] Run `python scripts/validate.py`, `python -m unittest discover -s tests` and `ruff check .`. Expect: pass.

### Task 6: Tickets and pull request (criterion 6)

- [x] Draft one ticket per skill with "no clear difference" or "worse": improve, shorten or remove, with evidence from the transcripts. If the skill did not load, the ticket is about its description.
- [x] Draft one ticket for harder tasks that names every dropped skill.
- [x] Open them after you approve the drafts, and link them in the results.
- [x] Open the pull request with the project's template, assigned to you. Use "Closes #147" only if all six criteria are met.
- [ ] After you confirm, delete `config` (it holds your login) and the scratch projects. Remove the worktree after the merge.

## 5. Final checks

| Check | How |
|---|---|
| The numbers in the docs are right | Recalculate the table from the `results.json` files and compare |
| Nothing still says that no model has run the tasks | `git grep -n -i "no model has run"` finds only this plan |
| All 9 manual rows are filled in | No "Not run" in that table |
| Only the files in section 3 changed | `git diff --stat origin/main` |
| No login or personal path in the diff | Read the whole diff |

## 6. Progress log

| Date | Task | State | Evidence | Notes |
|---|---|---|---|---|
| 2026-12-26 | 1 | Done | Commit 206a91a. 59 tests pass. The 9 manual projects are built | Subscription login, extra usage off |
| 2026-12-26 | 2 | Done | 12 of 12 runs usable. Claude Code 2.1.358, `claude-sonnet-5-6`. Cost estimate $1.85 | With / without the skill: `security-code-review` 6/6, 6/6; `verification-before-completion` 4/4, 4/4; `debugging` 5/5, 5/5; `requirements-discovery` 7/7, 7/7; `code-review` 5/6, 5/6; `test-driven-development` 15/15, 5/15 |
| 2026-12-26 | 2 | Dropped 4 tasks | Every point without the skill | `security-code-review`, `verification-before-completion`, `debugging`, `requirements-discovery`. Of these, only the last loaded its skill |
| 2026-12-26 | 3 | Done | `test-driven-development`: 5 usable runs per side, none left out. With the skill 15, 15, 15, 15, 15; without 15, 15, 15, 5, 15. Verdict: **no clear difference** (+2.0 of 15) | The skill loaded in 5 of 5. Cost estimate $1.13 with, $0.60 without. The run with 5 points wrote no tests |
| 2026-12-26 | 4 | Done | 9 of 9 pass, each in an isolated session with 44 skills | Run headless by Claude Code, see section 7 |
| 2026-12-26 | 5 | Done | 769 tests pass, validation and lint pass. The numbers were recalculated from the raw results | |
| 2026-12-26 | 6 | Tickets opened | [#158](https://github.com/vachan18/agent-factory/issues/158), [#159](https://github.com/vachan18/agent-factory/issues/159) | No verdict was surprising, so nothing was repeated |

## 7. Open questions and deviations

| Question or deviation | Decision | By | Date |
|---|---|---|---|
| Real usage per run | $0.11 to $0.30 a run by Claude Code's estimate, so no pauses were needed | Claude Code | 2026-12-26 |
| Which `code-review` skill loads | Ours replaces the built-in one in the list (18 skills on both sides). Neither loaded in the pilot | | 2026-12-26 |
| `code-review`: both sides reported the removed check in their answer, but not as an entry of its own in `review.json`, so it scored as missed | Drop the task as too easy, and record the 5/6 scores with this reason | Vachan | 2026-12-26 |
| The 9 manual cases ran headless instead of in interactive sessions | The owner asked Claude Code to do them. The results say so | Vachan | 2026-12-26 |
| Account plugins were downloaded into the separate folder during the 9 cases | The 6 affected cases were repeated with `--setting-sources project,local`. The benchmark runs already used it | Claude Code | 2026-12-26 |
| Runs are started in parallel groups, not one after the other | Same runs and limits. The groups are combined with `baseline_table()` | Claude Code | 2026-12-26 |
