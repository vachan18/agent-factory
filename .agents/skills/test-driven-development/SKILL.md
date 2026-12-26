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
