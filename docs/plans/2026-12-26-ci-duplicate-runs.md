# Implementation plan: run the test suite once for each commit in a pull request

> Source: [issue #145](https://github.com/vachan18/agent-factory/issues/145). Owner: Vachan. Status: Approved on 2026-12-26
> Branch: `fix/ci-duplicate-runs`, from an updated `origin/main`
> Free: no API key, no paid model run

## 1. Context

`validate.yml` has `push:` without a branch filter, so a commit in a pull request starts all 7 jobs twice: once for the push and once for the pull request.

**The issue is correct, and its fix is the right one.** Checked on 2026-12-26 in the last 400 runs (since 2026-12-21):

| Claim | Result |
|---|---|
| Each commit in a pull request is tested twice | True. 145 commits had both runs. The extra push runs lasted 1,338 minutes in total |
| The other heavy workflows already limit `push` to `main` | True: `security-scan`, `boundary-check`, `agent-security` |
| The push run never found a real problem alone | True. 4 of 145 pairs differ, the same 4 as in the issue: 2 cancelled, 2 where only the pull request run failed |
| The required checks still report | Expected. All 11 are job names without an event, and all their workflows run on `pull_request`, which has no branch or path filter. Task 2 proves it |
| **Tags (not in the issue)** | `push:` also matches tags, so each release is tested twice too. The fix stops the tag run. Nothing is lost: all 10 tags in these runs, v0.6.0 to v0.12.0, point to a commit that had already passed on `main` |
| **Merge conflicts (not in the issue)** | GitHub starts no `pull_request` run while a pull request has a conflict. It is tested once the conflict is solved. It could not be merged before that anyway |

## 2. Decisions to approve

| Decision | Value |
|---|---|
| The fix | `branches: [main]` under `push:`. Nothing else in the workflow changes |
| Cost to accept (from the issue) | A branch without a pull request is no longer tested on push. Open a draft pull request, or start the workflow by hand |
| **Small addition to the issue's scope** | One sentence in `CONTRIBUTING.md` that says this. Otherwise a contributor waits for a run that never starts |
| No new unit test | It would only repeat the YAML. The real runs on GitHub are the proof |
| Pushing | I push the branch, open the pull request, and push one temporary branch that I delete afterwards. **You merge** |

**Do not change:** `secret-scan.yml` (it takes seconds, and finds secrets on branches without a pull request), the test matrix, the job names, the branch protection.

## 3. Files

| File | Change |
|---|---|
| `.github/workflows/validate.yml` | One line added |
| `CONTRIBUTING.md` | One sentence under "Run the checks" |
| `docs/plans/2026-12-26-ci-duplicate-runs.md` | New: this plan, as for earlier issues |

No changelog line: users of Agent Factory notice nothing.

## 4. Tasks

Work in a git worktree in the scratchpad. Your checkout, on `fix/guard-wildcard-hooks` with an untracked video, stays as it is. The example guard is not active in this repository, so I can edit the workflow.

### Task 1: Make the change

- [ ] `git fetch origin`, then add a worktree for `fix/ci-duplicate-runs` from `origin/main`
- [ ] Edit `validate.yml`:
  ```diff
   on:
     push:
  +    branches: [main]
     pull_request:
     workflow_dispatch:
  ```
- [ ] In `CONTRIBUTING.md`, after "CI runs the same checks on Linux, Windows and macOS.", add: "It runs them on pull requests, not on a branch without one: open a draft pull request, or start the workflow by hand."
- [ ] Run at the same time: `python scripts/validate.py`, and `python -m unittest` on all test modules, split into a few groups. Expect PASS. `ruff` and `mypy` run in CI; no Python file changes
- [ ] Commit these two files: "Run the test suite once for each commit in a pull request"

### Task 2: Prove it on the pull request (criteria 1 and 2)

- [ ] Push, and open the pull request with every section of the template, `Closes #145`, assigned to you
- [ ] Add this plan as a second commit and push it. This is the exact case in criterion 1: a push to a branch **with an open pull request**
- [ ] `gh run list --workflow validate.yml --commit <second sha> --json event,status`. Expect exactly one run, with the event `pull_request`
- [ ] Cancel the run of the first commit, which is no longer needed
- [ ] When CI ends (about 25 minutes), `gh pr checks <n> --required`. Expect 11 passed and none pending, and `mergeStateStatus` `CLEAN`. If it is `BEHIND`, update the branch and wait again

### Task 3: Prove the manual start (criterion 4)

Use a temporary branch with its own commit. A cancelled run on the pull request's own commit could leave a required check there as cancelled, and block the merge.

- [ ] From the fix branch, make `test/ci-manual-start` with one empty commit, and push it. Expect a run of "Secret scan" and **none** of "Validate Agent Factory"
- [ ] `gh workflow run validate.yml --ref test/ci-manual-start`. Expect one run with the event `workflow_dispatch` whose jobs start
- [ ] Cancel that run and delete the temporary branch

This can run while task 2 waits for CI.

### Task 4: After you merge (criterion 3)

- [ ] `gh run list --workflow validate.yml --branch main --limit 1`. Expect a run with the event `push` for the merge commit, and that it passes
- [ ] Comment on #145 with the result of each criterion, and remove the worktree

## 5. Criteria and proof

| Criterion in the issue | Proof |
|---|---|
| One run, with the event `pull_request` | Task 2, third step |
| All required checks report, and it can be merged | Task 2, last step |
| A merge to `main` starts a `push` run | Task 4. Only possible after the merge |
| Can be started by hand on a branch | Task 3 |

## 6. Effects and limits

- **Open pull requests #152 and #153** keep running twice until they contain the new `main`. Branch protection already asks for that update before a merge.
- **To undo:** revert the one line. No setting changes.
- **Not included,** as in the issue: cancelling older runs of the same pull request, faster Windows tests, a smaller matrix.
