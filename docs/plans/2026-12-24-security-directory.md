# Implementation plan: a security directory, and the security pieces that are still missing

> Source: the owner's proposed tree, and four decisions of 2026-12-24 (section 2). There is no separate specification, so approving this plan also approves section 2.
> Status: approved 2026-12-24, PR 1 in progress.
> Delivery: five pull requests, each useful alone. **Starts after #121 is merged**, because it builds on the register.

## Context

Agent Factory has grown a scan, a penetration test, an agent security test and a vulnerability register. Their guides are spread over four folders in `examples/`, next to unrelated hooks and rules, and nothing shows them as one whole. There is also no single command, no combined report, no way to leave a scanner out on purpose, and no established scanner for running applications.

**Outcome:** `security/` is the one place to start. One command runs the parts you choose, one report shows what was found **and what was not tested**, and mature tools do the scanning.

**Why now:** the four folders are not in the last release (v0.10.0), so moving them breaks no released path.

### Where each folder of the proposed tree goes

| Proposed | Today | Result |
|---|---|---|
| `scanners/` sast, sca, secrets, iac | `security_scan.py`, guide in `examples/security/` | `security/scanners/`, one folder. Trivy does SCA and IaC, Semgrep does SAST, IaC and AI, so a folder per category would split or repeat each tool |
| `scanners/dast/` | Only our own `pentest.py` | `security/dast/` with OWASP ZAP (PR 5) |
| `agent-security/` with four folders | `agent_security.py` covers all four, and six more threats | `security/agent-security/`, one guide |
| `guard-tests/`, `fuzzing/`, `regression/` | `tests/test_guard_*.py`, `tests/test_guard_fuzz.py`, `vulnerabilities.py` | Stay, because CI finds tests in `tests/`. The map links to them |
| `policies/` | `.security/accepted.json`, described in one README | `security/policies/` |
| `reports/` | Written into the user's own folder, ignored by Git | No folder: reports can hold findings and must not be committed here |
| Three new templates | Missing | PR 3 |
| `security_check.py`, `security_report.py` | Missing | PR 4 |
| `vulnerability_check.py` | `security_scan.py` does this | Not added |

**Out of scope:** moving Python modules, empty placeholder folders, new scanners of our own, container images, licences, hosted or paid services, automatic fixes.

## 2. Fixed decisions

| Decision | Value | Source |
|---|---|---|
| Layout | Guides, workflows and policies in `security/`; commands stay in `scripts/`, tests in `tests/` | Owner |
| Optional scanners | Left out only when named. Shown as "Not run, by choice" with what is not covered. Missing without being named: still exit code 2 | Owner |
| DAST | ZAP's passive baseline scan, only `localhost`, in the last pull request | Owner |
| Command name | Keep `security_scan.py` | Owner |
| How to leave one out | A command option, `--without`. No new settings file: the example guard hook already stops an agent from changing workflows | Proposed |
| `hooks/`, `agents/`, `rules/`, `ci/` | Stay in `examples/`. `adopt.py` installs the guard from `examples/hooks/`, and that path is released | Proposed |
| Exit codes | 0 / 1 / 2 keep their meaning. `report.json` files only gain fields | Existing rule |
| Language | Python 3.10+, standard library only | Existing rule |

## 3. Target layout

```text
security/
  README.md            what to use when, map, limits
  scanners/            from examples/security/   (README, security-scan.yml, requirements.txt)
  secrets/             from examples/secrets/    (README, pre-commit, secret-scan.yml)
  pentest/             from examples/pentest/    (README, pentest.json, pentest.yml)
  agent-security/      from examples/agent-security/ (README, agent-security.yml)
  policies/            README, accepted.json and CODEOWNERS examples
  dast/                PR 5
scripts/               + security_check.py, security_report.py; PR 5: dast_scan.py
templates/             + vulnerability-report.md, penetration-test-report.md, security-assessment.md
```

## 4. Tasks

For every task: write the test, see it fail, implement, see it pass, run the suite, commit. For every pull request: `git checkout main`, `git pull --ff-only`, new branch. Leave `agent-factory-launch.mp4` alone.

### PR 1: `feat/security-directory` (move, no change in behavior)

**1.1** Save this plan as `docs/plans/<date>-security-directory.md`.

**1.2 Move** the four folders with `git mv`. First change the paths in `tests/test_example_{security,secrets,pentest,agent_security}.py` and see them fail. Then update:
- `.gitattributes` (`pre-commit` must keep LF line ends), `.github/workflows/security-scan.yml` and the moved `security-scan.yml` (path of `requirements.txt`), comments in `secret-scan.yml`.
- The message in `scripts/pentest.py:152`, the `penetration-testing` skill, and links in `examples/hooks/README.md`, `docs/`, and between the moved guides.
- `test_no_plain_value_breaks_the_yaml` must also read `security/**/*.yml`, or the moved workflows silently lose that check.
- Old plans and changelog entries keep the old paths as history. Links in them that `validate.py` checks are corrected.

**1.3 `security/README.md`**: a table "I want to..., use, needs", then where the tests, fuzzing and register live, then the limits. It links to the guides and repeats nothing from them.

**1.4 `security/policies/`**: what blocks and what does not, who may accept a risk, and the two example files. Move "Accept a finding" here from the scan guide and leave a link. Test: `security_scan.read_accepted` reads the example without a problem, using a date set in the test.

**1.5** `docs/GETTING-STARTED.md`, `README.md`, `CHANGELOG.md` ("if you copied a workflow from the main branch, copy it again and replace the SHA").

Watch for: a moved file counts as new for the scan, so an old serious finding in `requirements.txt` could block this pull request. Fix it; do not accept it. Dependabot's open #114 changes that file at its old path: the owner merges or closes it first.

### PR 2: `feat/optional-scanners`

**2.1** `security_scan.py --without semgrep|bandit|gitleaks|trivy [...]`.
- `Scan.left_out: bool`; each entry in `report.json` `scanners` gains `left_out`.
- Report state: `Not run, by choice`. The result line ends with, for example, `NOT RUN, by choice: Trivy`, and the report says that SCA was not covered.
- Refused with exit code 2: all scanners left out, or `--without trivy` with `--sbom`.
- Tests: a named scanner is not started and the exit code can be 0; a missing scanner that was not named still gives 2; the result line is never a bare "PASS".

**2.2 No false "fixed".** In `vulnerabilities.py`, `fixed` refuses a scan with a scanner left out, and `record` does not print "was not found any more" for one. Test both.

**2.3** SARIF is still written. The report warns that GitHub closes the open alerts of a scanner that you leave out. Update the scan guide, `security-verification` skill, `CHANGELOG.md`.

### PR 3: `feat/security-templates`

| Template | Copied to | Holds what no script can know |
|---|---|---|
| `vulnerability-report` | `docs/security/vulnerability-report-template.md` | One vulnerability for the people who fix it: impact, affected versions, steps, owner, deadline, disclosure. Same field names as the scan's card, and the `AF-VULN` number |
| `penetration-test-report` | `docs/security/penetration-test-report-template.md` | Authorization, scope, dates, manual tests, retest, sign-off. Links to `pentest-report/report.md` |
| `security-assessment` | `security-assessment.md` | The release decision: evidence used, **what was not tested**, open and accepted risks, who approved. Links to the threat model |

- The first two warn at the top not to commit details of an open vulnerability to a public repository.
- Register each in `adopt.py` (`TEMPLATES`, `INSTRUCTION_BUNDLE`, the `--templates` help text), `GETTING-STARTED.md`, `ARTIFACT-MATRIX.md`, `AI-SDLC.md`, and `README.md` (10 becomes 13). `test_adopt.py` and `validate.py` already fail when one is missing.
- Skills `security-verification`, `penetration-testing` and `release` name the matching template. No new skill.

### PR 4: `feat/security-check`

**4.1 `scripts/security_report.py`**: `--scan`, `--pentest`, `--agent` (at least one `report.json`), `--output`. It writes `report.md` and `report.json`.
- `combine(reports: dict[str, dict]) -> dict` and `as_markdown(data) -> str`. Reuse `security_scan.plain`, `screen`, `load`.
- First table: each part with result, what it covers, and `Not run` when it was not given. Then everything that blocks, everything that was not tested, warnings, and links to the full reports.
- It copies results and calculates no score. A scan finding that the penetration test proved is shown once, linked by `scan_id`.
- An unreadable or unknown report gives exit code 2.

**4.2 `scripts/security_check.py <project>`** starts the existing commands through their `main()` functions, then writes the combined report.

| Part | Runs |
|---|---|
| `security_scan.py`, with `--base`, `--without`, `--sbom` passed on | Always |
| `vulnerabilities.py check` | When the project has a register |
| `agent_security.py`, with `--accept` passed on | Only with `--agent`, because it runs the project's hooks |
| `pentest.py --scan <new scan>` | Only with `--url` and `--authorized-by` |

- Exit code: 1 if any part gives 1, otherwise 2 if any gives 2, otherwise 0. Parts that were not chosen are listed as `Not run`, never as passed.
- Delete each part's old report before it starts, so a part that crashes cannot show an earlier result. One part failing does not stop the others.
- Tests with stand-ins for the parts: every combination of exit codes; an old report is not reused; nothing optional starts by itself; no secret and no hostile text gets into the Markdown.

**4.3** Update `security/README.md`, `GETTING-STARTED.md`, `SECURITY.md` if its scope changes, and `CHANGELOG.md`. The existing workflows keep calling the separate scripts, so that their permissions stay separate.

### PR 5: `feat/dast-zap`

**5.1 Try it first, against `tests/planted_app.py`**, and write down the results. Continue only if the first two hold.
- With `docker run --network host` on Linux, ZAP reaches `localhost`. ZAP's documentation says that this does not work with the default network.
- A page with links and redirects to another host sends no request there. Otherwise the promise "only localhost" is false: stop and ask the owner.
- Whether the spider submits forms and so changes data, what `-I` does to the exit code, the real JSON of `-J`, and the scale of `riskcode`. The documentation leaves these open.

**5.2 `scripts/dast_scan.py <project> --url ... --authorized-by ...`**
- `pentest.check_target` decides whether the address is allowed. Reuse `security_scan.run_limited`, `card` and `read_accepted`, and `security_findings.short_hash`.
- Runs `zap-baseline.py -t <url> -J <file> -m 1` from `ghcr.io/zaproxy/zaproxy`, pinned by digest, with a temporary folder at `/zap/wrk`. No Docker, no image, or an unknown report format gives exit code 2.
- Findings use the same card with the category `DAST`, status `Needs verification`: a passive scan proves nothing. High ones block, unless accepted in `.security/accepted.json`.
- Not connected to the register in this version. The guide says so.

**5.3** `security_check.py --dast` and `security_report.py --dast`, `security/dast/` with a guide and a manual workflow, a CI job that finds a planted weakness, the `penetration-testing` skill, documentation. If ZAP only works on Linux, the script and guide say so.

## 5. Verification

| Check | How |
|---|---|
| Suite, structure | `python -m unittest discover -s tests`, `python scripts/validate.py` |
| Lint, types | `ruff check .`, `mypy` (in CI if they are not installed here) |
| Python 3.10 and 3.12, Windows and Linux | The existing CI matrix |
| Nothing left at the old paths | `git grep -nE "examples/(security\|secrets\|pentest\|agent-security)"` shows only history |
| Real scanners still work after the move | `python tests/planted.py --test <new folder>`, and the workflow on the pull request |
| Templates install | `adopt.py <scratch project> --templates vulnerability-report penetration-test-report security-assessment --apply` |
| One command, end to end | `security_check.py` on the planted project: fails with its findings. With `--without trivy`: the report names SCA as not covered |
| Each safeguard matters | Switch off, one at a time: the missing-scanner error, the refusal in `fixed`, the deletion of old reports, the localhost check. A test must fail each time |

Then `verification-before-completion` and `pr-ticket-quality`. Push and open each pull request only when the owner says so. No version change: entries go under "Unreleased". No paid model or API runs.

## 6. Open points

| Point | Handling |
|---|---|
| #121 is open, with some Windows checks still running when this was written | Merged before PR 1 started |
| #114 conflicts with the move | Closed: Semgrep 1.190.0 asks for `wcmatch~=8.3`, not 13.0. The two medium alerts for `wcmatch` stay open |
| ZAP on Windows and macOS (Docker Desktop) | Task 5.1. Not promised until tested |

## 7. Progress log

| Date | Task | Result |
|---|---|---|
| 2026-12-24 | 1.1 to 1.5 | Done. The scan with the real scanners passes: the moved `requirements.txt` shows its two known medium findings as new, and nothing serious |

## 8. Deviations

| Deviation | Why |
|---|---|
| Changelog entries under "Unreleased" name the new paths | They describe the next release, and the old paths were never in one. Only the old plans keep them |
| The example `accepted.json` has no valid date, so it accepts nothing as it is | Someone could copy it and accept a finding by mistake |
