# Security policies

What stops a change, who may let it through, and how that is written down. The scripts apply these rules. Change them with your team, not in the middle of a pull request.

## What blocks

| Check | Blocks | Does not block |
|---|---|---|
| [Security scan](../scanners/) | A new finding that is high or critical. A vulnerability that was fixed and is back, at any severity | Lower severities, and in a pull request a finding that was there before |
| [Penetration test](../pentest/) | An exploited weakness that is high or critical. One that was fixed and works again, at any severity | Lower severities |
| [Security code review by an agent](../scanners/README.md#add-what-an-agent-found) | Nothing, at any severity. A person checks each finding | Everything it finds |
| [AI agent security test](../agent-security/) | Everything that got through | What you name with `--accept` |

Each script ends with exit code 2 when something could not be tested. Treat that as a failure, not as a pass. A finding that a person accepted does not block, and stays in the report.

## Who decides

- **A person accepts a risk, never an agent.** The [example guard hook](../../examples/hooks/README.md) blocks an agent from changing `.security/accepted.json`.
- **An owner reviews each change that can hide a finding.** [`CODEOWNERS`](CODEOWNERS) lists those files. Copy it to `.github/CODEOWNERS`, name your owners, and turn on "Require review from Code Owners" in your branch protection. Without that setting, GitHub only suggests the reviewers.
- **Write down who accepted a serious risk, and why,** in section 8 of your [threat model](../../templates/security-threat-model.md).

## Accept a finding

For a false alarm or a risk you accept, a person adds the ID of the finding to `.security/accepted.json` in the project. The same file holds weaknesses that the penetration test exploited. Start from [`accepted.json`](accepted.json), which accepts nothing until its date is filled in:

```json
[
  {
    "id": "bde326eda0fdf87e",
    "reason": "The affected function is not used. We move to version 4 in March.",
    "accepted_by": "Name of the person",
    "until": "2027-03-31"
  }
]
```

- The report warns when an entry ends within 14 days. The last day still counts.
- An entry without all four fields, with an end date in the past, or with one more than a year ahead does not count. The report says so.
- In a pull request, the file is read from the base, so a pull request cannot accept its own findings. Merge the entry first.
- Comments in the code (`# nosec`, `nosemgrep`, `gitleaks:allow`, `trivy:ignore`) and the files `.trivyignore`, `trivy.yaml` and `.bandit` have no effect. This one file holds every exception.
- `.semgrepignore`, `.gitleaks.toml` and `.gitleaksignore` do work, but in a pull request the ones from the base are used, and the report names a change to them.
- The [example guard hook](../../examples/hooks/README.md) blocks an agent from changing `.security/accepted.json`.
