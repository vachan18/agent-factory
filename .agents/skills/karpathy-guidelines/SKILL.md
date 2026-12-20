---
name: karpathy-guidelines
description: Applies high-leverage coding-agent practices: clarify material ambiguity, prefer simple complete solutions, keep changes focused, and verify measurable outcomes. Use before implementation, refactoring, code review, or multi-step engineering work.
---

# Focused engineering practice

Use this as a short behavioral baseline, not a substitute for project requirements, architecture, security, or testing guidance.

## Before changing code

- Restate the requested outcome and identify constraints and success checks.
- If an ambiguity could materially change behavior, scope, cost, or risk, surface it and ask. Otherwise state a safe, reversible assumption and proceed.
- Inspect the relevant code, tests, and project conventions before choosing an approach.
- Mention a materially simpler or safer alternative when it would change the decision.

## While implementing

- Choose the smallest complete change that meets the agreed outcome; avoid speculative features and abstractions.
- Keep the diff focused on the request. Include directly necessary tests, documentation, migrations, and cleanup, but leave unrelated improvements for separate work.
- Follow established project patterns unless there is a concrete reason to change them.
- Handle realistic invalid input and failure modes at system boundaries. Avoid both speculative complexity and silent failure.
- Do not optimize for fewer lines at the expense of clarity, correctness, security, or maintainability.

## Verify and report

- Define observable completion criteria before implementation for non-trivial work.
- Run the smallest relevant tests, checks, or build; add broader checks when risk or results warrant them.
- For bug fixes, verify the reproducing condition and check nearby behavior for regressions.
- Inspect the final diff for unrelated changes and compare it with the requested outcome.
- Report what changed, what was actually verified, what was not run, and any remaining uncertainty. Never describe an unrun check as passing.

## Boundaries

- Ask before proceeding when unresolved ambiguity affects safety, privacy, security, irreversible actions, or external impact.
- Do not skip required security review, approvals, or repository checks in the name of simplicity or speed.
- Keep routine, low-risk work moving with explicit assumptions rather than asking unnecessary questions.

Inspired by public coding-agent observations summarized in [andrej-karpathy-skills](https://github.com/multica-ai/andrej-karpathy-skills).
