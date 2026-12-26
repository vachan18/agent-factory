# Implementation plan: how often the test-driven-development skill loads with the plugin, and which text to keep

> Source: [issue #163](https://github.com/vachan18/agent-factory/issues/163), follow-up of #158. Owner: Vachan. Status: Decided, keep the current text. Pull request and clean-up open
> Branch: `feat/tdd-skill-with-plugin`, from an updated `main`, in the worktree `%LOCALAPPDATA%\agent-factory-bench\repo`
> Uses your Claude subscription: 15 runs planned, at most 20. No API key, no extra usage

**For whoever runs this plan:** work in order, tick a step when its result is checked, and add a progress-log row after each task. Record deviations in section 7.

## 1. Context

Installed alone, the skill was read in only 3 of 9 runs, so the last test could not say whether the shorter text is better. Most people should get the skill through the plugin, whose routing table tells Claude when to load it. That was never measured on this task. The outcome is a loading rate with the plugin, and a decision between the two texts.

**The issue is correct. What I found in the code:**

| Found | Why it matters | Handling |
|---|---|---|
| The runner, task, prompt and old text for this case did not change between the 5 of 5 test (`206a91a`) and the 1 of 4 test (`e726898`). The project path was already random in both | The drop is not caused by our changes. The cause stays unknown | Compare only runs made together |
| `cases.json` has no `"plugin": true` for this case, and `tests/test_skill_benchmark.py:75-76` requires that it has none | Changing only the case breaks a test | Task 1 changes both |
| **No live run has used the runner's plugin mode yet.** It was tested only with a stand-in | The routing table might not load, and the runs would be worthless | A free check first, then one run checked alone |
| In plugin mode the runner counts only a `Skill` call with the full name. It misses a `Read` or `cat` of the file, and counts a call that was refused | The loading rate can be wrong both ways | Count from the transcripts |
| `CLAUDE_CONFIG_DIR` is required only with `--baseline`, which we do not use | Your own skills and hooks could load unnoticed | Set it, and check the skill list of each run |
| The routing table also says to work without a skill for "a small edit you can make and check directly", and can load other skills | Possible reason for not loading. Other skills add cost to both sides | Note all loaded skills for each run |
| The runner takes the plugin from its own checkout | Two texts need two checkouts | A second worktree. No runner change |

## 2. Fixed decisions

| Decision | Value | Source |
|---|---|---|
| Runs | Batch 1: 5 with the current text. Batch 2: 5 with each text, started together. **I ask before each batch** | You, today |
| Limit | $1 per run, 20 runs in total, including repeats and Task 3 | This plan |
| "Read" | Claude got the content of this skill's `SKILL.md`: an accepted `Skill` call, `Read`, or shell command. The injected routing table does not count | This plan |
| Usable run | No `ERROR`; Claude Code 2.1.358 and `claude-sonnet-5-6` in every run; no personal skills or plugins. Never excluded because of its result | This plan |
| "It loads" | Read in at least 4 of 5 usable runs of batch 1. Otherwise do Task 3 | This plan |
| No side without skills | The issue does not ask for it, and it would add 5 runs | This plan |
| Texts | Current: `main`. Shorter: `SKILL.md` from `207968f`, including its description | Issue |
| Scoring, verdict rule, prompt, task | Unchanged | Issue |

**The rule for choosing a text, fixed before the runs.** Adopt the shorter text only if all five hold. Conditions 3 to 5 use only runs that read the skill:

1. Five usable runs of each text, on the same day.
2. Each text was read in at least 4 of its 5 runs. If not, there is no comparison, and the current text stays.
3. The shorter text's average points are not lower.
4. Its share of runs in which the new tests ran and failed on their assertions before the real code was written is not lower.
5. Its average cost is at most 15% higher.

Otherwise keep the current text. **Condition 5 is my reading of your answer:** you chose the shorter text when there is no clear cost difference. With a strict "not one cent more", two equal texts would fail half of the time by chance.

## 3. Files

| File | Change |
|---|---|
| `tests/skill-benchmark/cases.json` | `"plugin": true` for `bench-test-driven-development` |
| `tests/test_skill_benchmark.py` | Lines 75-76: every case uses the plugin |
| `tests/skill-benchmark/README.md` | "What 'with' means", and the new result in the introduction |
| `docs/COMPATIBILITY-TESTS.md` | Results and decision under "Skill benchmark results". Old results stay |
| `CHANGELOG.md` | The benchmark entry under "Unreleased", and "Changed" if a skill changes |
| `docs/plans/2026-12-26-tdd-skill-with-plugin.md` | This plan |
| `.agents/skills/test-driven-development/SKILL.md` | Only if the shorter text wins, or in Task 3 |
| `.agents/skills/using-agent-factory/SKILL.md` | Only in Task 3, and only this skill's row |
| `README.md` line 72, `docs/GETTING-STARTED.md` | Only if the result makes them wrong |

## 4. Tasks

### Task 1: Prepare, without a model (rule written down: criterion 3)

- [x] `git pull --ff-only` on `main`, create the worktree and branch, and copy this plan into it. Commit it **before any run**: `Plan the plugin test of the test-driven-development skill`
- [x] Change the test to `self.assertTrue(case.get("plugin"))` and remove its comment. Run `python -m unittest tests.test_skill_benchmark`. Expect: FAIL for this case.
- [x] Add `"plugin": true` to the case and update "What 'with' means". Run it again with `tests.test_agent_eval`, and `python scripts/validate.py`. Expect: pass.
- [x] Commit: `Run the test-driven-development benchmark with the plugin`
- [x] Free check, no login needed: the discovery command in `docs/COMPATIBILITY-TESTS.md` ("Free discovery check"), plus `--setting-sources project,local --strict-mcp-config` as the runner uses. Expect: `agent-factory:test-driven-development` is listed, and the `hook_response` event holds the routing table. If not, stop and tell you.

### Task 2: Batch 1, how often it loads (criterion 1)

- [x] **You:** keep extra usage off, and log in to a separate folder:
  ```powershell
  $env:CLAUDE_CONFIG_DIR = "$env:LOCALAPPDATA\agent-factory-bench\config"
  claude auth login
  ```
- [x] Check with `claude auth status` that it is a subscription login. Ask you to start. Run in the worktree with `--repeats 1`:
  ```powershell
  Get-ChildItem Env: | Where-Object Name -match '^(CLAUDE|ANTHROPIC)' | Remove-Item
  $env:CLAUDE_CONFIG_DIR = "$env:LOCALAPPDATA\agent-factory-bench\config"
  $env:DISABLE_AUTOUPDATER = "1"
  python scripts/agent_eval.py --cases tests/skill-benchmark/cases.json --case bench-test-driven-development --model claude-sonnet-5-6 --repeats 1 --max-budget-usd 1 --out "$env:LOCALAPPDATA\agent-factory-bench\runs\batch1" --run
  ```
- [x] Check the setup in the transcript: version, model, only the plugin's and built-in skills listed, no refused `Skill` call, nothing read from this repository. **If the setup is wrong, stop.** If it is right, the run counts, whether or not the skill was read.
- [x] Run the same command with `--repeats 4`. Exit code 1 only means that a run missed the skill or a point.
- [x] For each run, note: skill read and how, other skills loaded, points, tests first or not, turns, cost. Log it and tell you the rate.
- [x] Read in 4 or 5 of 5: go to Task 4. Otherwise: Task 3.

### Task 3: Only if it does not load (step 3 of the issue)

- [x] Find the cause in the transcripts, such as another skill chosen, or the task treated as a small edit. Propose **one** change to the description or this skill's row, and ask you. It must not name the benchmark's task. If the cause is another line of the routing table, ask you first: that is outside the issue's scope.
- [x] Run `python scripts/validate.py`, commit, and run batch 1's command with `--repeats 5`.
- [ ] Not needed. Still below 4 of 5: undo the change, keep the current text, and go to Task 5. There is no comparison.
- [x] 4 or 5 of 5: go to Task 4, with this change in both texts. That uses all 20 runs, so a failed run cannot be repeated without your approval.

### Task 4: Batch 2, compare the texts (criterion 2)

- [x] Create the second checkout. The agent does not see its name, because the runner copies the plugin to a folder called `plugin`:
  ```powershell
  git worktree add --detach "$env:LOCALAPPDATA\agent-factory-bench\short"
  git -C "$env:LOCALAPPDATA\agent-factory-bench\short" checkout 207968f -- .agents/skills/test-driven-development/SKILL.md
  ```
- [x] Check with `git diff --stat HEAD` that only this file differs. Run `python scripts/validate.py` there.
- [x] Ask you to start. Start batch 1's command with `--repeats 5` in both checkouts at the same time, with `--out` ending in `runs\current` and `runs\short`. The five runs of batch 1 do not count here.
- [ ] Not needed. Repeat only runs that failed because of a usage limit, login or network, on the same day and within the 20 runs.
- [x] Note the same facts for all ten transcripts, then apply the rule in section 2 as written.

### Task 5: Record the decision and hand over (criterion 4)

- [ ] Not needed. If the shorter text won, take it over from `207968f`. Check that `examples/agents/implementer.md` still fits.
- [x] In `docs/COMPATIBILITY-TESTS.md`, record both batches, also a failed one: runs that read the skill, points, tests first, cost, other skills loaded, runs left out, the rule and its result, date, model, version, system and commits.
- [x] Say what is not shown: five runs per text cannot show small differences; costs are Claude Code's estimates; the task is one small function; the low rate when the skill is installed alone is not solved.
- [x] Update the other files in section 3, run the final checks, and commit: `Record how often the test-driven-development skill loads with the plugin`
- [ ] Ask you before pushing. Then open the pull request with the project's template, assigned to you. Use "Closes #163" only if all criteria are met. You merge it.
- [ ] After you confirm, delete `config`, which holds your login, and the scratch projects. Remove both worktrees after the merge.

## 5. Final checks

| Check | How |
|---|---|
| The four acceptance criteria of #163 | Compare with the new results section |
| The rule was fixed before the runs | The plan's commit is older than the first run |
| Rates, points and costs are right | Recalculate from `results.json` and the transcripts |
| Repository checks | `python scripts/validate.py`, `python -m unittest discover -s tests`, `ruff check .`, `mypy`. Expect: pass |
| Only the files in section 3 changed | `git diff --stat origin/main` |
| No login or personal path in the diff | Read the whole diff |

**Risk:** nothing isolates the code that the model writes and runs from your computer, as in the earlier tests.

## 6. Progress log

| Date | Task | State | Evidence | Notes |
|---|---|---|---|---|
| 2026-12-26 | 1 | Done | `e66beab`, `1952390`. The changed test failed first; then 67 tests and the validation pass | Free check: the plugin's skill is listed and the hook returns the routing table |
| 2026-12-26 | 2 | Done: the skill does not load | 5 of 5 runs usable at `1952390`, Claude Code 2.1.358, `claude-sonnet-5-6`. **Read in 0 of 5.** Points 5, 5, 5, 5, 5 of 15; $0.66 together | The routing table was in all five sessions. No run loaded any skill. The code was right in all five, but none left tests behind; one wrote a temporary test after the code and deleted it. One run gave a reason: "This is a small, self-contained change, so I'm doing it directly without a skill." The other four gave none |
| 2026-12-26 | 3 | Done: the skill loads with the new row | `a7f46cc`: the routing row now ends with "even when the change is small". 5 of 5 runs usable. **Read in 4 of 5**, each time with a `Skill` call. Points 15, 15, 15, 5, 15 of 15; $0.75 together | Exactly the limit. The run without the skill said: "This is a small, fully specified module, so I'm not loading a skill." 0 of 5 against 4 of 5 is a difference that chance gives in about 5% of cases (Fisher's exact test, two-sided) |
| 2026-12-26 | 4 | Done: condition 2 failed for both texts, so the current text stays | 10 of 10 runs usable, started together at `04810b6`. Current text: read in 3 of 5; 15, 5, 5, 15, 15 points; $0.73. Shorter text: read in 3 of 5; 5, 15, 15, 5, 15 points; $0.68 | In the runs that read the skill, tests ran and failed before the code was there in 3 of 3 on both sides. Claude saw the failure before it wrote the code in 1 of 3 (current) and 0 of 3 (shorter). All 20 runs are used |
| 2026-12-26 | 5 | Results recorded | All 35 test modules, the validation, `ruff` 0.17.8 and `mypy` 2.5.0 pass. Numbers recalculated from `results.json` | Open: the owner's decision on the new row, push, pull request, clean-up |

## 7. Open questions and deviations

| Question or deviation | Decision | By | Date |
|---|---|---|---|
| Runs per text | 5 | Vachan | 2026-12-26 |
| Which text if both are equal? | The shorter one | Vachan | 2026-12-26 |
| The last four runs of batch 1 were started in parallel, each with `--repeats 1` | Same runs and limits, as in the earlier tests | Claude Code | 2026-12-26 |
| The second checkout must also have the new row | Create it from this branch, not from `main` | Claude Code | 2026-12-26 |
| In three of the four runs that read the skill, one shell command ran the failing tests and then wrote the real code. The tests did fail first, but Claude wrote the code before it could see that | Condition 4 stays as written: the order in which things happened counts. Also report for each text in how many runs Claude saw the failure before it wrote the code. This does not decide | Claude Code, before batch 2 | 2026-12-26 |
| The new row loaded the skill in 4, 3 and 3 of 5 runs, so 10 of 15. Keep it, although two of the three groups are below 4 of 5? The plan does not say | Open. Recommended: keep, because the old row gave 0 of 5 | Vachan | |
