---
name: debugging
description: Finds and fixes the root cause of a bug, failing test, crash, error, or unexpected behavior by reproducing it, isolating it, and proving the fix with a regression test. Use when something is broken or behaves differently than expected. Not for designing new features or planning a test strategy.
---

# Debugging

## When to use

- A test fails, a build breaks, or the application crashes or throws an error.
- Behavior differs from what the requirements, specification, or user expect.
- A bug report or production incident needs a cause and a fix.

Do not use it to design new behavior or to plan a test strategy; use `specification-design` or `testing-evaluation`. For production systems, follow the project's incident process first: restoring service comes before root-cause work.

## Workflow

1. **Reproduce.** Get the exact failure: error message, stack trace, input, environment, and steps. Run it yourself. If you cannot reproduce it, say so and gather more evidence instead of guessing.
2. **Isolate.** Narrow the failure to the smallest input, code path, or commit that shows it. Compare a working case with a failing one, and use `git bisect` when a regression has a known good version.
3. **Form one hypothesis at a time.** State what you think causes it and what observation would prove it wrong. Check it with logs, a debugger, or a targeted test before changing code.
4. **Find the root cause.** Keep asking why until you reach the defect, not just the line that crashed.
5. **Write a failing test first.** Add a test that reproduces the bug and fails for the right reason. If a test fails already because of it, that is the one.
6. **Fix the cause.** Make the smallest change that removes the root cause. Do not hide the symptom by catching and ignoring the error, adding a retry, or loosening a check.
7. **Verify.** Run the new test, the tests around the changed code, and the original reproduction steps. Confirm the failure is gone and nothing nearby broke.
8. **Look for the same mistake elsewhere.** Say what the mistake was in one sentence, such as "a loop that starts at 1 skips the first item". Search the project for that pattern, not only for the same words, and read each hit. List which places have the mistake, which do not, and why. Fix another place only if it is part of the task or the person agrees; otherwise report it.
9. **Report.** State the cause, the fix, the evidence, the other places, and anything not verified.

If three fixes in a row fail, stop changing code. Go back to step 2, question your assumptions, and share what you have learned before continuing.

## Excuses to catch

| If you are about to think... | Do this instead |
|---|---|
| "I can see the problem, I'll just fix it." | Reproduce it first. A fix for a bug you never saw fail cannot be checked. |
| "I'll change a few things and see what helps." | Change one thing at a time, or you will not know which one mattered. |
| "It works now, though I'm not sure why." | You have not found the cause. Undo the change, see it fail again, and explain the difference. |
| "It's just a flaky test, I'll rerun it." | A flaky test has a cause: timing, order, shared state, or a real race. Find it, or report it as open. |
| "I'll catch the error so it stops crashing." | Find out why the error happens. Catching it hides the cause. |
| "One more fix should do it." | After three failed fixes, stop and question your assumptions. |
| "It must be the library or the environment." | Prove it with a small case that leaves out your own code. |

## Example

Weak debugging, which hides the symptom:

```text
Cart total was wrong sometimes. Wrapped the calculation in try/except and
return 0 on error. Tests pass now.
```

Root-cause debugging:

```text
Reproduce: test_total_two_items fails: expected 5, got 3. Fails every run.
Isolate: total([2, 3]) returns 3; total([7]) returns 0. The first item is always missing.
Hypothesis: the loop skips index 0. Checked: cart.py:3 uses range(1, len(items)).
Root cause: off-by-one in the loop start, added in commit a1b2c3d ("refactor cart totals").
Test first: added test_total_single_item (expects 7); it failed with 0 before the fix.
Fix: iterate over items directly; the change is one line in cart.py.
Verify: pytest tests/test_cart.py, 6 passed. Checkout flow tests, 14 passed.
Elsewhere: searched for range(1, len( and [1:]; 3 hits. shipping.py:20 skips the
first parcel too, reported as a follow-up. The other two skip a header row on purpose.
Not verified: discount codes, which also call total(); no tests cover them. Follow-up opened.
```

## Output

A short debugging report, in the PR description or the ticket, or in your reply if there is neither:

- Symptom and how to reproduce it, including environment and inputs.
- Root cause, with the evidence that confirms it, and where it was introduced if known.
- The fix and why it addresses the cause rather than the symptom.
- The regression test added, and proof that it failed before the fix.
- Checks run with exact commands and outcomes, and anything not verified.
- Other places with the same mistake, how you searched for them, and follow-up work.

## Done when

- The bug was reproduced, or the report says it could not be and what evidence was used instead.
- The root cause is stated with evidence, not just the line where the error appeared.
- A regression test exists that failed before the fix and passes after it, or the report explains why a test is not possible.
- The original reproduction steps and the tests around the changed code pass.
- The report names checks that were not run and the other places that have the same mistake, or how they were ruled out.

## Boundaries

- Do not silence errors, delete or weaken tests, or skip checks to make a failure disappear.
- Do not debug against production data or systems without approval; use logs, copies, or a safe environment.
- Do not include secrets or personal data from logs or stack traces in reports, tickets, or prompts.
- Do not claim a bug is fixed until the reproduction passes; say "not verified" when it has not been run.
