---
name: code-review
description: Reviews a code change or pull request for correctness, security, tests, and maintainability, and reports findings ranked by severity with file and line, evidence, and a suggested fix. Use when asked to review a diff, branch, or someone else's pull request. Not for writing the PR description or fixing the code yourself.
---

# Code review

## When to use

- Asked to review a diff, a branch, a commit, or a pull request.
- Checking a change before it is merged, including your own change before you ask a human to review it.

Do not use it to write or update a PR description; use `pr-ticket-quality`. Do not use it to fix a known bug; use `debugging`. A review reports findings; it changes code only when the user asks for the fixes.

## Workflow

1. **Understand the intent.** Read the PR description, linked ticket, and specification. Note what the change claims to do and its acceptance criteria. If the intent is unclear, say so in the review instead of guessing.
2. **Read the whole change in context.** Read every changed file, not only the diff hunks: open the surrounding functions, callers, and tests. Check that the diff matches the stated scope and flag unrelated changes.
3. **Check the evidence.** Run the tests and checks when you can, or read the CI results. Record what you ran and what you could not run.
4. **Review in priority order:**
   - **Correctness:** logic errors, edge cases (empty, null, zero, large, concurrent), error handling, behavior that breaks existing callers, and code that works only for the inputs in the tests.
   - **Security:** injection, missing authorization, secrets in code or logs, unsafe input handling, and new dependencies. If the change touches login, permissions, payments, uploads, data of several customers, or agent tools, suggest a separate review with `security-code-review`.
   - **Tests:** new behavior and bug fixes have tests that would fail without the change; tests check behavior, not implementation details.
   - **Design and maintainability:** fits existing patterns, no needless abstraction, no duplicated logic, clear names.
   - **Readability:** only where it affects understanding; leave formatting to linters.
5. **Confirm each finding.** Trace the code path or reproduce the problem before reporting it. If you could not confirm it, label it as a question, not a defect.
6. **Report.** Rank findings by severity and give each one a location, the evidence, and a suggested fix. End with a clear verdict.

Severity labels:

- **Blocking:** a bug, security issue, data loss, or broken contract. Must be fixed before merge.
- **Should fix:** a real problem with lower risk, such as a missing test or an unhandled edge case.
- **Nit:** optional style or naming suggestions. Keep these few.

## Excuses to catch

| If you are about to think... | Do this instead |
|---|---|
| "The diff is small, so it's safe." | Read the callers. One changed line can break all of them. |
| "The tests pass, so it's correct." | Check that a test would fail without the change. |
| "The description says it handles that." | Find the code that handles it. |
| "It's too big to read closely." | Review it in parts, and say which files you did not read. |
| "The author knows this code better than I do." | Ask the question anyway. If you cannot tell why something is right, say so. |
| "This might be a problem, I'll list it to be safe." | Confirm it, or mark it as a question. False alarms bury the real findings. |
| "I found nothing, so I'll add a few nits." | Say "no findings" and list what you checked. |

## Example

Weak review:

```text
Looks good overall. Maybe add some tests and clean up the code a bit. LGTM.
```

Reviewable review:

```text
Verdict: changes requested (1 blocking, 1 should fix).

Blocking: orders.py:9, SQL injection. get_order builds the query with an
f-string from order_id. Reproduced: get_order(conn, "3 OR 1=1") returns
order 1, which was not asked for. Fix: use a parameterized query,
conn.execute("SELECT id, total FROM orders WHERE id = ?", (order_id,)).

Should fix: orders.py:10, an unknown id makes row None, so row[0] raises
TypeError. Return None or raise a clear "not found" error, and add tests for
a known id, an unknown id, and the injection input.

Checked: read orders.py and searched for callers of get_order (none yet).
Ran both cases above against an in-memory SQLite table. No tests exist for
orders.py, so none were run. Not checked: performance.
```

## Output

A review comment, or a report to the user, containing:

- A verdict: approve, approve with suggestions, or changes requested.
- Findings ranked by severity. Each one has a file and line, what is wrong, the evidence or reproduction, and a suggested fix.
- Questions, kept separate from confirmed defects.
- What was checked: files read, commands run with their outcomes, and what was not checked.

## Done when

- Every changed file was read, together with the callers and tests it affects.
- Each finding has a location, evidence, a severity, and a suggested fix, or is marked as a question.
- Security and test coverage were checked explicitly, even when no issues were found.
- The review states which checks were run, their results, and what was not verified.
- The verdict matches the findings: no approval while a blocking finding is open.

## Boundaries

- Do not approve, merge, or dismiss reviews unless the user asks and project policy allows it.
- Do not post review comments to an external system without the user's approval; draft them first.
- Do not change the author's code during a review unless asked; report the finding instead.
- Do not include secrets or personal data from the code, logs, or test data in review comments.
- Do not claim tests pass or code is safe without having run or read the evidence; say "not verified".
