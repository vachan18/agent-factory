# System specification

> Status: Draft | In review | Approved | Superseded  
> Owner: [name/role]  
> Last reviewed: [YYYY-MM-DD]  
> Requirements source: [path/version]

## 1. Summary and goals

- System purpose:
- Goals and non-goals:
- Requirement IDs addressed:

## 2. Context and architecture

- Users, external systems, and trust boundaries:
- Architecture diagram: [link or Mermaid]
- Components and responsibilities:
- Data/control flow:
- Alternatives considered and trade-offs:

## 3. Decisions

| ID | Decision/status | Rationale and evidence | Alternatives | Owner/date |
|---|---|---|---|---|
| DES-001 | Proposed/Accepted/Rejected | | | |

## 4. Data model and lifecycle

| Entity/table | Fields and types | Keys/constraints | Classification | Retention/deletion |
|---|---|---|---|---|
| | | | | |

- Migration/backfill/rollback approach:
- Data ownership and source of truth:
- Encryption, residency, and access constraints:

## 5. API and event contracts

For each endpoint/event, specify method/name, request/schema, response/schema, authentication, authorization, validation, errors, idempotency, versioning, and rate limits.

| Contract ID | Operation | Request / event | Response / effect | AuthZ | Error behavior |
|---|---|---|---|---|---|
| API-001 | | | | | |

## 6. Identity and access control

- Identity providers and authentication flow:
- Roles/scopes and authorization rules:
- Service identities and secret management:
- Administrative and break-glass paths:

## 7. AI/model behavior (if applicable)

- Model/provider and versioning strategy:
- Effort/reasoning level and output token limit, if the model has them:
- Inputs, retrieved context, and output schema:
- Grounding, citations, refusal, and uncertainty behavior:
- Refused, cut-off, or schema-invalid responses (how each is detected, retry limit, fallback, what the user sees):
- Tool definitions, permissions, and confirmation requirements:
- Prompt content (goal and audience, a result that can be checked, the reason behind each rule, and three to five varied examples if format or tone matters):
- Prompt/configuration versioning and fallback behavior:
- Data retention and provider data-use assumptions to verify:

## 8. Scalability, reliability, and operations

- Workload assumptions and capacity targets:
- Availability, latency, throughput, and recovery targets:
- Failure modes, retries, timeouts, idempotency, and degradation:
- Observability: metrics, logs, traces, and privacy constraints:
- Deployment, rollback, migration, and support plan:

## 9. Security and privacy constraints

- Threat-model reference:
- Security requirements/controls and verification evidence:
- Data minimization and retention:
- Supply-chain and dependency constraints:
- Unresolved risks and owners:

## 10. Acceptance criteria and traceability

| Requirement | Design decision/component | Acceptance criterion | Verification/test |
|---|---|---|---|
| REQ-001 | DES-001 / [component] | AC-001: [observable pass condition] | TEST-001 |
| NFR-001 | DES-001 / [component] | AC-002: [measurable threshold met under the stated condition] | TEST-002 |

## 11. Rollout and change management

- Feature flags / migration steps:
- Backward compatibility:
- Release and rollback criteria:
- Monitoring and feedback loop:

## 12. Review record

| Reviewer/role | Area | Decision | Date |
|---|---|---|---|
| | | | |
