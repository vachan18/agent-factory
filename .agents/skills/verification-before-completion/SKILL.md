---
name: verification-before-completion
description: Checks that a claim of done, fixed, or passing is backed by a command run in this session and its actual output. Use before saying work is complete, fixed, or passing, before committing, pushing, or opening a pull request, and before relaying a subagent's report of success. Not for planning tests or finding a bug's cause.
---

# Verification before completion

A claim that work is done is only as good as the evidence behind it. Before you say it, run the check that proves it, read the result, and report what the result shows.

## When to use

- You are about to say a task is done, a bug is fixed, or tests, a build, or a linter pass.
- You are about to commit, push, open or update a pull request, or close a ticket.
- A subagent, script, or tool reports success and you are about to pass that on.
- The user asks "is it done?" or "does it work?"

Do not use it to plan which tests to write; use `testing-evaluation`. To find why something fails, use `debugging`.

## Workflow

1. **Name the claim.** Write down exactly what you are about to say, such as "the login bug is fixed" or "all tests pass".
2. **Pick the check that proves it.** Use the table below. A check proves only what it runs: a linter does not prove a build, and one test file does not prove the suite.
3. **Run it now, in full.** Use the project's own command. A result from before your last change is stale; run it again. If it is slow, split it into parts that do not depend on each other and run them at the same time, but still run every part. Do not do this for checks that share a database, port, or output files.
   - **How much to run:** while you work, run the tests for what you changed. Run the full suite once, at the end, after the last change. Do not repeat a check that passed if nothing has changed since.
   - **Check more** for a risky change, such as a migration or shared code, and for a failure that is hard to reproduce.
4. **Read the whole result.** Check the exit code and the counts of passed, failed, and skipped. Look for errors and warnings, not only the last line.
5. **Compare the result with the claim.** If it confirms the claim, say so and quote the evidence. If it does not, report what it shows instead, and keep working or say what is left.
6. **Name what you did not check.** List checks that were not run, and why, such as a suite that needs a service you do not have.

| Claim | Evidence that proves it | Not enough on its own |
|---|---|---|
| Tests pass | The test command, run after the last change: 0 failed, and skips explained | An earlier run, or one test file when the claim is about the suite |
| Build succeeds | The build command exits 0 | The linter or type checker passing |
| Bug is fixed | The original reproduction now behaves correctly | The code changed, or a related test passes |
| Regression test works | It failed before the fix and passes after it | It passes once |
| Requirement is met | Each acceptance criterion checked one by one | The tests passing |
| A subagent finished | The diff or files show the change, and the checks pass when you run them | The subagent's report |
| Pushed or merged | Git or the hosting service shows it | The command was sent |

## Excuses to catch

| If you are about to think... | Do this instead |
|---|---|
| "It should work now." | Run the check. |
| "It passed a few minutes ago." | If anything changed since, run it again. If nothing did and it ran in this session, quote that run. |
| "The change is too small to break anything." | Run the check; small changes break builds too. |
| "The linter is clean, so it builds." | Run the build. |
| "The subagent said it passed." | Look at the diff and run the check yourself. |
| "Running the full suite takes too long." | Run it, with independent parts at the same time where that is safe. If you still cannot run it all, say exactly which part you ran and which you did not. |

Words such as "should", "probably", "looks good", or "done!" before any check has run are a sign to stop and run it.

## Example

Unverified:

```text
Fixed the discount bug in cart.py. Everything should pass now. Ready for the PR.
```

Verified:

```text
Claim: the discount bug is fixed and the cart tests pass.
Ran: python -m unittest test_cart -v (after the last edit)
Result: 4 run, 1 failed. test_discount_never_negative: expected 0, got -5.
So it is not done: a discount over 100% still gives a negative total.
Next: clamp the total at 0 and rerun. Not run yet: the checkout end-to-end tests, which need the staging database.
```

## Output

In your reply, PR description, or ticket:

- The claim, and the exact command or check that supports it.
- The result as it came out: exit code, and counts of passed, failed, and skipped.
- Checks not run, with the reason.
- If the evidence does not support the claim, the actual state and what is left.

## Done when

- Every claim of done, fixed, or passing names a check that was run after the last change.
- The reported result matches the actual output, including failures and skips.
- A subagent's or tool's report of success was confirmed against the diff and a check you ran.
- Checks that were not run are listed with the reason.

## Boundaries

- Do not claim a check passed if it was not run, or if its result is unknown; say "not run".
- Do not weaken, skip, or delete a test or check to make it pass.
- Do not run checks that change shared systems, such as deploys or migrations against shared databases, without approval.
- Do not paste secrets or personal data from logs or output into reports.
