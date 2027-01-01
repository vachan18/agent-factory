# Fix what the second review found, then prepare 0.14.0

> Owner: repository owner. Status: Approved on 2027-01-01, in progress

## Context

A second outside review looked at `main` after #170, #171 and #172 and rated it 7.0/10: release 0.14.0 after two small fixes. Every claim was checked against the code. The main one is correct, and #170 caused most of it: the record is now written through a temporary file, but nothing checks first that this file can be created.

**Outcome:** `adopt.py`, `update_adopted.py` and `--rollback` find a record problem they can see in advance before they change any project file. If the write still fails, they say what to do instead of crashing. Then 0.14.0 is ready to release.

Baseline: `main` at `31f4185`, 35 of 35 test files pass, 799 tests, 14 skipped.

**How the phases work:** one branch per phase, from an updated `main`. At the end of each phase: full end-to-end test, fix any bug found, green-tick report, then wait for the owner to say "raise the PR". The next phase starts after the merge.

## Issues found

| # | Issue | Checked | Phase |
|---|---|---|---|
| 1 | `update_adopted.py --apply` replaces files, then crashes without updating the record | Reproduced: `.agent-factory.json.tmp` is a folder, no file can be created in the project folder, or the record is read-only | 1 |
| 2 | `--rollback --apply` restores files, then crashes without restoring the record. `check_updates.py` then reports false edits | Reproduced with the `.tmp` folder | 1 |
| 3 | `adopt.py --apply` copies files, then cannot record them | Reproduced with the `.tmp` folder and the blocked project folder | 1 |
| 4 | The `adopt.py` preview accepts a broken record that `--apply` refuses | Reproduced | 1 |
| 5 | Examples are Windows-first | 9 lines in `GETTING-STARTED.md`, `--help` of 8 scripts | 2 |
| 6 | 3 links in `templates/subagent.md` follow `main` | Confirmed | 2 |
| 7 | No timeouts in 4 workflow files. Outdated pull request runs are not cancelled | Confirmed. The other workflows have timeouts | 2 |
| 8 | No fast test command in `CONTRIBUTING.md` | Confirmed | 2 |
| 9 | The plugin description starts with "AI-SDLC" | Confirmed | 2 |
| 10 | #172 is not in the changelog | True, left out on purpose. One line at release | 3 |

## Phase 1: Check the record before changing anything (branch `fix/record-preflight`)

Files: `scripts/adopt.py`, `scripts/update_adopted.py`, `tests/test_adopt.py`, `tests/test_update_adopted.py`, `CHANGELOG.md`, and this plan saved as `docs/plans/2027-01-01-second-review-fixes.md`.

Each task: write the test, see it fail, fix it, see it pass, commit.

### 1.1 One shared check in `adopt.py`
- Move the record checks from `main()` into `record_problem(target) -> str | None`: a link or outside the project, not a regular file, read-only, or not valid (reuses `load_record`). It writes nothing.
- Add `record_write_problem(target) -> str | None`: creates and removes `.agent-factory.json.tmp`, the same way `write_record` does. A real attempt is needed because `os.access` is not reliable for folders on Windows. The message names the path and the cause.

### 1.2 `adopt.py`
- The preview and `--apply` both use `record_problem`, so a broken record gives exit 2 in both (issue 4).
- `--apply` also uses `record_write_problem`, after the destination checks and before the first copy (issue 3).
- **Tests:** preview with a broken record exits 2. `--apply` with a `.tmp` folder exits 2, copies nothing and leaves the folder alone. The same for a project folder where no file can be created (Linux and macOS, skipped as root; checked by hand on Windows with `icacls`). A preview still leaves no file behind.

### 1.3 `update_adopted.py`
- `update()`: run both checks after the preview returns and before the backup folder is created (issue 1).
- `rollback()`: run them before the first file is restored, and only if a record will be written (issue 2).
- **Tests:** update and rollback, each with a `.tmp` folder: exit 2, no traceback, and every project file, record and backup unchanged. Update with a read-only record: the same.

### 1.4 If the write still fails, such as on a full disk
- `update()`: catch `OSError` from `write_record`, say that the files were updated but not recorded, and point to `--rollback --apply`. Exit 1.
- `rollback()`: catch `OSError` around restoring files and writing the record. Keep the backup and say to fix the cause and run the same command again. Exit 1.
- **Tests:** make `os.replace` fail, as `test_failed_record_write_is_reported` does. Then follow the printed advice and check that files and record end up right, and that `check_updates.py` reports no false edits.

### Done when
- All the reproductions above change nothing and give a clear message.
- Existing tests pass unchanged, especially `test_interrupted_update_can_be_rolled_back` and `test_failed_copy_is_reported_and_earlier_copies_are_recorded`.

## Phase 2: Small docs and CI fixes (branch `chore/review-two-polish`)

1. **Examples for every system:** use `path/to/your-project` in `docs/GETTING-STARTED.md` and `path/to/my-app` in the 8 `--help` texts. It reads correctly on Windows, macOS and Linux. Keep the note about `python3`, and shorten its part about paths.
2. **Template links:** point the 3 links at the `v0.13.0` tag, where all three targets exist. They don't need a change at each release.
3. **Timeouts:** 15 minutes for `validate` and `coverage` (the slowest job takes about 4), and 10 for `lint`, both `secret-scan.yml` files and `examples/ci/agent-factory-check.yml`.
4. **Cancel outdated runs:** in `validate.yml`, a new push to a pull request cancels the older run. Runs on `main` are never cancelled.
5. **Fast tests:** add the command CI uses, several files at a time, to `CONTRIBUTING.md`, after running it here.
6. **Plugin description:** in `plugin.json` and `marketplace.json`, start with what it does: "Skills for planning, building, testing, reviewing and releasing software with Claude Code: ...", then the same list as now.
7. **Changelog:** one line each for the examples, the workflow files that people copy, and the template links.

Done when: no `C:\path` or `C:\work` example and no `blob/main` link is left in these files, each command shown was run, and `validate.py` passes.

## Phase 3: Prepare 0.14.0 (branch `release/0.14.0`)

Uses the `release` skill. The version is minor because there are new warnings and docs, and nothing is removed.

1. Set `VERSION` and `.claude-plugin/plugin.json` to 0.14.0, and the pinned tag example in `docs/GETTING-STARTED.md` to `v0.14.0`.
2. Turn "Unreleased" into `## 0.14.0 - <release date>`, and add one line for the coverage and lint work in #172.
3. Test upgrades from every released version (`tests/test_upgrade.py`), and a real 0.13.0 to 0.14.0 update and rollback in a scratch project.
4. Draft the release notes.

**Separate approvals:** the pull request first. After the merge, the tag and the GitHub release, only when the owner says so.

## Not changing, and why

- **Minimum test coverage:** it is 96% now and visible in every run. A limit would add little.
- **Banner image:** it also says "AI-SDLC", but it is a design choice for the owner.
- **Benchmark:** keeps the owner's 26 December decision. New runs need approval.
- **First outside users:** the guard post is drafted. The owner chooses where to publish it.

## Verification (at the end of each phase)

| Check | How |
|---|---|
| Related tests | `test_adopt.py`, `test_update_adopted.py`, `test_check_updates.py`, `test_upgrade.py`, `test_example_ci.py`, `test_example_secrets.py`, side by side |
| Full suite | All `tests/test_*.py`, several at a time in separate processes. Expect 35 of 35 files to pass |
| Python versions | The changed scripts' tests on 3.10 as well |
| Structure, lint, types | `python scripts/validate.py`, `ruff check .`, `mypy`, in the versions CI pins (scratch environment from the last round) |
| Real use | Repeat every reproduction in scratch projects, then a normal adopt, update and rollback |
| Scope | `git diff --stat main` shows only the phase's files. `agent-factory-launch.mp4` stays uncommitted |
| CI | After the pull request is open: every job passes on Linux, Windows and macOS |

## Progress log

| Date | Phase | Status | Evidence and notes |
|---|---|---|---|
| 2027-01-01 | Phase 1, 1.1 to 1.4 | Done | Each new test that runs on Windows failed before its fix. The eight failure cases, repeated with the real commands, change nothing. The test for a read-only project folder is skipped on Windows, so it first runs in CI; the same case was checked by hand with `icacls` |
| 2027-01-01 | Deviations in phase 1 | Recorded | One function, `check_record`, instead of two. It runs before `update_adopted.py` prints what it does, and also in its previews, so neither reports a change that did not happen |
| 2027-01-01 | Phase 1 merge | Done | [#173](https://github.com/vachan18/agent-factory/pull/173), all CI checks pass, including the read-only folder test on Linux and macOS |
| 2027-01-01 | Phase 2, points 1 to 7 | Done | 35 of 35 test files pass; the guide's commands were run in PowerShell or Bash with the new paths; the three links load. The cancelling of outdated runs can only be seen on GitHub. The Windows command in the README and the PowerShell notes in `COMPATIBILITY-TESTS.md` keep their Windows paths on purpose |
| 2027-01-01 | Phase 2 merge | Done | [#174](https://github.com/vachan18/agent-factory/pull/174), all CI checks pass |
| 2027-01-01 | Phase 3, points 1 to 4 | Prepared, not tagged or published | A real project was updated from 0.13.0 to 0.14.0 and rolled back; its own edit was kept, and the rollback gave the same files as before. 15 open code-scanning alerts, all medium and all from before 0.13.0 |
