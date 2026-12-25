# Implementation plan: record what an agent finds, and search for the same mistake elsewhere

> Feature: findings of `security-code-review` go into the scan report and the vulnerability register
> Source: the "Out of scope (second pull request)" part of `docs/plans/2026-12-25-security-code-review.md`. There is no separate specification, so **approving this plan also approves the decisions in section 2**
> Owner: Vachan. Status: Approved on 2026-12-25. Branch: `feat/record-agent-findings`

## 1. Context

Pull request #131 adds a skill that has an agent read the code for what scanners miss. Its findings exist only in a chat reply:

- `security_scan.py --review` takes an agent's opinion only about something a scanner already found. `add_review` refuses everything else with "no finding has this ID".
- `vulnerabilities.py record` reads only scanner findings and proven attacks, so an agent's finding gets no `AF-VULN` number and nobody can follow it until it is fixed.
- `debugging` has half a sentence about the same cause elsewhere, and `security-verification` has none. One fixed spot can leave five others open.

**Outcome:** a finding from the review is shown in `report.md`, gets a number that stays, and is closed only with a regression test and a second look. The scanners alone still decide whether a change passes.

**Approach:** the skill writes `security-report/findings.json`. A new option, `security_scan.py --findings`, checks it and adds it to the report. `vulnerabilities.py` then reads that report, as it does today.

**Out of scope:** an AI review in CI, API keys, showing agent findings in GitHub's Security tab, remembering which code was already reviewed, and changes to `pentest.py`.

## 2. Decisions to approve

| Decision | Value |
|---|---|
| **Does an agent's finding block?** | **Never.** Exit code and PASS/FAIL come from the scanners alone, as the policy says ("an agent may suggest, and a person decides"). The result line adds "An agent reported 2 findings that a person must check", so a PASS does not hide them |
| Input | `--findings <file>`, one JSON object: `commit`, `read` (files and folders that were read) and `findings` |
| Each finding | `title`, `severity`, `confidence`, `cwe`, `attacker`, `missing_check`, `impact`, `fix`, `path`, `second_check`; `component` is optional |
| Proof | Each step in `path` is a file, a line and code copied from that line. The script checks that it exists, as it does for `--review`. The last step is the finding's location |
| `second_check` | `confirmed`, `unclear` or `not checked`. Refuted findings stay out of the file |
| Invalid entry | Refused with a warning that names the reason. The others still count |
| A scanner found it too (same lines, same CWE) | Refused as a duplicate, and the warning names the scanner's ID, so one problem is not counted twice |
| ID | Made by the existing `identify()` from the file and the code, with one fixed rule name. A second run that uses another title or CWE gives the same ID |
| With `--base` | The finding is shown as "not compared". A removed check often leaves the reported line unchanged, so "new" cannot be worked out |
| Report | A section of its own, "Found by an agent". Not in the scanners' severity table, and not in `report.sarif`: the next CI scan, which has no agent, would close it there as fixed |
| Which ones get a number | Only `confirmed` ones, and not `low`, as today. `record` names those it leaves out |
| Register | A third `source`: `review`. An open entry still holds no title, file or detail |
| **When may it be called fixed?** | All of: a person or an attack has validated it; a new review of the current commit, with nothing refused, no longer reports it; the commit of the fix; a regression test |
| Accepting one | As today: a person adds the ID to `.security/accepted.json` |
| Search for the same mistake | Guidance in the skills, not a script. Report the other places; fix them only if the person agrees |

**Limits that the guides will state**

- CI cannot notice that an agent's finding is back, because CI runs no agent. The regression test is what notices.
- `record` still needs a complete scan, so all scanners must be installed.
- **Older versions of Agent Factory refuse a register with the source `review`.** A project must update the commit SHA in its workflow before it records one. This goes into the changelog in bold.

## 3. File map

| File | Change |
|---|---|
| `scripts/security_findings.py` | `Problem.agent` field; `blocks` is false for it; `validation` says "Reported by an agent" |
| `scripts/security_scan.py` | `--findings`, `add_findings()`, the report section, the result line. The evidence check moves out of `add_review` into `places_of()`, so both use it |
| `scripts/sarif.py` | Leave out agent findings |
| `scripts/security_register.py` | Allow the source `review` |
| `scripts/vulnerabilities.py` | `record` and `fixed` for the source `review` |
| `.agents/skills/security-code-review/recording.md` | Create: the format, an example, and the commands |
| `.agents/skills/security-code-review/SKILL.md` | Point to it. Stays under 10,000 bytes (9,013 now) |
| `.agents/skills/debugging/SKILL.md`, `.agents/skills/security-verification/SKILL.md` | The search for the same mistake |
| `tests/test_security_scan.py`, `test_vulnerabilities.py`, `test_sarif.py`, `test_security_code_review.py` | New tests |
| `security/README.md`, `security/scanners/README.md`, `security/policies/README.md`, `docs/GETTING-STARTED.md`, `docs/COMPATIBILITY-TESTS.md`, `CHANGELOG.md` | Explain it. `security/README.md` now says that these findings are in neither the report nor the register, which stops being true |

## 4. Tasks

**Start:** `git checkout main`, `git pull --ff-only`, create the branch, and copy this plan to `docs/plans/2026-12-25-record-agent-findings.md`. If #131 is not merged yet, branch from `feat/security-code-review`, and open the new pull request only after #131 is merged. Leave the two `.mp4` files alone.

### Task 1: The scan report takes agent findings

- Interface: `add_findings(path: Path, problems: list[Problem], scanned: list[Finding], copy: Path) -> tuple[list[Problem], dict | None, list[str]]` returns the new problems, the review (`commit`, `read`, `refused`) and the warnings. `report.json` gets `agent_review`, and each problem gets `agent` (null for a scanner's)
- Order in `assess()`: scanners, `merge` and `compare` as today, then the agent's findings, then accepted entries and register numbers for all of them. `--review` still answers only scanner findings
- [x] Write failing tests in a new `FindingsTests(ScanTest)`:
  - a critical agent finding is in the report and the exit code stays 0; with a scanner's high finding it stays 1
  - the result line and the section "Found by an agent" name it, and the severity table does not count it
  - each missing or wrong field, a line that does not exist, code that is not on that line, a path outside the project, and two findings in one place are refused
  - a duplicate of a scanner's finding is refused with that finding's ID
  - the ID stays the same with another title, CWE or line number
  - broken JSON changes no result and gives a warning; a review of another commit gives a warning
  - a token in any text field is not in the report; an accepted ID is shown as accepted
- [x] Write a failing test in `test_sarif.py`: an agent's finding is left out
- [x] Run `python -m unittest tests.test_security_scan.FindingsTests tests.test_sarif`. Expect failure: there is no `--findings`
- [x] Implement. Pass the agent's findings through `identify()` together with the scanners', so that secrets are hidden in the same way
- [x] Run `tests.test_security_scan`, `tests.test_security_findings` and `tests.test_sarif`. Expect pass, with every existing test unchanged
- [x] Commit: `Add an agent's findings to the security report`

### Task 2: The register follows them (after task 1)

- [x] Write failing tests in `test_vulnerabilities.py`:
  - `record` gives a confirmed one a number with the source `review`; an unclear, unchecked or low one gets none and is named
  - recording twice changes nothing, and a renamed file keeps its number
  - an open entry holds no title or file
  - a scan without `--findings` does not say that it "was not found any more"
  - `fixed` refuses without a validation, without a review, with a review of another commit, with an empty `read`, with a refused finding, and while it is still reported
  - `fixed` works once all of that is right, and the changelog names it
  - when it is reported again, the report says "Returned after a fix", and the exit code stays 0
- [x] Run `python -m unittest tests.test_vulnerabilities`. Expect failure: the source is unknown
- [x] Implement in `security_register.py`, `record()` and `check_retest()`
- [x] Run `tests.test_vulnerabilities` and `tests.test_pentest`. Expect pass
- [x] Commit: `Follow an agent's findings in the register of vulnerabilities`

### Task 3: The skill writes the file (after task 1)

- [x] Write failing tests in `test_security_code_review.py`: `recording.md` is linked from the skill, and **its example is accepted by the real `add_findings`**, so the guide and the script cannot drift apart
- [x] Run the test. Expect failure: there is no `recording.md`
- [x] Write `recording.md`: when to do it (only if the person wants the findings kept), the format, how to choose the last step of the path, and the three commands. Only a person runs `validate`
- [x] Add a step and a pointer to `SKILL.md`. Make clear that the scan works on a copy and does not run the project
- [x] Run the test and `python scripts/validate.py`. Expect pass
- [x] Commit: `Have security-code-review write its findings to a file`

### Task 4: Search for the same mistake elsewhere (independent)

Guidance has no behaviour to test first; the validator checks its structure.

- [x] `debugging`: a step after the fix. Describe the mistake in one sentence, search the project for its pattern, read each hit, and list which are affected, which are not, and why. Fix others only if they are in scope; otherwise report them
- [x] `security-verification`: the same search for each `likely real` finding. A scanner's rule can miss a differently written copy. New places go into `findings.json`
- [x] Run `python scripts/validate.py`. Expect pass
- [x] Commit: `Search for the same mistake after finding one`

### Task 5: Guides (after tasks 1 to 4)

- [x] Update the documents in section 3, with the three limits from section 2 and a "What blocks" row that says agent findings never block
- [x] Changelog under "Unreleased", with the bold note about the workflow's commit SHA. Leave `VERSION` alone
- [x] Run `python scripts/validate.py`. Expect pass
- [x] Commit: `Explain how an agent's findings are recorded`

## 5. Final checks

All on the last commit. Independent checks run at the same time, and the tests run split by file, six at once. That took under 4 minutes for #131.

| Check | Command or evidence |
|---|---|
| All tests, every file | Each `tests/test_*.py` with `python -B -m unittest`, compared with `main` |
| Links, skills, counts | `python scripts/validate.py` |
| Lint and types | `ruff check .` (0.17.8) and `mypy` (2.5.0) |
| Old behaviour is unchanged | The existing scan, register, pentest and SARIF tests pass without edits, except for new cases |
| **The whole way, with real scanners** | On the small shop project in the scratchpad: a fresh agent reviews it and writes `findings.json`; a second one checks it; then scan, `record`, `validate`, fix with a test, review again, `fixed`, `check`. The validation is a simulation with a made-up name in a throwaway project |
| The register blocks nothing in CI | A scan without `--findings` passes with a `review` entry in the register |
| Copying works | `adopt.py` copies `recording.md`, and `check_updates.py` reports it up to date |

The scanners are not installed on this computer. I would put them in a scratchpad folder, at the versions of the example workflow and checked against the published checksums, and install nothing system-wide. If one does not work there, I report that check as "Not run"; the tests with stand-in scanners still cover the logic.

No paid model run and no API key. `agent_eval.py --run` stays "Not run".

**Then:** `verification-before-completion`, `pr-ticket-quality`, push, and a pull request assigned to the owner. Merging stays with the owner.

## 6. Progress log

| Date | Task | State | Evidence | Notes |
|---|---|---|---|---|
| 2026-12-25 | 1 | Done | New tests seen failing, then passing; `test_security_scan` (73), `test_security_findings` and `test_sarif` pass | |
| 2026-12-25 | 2 | Done | New tests seen failing, then passing; `test_vulnerabilities` (29) passes; `test_pentest` runs in the final checks | |
| 2026-12-25 | 3 | Done | New test seen failing, then passing; `validate.py` passes | |
| 2026-12-25 | 4 | Done | `validate.py` passes | |
| 2026-12-25 | 5 | Done | `validate.py` passes; the trial with the real scanners is in `docs/COMPATIBILITY-TESTS.md` | |

## 7. Open questions and deviations

| Question or deviation | Decision | Decided by | Date |
|---|---|---|---|
| The second check of the trial's finding was reused from the live check of the same code earlier that day | Not repeated, because the code and the finding were the same | Agent; for review in the pull request | 2026-12-25 |
| `security-code-review`'s guide says that a part of a line is enough, and where open questions go | Added, because the agent of the trial found it unclear | Agent; for review in the pull request | 2026-12-25 |
