# Security

Everything in Agent Factory that looks for security problems, in one place. Each part is optional, and you can start with one. The scanning is done by established tools, which you install yourself, except for the review by an agent that reads the code. Agent Factory runs the tools, brings their findings into one format, and says what could not be tested.

| I want to... | Use | It needs |
|---|---|---|
| Find unsafe code, vulnerable packages, secrets and unsafe infrastructure files | [Security scan](scanners/) | Semgrep, Bandit, Gitleaks and Trivy |
| Find what scanners miss, such as a missing permission check or a business rule that can be skipped | [`security-code-review` skill](../.agents/skills/security-code-review/SKILL.md) | A coding agent. It only reads the code |
| Know which code such a review has read, and read only what changed the next time | [`review_coverage.py`](../.agents/skills/security-code-review/recording.md#remember-what-was-read) | Git, and the skill above |
| Keep secrets out of commits | [Secret scans](secrets/) | Gitleaks |
| Prove which weaknesses of my running application can be used | [Penetration test](pentest/) | A test copy of the application on this computer |
| See what a misled coding agent can do in my project | [AI agent security test](agent-security/) | Claude Code. No login and no model |
| Decide what blocks a change, and who may accept a risk | [Policies](policies/) | A person who decides |
| Follow a vulnerability until it is fixed, and notice when it is back | [Register of vulnerabilities](scanners/README.md#follow-a-vulnerability-until-it-is-fixed) | The security scan |
| Stop an agent before it does something dangerous | [Guard hook](../examples/hooks/) | Claude Code or Copilot |
| Think about threats before building | [Threat model template](../templates/security-threat-model.md) | The people who know the system |

New here? Start with the security scan on your own computer. It does not change your project.

## Where the rest is

- **The commands** are in [`scripts/`](../scripts/): `security_scan.py`, `vulnerabilities.py`, `review_coverage.py`, `pentest.py`, `agent_security.py` and `boundary_check.py`.
- **The tests of the guard hook** are in [`tests/`](../tests/), in the files that start with `test_guard_`. [`test_guard_fuzz.py`](../tests/test_guard_fuzz.py) tries thousands of random spellings of commands.
- **Reports** are written to a folder that you choose, and Git ignores them. They can describe open vulnerabilities, so do not commit them.
- **What was tested, and on which versions,** is in the [compatibility tests](../docs/COMPATIBILITY-TESTS.md).

## Limits

- **A clean result does not prove that a system is secure.** Each guide lists what its tool cannot see.
- **A check stops a merge only when you make it required.** Do that in your branch protection.
- **An agent may suggest, and a person decides.** No agent may accept a finding.
- **A review by an agent finds some problems, not all,** and a second run can find others. Its findings can be [added to the scan's report and the register](scanners/README.md#add-what-an-agent-found), and never block a change.
- **Code that did not change can become unsafe when other code changes.** Have an agent review everything again before a release, not only what `review_coverage.py` lists.

## Credit

The method of the `security-code-review` skill, with a pass for missing checks and a second agent that tries to disprove each finding, follows Cloudflare's [security-audit-skill](https://github.com/cloudflare/security-audit-skill) (MIT). The text here is our own.
