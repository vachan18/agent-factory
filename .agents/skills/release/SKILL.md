---
name: release
description: Prepares and ships a versioned release by confirming what is included, checking release gates, choosing the version number, updating the changelog, and planning rollout, rollback, and post-release checks, with tagging and publishing only after approval. Use when cutting, tagging, publishing, or deploying a release. Not for writing a PR description or designing tests.
---

# Release

## When to use

- Preparing, cutting, tagging, or publishing a new version.
- Deploying a release to users, or planning that deployment.
- Checking whether a set of merged changes is ready to ship.

Do not use it to write a pull request description; use `pr-ticket-quality`. To decide what to test or set quality thresholds, use `testing-evaluation`. To design a database migration, use `database-design`. Follow the project's own release process and versioning policy when one exists; this skill fills gaps, it does not replace them.

## Workflow

1. **Find the release process.** Read the project's versioning policy, changelog, release docs, and CI configuration. Note who approves a release and where it is published.
2. **Confirm what is included.** List the changes since the last release tag from the changelog, merged pull requests, and `git log <last-tag>..HEAD`. Flag changes that are merged but missing from the changelog, and changelog entries with no matching change.
3. **Check the release gates.** Confirm CI passes on the exact commit being released. Check the test and evaluation results (`testing-evaluation`) and open security findings (`security-verification`, `ai-security-threat-modeling`). For a release with much new or changed code that handles logins, permissions, money or personal data, ask for a complete security review of the code (`security-code-review`), or the reason there is none. If the project publishes an SBOM, make it from the commit being released, for example with `security_scan.py --sbom`, and attach it to the release. If it keeps a register of vulnerabilities (`.security/vulnerabilities.json`), list its open entries that are high or critical: each needs a fix or an acceptance by a person. Link `SECURITY-CHANGELOG.md` in the release notes. Ask for a recent penetration-test report (`penetration-testing`), or the reason there is none. If agents work on the project, ask the same for the test of their settings (`agent-security-testing`). A failing or skipped gate blocks the release unless the release owner accepts it in writing.
4. **Choose the version number.** Apply the project's policy. With semantic versioning: breaking changes raise the major number, new features the minor number, and fixes only the patch number. State the reason, and call out every breaking change.
5. **Prepare the release changes.** Update the version files and move the changelog's unreleased entries under the new version with today's date. Write release notes for users: what changed, what they must do, and known issues. Make these changes in a pull request, like any other change.
6. **Plan rollout and rollback.** Describe the deploy steps in order, migrations and their order relative to the code, feature flags, and how the rollout is staged. Name the rollback method for each step, and say which steps cannot be undone.
7. **Get approval, then publish.** Stop and ask the release owner to approve the version, notes, and plan. Only after approval: create the tag on the reviewed commit, publish the release, and deploy, following the project's process.
8. **Verify after release.** Check that the published version is the one intended, run smoke checks, and watch errors and key metrics for the agreed period. Report the result, and roll back if the agreed criteria are not met.

## Example

Weak release:

```text
Bumped to 3.0 and pushed the tag. Should be fine, CI was green last week.
```

Reviewable release:

```text
Release: invoice-service 2.4.0 (was 2.3.1). Minor: adds CSV export, fixes
rounding in tax totals. No breaking changes; the API is unchanged.

Included: 6 merged PRs since v2.3.1, all in CHANGELOG. PR #212 (logging
refactor) is merged but missing from the changelog; added under Changed.
Gates: CI green on commit 9f3c2e1. Tests 412 passed. No open high-severity
security findings. Load test not run for this release; accepted by the owner.
Changes: VERSION 2.4.0, CHANGELOG "Unreleased" moved under "2.4.0 - 2026-03-02".
Rollout: deploy to staging, run smoke checks, then 10% of production for
30 minutes, then 100%. No database migration.
Rollback: redeploy 2.3.1; there is no data change, so it is safe at any step.
Verify: /health reports 2.4.0; error rate and p95 latency at or below the
2.3.1 baseline for 1 hour.
Status: waiting for approval. Not tagged, published, or deployed.
```

## Output

A release plan or report, in the release pull request or ticket:

- The version, the previous version, and why this number was chosen, with every breaking change listed.
- What is included, and any mismatch between merged changes and the changelog.
- Each gate with its result and evidence, and any exception with the name of who accepted it.
- Release notes for users, including the actions they must take and known issues.
- Rollout steps, the rollback method for each, and the steps that cannot be undone.
- Post-release checks, how long to watch, and the criteria for rolling back.
- The current status: prepared, approved, tagged, published, deployed, or verified.

## Done when

- The version number follows the project's policy, and the reason is stated.
- The changelog matches what is being released, and the release notes are written.
- Every gate has a recorded result; any exception has a named approver.
- Rollout, rollback, and post-release checks are written down before publishing.
- Tagging, publishing, and deploying happened only after approval, or the report says they have not happened yet.
- The report states the release status and what was not verified.

## Boundaries

- Do not tag, publish, deploy, or push to a release branch without explicit approval from the release owner.
- Do not move, delete, or reuse an existing release tag; publish a new version instead.
- Do not skip or ignore a failing gate to meet a date; report it and let the owner decide.
- Do not put secrets, credentials, or customer data in release notes, tags, or logs.
- Do not claim a release is deployed or verified until it has been; state the current status.
