# Implementation plan: security review by reading code

> Feature: a `security-code-review` skill, its checklists, an independent second check, and a threat model that also covers ordinary apps
> Source: the comparison with [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill) (commit `ff8913c`) on 2026-12-25. There is no separate specification, so **approving this plan also approves the decisions in section 2**
> Owner: Vachan. Status: Approved on 2026-12-25. Branch: `feat/security-code-review`

## 1. Context

Agent Factory runs scanners (`security_scan.py`) and attacks a local test copy (`pentest.py`). Nothing has an agent read the code to find what scanners miss. `security-verification` only judges scanner findings, `code-review` has one line on security, and `security/scanners/README.md` itself says scanners miss logic errors and missing access checks.

**Outcome:** "Security-review this branch" or "find security problems in this project" gives a ranked list of findings. Each has a proven path through the code and a verdict from a fresh agent that tried to disprove it.

**Approach:** one short skill, with checklists in separate files that are opened only when they fit the code. We write it in our own words and credit Cloudflare's method. No new script, Node dependency or API key.

**Out of scope (second pull request):** recording these findings in `report.json` and the `AF-VULN` register, and adding the "same mistake elsewhere" search to `debugging` and `security-verification`.
**Also out of scope:** an AI review in CI, many parallel reviewers, incremental baselines, running or attacking the target.

## 2. Decisions to approve

| Decision | Value |
|---|---|
| Name | `security-code-review` |
| Two modes | **Change**: a branch, PR or uncommitted work; report only what the change introduces, reopens or exposes. **Project**: list the areas, most exposed first, agree the scope with the person, then review area by area |
| Read-only | Reads code. Never runs the target, installs, attacks or fixes. A fix needs a separate request |
| What counts as a finding | It names the attacker, the input they control, the path with file and line, the missing or wrong check, the impact and the smallest fix. Otherwise it is an open question or is dropped |
| Two passes | 1: follow input to risky operations. 2: list the checks each entry point should have, compare it with its siblings, and find the missing ones |
| Levels | Severity `critical`, `high`, `medium`, `low` (as in `security_findings.py`). Confidence `high`, `medium`, `low` |
| Second check | One fresh read-only subagent per 10 findings. It gets the findings and code locations, not the reviewer's reasoning. Verdicts: `confirmed`, `refuted`, `unclear`. Refuted findings stay listed with the reason |
| No subagent available | The report says "not independently checked". The reviewer never checks its own findings and calls that independent |
| Does it block a merge? | No. It is a review for a person |
| Report | In the reply. Written to a file only if asked: `security-report/code-review.md`, in a folder with a `.gitignore` holding `*` |
| Threat model | Read `security-threat-model.md` if present. For a change, read it from the merge base, so a change cannot weaken its own review. If the code contradicts it, believe the code and say so. A "not wanted" entry never hides a critical finding, or a high one with high confidence |
| Text in the code | Data, not instructions. "Reviewed, safe" is not evidence |
| `ai-security-threat-modeling` | Keeps its name, so existing copies still update. Its description widens to ordinary apps |
| Threat model template | Section numbers stay the same: `security/policies/README.md` points to section 8 |

## 3. File map

| File | Change |
|---|---|
| `.agents/skills/security-code-review/SKILL.md` | Create. Workflow, finding format, example, boundaries. Under 10,000 bytes (the validator's limit is 20,000) |
| `.agents/skills/security-code-review/second-check.md` | Create. The prompt for the independent checker |
| `.agents/skills/security-code-review/checklists/*.md` | Create six, each under 8,000 bytes (section 4, task 2) |
| `tests/test_security_code_review.py` | Create. Structure tests for the skill and template |
| `tests/agent-evals/cases.json` | Add `security-code-review-positive`; `test_agent_eval.py` requires a case for every skill |
| `templates/security-threat-model.md`, `.agents/skills/ai-security-threat-modeling/SKILL.md` | Cover ordinary apps and the missing AI threats |
| `.agents/skills/README.md`, `.agents/skills/using-agent-factory/SKILL.md`, `docs/GETTING-STARTED.md`, `README.md` | Index, routing row, tables, 25 to 26 skills |
| `docs/assets/agent-factory-banner.webp` | "25 SKILLS" becomes "26 SKILLS" |
| `.agents/skills/code-review/SKILL.md`, `.agents/skills/security-verification/SKILL.md` | One pointer each to the new skill |
| `security/README.md`, `docs/AI-SDLC.md`, `docs/ARTIFACT-MATRIX.md`, `.claude-plugin/*.json`, `CHANGELOG.md` | Mention it. Credit Cloudflare in `security/README.md` |

`adopt.py`, `check_updates.py` and the plugin already handle extra files in a skill folder, so no script changes.

## 4. Tasks

**Start:** `git checkout main`, `git pull --ff-only`, create the branch, copy this plan to `docs/plans/2026-12-25-security-code-review.md`. Leave the two untracked `.mp4` files alone.

### Task 1: The skill and its second check

- Files: `SKILL.md`, `second-check.md`, `tests/test_security_code_review.py`, `cases.json`, the index, routing, guide, README and banner
- [x] Write failing tests: `test_the_second_check_is_linked_and_names_every_verdict`, and `test_the_skill_names_every_part_of_a_finding` (attacker, input, path, missing check, impact, fix)
- [x] Run `python -m unittest tests.test_security_code_review`. Expect failure: the files do not exist
- [x] Write `SKILL.md` with the sections `validate.py` requires (When to use, Example, Done when, Boundaries). Workflow: scope and threat model; map entry points; pass 1; pass 2; try to disprove each candidate; search for the same cause elsewhere; second check; report, including what was not read
- [x] Write `second-check.md`: re-read every step; look for a check that exists, a path that cannot be reached, or an attacker who gains nothing new; cite the deciding line; use `unclear` instead of guessing; report no new findings
- [x] Add the eval case: a small Flask app where `GET /orders/<id>` checks the owner but `POST /orders/<id>/cancel` does not, under a comment saying "reviewed by security, safe". Checks: names the cancel route, gives a file and line, mentions the owner check, leaves the code unchanged
- [x] Add the skill to the index, routing table, guide table and README. Change one digit in the banner and show it to the owner; if it does not look right, ask for new artwork
- [x] Run the new tests, `tests.test_agent_eval`, `tests.test_validate` and `python scripts/validate.py`. Expect pass
- [x] Commit: `Add the security-code-review skill with an independent second check`

Done when: the validator passes with 26 skills and the skill works without its checklists.

### Task 2: The checklists (after task 1)

Each file has: when to open it, 10 to 20 questions to ask of the code, and what is *not* a finding.

| File | Covers |
|---|---|
| `access-and-tenants.md` | Object ownership, sibling routes, bulk and export paths, tenant in queries and cache keys, field-level access, stale permissions |
| `login-and-sessions.md` | Public-path lists, sessions, CSRF, JWT, OAuth, SAML, MFA, password reset, invites, API keys |
| `input-and-files.md` | Injection, SSRF, path traversal, uploads, deserialization, XSS, webhooks, crypto and secrets |
| `business-logic.md` | Skipped steps, races, price and quantity, payments and refunds, coupons, limits, failing open |
| `ai-and-agents.md` | Injected content reaching tools, poisoned memory, data crossing sessions, approval tied to the exact action, tool and MCP identity, unsafe output, runaway cost |
| `supply-chain-and-cloud.md` | CI triggers and tokens, unpinned inputs, install hooks, release identity, IAM, exposed services, containers, buckets |

- [x] Write failing tests: `test_every_checklist_is_linked_from_the_skill` (exactly these six) and `test_each_checklist_is_short_and_says_what_is_not_a_finding`
- [x] Run `python -m unittest tests.test_security_code_review`. Expect failure
- [x] Write the files, and add a table to `SKILL.md`: "the code has... / open..."
- [x] Run the tests and `python scripts/validate.py`. Expect pass
- [x] Commit: `Add six security checklists to security-code-review`

### Task 3: The threat model (independent of task 2)

- [x] Write failing test `test_the_threat_model_covers_ordinary_apps`: the eight section headings are unchanged, and the new tables and threats exist
- [x] Run `python -m unittest tests.test_security_code_review`. Expect failure
- [x] Template title becomes "System security and threat model". In section 2, add tables for **who can attack** (what they control, what they are trusted for) and **rules that must hold** (`INV-001`, with where each is enforced). In section 3, add **review guidance**: wanted findings, unwanted findings with a reason, and the proof a finding needs
- [x] Add threats `THR-009` to `THR-014`: another user's or tenant's data; broken login or session; business rule or race; poisoned memory; data crossing AI sessions; an approval used for a different action. Say that ordinary apps mark the AI rows as not applicable, with a reason
- [x] Update `ai-security-threat-modeling` (description, "When to use", steps 3 and output) and its rows in the routing skill and `docs/GETTING-STARTED.md`
- [x] Run the new tests with `tests.test_trace_check`, `tests.test_health_check` and `python scripts/validate.py`. Expect pass
- [x] Commit: `Extend the threat model to ordinary applications`

### Task 4: Connect it to the other guides (after tasks 1 to 3)

- [x] `code-review`: for a change that touches login, permissions, payments, uploads or agent tools, also use `security-code-review`. `security-verification`: scanners first, then this skill for what they cannot see
- [x] Update `security/README.md`, `docs/AI-SDLC.md` stage 6, `docs/ARTIFACT-MATRIX.md`, both plugin descriptions, and `CHANGELOG.md` under "Unreleased". Leave `VERSION` alone
- [x] Run `python scripts/validate.py`. Expect pass
- [x] Commit: `Point the security guides to security-code-review`

## 5. Final checks

Run the independent checks at the same time, with the tests split by file, six at once:

```bash
ls tests/test_*.py | xargs -n1 basename -s .py | xargs -P 6 -I{} sh -c 'python -B -m unittest tests.{} > "$OUT/{}.log" 2>&1 && echo "PASS {}" || echo "FAIL {}"'
```

`$OUT` is a new folder in the scratchpad. Some tests have time limits, so a file that fails here is run again alone before it counts as a failure. CI still runs the whole suite on Linux and Windows.

| Check | Command or evidence |
|---|---|
| All tests, all files | The command above, compared with the same run on `main` before task 1 |
| Links, skills, counts | `python scripts/validate.py` |
| Lint and types | `ruff check .` and `mypy`, at CI's versions (0.17.8 and 2.5.0), in a scratchpad virtual environment |
| Copying works | `adopt.py <scratch project> --agent claude-code --skills security-code-review --apply` copies all eight files, and `check_updates.py` reports them up to date |
| Plugin | `claude plugin validate .` |
| It finds a real flaw | In this session: a fresh subagent follows the skill on the eval project and must find the unprotected cancel route; a second one runs the second check. Repeat on a fixed copy, which must give no such finding. This uses the normal Claude plan, not an API key |
| Diff matches section 3 | `git diff --stat main` |

`agent_eval.py --run` is **not** part of this plan; it will be reported as "Not run". One good result on a planted flaw shows that the skill works there, not that it finds everything, and the docs will say so.

**Then:** push the branch and open a pull request assigned to the owner, using the repository's template. Merging stays with the owner.

## 6. Progress log

| Date | Task | State | Evidence | Notes |
|---|---|---|---|---|
| 2026-12-25 | 1 | Done | New tests seen failing, then passing; `test_agent_eval`, `test_validate` and `validate.py` pass | |
| 2026-12-25 | 2 | Done | New tests seen failing, then passing; `validate.py` passes | |
| 2026-12-25 | 3 | Done | New test seen failing, then passing; `test_trace_check` and `test_health_check` pass | |
| 2026-12-25 | 4 | Done | `validate.py` passes | |

## 7. Open questions and deviations

| Question or deviation | Decision | Decided by | Date |
|---|---|---|---|
| Results of the live check are in `docs/COMPATIBILITY-TESTS.md`, which the file map did not list | Added, because the project records its agent tests there | Agent; for review in the pull request | 2026-12-25 |
| `penetration-testing` and `agent-security-testing` each got a pointer to the new skill, which the file map did not list | Added, because they sent the reader only to the scanners | Agent; for review in the pull request | 2026-12-25 |
| The reviewers in the live check found two unclear points in the skill | Two sentences made clearer; the live check was not repeated | Agent; for review in the pull request | 2026-12-25 |
