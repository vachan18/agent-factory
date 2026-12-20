---
name: harness-engineering
description: Plans a bounded agent execution loop, task decomposition, tool permissions, environment, state, approvals, recovery, and verification. Use when designing or reviewing an AI coding-agent workflow or harness.
---

# Harness engineering

## Workflow

1. Define the task objective, scope, non-goals, acceptance checks, and stop conditions.
2. Inspect code and repository instructions before proposing implementation.
3. Decompose work into bounded tasks with dependencies, owners, write boundaries, and verification.
4. Specify model/tool access, data boundaries, identity, network, sandbox, resource limits, state handling, logs, and approval points.
5. Verify which controls are enforced by the actual runtime. Label prose-only controls as guidance, not enforcement.
6. Define failure handling: timeouts, retries, cancellation, recovery, escalation, and safe state preservation.
7. Run the inspect-plan-implement-verify loop and report evidence, failures, unrun checks, and residual risks.
8. Use parallel agents only when tasks are independent and integration ownership is explicit.

## Output

Use `templates/agent-execution.md` when it is available in the current project or Agent Factory checkout. Do not assume the template is installed alongside this skill.

If the template is unavailable, produce a task execution plan with:

- Bounded objective, scope, non-goals, acceptance checks, and stop conditions.
- Task owners/roles, dependencies, write boundaries, and integration points.
- Required context and excluded/untrusted sources.
- Tool/resource permissions, data boundaries, identity, network, sandbox, and resource limits.
- Human approval points and an explicit distinction between enforced and prose-only controls.
- State handling, timeout/retry/cancellation/recovery behavior, and escalation.
- Verification evidence, failures/unrun checks, residual risks, and handoff.

## Boundaries

- Never broaden tool, network, or data permissions to make a task easier without authorized approval.
- Require human review for destructive, production, externally visible, financial, or otherwise high-impact actions according to project policy.
- Markdown cannot create sandboxing, access control, or human approval enforcement.
