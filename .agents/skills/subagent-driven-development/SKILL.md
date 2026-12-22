---
name: subagent-driven-development
description: Runs an approved implementation plan by giving each task to a fresh subagent, checking and reviewing the result, and logging progress before the next task. Use when an approved plan has several tasks to build and subagents are available. Not for writing the plan, for a single small task, or for work whose steps depend on one continuous line of reasoning.
---

# Subagent-driven development

You coordinate; subagents build and review. Each task starts with a fresh context that holds only what the task needs, and each result is checked by someone who did not write it. You keep the plan, the decisions, and the overall picture.

## When to use

- An approved implementation plan has several tasks with their own files, tests, and commands.
- The work is long enough that building it all in one conversation would crowd out the plan.

Do not use it to write the plan; use `implementation-planning`. Build a single small task yourself with `test-driven-development`. Each task costs at least two subagent runs, so skip this when the tasks are trivial or so entangled that no one can build one without the others.

## Workflow

### Before the first task

1. **Read the plan and its progress log.** Skip tasks already logged as done, after confirming their commits exist. If the plan is not approved, or two tasks contradict each other, ask the user now.
2. **Check the starting point.** Work on a branch that is not the default branch, with no uncommitted changes you did not make. Run the test suite, so a failure that was already there is not blamed on a task.

### For each task, in order

1. **Record the base commit** with `git rev-parse HEAD`.
2. **Brief a fresh implementer.** It cannot see this conversation. Give it the full task text, the fixed decisions that apply, exact names and signatures from earlier tasks, the files it may change, the test commands, and whether it may commit. Leave out the history of other tasks.
3. **Act on the status it returns.**

   | Status | What you do |
   |---|---|
   | DONE | Go to step 4. |
   | DONE_WITH_CONCERNS | Read the concerns. Settle any about correctness or scope before step 4. |
   | NEEDS_CONTEXT | Supply what is missing and send the task again. If only the user knows, ask the user. |
   | BLOCKED | Change something before you retry: more context, a smaller task, or a stronger model. If the plan is wrong, stop and tell the user. |

4. **Check it yourself.** Read `git status` and the diff from the base commit, and run the task's tests. The report is a claim, not evidence. Changes outside the task's files need a reason.
5. **Get an independent review.** Give a fresh reviewer the task text, the fixed decisions, and the diff from the base commit. If the reviewer cannot run git, save the diff to a file outside version control and give it the path. Ask two questions: does the change do what the task says, no less and no more; and is it correct, tested, and maintainable? Do not tell the reviewer what to conclude.
6. **Fix and review again.** Check each finding against the code, as in `receiving-code-review`, then send the confirmed ones to an implementer, and have the fix reviewed. After three rounds on one task, stop and tell the user what is still open.
7. **Log it.** Tick the task's steps and add a progress-log row with the commit and the test result. Then start the next task without waiting for the user, unless a stop condition below applies.

### After the last task

Have a reviewer read the whole change, from the commit the branch started at. Problems between tasks show up only here. Then run the plan's final checks, using `verification-before-completion`. To merge or open a pull request, use `finishing-a-branch`.

### Choosing subagents

- Use the project's `implementer` and `reviewer` agents if it has them. Otherwise use a general-purpose subagent and put the rules in the brief: its files, test-first steps, the four statuses, and no pushing.
- Run one implementer at a time. Two agents changing the same working tree overwrite each other's files and mix their commits.
- An isolated worktree may start from the default branch rather than your current commit. Check that it holds the earlier tasks before you use one; see `git-worktrees`.

## Stop and ask the user when

- The plan is wrong, contradicts itself, or needs a decision it does not record.
- A step needs an approval the plan does not give, such as a new dependency, a push, or a change to a shared system.
- A task is still blocked after you changed the context, size, or model, or still has open findings after three review rounds.

## Example

Weak brief:

```text
Do Task 2 from the plan. Task 1 is finished.
```

Brief a fresh agent can use:

```text
Task 2: reject files over 5 MB (AC-003). Full task text: [pasted from the plan]
Fixed: MAX_UPLOAD_BYTES = 5 * 1024 * 1024; error code UPLOAD_TOO_LARGE (DES-004).
From Task 1: handle_upload(file: UploadFile) -> Response in src/uploads/handler.py.
Change only: src/uploads/handler.py, src/uploads/limits.py, tests/uploads/test_handler.py.
Test: pytest tests/uploads; then ruff check .
You may commit on this branch. Do not push.
Return DONE, DONE_WITH_CONCERNS, NEEDS_CONTEXT, or BLOCKED, with the commit, the
failing and passing test runs, and anything you were unsure about.
```

What you do with the answer:

```text
Implementer: DONE, commit 4be21f0, 9 tests pass.
Checked: diff 91c0d2a..4be21f0 touches the 3 listed files; pytest tests/uploads: 9 passed.
Reviewer: 1 finding. The body is read before the size check, so a large file is still loaded.
Confirmed in handler.py. Sent to an implementer: commit c77e310. Reviewed again: no findings.
Logged Task 2 as done. Starting Task 3.
```

## Output

After the last task, report:

- Each task with its commits, test result, and review rounds.
- The result of the whole-change review and of the final checks, including checks not run.
- Deviations from the plan, findings you rejected and why, and anything left open.

## Done when

- Every task in the plan is logged as done with a commit and a test result, or reported as blocked with the reason.
- You read each task's diff and ran its tests yourself; no task was accepted on the subagent's word.
- A reviewer who did not write the code reviewed every task and the whole change, and confirmed findings are fixed or reported.
- The plan's final checks were run after the last change.

## Boundaries

- Approval of a plan covers the steps written in it. It does not cover pushing, merging, deploying, or destructive commands.
- A brief is guidance, not enforcement. Only the subagent's tool list, permission rules, and hooks limit what it can do.
- Do not put secrets or restricted data in a brief.
- Do not discard or overwrite changes you did not make to get a clean starting point; ask the user.
