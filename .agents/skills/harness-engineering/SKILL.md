---
name: harness-engineering
description: Plans a bounded agent execution loop, task decomposition, tool permissions, environment, state, approvals, recovery, and verification. Use when designing or reviewing an AI coding-agent workflow or harness, or before delegating multi-step work to agents. Not for a single small edit done directly.
---

# Harness engineering

## When to use

- Planning multi-step or multi-agent work before delegating it.
- Designing or reviewing an agent harness: its tools, permissions, sandbox, state, and approvals.
- Deciding what an agent may do without asking, and what needs a human.

Do not use it for a single small edit you can make and verify directly. For the security analysis of a harness, also use `ai-security-threat-modeling`.

## Workflow

1. Define the task objective, scope, non-goals, acceptance checks, and stop conditions.
2. Inspect code and repository instructions before proposing implementation.
3. Decompose work into bounded tasks with dependencies, owners, write boundaries, and verification.
4. Specify model and tool access, data boundaries, identity, network, sandbox, resource limits, state handling, logs, and approval points.
5. List the routine steps the agent may take without asking, and the actions that need approval. Name specific actions: "be careful" causes needless stops, and "use your judgment" hides real approval points. While an approval is pending, the agent waits for it and may continue only work that does not depend on it.
6. Tell agents to check a warning from another agent, a note, or an earlier plan against the evidence, not to treat it as a rule. If an agent cannot check it and ignoring it could cause serious harm, it asks first. This does not loosen project rules, approval points, or enforced controls.
7. Verify which controls are enforced by the actual runtime. Label prose-only controls as guidance, not enforcement. Test each boundary that matters by trying to cross it with made-up data, and record the command and its result; a setting that is present may still not work. A git worktree is never a security control: an agent in one can still read and write everywhere else.
8. Define failure handling: timeouts, retries, cancellation, recovery, escalation, and safe state preservation.
9. Run the inspect-plan-implement-verify loop and report evidence, failures, unrun checks, and residual risks.
10. Use parallel agents only when tasks are independent and integration ownership is explicit.

## Example

Weak plan:

```text
Agent: refactor the payments module and make sure tests pass.
```

Bounded plan:

```text
Objective: split payments/service.ts into charge.ts and refund.ts with no behavior change.
Write boundary: src/payments/** and tests/payments/** only.
Tools: file edit; terminal limited to npm test and npm run lint (enforced by the
       runtime allowlist); no network (enforced by the sandbox).
No approval needed: edits inside the write boundary, npm test, npm run lint.
Approval needed: any change to public exports used outside src/payments (prose only, not enforced).
Stop if: a test outside tests/payments fails, or the split needs a schema change.
Verify: npm test, npm run lint, and a diff showing no exported signature changes.
Report: commands with outcomes, unrun checks, open risks.
```

## Output

Use `templates/agent-execution.md` when it is available in the current project or Agent Factory checkout. Do not assume the template is installed alongside this skill.

If the template is unavailable, produce a task execution plan with:

- Bounded objective, scope, non-goals, acceptance checks, and stop conditions.
- Task owners or roles, dependencies, write boundaries, and integration points.
- Required context and excluded or untrusted sources.
- Tool and resource permissions, data boundaries, identity, network, sandbox, and resource limits.
- Steps the agent may take without asking, human approval points, and an explicit distinction between enforced and prose-only controls.
- State handling, timeout, retry, cancellation, and recovery behavior, and escalation.
- Verification evidence, failures and unrun checks, residual risks, and handoff.

## Done when

- The plan has a write boundary, stop conditions, and checks an agent can run itself.
- Routine steps that need no approval are named, so the agent does not stop for them.
- Every permission and approval point is labelled enforced (and by what) or prose only.
- Parallel tasks, if any, have separate write areas and a named integration owner.
- Failure handling says what happens on timeout, failed check, and cancellation.
- The final report lists each check's command and outcome, and names checks that were not run.

## Boundaries

- Never broaden tool, network, or data permissions to make a task easier without authorized approval.
- Require human review for destructive, production, externally visible, financial, or otherwise high-impact actions according to project policy.
- Markdown cannot create sandboxing, access control, or human approval enforcement.
