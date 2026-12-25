---
name: implementation-planning
description: Turns an approved specification or issue into a step-by-step implementation plan of small, test-first tasks with exact files, interfaces, commands, and a progress log. Use before writing code for a change that spans several files or steps, or before handing the build to another agent. Not for designing the system, setting agent permissions, or a small edit you can make and check directly.
---

# Implementation planning

Write the plan for someone who has not seen this codebase or the specification, such as a fresh agent or a new teammate. They can write good code once they know what you decided. What they cannot guess is which files, which names and signatures, which values from the specification, and which test proves each task. Put those in the plan.

## When to use

- A specification or issue is approved and the change spans several files, steps, or commits.
- Before handing the build to a subagent, another agent, or a person.
- When work will span sessions and needs to survive a break, a compaction, or a handoff.

Do not use it to make design decisions; use `specification-design`, and `requirements-discovery` if the need is unclear. For which tools and approvals an agent may use, use `harness-engineering`. Skip it for a small edit you can make and check directly.

## Workflow

1. **Check the inputs.** Confirm there is an approved specification or issue with acceptance criteria. If there is none, or it leaves a design choice open, stop and say so. Do not decide it inside the plan.
2. **Read the code.** Find the files to change, the patterns they follow, and the exact commands that run the tests, linter, and build.
3. **Map the files first.** List every file to create or change and what it is responsible for. Follow the project's structure; prefer small files with one job.
4. **Cut tasks.** A task is the smallest change with its own test cycle that a reviewer could accept or reject on its own. Fold setup and documentation into the task that needs them. Order tasks by dependency, and mark which ones are independent.
5. **Write each task.** Give the acceptance criteria it covers, the files, the exact names and signatures, the test to write first, the command to run with the result to expect, and the commit.
6. **Record the fixed decisions.** List the values from the specification that must not change, such as paths, limits, and error codes. Leave everything else to the person running the plan.
7. **Check the plan.** Every acceptance criterion maps to a task. No step says "TBD", "add error handling", or "same as Task 2" without spelling it out. Every command exists in this project.
8. **Get approval, then save it.** Use `docs/plans/YYYY-MM-DD-<feature>.md` unless the project says otherwise. Ask the owner to approve it before anyone starts.

While the plan runs, tick each step when its result is checked, add a progress-log row after each task, and record any deviation instead of quietly changing the plan. When you resume, read the progress log first.

## Plan mode in Claude Code

Plan mode usually blocks file edits until the user approves the plan. Use it when the `EnterPlanMode` tool is available, including as a tool you must load first:

1. After step 1, call `EnterPlanMode`, unless you are already in plan mode. Claude Code may ask the user first; in auto mode it can switch without asking, so tell the user you are switching. If they decline, continue with the normal workflow.
2. Do steps 2 to 7 in plan mode and write the plan to the file that plan mode names.
3. Ask for approval with `ExitPlanMode`. That is the approval in step 8; do not ask twice.
4. Once approved, copy the plan to its place in step 8 before you write any code. Plan mode keeps its own file outside the project.

In an agent without that tool, such as GitHub Copilot, skip this section.

## Example

Weak plan:

```text
1. Add resume upload endpoint.
2. Add validation and error handling.
3. Write tests.
```

Plan someone else can run:

```text
Task 2: Reject files over 5 MB (covers AC-003)
Files: modify src/uploads/handler.py; test tests/uploads/test_handler.py
Interface: MAX_UPLOAD_BYTES = 5 * 1024 * 1024 in src/uploads/limits.py (fixed, DES-004)
- [ ] Write test_rejects_file_over_limit: a 5 MB + 1 byte upload returns 413
- [ ] Run pytest tests/uploads/test_handler.py -k over_limit; expect FAIL (returns 201)
- [ ] Check the size before reading the body; return 413 with error code UPLOAD_TOO_LARGE
- [ ] Run the same test; expect PASS. Run pytest tests/uploads and ruff check .; expect PASS
- [ ] Commit: "Reject resume uploads over 5 MB"
Done when: an oversize upload returns 413 and nothing is stored.
```

## Output

Use `templates/implementation-plan.md` when it is available in the current project or Agent Factory checkout. Do not assume the template is installed alongside this skill.

If the template is unavailable, produce a plan with:

- A header naming the feature, the specification or issue, the owner, and the status.
- The goal, the approach, and what is out of scope.
- Fixed decisions, with their source.
- A file map.
- Tasks with the acceptance criteria covered, files, interfaces, test-first steps with commands and expected results, and a commit.
- Final checks for the whole change, a progress log, and a table of open questions and deviations.

## Done when

- Every acceptance criterion is covered by at least one task.
- Every task names its files, the test that proves it, and the command to run with the expected result.
- No step depends on a decision the plan does not record or on a command the project does not have.
- The plan is saved and its owner has approved it before work starts.

## Boundaries

- Do not invent requirements or design decisions to fill gaps; list them as open questions.
- A plan is not approval to run destructive or externally visible commands. Those still need the approvals in the project's rules and `agent-execution.md`.
- Do not plan to weaken, skip, or delete tests to make a task pass.
