# Example security scan

A scan for vulnerabilities that runs on each pull request, and on your own computer. It runs established scanners, brings their findings into one format, and writes one report in which every finding has [the same fields](#what-the-report-says-about-a-finding). It does not ask an AI model whether the code is secure.

| What it looks for | Scanner |
|---|---|
| Unsafe code (SAST), such as SQL and shell injection | [Semgrep](https://github.com/semgrep/semgrep) with its `p/default` rules, and [Bandit](https://github.com/PyCQA/bandit) when there is Python |
| Secrets | [Gitleaks](https://github.com/gitleaks/gitleaks) |
| Vulnerable dependencies (SCA) | [Trivy](https://github.com/aquasecurity/trivy) |
| Unsafe infrastructure files (IaC), such as Terraform, Kubernetes and Dockerfiles | Trivy and Semgrep |
| Unsafe agent settings, hooks, MCP servers and model calls (AI security) | Semgrep with its `p/ai-best-practices` rules |

All four are free. They download rules and vulnerability data, and send none of your code: usage reports are switched off.

## Run it on your computer

1. Install [Semgrep](https://semgrep.dev/docs/getting-started/), [Bandit](https://bandit.readthedocs.io/en/latest/start.html), [Gitleaks](https://github.com/gitleaks/gitleaks#installing) and [Trivy](https://trivy.dev/latest/getting-started/installation/). The script does not install them, and says which one is missing. It was tested with Semgrep 1.190.0, Bandit 1.9.4, Gitleaks 8.30.1 and Trivy 0.77.0.
2. From the Agent Factory folder, scan a project that is a Git repository:

   ```text
   python scripts/security_scan.py <project>
   python scripts/security_scan.py <project> --base main
   ```

   With `--base`, only findings that are new since the commit where your branch left `main` can fail the scan.
3. Read `security-report/report.md`. `report.json` has the same for tools, and `report.sarif` is for [GitHub's Security tab](#see-the-findings-in-githubs-security-tab). Git ignores that folder.

| Exit code | Meaning |
|---|---|
| 0 | Nothing new that is high or critical |
| 1 | A new finding that is high or critical, or one that [was fixed](#follow-a-vulnerability-until-it-is-fixed) and is back |
| 2 | It could not be tested: a scanner is missing, failed, or did not finish in 10 minutes. This is never reported as clean |

The first run takes a few minutes, because Trivy downloads its vulnerability data. The project itself is not changed: the scanners work on a temporary copy of the files that Git does not ignore.

## Install the workflow

1. Run it on your computer first, without `--base`, to see what is already there.
2. Copy [`security-scan.yml`](security-scan.yml) to `.github/workflows/` in your project, and replace `REPLACE-WITH-A-COMMIT-SHA` with the full commit SHA of an Agent Factory version that has `scripts/vulnerabilities.py`.
3. If your main branch is not called `main`, change that too.
4. Open a pull request and check that the job runs. The report is on the summary page of the run.
5. Make the `security-scan` job a required check for your main branch. Until you do, a failed scan does not stop a merge.
6. Require a review from an owner for `.github/` and `.security/`, for example with the [`CODEOWNERS`](../policies/CODEOWNERS) file and branch protection. A pull request can change its own workflow.

The workflow fixes each scanner to one version and checks its SHA-256 before it runs, and the job gets no secrets. This matters: in March 2026 a release of Trivy and most tags of its GitHub Actions were replaced with ones that stole credentials ([advisory](https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23)). Dependabot does not update these versions. To update one, change its version and its checksum together. The top of [`requirements.txt`](requirements.txt) says how to update Semgrep and Bandit.

It runs on each pull request, and scans the whole project on each change of the main branch and once a week. That scan finds new vulnerabilities in packages you did not change, and **fails when an accepted finding has expired**: in a pull request an old finding never fails. It also fails until every old serious finding is fixed or accepted.

In a public repository, anyone can read the report and the files that a run keeps.

## See the findings in GitHub's Security tab

The scan writes `security-report/report.sarif`, and the workflow's second job, `upload-sarif`, sends it to GitHub. The findings are then alerts under **Security > Code scanning**, next to those of CodeQL if you use it. GitHub closes an alert when a later scan of the main branch no longer finds it.

- Only that job may write to the Security tab. It runs no scanner and no command, so that a scanner that was tampered with cannot use the permission.
- When a scanner fails, there is no SARIF file. GitHub would otherwise close the missing alerts as fixed.
- Pull requests from forks and from Dependabot are scanned, but not uploaded.
- A private repository needs [GitHub Code Security](https://docs.github.com/en/code-security/code-scanning/integrating-with-code-scanning/uploading-a-sarif-file-to-github) for this. Without it, delete the `upload-sarif` job.
- **Accept a finding in both places.** GitHub does not read `.security/accepted.json`, and shows an accepted finding as open. Dismiss the alert there too, or GitHub's own check on the pull request keeps failing for a serious one.
- Findings of low severity are only in the report, because GitHub writes a comment about each new one.
- GitHub needs a line for each alert. A finding about a whole file is shown at line 1, and says so.

## List your packages (SBOM)

```text
python scripts/security_scan.py <project> --sbom
```

This also writes `security-report/sbom.cdx.json`, a list of the project's packages and versions in the [CycloneDX](https://cyclonedx.org/) format, made by Trivy. The workflow keeps it with each run, under the name `sbom`. Attach it to a release, so that you can find out later whether a release holds a package that turned out to be vulnerable. It lists only packages with an exact version, as in a lock file, and the report says when there are none. If the SBOM cannot be made, the exit code is 2.

## How a finding is judged

- **Duplicates become one.** Findings on the same lines of a file with the same CWE are one finding that names each tool. A dependency finding is one for each file, package and CVE. Two tools that give different CWEs for one line stay two findings.
- **Validation** is `Agreed by 2 tools`, `Reported by 1 tool` or `Known vulnerability`. Agreement makes a finding more likely; it proves nothing.
- **Severity** comes from the scanner. A Semgrep finding with low confidence is lowered from high to medium, and a secret is always critical.
- **New** means that the rule, the file and the code together were not in the base. A line that only moved is not new. A renamed file is, and the report shows its old name.

## What the report says about a finding

Every finding has all of these fields. One that does not apply says so.

| Field | Where it comes from |
|---|---|
| ID | The rule, the file and the code. It stays the same when the line only moves, and changes when the code or the file name does |
| Severity, category, CWE, OWASP, CVE, fix | The scanner, or a fixed table in the script for scanners that do not give it |
| CVSS | Score, version and vector, from the source that also gave the severity. Only published vulnerabilities (CVE) have one. The script never calculates or guesses a score |
| Location and evidence | File, line and code, read from your files |
| Component | The package and its version, the cloud resource, the name from an agent's review, or else the file |
| Exploitability | `Shown by an attack`, `Attacked without success, still open`, `AI suggestion: ...` or `Not assessed` |
| Status | `Needs verification`, `Validated` after a proven attack or by a person, `Accepted until` a date, or `Returned after a fix` |

Exploitability and status change no severity and no result. To fill them in with attacks on a test copy of your application, run the [penetration test](../pentest/README.md) between two scans:

```text
python scripts/security_scan.py <project>
python scripts/pentest.py <project> --url http://localhost:8000 --authorized-by "Your Name" --scan security-report/report.json
python scripts/security_scan.py <project> --pentest pentest-report/report.json
```

An entry in `pentest.json` must name the ID of the finding it attacks, in its `finding` field. An attack that failed closes nothing.

## Accept a finding

For a false alarm or a risk you accept, a person adds the finding's ID to `.security/accepted.json`, with a reason, their name and an end date. See [policies](../policies/README.md#accept-a-finding).

## Follow a vulnerability until it is fixed

The ID in the report changes when the code changes. To give each vulnerability a number that stays, such as `AF-VULN-001`, keep a register. It is optional.

```text
python scripts/security_scan.py <project>
python scripts/vulnerabilities.py record <project> --scan security-report/report.json
python scripts/vulnerabilities.py validate <project> AF-VULN-001 --by "Name of the person"
```

`record` writes `.security/vulnerabilities.json`. Commit it. The next scan shows the numbers. Add `--pentest pentest-report/report.json` to record the weaknesses that an attack has proven, which are then validated. Findings of low severity get no number.

After the fix, with its regression test, is committed, scan again and close the entry:

```text
python scripts/security_scan.py <project>
python scripts/vulnerabilities.py fixed <project> AF-VULN-001 --scan security-report/report.json --commit <sha of the fix> --test tests/test_users.py::test_name_is_a_parameter --summary "The user search put text into SQL" --component "User search" --cwe CWE-89
```

- **It refuses** when the finding is still there, when the scan was incomplete, of another commit or had changes that were not committed, and when the commit or the test does not exist. It does not run the test: your own test run does.
- For a vulnerable package, `--cve CVE-2027-12345 --test scan` is enough, because each scan tests it again.
- A weakness that only the penetration test found needs `--pentest pentest-report/report.json --category "<name in the report>"` instead of `--scan`.
- **From then on, the scan and the penetration test fail when it is back,** at any severity, unless a person accepted it. In a pull request the register is read from the base, like the accepted findings. This recognizes the same code. The regression test is what notices the same mistake in other code.
- `fixed` also writes `SECURITY-CHANGELOG.md`, which lists only what was fixed. Commit it too.
- `check`, which the workflow runs, fails when a regression test was removed or the changelog does not match.
- **An open entry holds no title, file or detail,** because everyone can read it in a public repository. It does show that something of that severity is open. The scan's report shows the details, and in a public repository everyone can read that too.
- Nothing is closed by itself. `record` names entries that a scan no longer finds, but changed code can still be unsafe.
- Record on the main branch, or in one pull request at a time. Two branches can take the same number, and the scan then says so and stops.

## Add what an agent found

Scanners do not know who may do what, so they miss a missing permission check. The [`security-code-review`](../../.agents/skills/security-code-review/SKILL.md) skill has an agent read the code for that. It can write what it found to `findings.json`, in [this format](../../.agents/skills/security-code-review/recording.md):

```text
python scripts/security_scan.py <project> --findings security-report/findings.json
```

The report shows these findings in a section of their own, "Found by an agent".

- **They never block,** at any severity, with or without `--base`. The scanners alone decide the result, and the result line says how many findings of an agent a person must check.
- The script refuses a finding whose code is not at the place it names, or that a scanner reports too. It checks that the code exists, not that the finding is right.
- They are not compared with the base. A deleted check often leaves the reported line as it was, so the script cannot tell whether the finding is new.
- They are not in `report.sarif`. The next scan in CI has no agent, and GitHub would close them there as fixed.

`vulnerabilities.py record` gives a number to those that a second agent confirmed and that are not low. `fixed` then needs more than for a scanner's finding: a person has run `validate`, or an attack has proven it, and the scan has the findings of a new review of the current commit that no longer reports it. That review may be empty, but it must say what was read. It must have read the place of the finding again: the script cannot check that. [`review_coverage.py`](../../.agents/skills/security-code-review/recording.md#remember-what-was-read) keeps each file with a finding on the list of what to read.

- **CI does not notice that such a finding is back,** because it runs no agent. The regression test does.
- `record` needs a complete scan, so the scanners must be installed.
- **Update the commit SHA in your workflow before you record the first one.** Older versions of Agent Factory do not know the source `review`, and stop at the register.

## Let an agent sort the findings

The [`security-verification`](../../.agents/skills/security-verification/SKILL.md) skill has an agent read the code behind each finding and write what it thinks to `review.json`: `likely real`, `likely false alarm` or `unclear`, with files and lines as evidence. It can also name the affected component, such as "User search endpoint".

```text
python scripts/security_scan.py <project> --base main --review security-report/review.json
```

The script checks that the evidence exists, not that the conclusion is right, and adds it to the report as a suggestion. **It changes no severity and no result.** This step runs in your own agent session. The workflow uses no model and no API key.

## Limits

- **A clean report does not prove that the code is secure.** Scanners miss logic errors and missing access checks.
- **Semgrep skips tests by default**, and folders such as `node_modules` and `vendor`. Add your own `.semgrepignore` to change that. Files over 1 MB are skipped too.
- **Trivy needs exact versions**, as in a lock file or `package==1.2.3`. It cannot look up the versions of `package>=1`. Dependencies inside `.jar` files can be missed, because it runs without outside lookups.
- **Semgrep's rules and Trivy's data change daily.** Both sides of a comparison use the same ones, so a new rule does not fail an unrelated pull request. A scan without `--base` can fail tomorrow on code that passed today.
- **On Windows, Semgrep fails when the path of your temporary folder is longer than about 65 characters.** The scan then says that it could not test. Set `TEMP` and `TMP` to a shorter folder.
- **Git submodules and links are not scanned.**
- **A weak password that no scanner recognizes can show in a code excerpt.** Known formats of secrets, and every line that a scanner reports as a secret, are hidden.
- **Not included:** tests of a running application (DAST), container images, licenses, and automatic fixes.
