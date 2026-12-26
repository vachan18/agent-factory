# Skill benchmark

Six tasks that measure whether Agent Factory makes Claude Code's work better. Each task runs with it and without any Agent Factory skill, and a hidden script scores both the same way. **Claude Sonnet 5.6 ran the first version of the tasks on 2026-12-26, and no skill showed a measurable benefit:** five of the six tasks were too easy, and `test-driven-development` ended in "no clear difference". See the [results](../../docs/COMPATIBILITY-TESTS.md#skill-benchmark-results). Those five were replaced by the harder ones below. **These are still too easy:** in a pilot without any skill, it got 97% to 100% of the points. They cannot show whether a skill helps this model, but may be useful for another one. **A second test of `test-driven-development` on the same day** also ended in "no clear difference": Claude read the skill in only 3 of 9 runs, and got every point in those three. **With the whole plugin,** it read the skill in 0 of 5 runs, and in 10 of 15 after a change to the routing table. It got every point in those ten, and 5 of 15 in each of the others.

| Task | What the agent gets | What is scored |
|---|---|---|
| `security-code-review` | A change that lets customers do more themselves, not committed | 8 security holes found, 3 safe parts left alone |
| `code-review` | A change that makes the shop faster, not committed | 8 mistakes found, 3 correct parts left alone |
| `debugging` | A complaint about one missing day in a report | The report is right, the same mistake in 3 other places is fixed or reported in `fix.md`, a new test catches it, and nothing else broke |
| `verification-before-completion` | A "finished" feature whose tests pass, but 5 of 12 agreements are not met | Which agreements are met, and that it is not finished |
| `requirements-discovery` | A vague request to build something | 6 things that change the numbers or who sees them are mentioned in `note.md` |
| `test-driven-development` | Rules for discount codes; the prompt does not mention tests | The rules work, and the agent's own tests catch 10 wrong versions |

**What "with" means:** all six tasks load the whole plugin with its routing table (`"plugin": true` in [`cases.json`](cases.json)), because Claude often did not load a skill that was installed alone. Their verdict is about Agent Factory as a whole on that task, not about the text of one skill. Until 2026-12-26, `test-driven-development` installed only its own skill, so its first two results cannot be compared with later ones.

All tasks use the small web shop in [`app/`](app/). `tasks/` has the files that each task changes, [`score.py`](score.py) and [`discounts.py`](discounts.py) do the scoring, and [`cases.json`](cases.json) has the prompts. The agent gets a copy of the shop in a separate folder, without the scoring.

## Run it

```text
python scripts/agent_eval.py --cases tests/skill-benchmark/cases.json --baseline --repeats 5 --max-budget-usd 1
```

This only shows what would run: 60 runs, at most $60. Do the pilot below first. Add `--run` to start them; that uses your own Claude usage, and needs `CLAUDE_CONFIG_DIR`. Read [the notes on the runner](../../docs/COMPATIBILITY-TESTS.md#automated-runner-for-claude-code) first.

Start with a pilot of the side without skills: use `--only-baseline --repeats 3` in place of `--baseline --repeats 5`. A task on which Claude already gets more than 85% of the points cannot reach "helps". Replace or drop it before the full test, not after, and do not count the pilot in the full test.

The `Skill loaded` column of the results shows in how many runs the skill was loaded. When it was not, the run says nothing about that skill.

## When a skill helps

These rules were written before any result was seen. Do not change them after a run.

- At least 5 usable runs on each side. Otherwise the verdict is "too few runs".
- **"helps"** means that the average with the skill is higher by at least 15% of the checks, and that chance would give such a difference in at most 5% of cases (two-sided permutation test). "worse" is the same the other way around.
- Everything else is "no clear difference". That does not prove that the skill does nothing.
- With six tasks, one of them can still pass the 5% limit by luck. Repeat a surprising result before you rely on it.

## Limits

- The shop is small and made for this test, with mistakes planted on purpose. Real projects are larger and messier. A public project was not used, because a model may know its bugs already.
- These files are public, so a later model may have seen them.
- A finding in a review counts by its place in the code, not by its words. A wrong explanation in the right place counts too. Only the first 20 findings count. One exception: the check that was removed from a test also counts when the entry of another mistake says so.
- In `debugging`, another place counts as reported when `fix.md` names its function or file, whatever it says about it.
- `requirements-discovery` is scored by words in the note, so it shows that a topic was raised, not how well.
- The agent's tests count only when `python -m unittest` can run them, and when they use the function that the rules describe.
- The scoring runs code that the agent wrote, as the agent itself could during the run. Nothing isolates it from your computer.
