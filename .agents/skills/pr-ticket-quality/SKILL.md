---
name: pr-ticket-quality
description: Prepares complete GitHub issues/tickets and pull requests, verifies bug-fix closeout, and checks acceptance criteria, tests, evidence, scope, ownership, dependencies, and follow-up. Use automatically whenever creating, drafting, opening, updating, or closing an issue/ticket or pull request, especially bug-fix PRs. Not for reviewing the code in someone else's PR.
---

# Ticket and pull-request quality

Use this workflow when asked to create or prepare a ticket, draft/open/update a pull request, or close out a merged bug fix. Inspect the repository, issue, diff, and available test evidence first. Populate fields from evidence; do not invent facts or claim unrun checks passed.

## When to use

- Creating or drafting an issue or ticket.
- Drafting, opening, or updating a pull request description.
- Closing a bug-fix ticket after its fix is merged.

Do not use it to review the code in someone else's pull request; that is a code review. Commit messages follow the project's own conventions.

## Creating a ticket or issue

Before creating it, ensure the ticket captures the applicable items below. If a detail is unknown, mark it as unknown/TBD with an owner or ask the user when it blocks a useful ticket. Mark genuinely inapplicable fields N/A with a short reason.

- Problem or requirement, stated clearly.
- Business context and why the work is needed.
- Expected behavior or desired outcome.
- Measurable acceptance criteria.
- Scope and explicit boundaries: included and excluded work.
- Relevant screenshots, logs, recordings, or reference links, where available and safe to share.
- Environment: Dev, UAT, Prod, other, or N/A.
- Priority and severity, when applicable; do not infer them.
- Dependencies and impacted modules.
- Related tickets, PRs, and documentation.
- Known limitations and follow-up work.
- Appropriate owner/team, when known and applicable.

## Preparing, opening, or updating a pull request

Review the change and related ticket/specification. Ensure the PR description contains the following sections or equivalent fields, marking items N/A only with a reason:

### Suggested PR description

```markdown
## Summary
[What changed and why]

## Related ticket
[Issue/ticket link, or explain why none applies]

## Root cause (bug fixes)
[Brief cause and why the change addresses it]

## Expected behavior and acceptance criteria
- [Criterion] — [verification/evidence]

## Scope and impact
- Included / excluded:
- Impacted modules and dependencies:
- Environment tested:

## Validation and regression checks
- [Command/check] — [Pass, fail, or not run; include relevant details]
- Regression coverage for surrounding behavior:

## Evidence
[Screenshots, logs, test results, or N/A with reason]

## Release and follow-up
- Release/changelog impact:
- Follow-up tickets or known limitations:
```

Before submitting:

- Confirm the problem and purpose are clear and link the relevant ticket when one exists.
- Check the diff against the stated scope; call out impacted modules and dependencies.
- Verify acceptance criteria/expected behavior with test or review evidence.
- Run relevant regression checks for surrounding functionality. Report exact commands and outcomes; distinguish not run from passed.
- State the environment tested (Dev/UAT/Prod as applicable); do not imply production verification if only local/Dev tests ran.
- Attach useful evidence, considering secrets, personal data, and customer information before sharing.
- Consider release/changelog impact and create or link separate follow-up tickets for out-of-scope work or known limitations.
- For a bug fix, include a concise evidence-based root cause.
- Do not claim a PR is merged, a fix is deployed, or a ticket is closed before that event actually happens.

If required information is absent, ask focused questions when it changes correctness, risk, or scope. Otherwise state the gap transparently in the draft instead of blocking on or fabricating it.

## Closing a bug-fix ticket after merge

This is a post-merge closeout, not a pre-merge PR claim. Close the ticket only when the repository/workflow confirms the fix was implemented and merged and the applicable checks below are complete:

- Root cause is briefly captured.
- Acceptance criteria/expected behavior are verified.
- Regression checks for surrounding functionality are completed.
- The appropriate environment was tested; deployment verification is recorded separately when required.
- Useful evidence is attached or linked.
- Release/changelog impact is considered.
- Remaining work or limitations have separate follow-up tickets.

If any required item is incomplete, leave the ticket open or in the correct workflow state and report what remains.

## Example

Weak validation section:

```markdown
## Validation
Tested locally, all good.
```

Reviewable validation section:

```markdown
## Validation and regression checks
- `npm test -- cart` — Pass (42 tests, including new test for the empty-cart crash)
- `npm run lint` — Pass
- End-to-end checkout suite — Not run (needs the staging payment sandbox; tracked in #318)
- Environment tested: local Dev only; not verified in UAT or Prod
```

## Done when

- Every section of the ticket or PR is filled from evidence, or marked unknown, TBD with an owner, or N/A with a reason.
- Each validation line names the exact command or check and says Pass, Fail, or Not run.
- The environment tested is stated, and nothing implies Prod verification that did not happen.
- A bug-fix PR states its root cause, and out-of-scope work has a linked follow-up ticket.
- No merge, deployment, or closure is claimed before it has happened.

## External actions and safety

- Create, update, merge, or close GitHub items only when the user requested that action and the target is unambiguous.
- Never fabricate test results, environment validation, approvals, severity, ownership, or merge/deployment status.
- Do not attach secrets or sensitive customer data. Redact or use approved secure evidence storage.
- Treat approval to draft a PR as distinct from approval to merge, deploy, or close a ticket.
