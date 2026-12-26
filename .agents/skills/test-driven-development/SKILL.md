---
name: test-driven-development
description: Writes code test-first in short cycles of one failing test, the smallest code that passes it, then a refactor with the tests green. Use when adding a feature, changing behavior, or writing the fix for a bug in code that has or can have automated tests. Not for planning a test strategy, evaluating an AI feature, or finding why a bug happens.
---

# Test-driven development

Write the test before the code, and watch it fail. A test you have only seen pass proves nothing: it may test the wrong thing, or nothing at all. Seeing it fail for the reason you expect shows that it checks the behavior you are about to build.

## When to use

- Adding a feature or changing behavior in code that has a test runner.
- Writing the fix for a bug, after `debugging` has found the cause.
- Running the test-first steps of a task in an implementation plan.

Do not use it to decide which tests a feature needs overall; use `testing-evaluation`. To find why something fails, use `debugging` first. Skip it, and say so, for changes with no behavior to test, such as documentation, configuration, or formatting, and for a throwaway spike the user asked for. If the project has no test runner, ask before adding one.

## Workflow

Repeat this cycle once per behavior.

1. **Pick one behavior.** Take the smallest next step from the acceptance criteria or plan task, such as "a total of exactly 50 gets free shipping".
2. **Write one test for it.** Name the test after the behavior. Call the code the way its users will, through its public interface. Use real code over mocks unless the dependency is slow, random, or outside your control.
3. **Run it and watch it fail.** Use the project's test command. Check that it fails for the reason you expect: the assertion about the missing behavior, not a typo, a wrong import path, or a broken fixture. If the function or class does not exist yet, add an empty one first, so the test fails on its assertion and not on the import. If it passes, the behavior already exists or the test is wrong; find out which before you go on.
4. **Write the smallest code that passes.** Only what this test needs. Do not add options, cases, or clean-ups that no test asks for yet. "Smallest" still means real logic that is right for every valid input of this behavior: do not hard-code the expected value or special-case the test's input. If the test itself is wrong, say so instead of coding around it.
5. **Run the test, then the tests around it.** The new test passes and nothing else broke. If another test fails, fix it now, before the next behavior.
6. **Refactor with the tests green.** Remove duplication and improve names in the code and the tests. Run the tests after each change.
7. **Record the step.** Tick the plan step or commit, then go back to step 1 for the next behavior.

### Code written before its test

If code for the behavior already exists, such as code you wrote before the test, a test written now will pass at once and prove nothing. Either set the code aside and rebuild it from the test, or keep it and check the test: write the test, break the code on purpose (revert it, or change the result), run the test and see it fail, then restore the code and see it pass. Say which you did.

## Excuses to catch

| If you are about to think... | Do this instead |
|---|---|
| "It's too simple to need a test." | Write the test; it takes a minute and catches the boundary you missed. |
| "I'll write the tests after." | Tests written after pass at once, so they cannot show they test anything. Write it first, or break the code to see it fail. |
| "I already checked it by hand." | A manual check is gone after this session. Write the test so it runs again. |
| "The test passed the first time, good." | A test that never failed is unproven. Find out why it passed. |
| "Returning the expected value makes it pass." | That satisfies the test, not the requirement. Write the real logic, and add a second example if one test cannot tell them apart. |
| "While I'm here, I'll add X too." | Write a test for X first, or leave X for later. |
| "This test is in the way, I'll loosen it." | The test describes required behavior. Change it only if the requirement changed, and say so. |

## Example

Code first, tests after:

```text
Added free_shipping() to cart.py and a test for it. Test passes.
```

Test first:

```text
Behavior: totals of 50 or more ship free (AC-002).
Test: test_free_shipping_at_exactly_50 in test_cart.py asserts free_shipping(50) is True.
Added an empty free_shipping(total) that returns None, so the import works.
Ran: python -m unittest test_cart -v
Result: FAIL as expected: AssertionError: None is not True.
Changed it to: return total >= 50
Ran: python -m unittest test_cart -v
Result: 3 run, 0 failed.
Next behavior: a total of 49.99 pays for shipping.
```

## Output

For each behavior, in your reply, plan progress log, or pull request:

- The test's name and the behavior it checks.
- The failing run: the command and the reason it failed.
- The passing run after the change, and the wider test run.
- Any behavior you built without a failing test first, and why.

## Done when

- Every new or changed behavior has a test that was seen to fail before the code that passes it.
- Each test failed for the expected reason, not because of a typo, import error, or broken setup.
- The new tests and the tests around the change pass in a run after the last edit.
- The code works for valid inputs the tests do not list; no expected value or test input is hard-coded.
- No code was added that no test needed, and any skipped test-first step is named with the reason.

## Boundaries

- The user's instructions and the project's `CLAUDE.md` or `AGENTS.md` win over this cycle.
- Do not weaken, skip, or delete a test to make it pass.
- Do not add a test framework, dependency, or CI job without approval.
- Tests must not call production systems, real payment or email services, or shared databases. Use test doubles or a local copy.
- Do not put secrets or personal data in test fixtures.
