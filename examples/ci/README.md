# Example CI check

Skills and instructions are guidance: an agent can ignore them. A CI check cannot be skipped by the agent in the same way. This example runs [`health_check.py`](../../scripts/health_check.py) on every pull request and fails it when a rule you picked is broken.

## Pick a profile

| Profile | Fails on | Files that must exist |
|---|---|---|
| `basic` | Problems with copied files, instructions, skills or the guard hook. Document, traceability and reference gaps are shown but do not fail | `AGENTS.md` |
| `standard` | Everything the health check marks as needing action, including template text left in a document, requirements without a test, and documents that link to or name a missing file | `AGENTS.md`, `requirements.md`, `spec.md` |
| `strict` | The same as `standard` | The files for `standard`, `context-map.md`, `agent-execution.md`, `test-evaluation.md`, `security-threat-model.md` and `.claude/hooks/guard.py` |

Start with `basic`. Move to `standard` when the project keeps its requirements and design at the project root. `strict` suits few projects: small changes do not need every document.

Add single files to a profile with `--require`: `instructions`, `requirements`, `specification`, `context-map`, `agent-execution`, `test-evaluation`, `security-threat-model` or `guard-hook`. For example, `--profile basic --require security-threat-model`. It checks only that the file exists: with `basic`, a blank template passes. Use `standard` to fail on template text too.

Without `--profile` or `--require`, the command fails on everything that needs action, and requires no file.

## Install

1. Try the profile on your machine first, from the Agent Factory folder: `python scripts/health_check.py <project> --profile basic`. Lines marked `FAIL` would fail the build. Fix those, or pick another profile.
2. Copy [`agent-factory-check.yml`](agent-factory-check.yml) to `.github/workflows/` in your project.
3. Replace `REPLACE-WITH-A-COMMIT-SHA` with the full commit SHA of the Agent Factory version you adopted, and set the profile. `--profile` was added in version 0.9.0. With an older version the step fails with a usage error.
4. Open a pull request and check that the job runs.
5. In GitHub, make the job a required check for your main branch. Until you do, a failed check does not stop a merge.

When you update your copies with `update_adopted.py`, change the commit SHA in the same pull request. Otherwise the check compares the new copies with the old version and reports them.

## Limits

- **Finding deleted and renamed files needs the full git history**, so the workflow sets `fetch-depth: 0`. In a shallow checkout only links are checked. The output says so in a `NOTE`, but that does not fail the job, so do not remove `fetch-depth: 0`.
- **It checks files, not behavior.** A pass does not mean an agent followed the instructions, or that a requirement is correct or its test exists.
- **A pull request can change the check itself.** Someone, or an agent, can edit the workflow or remove a rule in the same pull request. Require a review from an owner for `.github/workflows/`, for example with a `CODEOWNERS` file and branch protection.
- **It sees only committed files.** A guard hook registered in `.claude/settings.local.json`, which is normally not committed, is reported as not registered.
- **It was tested in one small public project.** Each profile passed and failed as described above; see the [results](../../docs/COMPATIBILITY-TESTS.md#example-ci-check-results). Private repositories and pull requests from forks were not tested.
