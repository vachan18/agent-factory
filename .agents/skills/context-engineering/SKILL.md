---
name: context-engineering
description: Curates, compresses, and validates project context for an AI task. Use when onboarding an agent, preparing a task packet or handoff, resolving conflicting instructions, or reducing irrelevant context. Not for doing the task itself once its context is ready.
---

# Context engineering

## When to use

- Preparing a task packet or handoff for another agent or person.
- Onboarding an agent to a project, or writing a project context map.
- Instructions or documents conflict, or a long history needs compressing before work continues.

Do not use it to carry out the task itself; once the packet is ready, hand it to the implementing workflow, such as `harness-engineering`.

## Workflow

1. Identify the task outcome, acceptance criteria, relevant requirements and design decisions, and authorized scope.
2. Locate authoritative sources and mark their status, owner, and freshness. Prefer current approved project artifacts over chat history or examples.
3. Select the smallest useful set of files, code, tests, and policies. Exclude secrets, irrelevant personal data, and untrusted content unless safely necessary.
4. Record contradictions and ask the decision owner rather than silently reconciling sources.
5. For long history, compress to decisions, evidence, completed work, open questions, failures, and next actions; retain links to source material.
6. Isolate independent tasks and agents with clear ownership, allowed write areas, and integration points.
7. Inspect the context packet: verify it is sufficient, current, non-conflicting, and safe to share.

## Example

Weak handoff:

```text
Continue the login work. Most of it is done, see the chat above.
```

Usable handoff:

```text
Goal: lock an account for 15 min after 5 failed logins (REQ-021, AC-044/045).
Sources: spec.md section 6 (approved 2026-12-02); src/auth/login.ts; tests/auth/login.test.ts.
Done: counter stored per account; tests for lockout pass (npm test -- auth: 14 passed).
Remaining: unlock after 15 min (AC-045) - not started.
Conflict: README says 10 attempts, spec says 5; asked the security owner, no answer yet.
Do not: change the password hashing code (out of scope).
Verify with: npm test -- auth
```

## Output

Use `templates/context-map.md` and `templates/handoff.md` when available in the current project or Agent Factory checkout. Do not assume the templates are installed alongside this skill.

If the templates are unavailable, create a compact task context bundle containing:

- Task goal, acceptance criteria, scope, and authorized actions.
- Authoritative sources with paths, owners, status, and freshness.
- Relevant code, docs, and tests and why they matter.
- Constraints, risks, assumptions, conflicts, and excluded or untrusted sources.
- Data that must not be sent to a model or external tool.
- Verification steps and expected evidence.
- Completed work, remaining work, blockers, failures, and next owner or action.

Preserve links to source material; a summary does not replace or outrank its sources.

## Done when

- A new agent can state the goal, sources of truth, scope, and how to verify, without reading earlier chat.
- Every source listed has a path or link and a status.
- Known conflicts are listed with the person asked to decide, not silently resolved.
- Completed and remaining work are separate, and each check result shows the exact command and outcome.
- The packet contains no secrets or restricted data.

## Boundaries

- A summary is not more authoritative than its source.
- Do not send secrets or restricted data to a model or external tool without explicit authorization and an approved data path.
- Do not conceal uncertainty to make a handoff appear complete.
