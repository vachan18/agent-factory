---
name: specification-design
description: Turns approved requirements into a reviewable system specification, architecture, data model, API contracts, security constraints, and acceptance criteria. Use before implementing a feature or system with meaningful design decisions. Not for small changes that follow an existing pattern with no design choice.
---

# Specification-driven design

## When to use

- A feature or system needs design decisions before code: architecture, data, contracts, security, or rollout.
- Requirements are approved (with a GO or CONDITIONAL GO decision, where the project records one) and implementation is about to be delegated to an agent or team.
- An existing design must change in a way that affects other components or teams.

Do not use it for a change that follows an existing pattern with no real design choice. If the requirements are not yet clear, use `requirements-discovery` first. For a deep dive on one area, use `api-design`, `database-design`, or `ai-security-threat-modeling`.

## Workflow

1. Read the approved requirements and inspect the existing repository and platform evidence relevant to the change.
2. Identify system boundaries, components, data flows, integrations, and trust boundaries.
3. Propose architecture alternatives and record decisions, rationale, evidence, and unresolved trade-offs.
4. Specify schemas, lifecycle and migrations, API and event contracts, authentication and authorization, error behavior, and versioning.
5. Address scalability, reliability, observability, privacy, security, and operations appropriate to the system.
6. For AI systems, define model and provider assumptions, inputs and outputs, grounding, tool permissions, refusal and uncertainty behavior, and human approvals. Say what the application does when a response is refused, cut off, or does not match its schema; it must check for these before it uses the output. For each prompt, state the goal, a result that can be checked, and the reason behind each rule. If format or tone matters, add three to five varied examples, since a model can copy a single one too closely. Check the provider's current documentation before you rely on a prompt technique: some newer models reject a reply started for them, or a request to write out their reasoning.
7. Derive acceptance criteria and tests traceable to requirements. Separate confirmed decisions from proposals.
8. Request owner review before treating the design as approved or implementing material changes. If the build has more than one step, say that the next step after approval is a plan with `implementation-planning`; do not offer to start coding.

## Example

Weak design decision:

```text
We'll use a message queue for notifications.
```

Reviewable decision:

```text
DES-007 (Proposed) Send notifications through the existing job queue, not synchronously in the request.
Requirement: REQ-012 (checkout must not wait on email delivery).
Alternatives: synchronous send (rejected: adds 300-800 ms to checkout, measured in staging);
              new message broker (rejected: new infrastructure for one use).
Failure behavior: 5 retries with backoff, then dead-letter and alert.
Acceptance: AC-031 checkout p95 unchanged; AC-032 a failed send is retried and visible in the dead-letter view.
Owner: Payments lead; open question: retention period for dead-lettered jobs.
```

## Output

Use `templates/specification.md` when it is available in the current project or Agent Factory checkout. Do not assume the template is installed alongside this skill.

If the template is unavailable, produce a specification with:

- Goals, non-goals, system context, components, boundaries, and data flows.
- Decisions with status, rationale, evidence, alternatives, and owner. Record significant ones as ADRs based on `templates/adr.md` when it is available.
- Data model, lifecycle, constraints, and migration and recovery approach.
- API and event contracts, validation, error behavior, authentication, and authorization.
- Scalability, reliability, observability, privacy, security, and operational requirements.
- AI and model behavior, prompt content, handling of failed responses, and tool permissions when applicable.
- Requirement-linked acceptance criteria and verification methods.
- Rollout, compatibility, rollback, open risks, and review record.

Keep proposals distinct from approved decisions.

## Done when

- Each requirement maps to at least one design decision or component and one acceptance criterion.
- Each decision has a status, rationale, rejected alternatives, and an owner.
- Failure behavior and rollback are defined for every new component or migration.
- Security and operational risks have an owner or an explicit follow-up.
- Every decision is still marked Proposed until an owner approves it.

## Boundaries

- Do not invent provider guarantees, performance targets, data classifications, or authorization policy.
- Prefer evidence from the codebase and official product documentation; cite sources for consequential claims.
- Do not expand scope to architecture changes without approval.
