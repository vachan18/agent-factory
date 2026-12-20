---
name: specification-design
description: Turns approved requirements into a reviewable system specification, architecture, data model, API contracts, security constraints, and acceptance criteria. Use before implementing a feature or system with meaningful design decisions.
---

# Specification-driven design

## Workflow

1. Read the approved requirements and inspect the existing repository/platform evidence relevant to the change.
2. Identify system boundaries, components, data flows, integrations, and trust boundaries.
3. Propose architecture alternatives and record decisions, rationale, evidence, and unresolved trade-offs.
4. Specify schemas, lifecycle/migrations, API/event contracts, authentication/authorization, error behavior, and versioning.
5. Address scalability, reliability, observability, privacy, security, and operations appropriate to the system.
6. For AI systems, define model/provider assumptions, inputs/outputs, grounding, tool permissions, refusal/uncertainty behavior, and human approvals.
7. Derive acceptance criteria and tests traceable to requirements. Separate confirmed decisions from proposals.
8. Request owner review before treating the design as approved or implementing material changes.

## Output

Use `templates/specification.md` when it is available in the current project or Agent Factory checkout. Do not assume the template is installed alongside this skill.

If the template is unavailable, produce a specification with:

- Goals, non-goals, system context, components, boundaries, and data flows.
- Decisions with status, rationale, evidence, alternatives, and owner.
- Data model, lifecycle, constraints, and migration/recovery approach.
- API/event contracts, validation, error behavior, authentication, and authorization.
- Scalability, reliability, observability, privacy, security, and operational requirements.
- AI/model behavior and tool permissions when applicable.
- Requirement-linked acceptance criteria and verification methods.
- Rollout, compatibility, rollback, open risks, and review record.

Keep proposals distinct from approved decisions.

## Boundaries

- Do not invent provider guarantees, performance targets, data classifications, or authorization policy.
- Prefer evidence from the codebase and official product documentation; cite sources for consequential claims.
- Do not expand scope to architecture changes without approval.
