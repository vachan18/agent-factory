# Implementation plan: remember which code was reviewed, then test everything

> Feature: a later security review re-reads only what changed (gap 8 of the Cloudflare comparison)
> Source: the comparison with [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill) and the owner's request on 2026-12-25. There is no separate specification, so **approving this plan also approves the decisions in section 2**
> Owner: Vachan. Status: Approved on 2026-12-25. Branch: `feat/review-coverage`
> Free: no API key, no paid model run

## 1. Context

`security-code-review` starts from zero each time. On a large project that is slow, uses up the plan's limits, and nobody can say which parts were never read. Cloudflare keeps the content ID of each reviewed file, and next time reads only what changed.

**Outcome:** a second project review starts with a list: changed since the last review, never reviewed, had a finding, unchanged. The agent reads the first three and says what it skipped.

**Approach:** one small script, `scripts/review_coverage.py`, with two commands. It uses the content IDs that Git already has. The skill runs it before and after a project review.

**Then:** a full test of everything from #131, #132 and this change, and a separate pull request with the fixes (section 5).

**Also included, because it is small:** the rest of gap 6, looking at past security fixes (task 3). You asked for gap 8 only, so say so if you want it left out.

**Out of scope:** an AI review in CI, API keys, the audit with 120 to 150 agents, and recording the review of a single change (section 2).

## 2. Decisions to approve

| Decision | Value |
|---|---|
| Commands | `review_coverage.py status <project>` lists what to read. `review_coverage.py record <project> --findings security-report/findings.json` remembers what was read |
| **Where it is kept** | `security-report/reviewed.json`, which Git ignores. **It stays private:** it shows which code nobody has checked and which files had a finding. On another computer, or if it is deleted, the next review simply reads everything |
| What it holds | For each file: Git's content ID, the commit, the date, and whether a finding touched it. No title or detail of a finding |
| What counts as read | Only what `read` in `findings.json` names, at the `commit` it names. A folder means every file in it. An unknown name, or `.` for the whole project, is refused with a warning; the rest still counts |
| Uncommitted files | Not recorded, with a warning: the commit does not hold what the agent read |
| **A file on the path of a finding** | Always on the list to read again, until a review of it reports nothing. Otherwise an unchanged file with an open problem would be skipped, and `vulnerabilities.py fixed` could close it too easily |
| Changed, new, renamed | Read again. Deleted files are named too, because a check can disappear with them |
| **Threat model changed** | Everything is to be read again, as in Cloudflare's skill. This is any file named `security-threat-model.md` |
| Only project reviews are recorded | A review of a change judges only the changed lines, so it must not mark whole files as reviewed |
| Unchanged code that a change affects | The skill has the agent also read the code that uses a changed file, above all when a shared check changed. The script does not work this out |
| Complete review | Recommended before a release, and when someone asks for one. `status` shows the oldest review date |
| Binary files | Left out. `status` says how many |
| Damaged record | Stops with exit code 2 and says to delete it. Never read in part |
| Does it block? | No. Exit code 0, or 2 when something could not be read |

**Limits that the guide will state**

- The script knows what the agent *says* it read, not whether it read it well.
- An unchanged file can become unsafe when another file changes. Cloudflare measured a related case: 3% of fixed findings stayed in the report, because the fix was in a file elsewhere. That is why a complete review is still needed.
- "Reviewed" never means "secure".

## 3. File map

| File | Change |
|---|---|
| `scripts/review_coverage.py` | Create, about 150 lines. Reuses `git`, `load` and `CannotTest` from `security_scan.py`, and `screen` from `security_findings.py` |
| `tests/test_review_coverage.py` | Create |
| `.agents/skills/security-code-review/recording.md` | New section "Remember what was read", with both commands |
| `.agents/skills/security-code-review/SKILL.md` | Project mode: run `status` first, then record; report what was skipped. Past security fixes. Stays under 10,000 bytes (9,346 now), so the detail goes into `recording.md` |
| `tests/test_security_code_review.py` | The guide's commands exist in the script |
| `security/README.md`, `security/scanners/README.md`, `docs/GETTING-STARTED.md`, `docs/COMPATIBILITY-TESTS.md`, `CHANGELOG.md` | Explain it |

## 4. Tasks for the gap 8 pull request

**Start:** only after #132 is merged, because this changes the same files. `git checkout main`, `git pull --ff-only`, create the branch, copy this plan to `docs/plans/2026-12-25-review-coverage.md`. Leave the two `.mp4` files alone.

### Task 1: The script

- Interface: `files_of(project, commit) -> dict[str, str]` (path to content ID, from `git ls-tree -r -z`), `record(project, findings)`, `status(project)`, `main(arguments) -> int`
- [ ] Write failing tests, each with a small real Git repository:
  - with no record, everything is "never reviewed", grouped by folder with counts
  - after `record`, unchanged files are current; a changed, new or renamed one is to be read, and a deleted one is named
  - a changed but uncommitted file is to be read, and is not recorded
  - `read` with a folder covers its files only; an unknown name and `.` are refused, and the rest is recorded
  - an unchanged file on a finding's path stays on the list, and leaves it after a review without that finding
  - a second `record` of one folder keeps what is known of the others
  - a changed, new or deleted threat model puts everything on the list
  - an unknown commit, broken JSON and a damaged record give exit code 2, and the old record is unchanged
  - names with spaces, other alphabets and control characters; a project in a subfolder of a repository
  - the record is ignored by Git, and `security_scan.py` leaves it alone
- [ ] Run `python -m unittest tests.test_review_coverage`. Expect failure: no script
- [ ] Implement, run again, expect pass
- [ ] Commit: `Remember which code a security review has read`

### Task 2: The skill uses it (after task 1)

- [ ] Write a failing test: `recording.md` names both commands, and the script accepts them and the guide's own example
- [ ] Update `recording.md` and `SKILL.md`. The report must say "Not read this time: unchanged since the review of <date>". Without an Agent Factory checkout the skill works as today
- [ ] Run `tests.test_security_code_review` and `python scripts/validate.py`. Expect pass
- [ ] Commit: `Have a project review read only what changed`

### Task 3: Past security fixes (the rest of gap 6)

- [ ] In a project review, find earlier security fixes with `git log` and in `SECURITY-CHANGELOG.md`, and check two things: is each fix still there, and does the same mistake exist elsewhere? Guidance only, so the validator checks its structure
- [ ] Commit: `Look at past security fixes in a project review`

### Task 4: Guides and pull request

- [ ] Update the documents in section 3, with the limits from section 2. Changelog under "Unreleased". Leave `VERSION` alone
- [ ] **Trial on the small shop project:** review everything, record, change one file, run `status`, and have a fresh agent review only that list. Pass: it finds a mistake planted in the changed file and names what it skipped
- [ ] Final checks on the last commit: all test files (six at a time, about 4 minutes), `validate.py`, `ruff check .`, `mypy`, `git diff --check`
- [ ] `verification-before-completion`, `pr-ticket-quality`, push, open the pull request assigned to the owner, and watch its checks until they pass

## 5. Full test of everything, and a pull request with the fixes

Starts once the gap 8 pull request is open and its checks have passed. It covers #131, #132 and gap 8 together, not only each part by itself.

| What | How | Passes when |
|---|---|---|
| Every automatic test | All `tests/test_*.py`, plus `validate.py`, `ruff`, `mypy` | 0 failed, and every skipped test has a reason |
| The whole path, with the real scanners | On a fresh copy of the shop: review, second check, scan, `record`, `validate`, fix with a test, review only what changed, `fixed`, `check` | Each step does what the guide says. The validation uses a made-up name in a throwaway project |
| The skill finds real problems | One planted mistake for each of the six checklists, and safe code that looks unsafe. Two agents who are not told what is planted | Report how many were found, missed and wrongly reported. No pass mark: one run cannot prove a rate |
| Search for the same mistake | One mistake planted in three places, for `debugging` and `security-verification`. **Never tried with an agent so far** | All three places are listed |
| Hostile input | Wrong, huge and misleading `findings.json` and `reviewed.json` files, and text in the code that tries to steer the review | Refused or reported, no crash, no secret shown |
| Copying and updating | `adopt.py`, `check_updates.py` and `update_adopted.py`, from 0.12.0 to the new version, and the plugin's files | New files arrive, and local changes are kept |
| **Files that are out of date** | Read every guide, table, count, link, command and changelog line that names these features, and run each command as written | No wrong count, old statement or command that fails |
| Old gaps | Each of the 8 gaps against the code, with a file and line as evidence | Each is done, or is listed as left out with the reason |

**When something is wrong**

- [ ] New branch from `main`, after the gap 8 pull request is merged. If it is not merged yet, a fault of gap 8 is fixed in that pull request instead
- [ ] For each bug: find the cause (`debugging`), write a test that fails, fix it, see it pass, and search for the same mistake elsewhere
- [ ] Outdated files and wrong text are fixed in the same branch. A new feature idea is listed for the owner, not built
- [ ] Run all checks again on the last commit, open the pull request, and watch its checks until they pass
- [ ] If nothing is wrong, say so and open no pull request

**Uses the plan's limits, not a paid key:** about six agents in all, for the trial and the full test. Approving this plan approves them.

**Not run:** `agent_eval.py --run` (paid), and GitHub Copilot.

**Merging stays with the owner,** for both pull requests. The permission to merge #132 covers only #132.

## 6. Progress log

| Date | Task | State | Evidence | Notes |
|---|---|---|---|---|
| 2026-12-25 | 1 | Done | 16 tests, seen to fail first | Written while #132 was still being checked, as new files |
| 2026-12-25 | 2 and 3 | Done | Guide test, seen to fail first; `validate.py` | |
| 2026-12-25 | 4, trial | Done | `docs/COMPATIBILITY-TESTS.md`, "Security code review results" | Two agents |
| 2026-12-25 | 4, pull request | Done | #133 | Three faults of the new script, found by section 5, were fixed there |
| 2026-12-25 | 5 | Done | `docs/COMPATIBILITY-TESTS.md`, "Security code review results" | Four agents. One more fault and some unclear sentences, fixed in a pull request of their own |

The eight gaps of the comparison, checked against the code:

| Gap | State | Where |
|---|---|---|
| 1. A review by reading the code | Done | `security-code-review/SKILL.md` |
| 2. Checklists | Done, six short ones | `security-code-review/checklists/` |
| 3. A place for what an agent finds | Done | `add_findings` in `security_scan.py`, source `review` in `security_register.py` |
| 4. An independent second check | Done | `security-code-review/second-check.md` |
| 5. A threat model for any application, which the review reads | Done | `templates/security-threat-model.md`, step 2 of the skill |
| 6. The same mistake elsewhere, also from earlier fixes | Done | Step 8 of `debugging`, step 5 of `security-verification`, steps 1 and 7 of `security-code-review` |
| 7. Memory, exact approval and sessions of AI features | Done | `checklists/ai-and-agents.md`, `THR-012` and `THR-013` |
| 8. Which code was reviewed | Done | `review_coverage.py` |
| An AI review in CI, and an audit with 120 to 150 agents | Left out on purpose | A paid key, and the size |

## 7. Open questions and deviations

| Question or deviation | Decision | Decided by | Date |
|---|---|---|---|
| A record that is in Git, or is a link, is refused | Added: someone who can change the project could otherwise write that everything was reviewed | Agent, for the owner to check in the pull request | 2026-12-25 |
| The branch was made before #132 was merged | It started at the last commit of #132, which has the same files as `main` after the merge. The pull request is opened after the merge | Agent | 2026-12-25 |
| The full test started before the checks of #133 had finished | So that faults of the new script could be fixed in #133 | Agent | 2026-12-25 |
