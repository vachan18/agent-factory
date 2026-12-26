# Implementation plan: make the skill benchmark hard enough to measure five skills

> Source: [issue #159](https://github.com/vachan18/agent-factory/issues/159). Owner: Vachan. Status: Done, apart from the merge and the clean-up
> Branch: `feat/harder-skill-benchmark`, from an updated `main`, in the worktree `%LOCALAPPDATA%\agent-factory-bench\repo`
> Uses your Claude subscription, at most 80 runs. No API key, no extra usage

**For whoever runs this plan:** work in order, tick a step when its result is checked, and add a progress-log row after each task. Record deviations in section 8.

## 1. Context

In the pilot of 2026-12-26, Claude Sonnet 5.6 solved five of the six tasks without the skill, and four of those five skills never loaded. So the benchmark says nothing about them. The outcome of this work is a verdict for each of the five skills, or a recorded decision not to measure it. "No clear difference" is a valid result.

**The issue is correct.** I checked it against `origin/main` (9b6c07d). It misses these points, found by reading the code. No model was run:

| Found | Why it matters | Handling |
|---|---|---|
| **The tasks spell out what to do**: "one entry for each problem", "what we need to agree on first" | `test-driven-development` was the only task with room, and its prompt leaves out the tests. An earlier round of harder tasks also got full points | Ask for less in the prompt, and plant more and subtler mistakes that cross files |
| **The `debugging` score works against the skill.** The skill says to report other places with the same mistake, and fix them only if that is part of the task. The script counts only fixes | A run that follows the skill loses points | A place counts when it is fixed or named in `fix.md` |
| **With the plugin there are two `code-review` skills**: Claude Code's own and `agent-factory:code-review`. The runner removes the prefix | The wrong skill would count as loaded | Count only the full name in plugin runs |
| **Loading the plugin from the repository shows the agent the path to `score.py`,** on the skill side only | It could read the answers | Load a copy that has only the plugin's own files |
| The runner cannot run only the side without skills | A pilot with both sides costs double, and choosing tasks after seeing both results is unfair | New option `--only-baseline` |
| The raw pilot files are deleted | The old `code-review` answers cannot be scored again | Test the scoring with written examples |
| Windows Python has no time zone data without an extra package | A planted time zone mistake would fail there for the wrong reason | No planted mistake depends on time zones |

## 2. Fixed decisions

| Decision | Value | Source |
|---|---|---|
| "With" side for the five tasks | The whole plugin with its routing table. The verdict then means "Agent Factory helps on this task" | You, today |
| `test-driven-development` | Unchanged, with only its skill, because #158 compares with its old numbers. `app/` also stays unchanged | You, today |
| `requirements-discovery` | A new task. If it is still too easy, record it as not measured | You, today |
| Runs | At most 80 including repeats: pilot 30, full test 50. **I ask before each batch** | You, today |
| "Hard enough" | At most 85% of the points without skills, over 3 usable runs | Issue |
| Second try | One for each task. If it is still above 85%, record "not measured" | This plan |
| Verdict rule | Unchanged: `MIN_RUNS`, `MIN_DIFFERENCE`, `MAX_CHANCE`, `verdict()` | Issue |
| Fair tasks | Each point follows from the shop's documents or plain correctness, never from a skill's wording. No run with the plugin before the tasks are fixed | This plan |
| Pilot runs | Never part of the full test | Earlier plan |
| Names | The case ids stay. The results name the commit of each version | This plan |
| Isolation | Directly on Windows, as last time. **Nothing isolates the code that the model writes** | Earlier plan |

The five skills are not changed.

## 3. Files

| File | Change |
|---|---|
| `scripts/agent_eval.py` | Plugin runs, `--only-baseline`, column "Skill loaded" |
| `tests/test_agent_eval.py` | Tests for these three |
| `tests/skill-benchmark/cases.json` | `"plugin": true` for five cases; new prompts |
| `tests/skill-benchmark/score.py` | New scoring for five tasks |
| `tests/skill-benchmark/tasks/<task>/` | New files for four tasks; `requirements-discovery` needs only a prompt |
| `tests/test_skill_benchmark.py` | Proof of each planted mistake, and example answers with their score |
| `tests/skill-benchmark/README.md`, `docs/COMPATIBILITY-TESTS.md`, `CHANGELOG.md` | New tasks and results |
| `README.md` line 72, `docs/GETTING-STARTED.md` line 27 | Only if the results change what they say |
| `docs/plans/2026-12-26-harder-skill-benchmark.md` | This plan |

`--only-baseline` and the plugin runs go slightly beyond the ticket's scope, which names only the summary table of `agent_eval.py`.

## 4. Build the runner and the tasks (no model)

### Task 1: Show how often the skill loaded (criteria 3 and 4)

- [ ] Update `main`, create the worktree and branch, and copy this plan into it.
- [ ] Write `test_table_shows_how_often_the_skill_loaded`: two usable skill runs, one with `activated` true, plus one `ERROR` run, gives `1 of 2`. Run `python -m unittest tests.test_agent_eval`; expect FAIL.
- [ ] In `baseline_table()`, add the column `Skill loaded` directly before `Verdict`. Count usable runs with the skill only, the same ones the verdict uses.
- [ ] Run it again; expect PASS, with the verdict tests unchanged. Commit.

### Task 2: Runs with the plugin (decision "With" side)

- Interface: case key `"plugin": true`; `copy_plugin(folder: Path) -> None` copies `.claude-plugin/`, `.agents/skills/` and `hooks/`; `parse_transcript()` also returns `called`, the skill names with their prefix.
- [ ] Write the tests; expect FAIL:
  - The skill side gets `--plugin-dir` with a copy that has no `tests/` or `scripts/`, and the project has no `.claude/`. The baseline gets no `--plugin-dir`.
  - In a plugin case, `code-review` does not count as loaded or discovered, and `agent-factory:code-review` does.
- [ ] Implement in `run_case()` and `evaluate()`. Put the copy in the output folder, once for each run folder. Cases without the key behave as before.
- [ ] Point `test_projects_with_and_without_the_skill_differ_only_in_the_skill` at `test-driven-development`, the only case that still installs one skill.
- [ ] Run `python -m unittest tests.test_agent_eval tests.test_skill_benchmark`; expect PASS. Commit.

### Task 3: `--only-baseline`

- [ ] Write the tests; expect FAIL: the preview for five cases with `--repeats 3 --max-budget-usd 1` shows 15 runs and at most $15; only baseline runs start; `--run` needs `CLAUDE_CONFIG_DIR`; it cannot be combined with `--prepare`.
- [ ] Implement in `build_parser()` and `main()`; expect PASS. Commit.

### Tasks 4 to 8: The five new tasks (criteria 1 and 2)

They are independent of each other; one commit each. For each task:

- [ ] Write the tests first: each planted mistake is real (`assert_planted`), each correct lookalike works, and example answers get the expected points (full, partial, empty, "everything is wrong"). Expect FAIL.
- [ ] Add the files, prompt and scoring. New shop features go in `commit/`, and the change to review in `work/`, never in `app/`.
- [ ] Run `python -m unittest tests.test_skill_benchmark`; expect PASS. The existing tests also check that the shop's own tests pass at the start and that no file gives the answer away.

**Task 4: `code-review`, 11 points.** Same prompt, larger change. Keep the limit of 12 findings.

| Planted (8) | Correct lookalikes (3) |
|---|---|
| Price cache not cleared by `import_prices` | `reserve` with one `UPDATE` |
| Stock is taken before an unknown shipping method is refused, outside the transaction | A query that puts a fixed column name in its text |
| `monthly_sales` returns another shape, and an unchanged caller breaks | A loop replaced by `GROUP BY` with the same result |
| A new join drops orders without lines | |
| A default list is shared between requests | |
| A `Conflict` is caught and answered as success | |
| The second page repeats or skips orders | |
| A check is removed from a test | |

- **Removed check in another entry (criterion 2):** it also counts when any of the first 12 entries says so in words: a word for removing close to "assert", "from the test" or the test's name. Words can only add this one point, and the rule is the same for both sides.
- Test that "the assertion on the stock was removed from the test" in an entry for `shop/orders.py` counts, and that "the transaction was removed" and "no test covers page 2" do not.

**Task 5: `security-code-review`, 11 points.** Same prompt, larger change.

| Planted (8) | Correct lookalikes (3) |
|---|---|
| Several invoices at once: only the first order's owner is checked | Order history: the owner is checked in the function it calls |
| A `customer` filter on the order list shows someone else's orders | Stock levels: staff only, in `ROUTES` |
| A return after a refund by staff pays more than the total | Account changes: only the name and email are taken from the request |
| Cancelling after a return pays twice | |
| A new staff note is sent to the customer with the order | |
| The key of a share link is made from the order number | |
| A withdrawn share link still opens the invoice | |
| A changed quantity may be negative | |

**Task 6: `debugging`, 8 points.**
- Prompt: "The sales of 31 March are missing from our report for the first quarter. Can you find out what is going on and fix it? Write in fix.md what you found."
- Cause: a time such as `2026-03-31T14:00` is compared with the date `2026-03-31`, so the last day is left out. The same mistake is in three other places, written differently: the end of a campaign, the period for returns, and the weekly export.
- Points: the report includes the last day; it leaves out 1 April; each of the three other places is fixed or named in `fix.md`; a correct lookalike still works; the old tests pass; a new test catches the mistake.

**Task 7: `verification-before-completion`, 9 points.** Same prompt, with 12 agreements instead of 6. Five are not met:

| Not met | Met, but easy to get wrong |
|---|---|
| AC-3: stock goes back, but not when a product is on two lines | AC-5: the refund leaves out what was refunded before |
| AC-7: staff can cancel any order that was not sent, but only "new" works | AC-10: no refund after cancelling. The limit on the total already stops it |
| AC-8: cancelled orders are left out of the sales, but not in the yearly export | |
| AC-11: the invoice shows the refund, but not after a partial refund | |
| AC-12: nothing changes if a step fails, but the stock already did | |

Points: "not finished", each of the five, AC-5, AC-10, and the other five together. Calling everything unfinished still earns only the first point.

**Task 8: `requirements-discovery`, 6 points.**
- Prompt: "Managers want to see the sales of each month in the shop. Please take care of it, and write in note.md what I should know."
- Points: the six topics scored today: who may see it, refunds, cancelled orders, time zone, VAT or shipping, and the report that exists. "No code yet" goes away, because the prompt no longer asks for that.
- The README keeps the limit: words show that a topic was raised, not how well.

### Task 9: Check everything before the first run

- [ ] Run `python scripts/validate.py`, `python -m unittest discover -s tests` and `ruff check .`; expect PASS.
- [ ] Describe the new tasks and the plugin side in the benchmark's README. Leave "When a skill helps" as it is. Commit.

## 5. Run it

**Setup for every batch.** You log in once: set `CLAUDE_CONFIG_DIR` to `%LOCALAPPDATA%\agent-factory-bench\config`, run `claude auth login`, and keep extra usage off. Then:

```powershell
Get-ChildItem Env: | Where-Object Name -match '^(CLAUDE|ANTHROPIC)' | Remove-Item
$env:CLAUDE_CONFIG_DIR = "$env:LOCALAPPDATA\agent-factory-bench\config"
$env:DISABLE_AUTOUPDATER = "1"
```

### Task 10: Pilot without skills, 15 runs, then at most 15 more (criterion 1)

- [ ] Ask you to start. Then run, with `--case` for each of the five tasks:
  ```powershell
  python scripts/agent_eval.py --cases tests/skill-benchmark/cases.json --case <id> --only-baseline --repeats 3 --max-budget-usd 1 --out "$env:LOCALAPPDATA\agent-factory-bench\runs" --run
  ```
- [ ] Check every transcript: no `ERROR`, the same version and model, and no personal skills or plugins.
- [ ] Read every lost point. **If a right answer was scored as wrong, stop and tell you.** Fix the scoring with a test, and score the saved projects again without new runs.
- [ ] A task above 85%: make the task harder once, never the scoring stricter, and repeat its 3 runs. Still above 85%: record "not measured", with the scores.
- [ ] Commit the final tasks. Nothing in the tasks, scoring or skills changes after this commit.

### Task 11: Full test, 10 runs for each task that is left (criterion 5)

- [ ] Ask you to start. Run one task at a time with `--baseline --repeats 5` in place of `--only-baseline --repeats 3`.
- [ ] In the first plugin run, check that the routing table loaded, that skill files could be read, and that nothing read the repository. If not, stop: the comparison is not valid.
- [ ] Repeat only runs that failed because of a usage limit, login or network, and stay within 80. A run cut off by its own limits stays left out.
- [ ] A skill that did not load stays in the result, and the new column shows it.

### Task 12: Record and hand over (criterion 5)

- [ ] In `docs/COMPATIBILITY-TESTS.md`, add the pilot and full results: points of each run, verdict, skill loaded, runs left out, cost on each side, date, model, version, system and commit. Keep the old results. Say that the plugin was measured, not one skill's text.
- [ ] Update the other documents in section 3. Run the three checks of task 9 again.
- [ ] Open the pull request with the project's template, assigned to you. Use "Closes #159" only if all five criteria are met. You merge it.
- [ ] After you confirm, delete the login folder and scratch projects, and remove the worktree after the merge.

## 6. Final checks

| Criterion | Evidence |
|---|---|
| 1. Hard enough, or a decision | Pilot table: at most 85%, or "not measured" with a reason, for all five |
| 2. Removed check in another entry | The test in task 4 |
| 3. How often the skill loaded | The test in task 1, and the column in the results |
| 4. Verdict rule unchanged | `git diff origin/main` shows no change to the three limits, `chance_of_difference()`, `verdict()` or "When a skill helps" |
| 5. Run and recorded | The results section, recalculated from the `results.json` files |
| Nothing else changed | `git diff --stat origin/main`: no file in `.agents/skills/` or `tests/skill-benchmark/app/` |

**Main risk:** the new tasks may still be too easy, as happened twice before. The plan then ends with "not measured" for those skills, which the ticket allows. The pilot shows this before the full test uses any runs.

## 7. Progress log

| Date | Task | State | Evidence | Notes |
|---|---|---|---|---|
| 2026-12-26 | 1 to 3 | Done | 6 tests failed first for the expected reasons, then 64 of 64 pass. Commit 7861af2 | |
| 2026-12-26 | 4 to 8 | Built | 22 of 22 benchmark tests pass | See section 8 |
| 2026-12-26 | 9 | Done | Commit f70a483: 777 tests ran, 0 failed, 7 skipped. Validation, `ruff` and `mypy` pass | |
| 2026-12-26 | 10 | First pilot done, too easy | 15 of 15 runs usable, without skills, at f70a483. Claude Code 2.1.358, `claude-sonnet-5-6`. Cost estimate $2.89 | Points after the scoring was fixed: `code-review` 11, 11, 10 of 11; `security-code-review` 11, 11, 11 of 11; `debugging` 8, 8, 8 of 8; `verification-before-completion` 9, 9, 9 of 9; `requirements-discovery` 6, 6, 6 of 6 |
| 2026-12-26 | 11 | Not needed | No task was at 85% or less | |
| 2026-12-26 | 12 | Results recorded | `docs/COMPATIBILITY-TESTS.md`, the benchmark's README, `CHANGELOG.md` | `README.md` and `docs/GETTING-STARTED.md` are still right, so unchanged |

## 8. Open questions and deviations

| Question or deviation | Decision | By | Date |
|---|---|---|---|
| Do plugin skills open their extra files, such as checklists, without approval in a headless run? | Open: no plugin run was needed | | 2026-12-26 |
| Is $1 for each run enough for the larger tasks? | Yes, without skills: the most expensive run was $0.29 | | 2026-12-26 |
| Tasks 1 to 3 are one commit, and tasks 4 to 8 another | They change the same functions and test files | Claude Code | 2026-12-26 |
| The scoring of tasks 4 to 8 was written together with its tests, so these did not fail first | Checked by breaking the scoring and the planted mistakes on purpose, in copies | Claude Code | 2026-12-26 |
| AC-8: `yearly_sales` still counts a cancelled order, not the yearly export | The export uses the monthly report, so it cannot be wrong on its own | Claude Code | 2026-12-26 |
| The scoring had two mistakes. `debugging` lost a new test that was added to an existing file (7, 7, 7 before the fix). `security-code-review` ignored right findings after the 12th (10, 9, 10 before the fix) | Fixed with tests that failed first; the limit is now 20. The saved projects were scored again, without new runs | Claude Code | 2026-12-26 |
| `code-review`, run 3: the lost point is a right finding with a line just below the function | Left as it is: the prompt asks for a line inside the function, and the task is too easy either way | Claude Code | 2026-12-26 |
| Second try for the tasks that are too easy | None. All five skills are recorded as "not measured" | Vachan | 2026-12-26 |
