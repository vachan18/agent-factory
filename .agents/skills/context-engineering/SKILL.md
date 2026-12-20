---
name: context-engineering
description: Curates, compresses, and validates project context for an AI task. Use when onboarding an agent, preparing a task packet or handoff, resolving conflicting instructions, or reducing irrelevant context.
---

# Context engineering

## Workflow

1. Identify the task outcome, acceptance criteria, relevant requirements/design decisions, and authorized scope.
2. Locate authoritative sources and mark their status, owner, and freshness. Prefer current approved project artifacts over chat history or examples.
3. Select the smallest useful set of files, code, tests, and policies. Exclude secrets, irrelevant personal data, and untrusted content unless safely necessary.
4. Record contradictions and ask the decision owner rather than silently reconciling sources.
5. For long history, compress to decisions, evidence, completed work, open questions, failures, and next actions; retain links to source material.
6. Isolate independent tasks and agents with clear ownership, allowed write areas, and integration points.
7. Inspect the context packet: verify it is sufficient, current, non-conflicting, and safe to share.

## Output

Use `templates/context-map.md` and `templates/handoff.md` when available in the current project or Agent Factory checkout. Do not assume the templates are installed alongside this skill.

If the templates are unavailable, create a compact task context bundle containing:

- Task goal, acceptance criteria, scope, and authorized actions.
- Authoritative sources with paths, owners, status, and freshness.
- Relevant code/docs/tests and why they matter.
- Constraints, risks, assumptions, conflicts, and excluded/untrusted sources.
- Data that must not be sent to a model or external tool.
- Verification steps and expected evidence.
- Completed work, remaining work, blockers, failures, and next owner/action.

Preserve links to source material; a summary does not replace or outrank its sources.

## Boundaries

- A summary is not more authoritative than its source.
- Do not send secrets or restricted data to a model or external tool without explicit authorization and an approved data path.
- Do not conceal uncertainty to make a handoff appear complete.
