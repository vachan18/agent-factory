# Implementation plan

> Feature: [name]  
> Specification or issue: [link, and REQ / AC IDs]  
> Agent execution plan: [link to `agent-execution.md` for tool and approval limits, or N/A]  
> Owner: [person who approves this plan]  
> Status: Draft | Approved | In progress | Done  
> Branch or worktree: [name]

<!-- Save each plan as docs/plans/YYYY-MM-DD-<feature>.md. One plan per feature or change. -->

**For whoever runs this plan:** work the tasks in order and tick each step when its result is checked. After each task, add a row to the progress log in section 6. When you resume after a break, a compaction or a handoff, read the progress log first. If a step cannot be done as written, stop that task and record the deviation in section 7. Do not quietly change the plan.

## 1. Goal and approach

- Outcome, in one sentence:
- Approach, and why it was chosen. Alternatives belong in the specification or an ADR:
- Out of scope:

## 2. Fixed decisions

Decisions already made that the person running the plan must not change. Everything not listed here is left to their judgment and the project's conventions.

| Decision | Value | Source (spec ID, ADR, issue) |
|---|---|---|
| [such as: endpoint path] | [such as: `POST /v1/resumes`] | [DES-001] |

## 3. File map

Every file the plan creates or changes, and what it is responsible for. Decide the structure here, before writing tasks.

| File | Create / modify / test | Responsibility |
|---|---|---|
| [path] | | |

## 4. Tasks

A task is the smallest change with its own test cycle that a reviewer could accept or reject on its own. Fold setup, configuration and documentation into the task that needs them.

### Task 1: [name]

- Covers: [AC-001, AC-002]
- Depends on: [none, or Task N]
- Files: create [path]; modify [path]; test [path]
- Interface: [exact names and signatures this task adds or changes]

Steps:

- [ ] Write the failing test: [test name, and what it asserts]
- [ ] Run `[test command]`. Expect it to fail because [reason].
- [ ] Implement: [the smallest change that makes the test pass]
- [ ] Run `[test command]`. Expect it to pass.
- [ ] Run `[tests for the area this task touches, and the linter]`. Expect them to pass. Run the full suite here only if the task could break code outside that area; otherwise it runs once, in section 5.
- [ ] Commit: `[commit message]`

Done when: [observable result, such as "uploading a 6 MB file returns 413 and the test proves it"]

### Task 2: [name]

[Same structure. Copy the block above for each task.]

## 5. Final checks

Run after the last task, against the whole change.

| Check | Command or evidence | Result |
|---|---|---|
| Every acceptance criterion in section 4 is met | [AC-001: test name ...] | Pass / Fail / Not run |
| Full test suite | `[command]` | |
| Linter, type checker, build | `[command]` | |
| Diff matches the file map; nothing outside it changed | `git diff --stat [base]` | |

## 6. Progress log

| Date | Task | State (done, blocked, changed) | Evidence (commit, command and result) | Notes |
|---|---|---|---|---|
| | | | | |

## 7. Open questions and deviations

| Question or deviation | Decision | Decided by | Date |
|---|---|---|---|
| | | | |
