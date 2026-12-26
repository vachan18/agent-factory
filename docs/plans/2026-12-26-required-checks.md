# Implementation plan: require the security checks and macOS tests on `main`

> Source: [issue #142](https://github.com/vachan18/agent-factory/issues/142). Owner: Vachan. Status: Approved on 2026-12-26
> Branch: `docs/required-checks-plan`, from an updated `main`
> Free: no API key, no paid model run

## 1. Context

`main` requires 5 checks, but six more run on every pull request without being required. With 0 approvals required, a pull request can merge while a security check or macOS test fails.

**The issue is correct, and its fix is the right one.** Checked on 2026-12-26:

| Claim | Result |
|---|---|
| Only 5 checks are required | True. `strict` is on, administrators are included, and there are no rulesets |
| The other six run on every pull request | True. Their workflows have no path filter, no job condition and no secrets. Each reported on the pull requests checked (macOS since #136, when it was added) |
| Leave out `planted-app` and `upload-sarif` | True. The first has a path filter. The second is skipped for forks and Dependabot |
| Waiting time does not grow | True. Slowest of the six: about 9 minutes. `validate (windows-latest, 3.12)`, already required: up to 25 |
| Risk of random failures (not in the issue) | Low. In the last 100 runs or fewer of each workflow, every job that failed and then passed on a rerun was a Windows one, already required. macOS has little history so far |

The cause is a repository setting, so **no workflow, script or test changes**.

**Improvements to the issue's steps:**

- **Prove it before and after.** The test pull requests are opened first. The same failing pull request must go from "can be merged" to "blocked" when the setting changes. That proves the setting is the reason.
- **Use the API, not the settings page.** One request sets all 11 names with their source, so a typing mistake cannot leave a check pending forever.

## 2. Decisions to approve

| Decision | Value |
|---|---|
| **Change the live settings** | I run the request in task 2 with your `gh` login, which has admin rights |
| **Open two public pull requests** | One fails on purpose and is closed. One adds only this plan |
| Which check fails in the test | `boundary-check`: no unit test reads its workflow, so the other 10 checks stay green |
| Who merges the plan's pull request | You. I do not merge anything |

**Fixed values** (from the issue): `strict: true`; `app_id: 15368` (GitHub Actions); these 11 names:

`validate (ubuntu-latest, 3.10)`, `validate (ubuntu-latest, 3.12)`, `validate (windows-latest, 3.10)`, `validate (windows-latest, 3.12)`, `lint`, **new:** `validate (macos-latest, 3.10)`, `validate (macos-latest, 3.12)`, `gitleaks`, `security-scan`, `boundary-check`, `agent-security`

## 3. Files

| File | Change |
|---|---|
| `docs/plans/2026-12-26-required-checks.md` | New: this plan, as for earlier issues |
| `.github/workflows/boundary-check.yml` | Only on the temporary branch, never merged |

No changelog line: users of Agent Factory notice nothing.

## 4. Tasks

Work in two git worktrees in the scratchpad, from an updated `origin/main`. Your checkout, on `fix/guard-piped-delete` with an untracked video, stays as it is.

### Task 1: Open both pull requests and record the state before

- [ ] `git fetch origin`, then add worktrees for `test/required-check-fail` and `docs/required-checks-plan`
- [ ] On the test branch, add this as the first step in `boundary-check.yml`:
  ```yaml
      - name: Fail on purpose (test of issue 142)
        run: exit 1
  ```
- [ ] On the docs branch, add this plan. Run `python scripts/validate.py` in both worktrees; expect PASS
- [ ] Commit, push and open both, assigned to you, not as drafts. Title of the first: "TEMPORARY TEST, do not merge: a failed boundary check must block". Fill in the template for both
- [ ] Wait about 25 minutes for CI. Expect only `boundary-check` to fail on the test one, and all to pass on the docs one
- [ ] `gh pr view <n> --json mergeable,mergeStateStatus`. Expect `UNSTABLE` for the test one (**can be merged: this is the bug**) and `CLEAN` for the docs one

### Task 2: Change the setting (criteria 1 and 2)

- [ ] Save `gh api repos/vachan18/agent-factory/branches/main/protection` to `before.json` in the scratchpad. **Stop if it no longer has exactly the 5 checks**, because the request replaces the whole list
- [ ] Write `checks.json`: `{"strict": true, "checks": [{"context": "<name>", "app_id": 15368}, ...]}` with the 11 names
- [ ] `gh api -X PATCH repos/vachan18/agent-factory/branches/main/protection/required_status_checks --input checks.json`
- [ ] Read the protection again and compare it with `before.json`. Expect 11 checks, each with `app_id` 15368, `strict` and `enforce_admins` still `true`, and **no other difference**

### Task 3: Prove it (criteria 3 and 4)

- [ ] Test pull request: expect `BLOCKED`, with `boundary-check` the only failed check in `gh pr checks <n> --required`. I do not try a real merge: if the setting were wrong, it would succeed
- [ ] Docs pull request: expect `CLEAN`, with 11 required checks passed and none pending
- [ ] If either shows `BEHIND`, because `main` moved (such as by merging #148), update its branch and wait for CI again
- [ ] If the docs one is blocked although its checks passed, undo the change (below) and find out why

### Task 4: Clean up and report

- [ ] Close the test pull request without merging. Delete its branch, and remove both worktrees
- [ ] Comment on #142 with the result of each criterion, before and after
- [ ] Put the same evidence in the docs pull request, with `Closes #142`. You merge it

**To undo task 2:** send the same request with the 5 checks in `before.json`.

## 5. Criteria and proof

| Criterion in the issue | Proof |
|---|---|
| All 11 checks, each with `app_id` 15368 | Task 2, last step |
| `strict` and the rules for administrators unchanged | Task 2, last step |
| A failed added check blocks the merge | `UNSTABLE` in task 1, `BLOCKED` in task 3 |
| A document-only pull request can be merged, nothing pending | `CLEAN` in task 3 |

Only `boundary-check` is made to fail. The other five are shown to be on the list and to report, not to block one by one.

## 6. Effects and limits

- **Open pull request #148** already runs all 11 checks, so it needs no change. It must now pass all of them.
- **A renamed job** or a changed Python or system version in the `validate` matrix needs the same change in this list. Otherwise every pull request waits forever.
- **A failed download or a new vulnerability** in a dependency can hold up an unrelated pull request. The issue accepts this.
- **A pull request can still weaken a check** by changing its workflow. Preventing that needs required reviews, which the issue leaves out.
