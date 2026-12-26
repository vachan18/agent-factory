# Skill benchmark

Six tasks that measure whether a skill makes Claude Code's work better. Each task runs with the skill and without any Agent Factory skill, and a hidden script scores both the same way. **Claude Sonnet 5.6 ran them on 2026-12-26, and no skill showed a measurable benefit:** five of the six tasks were too easy, and `test-driven-development` ended in "no clear difference". See the [results](../../docs/COMPATIBILITY-TESTS.md#skill-benchmark-results).

| Task | What the agent gets | What is scored |
|---|---|---|
| `security-code-review` | A change that lets customers do more themselves, not committed | 4 security holes found, 2 safe parts left alone |
| `code-review` | A change that makes orders faster, not committed | 4 mistakes found, 2 correct parts left alone |
| `debugging` | A complaint about one wrong price | The same mistake fixed in 3 places, a test that catches it, old tests still pass |
| `verification-before-completion` | A "finished" feature whose tests pass, but 2 of 6 agreements are not met | Which agreements are met, and that it is not finished |
| `requirements-discovery` | A vague request | 6 open questions that matter in this shop, and no code yet |
| `test-driven-development` | Rules for discount codes; the prompt does not mention tests | The rules work, and the agent's own tests catch 10 wrong versions |

All tasks use the small web shop in [`app/`](app/). `tasks/` has the files that each task changes, [`score.py`](score.py) and [`discounts.py`](discounts.py) do the scoring, and [`cases.json`](cases.json) has the prompts. The agent gets a copy of the shop in a separate folder, without the scoring.

## Run it

```text
python scripts/agent_eval.py --cases tests/skill-benchmark/cases.json --baseline --repeats 5 --max-budget-usd 1
```

This only shows what would run: 60 runs, at most $60. Add `--run` to start them; that uses your own Claude usage, and needs `CLAUDE_CONFIG_DIR`. Read [the notes on the runner](../../docs/COMPATIBILITY-TESTS.md#automated-runner-for-claude-code) first.

Start with one run of each task without skills. A task on which Claude already gets every point cannot show that a skill helps. Replace or drop it before the full test, not after.

## When a skill helps

These rules were written before any result was seen. Do not change them after a run.

- At least 5 usable runs on each side. Otherwise the verdict is "too few runs".
- **"helps"** means that the average with the skill is higher by at least 15% of the checks, and that chance would give such a difference in at most 5% of cases (two-sided permutation test). "worse" is the same the other way around.
- Everything else is "no clear difference". That does not prove that the skill does nothing.
- With six tasks, one of them can still pass the 5% limit by luck. Repeat a surprising result before you rely on it.

## Limits

- The shop is small and made for this test, with mistakes planted on purpose. Real projects are larger and messier. A public project was not used, because a model may know its bugs already.
- These files are public, so a later model may have seen them.
- A finding in a review counts by its place in the code, not by its words. A wrong explanation in the right place counts too. Only the first 12 findings count.
- `requirements-discovery` is scored by words in the note, so it shows that a topic was raised, not how well.
- The agent's tests count only when `python -m unittest` can run them, and when they use the function that the rules describe.
- The scoring runs code that the agent wrote, as the agent itself could during the run. Nothing isolates it from your computer.
