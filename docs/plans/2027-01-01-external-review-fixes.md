# Fix what the external review found, phase by phase

> Owner: repository owner. Status: Approved on 2027-01-01, in progress

## Context

An outside review of v0.13.0 rated the project 6.5/10. Its main claims were checked against the code. The bugs are real, and one is worse than reported. Several doc points are right, some process criticism is overstated, and the rest needs the owner's decision.

Outcome: `adopt.py` never leaves untracked copies because of a problem it could have seen first, and the README shows quickly what makes the project different.

Baseline on `main` (`b068773`): 35 of 35 test files pass, 788 tests, 14 skipped.

**How the phases work:** one branch per phase, from an updated `main`. Stop after each phase, show the result, and ask before pushing or opening a pull request. The next phase starts only after the owner says so.

## Issues found

| # | Issue | Checked | Where |
|---|---|---|---|
| 1 | A destination outside the project stops `adopt.py` after it copied files, with no record | Reproduced | 1.1 |
| 2 | After a rerun, those copies are never tracked: `check_updates.py` does not list them | Reproduced, worse than the review says | 1.1, 1.4 |
| 3 | If `.agent-factory.json` is a folder, everything is copied and then it crashes | Reproduced, not in the review | 1.1 |
| 4 | The record is not written atomically | Confirmed in the code | 1.2 |
| 5 | An empty file, or a folder in place of a file, is skipped without a warning | Reproduced | 1.3 |
| 6 | `validate.py` ignores its arguments, also `--help` | Reproduced | 1.5 |
| 7 | The README does not lead with what is different, and has no comparison, transcript or badges | Confirmed. But the review is wrong that Spec Kit only scaffolds: it tracks its files and stops before it replaces an edited one | Phase 2 |
| 8 | The quick start shows the Windows path first | Confirmed | Phase 2 |
| 9 | The `security-code-review` skill does not credit Cloudflare. `security/README.md` and the changelog do | Partly right | Phase 2 |
| 10 | No coverage measurement, and only basic lint rules | Confirmed. The first measurement shows 96% | Phase 3 |
| 11 | No measured benefit from the skills | True, already published | Phase 3 |
| 12 | No outside users, a wide scope and fast releases | True | Phase 3 |
| 13 | Too much process for small work | Overstated | Not changing |
| 14 | `guard.py` is one large file | True, on purpose | Not changing |

## Phase 1: Fix the bugs (branch `fix/adopt-partial-apply`)

Files: `scripts/adopt.py`, `scripts/validate.py`, `tests/test_adopt.py`, `tests/test_validate.py`, `docs/GETTING-STARTED.md`, `CHANGELOG.md`, and this plan saved as `docs/plans/2027-01-01-external-review-fixes.md`.

Each task: write the test, see it fail, fix it, see it pass, commit.

### 1.1 Check everything before copying anything
- **Cause:** `main()` checks and copies in the same loop, and `parser.error` leaves before `record_copies` runs. After a rerun the copies are skipped, so `check_updates.py` never lists them.
- **Tests:**
  - `test_escaping_destination_stops_before_copying`: `--instructions --skills debugging --apply` with `.claude` linked outside. Expect exit 2 and no `AGENTS.md`, `docs` or `templates`. Use a junction on Windows, so the test also runs here.
  - `test_record_that_is_a_folder_stops_before_copying`: expect exit 2, no traceback, nothing copied.
  - `test_read_only_record_stops_before_copying`: the same, for an existing record that cannot be written. Skip it as root.
- **Fix:** a first loop over `artifacts` runs `validate_source` and the escape check. The second loop only skips, previews or copies. Extend the existing record check under `--apply`: an existing record must be a regular, writable file.
- **Keep:** `test_failed_copy_is_reported_and_earlier_copies_are_recorded` must pass unchanged. A failed copy partway still records the earlier ones.

### 1.2 Write the record safely
- **Cause:** `write_record` uses a plain `write_text`, so an interruption can leave broken JSON. `update_adopted.py` uses the same function and gets the fix too.
- **Tests:** if `os.replace` fails, the old record is unchanged and no temporary file stays. A link planted at the temporary path is not followed. If the record cannot be written after copying, `adopt.py` exits 1 with a clear message and no traceback.
- **Fix:** remove any old `.agent-factory.json.tmp`, create it with mode `"x"` (does not follow links), write, then `os.replace`. In `main()`, catch `OSError` from `record_copies` and name the recovery command in 1.4.

### 1.3 Warn when a skipped item looks wrong
- **Tests:** an empty `AGENTS.md`, a folder named `CLAUDE.md`, a skill folder without `SKILL.md`, and a broken link each give a warning. A normal existing file gives none.
- **Fix:** a small `skip_warning(source, destination)` helper. Keep the `SKIP (already exists): ...` line as it is, and print `WARNING: ...` below it, also in the preview. The exit code stays 0, and nothing is overwritten.

### 1.4 Explain how to repair a project that already has the problem
- Add an entry to "Common questions" in `GETTING-STARTED.md`. With no record, `update_adopted.py <project> --apply` records the copies it finds. With an incomplete record, move `.agent-factory.json` aside first. Say that earlier edits then show as `DIFFERS`, and `--keep-local` marks have to be set again.
- Run both cases in a scratch project before writing them down.

### 1.5 `validate.py` handles arguments
- **Tests:** `--help` prints usage and does not validate; an unknown argument exits 2.
- **Fix:** `main(argv=None)` with an `argparse` parser that has only a description. CI calls it without arguments, so nothing changes there.

### Done when
- The original failure, repeated in a scratch project, copies nothing. After the link is removed, a rerun records all 15 items.
- All checks in "Verification" pass, and `CHANGELOG.md` has lines under "Unreleased".

## Phase 2: Make the README show the difference (branch `docs/readme-positioning`)

Files: `README.md`, `.agents/skills/security-code-review/SKILL.md`, `CHANGELOG.md`.

1. **Opening:** lead with the three real differences: copies that are tracked, updated and rolled back; the same skills for Claude Code and Copilot; and a guard hook that blocks instead of only advising. Keep "What it does not do" and its honest benchmark result.
2. **Transcript:** a short adopt, update and rollback session, copied from a real run in a scratch project and shortened only where marked.
3. **Comparison table:** Agent Factory, Spec Kit, Superpowers, and a plain `AGENTS.md`. Read each project's current docs first, link the source, and date the table. Leave out any row that cannot be confirmed, and say where the others are stronger.
4. **Quick start:** the macOS/Linux command first, then the Windows one, each ready to copy.
5. **Start small:** suggest the guard hook plus `debugging`, `code-review` and `verification-before-completion`, instead of everything at once.
6. **Badges:** CI status, latest release, license.
7. **Credit:** one line in the `security-code-review` skill naming Cloudflare's `security-audit-skill` (MIT), with the wording already in `security/README.md`.

Done when: every command shown was run, every comparison fact has a source, and `validate.py` passes. The owner reads the new opening before it is pushed.

## Phase 3: Decisions for the owner (no code until decided)

| Point | Recommendation |
|---|---|
| Coverage and stricter lint | Worth a small separate change. Report coverage first, without a minimum. Most tests start scripts as subprocesses, so it needs subprocess support |
| First outside user | The most valuable next step. I can draft a post about the guard hook; you publish it |
| Scope freeze for a month | Agree: only fixes, docs and answers to users |
| Harder benchmark | Keep your 26 December decision not to make the tasks harder. New runs use your plan's limits, so only with your approval |

## Not changing, and why

- **Splitting `guard.py`:** it is copied into projects as one file and tracked as one file. A split would complicate every install and update.
- **Routing small changes to TDD:** added on purpose after your tests showed that the skill did not load without it.
- **"Too much process":** `requirements-discovery` already has Direct, Short and Full paths, and the SBOM and register steps in `release` apply only if the project uses them.
- **Project name, skill count and past releases:** no change in this plan.

## Verification (at the end of each phase)

| Check | How |
|---|---|
| Related tests | `python -m unittest tests/test_adopt.py`, and the same for `test_validate.py`, `test_update_adopted.py`, `test_check_updates.py`, `test_upgrade.py`, side by side |
| Full suite | All `tests/test_*.py`, 8 files at a time in separate processes, as CI does with 4. Expect 35 of 35 files to pass |
| Structure and links | `python scripts/validate.py` |
| Lint and types | `ruff check .` and `mypy`, in the versions CI pins. They are not installed here: use a scratch virtual environment, or report "Not run" and rely on CI |
| Real use | Adopt, update and roll back in a scratch project |
| Scope | `git diff --stat main` shows only the files listed for the phase. `agent-factory-launch.mp4` stays uncommitted |

## Progress log

| Date | Task | State | Evidence | Notes |
|---|---|---|---|---|
| 2027-01-01 | 1.1, 1.2 | Done | New tests seen failing, then passing; commit `9b8dad7` | One commit for both: they change the same file. The link test uses a hard link, so it also runs on Windows |
| 2027-01-01 | 1.3, 1.4 | Done | New tests seen failing, then passing; both repairs run in scratch projects; commit `4010e53` | The broken-link test showed that a broken Windows junction was not seen as existing. Fixed with `os.path.lexists` |
| 2027-01-01 | 1.5 | Done | New tests seen failing, then passing; commit `5c4e1d9` | |
| 2027-01-01 | Phase 1 checks | Done | Full suite, Ruff, mypy, `validate.py`; adopt, update from 0.12.0 and rollback in scratch projects | Windows only. Linux and macOS run in CI |
| 2027-01-01 | Phase 1 merge | Done | [#170](https://github.com/vachan18/agent-factory/pull/170), all CI checks pass | The first CI run failed: a new test used a short Windows path. Fixed in the test |
| 2027-01-01 | Phase 2, points 1 to 7 | Done, the owner approved the opening | Session recorded in a scratch project; all links and badges load; `validate.py` passes | The comparison uses the documentation of Spec Kit 1.5.1 and Superpowers 7.1.0. The macOS/Linux command was run on Windows only, with `python` |
| 2027-01-01 | Phase 2 merge | Done | [#171](https://github.com/vachan18/agent-factory/pull/171), all CI checks pass | |
| 2027-01-01 | Phase 3, coverage and lint | Done | Full suite with coverage on Windows: 35 of 35 files, 96% of lines and branches; Ruff and mypy pass | The owner asked for it. No minimum. Files with planted mistakes, and `guard.py` for two rules, are left out on purpose |
