# Implementation plan: make the test-driven-development skill shorter and cheaper

> Source: [issue #158](https://github.com/vachan18/agent-factory/issues/158). Owner: Vachan. Status: Decided, keep. Pull request and clean-up open
> Branch: `feat/shorter-tdd-skill`, from an updated `main`, in the worktree `%LOCALAPPDATA%\agent-factory-bench\repo`
> Uses your Claude subscription, at most 15 runs. No API key, no extra usage

**For whoever runs this plan:** work in order, tick a step when its result is checked, and add a progress-log row after each task. Record deviations in section 7.

## 1. Context

In the benchmark, the skill cost $1.13 for five runs against $0.60 without it, and the verdict was "no clear difference". The issue asks for a decision with evidence: keep, shorten or remove. You chose to shorten it **and** let Claude group closely related behaviors in one test cycle.

**The issue's numbers match the recorded results. Its suggested fix, a shorter text, is not enough on its own:**

| Found | Why it matters | Handling |
|---|---|---|
| **The text is a small part of the extra cost.** 6,182 bytes is about 1,500 to 2,000 tokens. At Sonnet 5.6 prices that is about $0.01 of the extra $0.11 per run. This is an estimate: the old transcripts are deleted | Halving the text saves only a few percent | Also change the work it asks for: group related behaviors, and report once at the end |
| **The scoring does not see whether tests came first.** Tests written after the code also get 15/15 | The new text could lose its purpose and still score full points | Check the order in each transcript |
| **"Helps" is hard to reach.** The side without the skill must average 85% or less. Last time it had 87% | Another "no clear difference" is likely | Decide by the rule in section 2, not by the verdict |
| A cost difference in five runs can be chance | $1.13 is one measurement | Compare with $1.13, and with the side without the skill on the same day |
| The skill, shop, task prompt and planted mistakes are unchanged since the first runs (`206a91a`) | The comparison with $1.13 is fair if the model and version also match | Claude Code is still 2.1.358. Check both in each transcript |

## 2. Fixed decisions

| Decision | Value | Source |
|---|---|---|
| Direction | Shorten, and allow grouping. Tests still come first | You, today |
| Runs | Batch 1: 5 with and 5 without. Batch 2, only if needed: 5 with the skill. **I ask before each batch** | You allowed 20; 15 is enough, because the side without the skill does not change |
| Limit | $1 per run, so at most $15. About $2 to $3 expected | This plan |
| **Adopt the new text only if all four hold** | 1. Five usable runs with the skill, and it loaded in each.<br>2. Each of them gets 15/15, so its tests catch all ten mistakes.<br>3. In each, the new tests ran and failed on their assertions before the real code was written.<br>4. They cost at most **$0.96** together, 15% less than $1.13 | 1 and 2: issue. 3 and 4: this plan, set before any run |
| If a condition fails | Correct the text once, for a cause seen in the transcripts, then run batch 2. All four must hold in batch 2 alone | This plan |
| If it fails again | Restore the old text and record "keep", with both results | This plan |
| No teaching to the test | The text must not name the benchmark's rules or its ten mistakes | This plan |
| Verdict rule, scoring, task | Unchanged | Issue |
| Isolation | Directly on Windows, as before. **Nothing isolates the code that the model writes** | Earlier plans |

## 3. Files

| File | Change |
|---|---|
| `.agents/skills/test-driven-development/SKILL.md` | The new text |
| `docs/COMPATIBILITY-TESTS.md` | Results and decision under "Skill benchmark results"; the "Follow-up" line. Old results stay |
| `tests/skill-benchmark/README.md` | One sentence in the introduction with the new result |
| `CHANGELOG.md` | "Changed" under "Unreleased", and the benchmark entry there |
| `docs/plans/2026-12-26-shorter-tdd-skill.md` | This plan |
| `README.md` line 72, `docs/GETTING-STARTED.md` line 27 | Only if the result makes them wrong |

Not changed: the skill's name and purpose, the routing table, the guide's skill table, `examples/agents/implementer.md` (its "for each behavior" still fits), scoring, cases and scripts.

## 4. Tasks

### Task 1: Write the shorter text (no model)

- [x] Update `main` with `git pull --ff-only`, create the worktree and branch, and copy this plan into it.
- [x] Replace `SKILL.md` with the text in section 5.
- [x] Compare old and new. These rules must still be there: see the test fail for the right reason; no hard-coded values; a wrong test is reported; code written before its test; do not weaken tests; no new framework without approval; no production systems, secrets or personal data.
- [x] Run `python scripts/validate.py` and `python -m unittest tests.test_skill_benchmark tests.test_agent_eval`. Expect: pass. There is no failing test to write first, because this is a text change; the runs are its test.
- [x] Commit: `Shorten the test-driven-development skill and let it group related behaviors`

### Task 2: Batch 1, 10 runs (criteria 2 and 3)

- [x] **You:** keep extra usage off, and log in to a separate folder:
  ```powershell
  $env:CLAUDE_CONFIG_DIR = "$env:LOCALAPPDATA\agent-factory-bench\config"
  claude auth login
  ```
- [x] Check with `claude auth status` that it is a subscription login. Ask you to start. Then run in the worktree:
  ```powershell
  Get-ChildItem Env: | Where-Object Name -match '^(CLAUDE|ANTHROPIC)' | Remove-Item
  $env:CLAUDE_CONFIG_DIR = "$env:LOCALAPPDATA\agent-factory-bench\config"
  $env:DISABLE_AUTOUPDATER = "1"
  python scripts/agent_eval.py --cases tests/skill-benchmark/cases.json --case bench-test-driven-development --model claude-sonnet-5-6 --baseline --repeats 5 --max-budget-usd 1 --out "$env:LOCALAPPDATA\agent-factory-bench\runs" --run
  ```
  Exit code 1 only means that a run with the skill missed a point.
- [x] Check all ten transcripts: version 2.1.358, model `claude-sonnet-5-6`, no personal skills or plugins, no `ERROR`. Repeat only runs that failed because of a usage limit, login or network, and only within the 15 runs.
- [x] Read the five transcripts with the skill for condition 3. For each run, note the number of test runs, turns, output tokens and cost.
- [x] Check the four conditions, log the result, and tell you.

### Task 3: Batch 2, 5 runs, only if a condition failed

- [ ] Name the cause from the transcripts. Change only the sentence behind it, validate and commit. If there is no clear cause in the text, skip the batch and restore the old text.
- [ ] Ask you to start. Run the same command **without** `--baseline`: that runs only the side with the skill.
- [ ] Check the four conditions for these five runs alone. Compare them with batch 1's side without the skill, using the existing `baseline_table()` in `scripts/agent_eval.py`.
- [ ] If a condition fails again: restore the old `SKILL.md` from `main`, and the decision is "keep".

### Task 4: Record the decision and hand over (criterion 1)

- [ ] In `docs/COMPATIBILITY-TESTS.md`, record the decision and its reason, the points of every run, the verdict, how often the skill loaded, whether tests came first, cost on both sides next to $1.13 and $0.60, date, model, version, system and commit. Include a failed batch. Say that costs are Claude Code's estimates and that five runs cannot show small differences.
- [ ] Update the other files in section 3.
- [ ] Run the final checks and commit: `Record the decision on the test-driven-development skill`
- [ ] Ask you before pushing. Then open the pull request with the project's template, assigned to you, with "Closes #158". You merge it.
- [ ] After you confirm, delete `config`, which holds your login, and the scratch projects. Remove the worktree after the merge.

## 5. The new text

About half the length. The description changes only in its first sentence, so that Claude still picks the skill for the same tasks.

````markdown
---
name: test-driven-development
description: Writes code test-first in short cycles of failing tests for one behavior or a few closely related ones, the smallest code that passes them, then a refactor with the tests green. Use when adding a feature, changing behavior, or writing the fix for a bug in code that has or can have automated tests. Not for planning a test strategy, evaluating an AI feature, or finding why a bug happens.
---

# Test-driven development

Write the tests before the code, and watch them fail. A test you have only seen pass may test the wrong thing, or nothing at all.

## When to use

- Adding a feature, changing behavior, or fixing a bug whose cause is known, in code that has a test runner.
- Running the test-first steps of a task in an implementation plan.

Use `testing-evaluation` to decide which tests a feature needs overall, and `debugging` to find why something fails. Skip this skill, and say so, for changes with no behavior to test, such as documentation or formatting, and for a throwaway spike the user asked for. If the project has no test runner, ask before adding one.

## Workflow

1. **Pick the next behavior.** Take closely related ones together, such as the rules of one small function. Keep behaviors apart when they touch different parts of the code, or when the first one decides how to build the next.
2. **Write a test for each behavior,** named after it, through the public interface. Cover what the requirement states, including both sides of each limit and what must be refused. Use mocks only for what is slow, random, or outside your control.
3. **Run the tests and see each new one fail** on its assertion, not on a typo or an import. If the function does not exist yet, add an empty one first. If a new test passes, the behavior already exists or the test is wrong; find out which.
4. **Write the smallest code that passes.** It must be right for every valid input: do not hard-code expected values. Add nothing that no test asks for. If a test is wrong, say so instead of coding around it.
5. **Run the new tests and the tests around them.** Fix a failure before the next behavior.
6. **Refactor if it helps,** and run the tests again.

**If the code came first,** a new test passes at once and proves nothing. Break the code on purpose, see the test fail, then restore the code. Say that you did.

## Example

```text
Behaviors: totals of 50 or more ship free; smaller totals do not (AC-002).
Tests in test_cart.py: free at exactly 50, not free at 49.99.
Added an empty free_shipping(total) that returns None, so the import works.
Ran: python -m unittest test_cart -v
Result: 2 failed as expected: None is not True, None is not False.
Changed it to: return total >= 50
Ran the same command: 3 run, 0 failed.
```

## Output

Report once, at the end, in a few lines: the behaviors and their tests, that they failed first and why, the last passing run with its command, and anything built without a failing test, with the reason.

## Done when

- Every new or changed behavior has a test that failed for the expected reason before the code that passes it.
- The new tests and the tests around the change pass in a run after the last edit.
- No expected value is hard-coded, and no code was added that no test needed.

## Boundaries

- The user's instructions and the project's `CLAUDE.md` or `AGENTS.md` win over this cycle.
- Do not weaken, skip, or delete a test to make it pass.
- Do not add a test framework, dependency, or CI job without approval.
- Tests must not call production systems, real payment or email services, or shared databases, and must not contain secrets or personal data.
````

**Left out on purpose:** the table of excuses, whose rules are now in the steps; the "code first" example; and the report for each behavior.

## 6. Final checks and progress log

| Check | How |
|---|---|
| The decision and its reason are recorded | Read the new results section |
| Points, verdict and cost are right | Recalculate them from `results.json` |
| Repository checks | `python scripts/validate.py`, `python -m unittest discover -s tests`, `ruff check .`, `mypy`. Expect: pass |
| Only the files in section 3 changed | `git diff --stat origin/main` |
| No login or personal path in the diff | Read the whole diff |

| Date | Task | State | Evidence | Notes |
|---|---|---|---|---|
| 2026-12-26 | 1 | Done | Validation passes, 67 tests pass | The text went from 1,118 to 660 words, and from 6,182 to 3,659 bytes |
| 2026-12-26 | 2 | Done, conditions 1, 2 and 3 failed | 10 of 10 runs usable at `207968f`, Claude Code 2.1.358, `claude-sonnet-5-6`. With the skill 15, 15, 5, 15, 5 for $0.62; without 5, 5, 5, 5, 5 for $0.50. Verdict: no clear difference | The runner counts the skill as loaded in 1 of 5. In one more run Claude read the file with `cat`, which the runner does not count. Both of these runs wrote failing tests first and got 15/15, for $0.12 and $0.18. The other three did not read it: one wrote tests after the code, two wrote none |
| 2026-12-26 | Control (not in the plan) | 4 of 5 runs finished | The old text at `e726898`, same setup, same day: 5, 15, 5, 5 points for $0.47. The skill loaded in 1 of 4, and no other run read the file. That run wrote failing tests first, got 15/15 and cost $0.17 | The fifth run was cut off when the session ended. It was not repeated: with it, at most 2 of 5 could load, and the limit set before the control was 4 |
| 2026-12-26 | 3 | Skipped | | No clear cause in the text: the old text loads as rarely. No second batch was run |
| 2026-12-26 | 4 | Decision: keep | The old `SKILL.md` is restored and is the same as on `main`. Results in `docs/COMPATIBILITY-TESTS.md` | The shorter text stays in section 5 and in `207968f`. Follow-up: [#163](https://github.com/vachan18/agent-factory/issues/163) |

## 7. Open questions and deviations

| Question or deviation | Decision | By | Date |
|---|---|---|---|
| Does grouping lose quality on larger tasks? This benchmark has one small function and cannot show it | Say so in the results | This plan | 2026-12-26 |
| The side without the skill fell from 15, 15, 15, 5, 15 to five times 5, with the same prompt, files, model name and Claude Code version. The cause is unknown | The $1.13 from the first runs may no longer be a fair comparison. Run the old text five times as a control | Vachan | 2026-12-26 |
| The runs were started in five parallel groups | Same runs and limits, as in the first benchmark | Claude Code | 2026-12-26 |
| Keep the old text, or adopt the shorter one although it failed the rule? | Keep the old text | Vachan | 2026-12-26 |
