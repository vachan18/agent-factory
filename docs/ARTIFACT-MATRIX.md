# AI-SDLC artifact and gate matrix

| Stage | Inputs | Primary outputs | Review / exit gate | Downstream consumers |
|---|---|---|---|---|
| 1. Requirements | User needs, business goals, constraints | `requirements.md`, success measures, open questions, go / no-go decision; for a small change, a short note or none ([stage 1](AI-SDLC.md#stage-1--assisted-requirements-engineering)) | Stakeholder confirms scope, priority, testability, and unresolved decisions; a named owner records GO, CONDITIONAL GO, NO-GO or DEFER | Product, design, architecture, security, evaluation |
| 2. Specification | Approved requirements with a GO or CONDITIONAL GO decision, codebase/platform evidence | `spec.md`, ADRs, contracts, acceptance criteria | Owners review architecture, interfaces, data, identity, operations, and risks | Implementation, testing, security, operations |
| 3. Context engineering | Current project docs/code/decisions and task | `context-map.md`, selected task context, handoff | Another agent can reconstruct task, sources of truth, constraints, and checks | All agents and reviewers |
| 4. Agentic development / harness | Specification, task, permissions, context | `agent-execution.md`, implementation plan (`docs/plans/`), code/config changes, verification report | Scope and permissions respected; required checks and human approvals completed | Review, testing, release |
| 5. Testing and evaluation | Acceptance criteria, code, evaluation data | `test-evaluation.md`, test/eval evidence, regression records | Defined thresholds met; failures and limitations visible; release owner approves | Product owners, developers, operations |
| 6. Safety and security | Architecture, data flows, threats, deployment | `security-threat-model.md`, controls, findings, residual-risk record | Controls verified; severe risks resolved or formally accepted | Implementation, release, operations, incident response |
| Feedback loop | Usage/quality/reliability/security/cost telemetry and incidents | Updated requirements/specs/evaluations and corrective tasks | Findings are triaged, owned, and tracked to closure | Next lifecycle iteration |

## Traceability convention

Use stable identifiers (`REQ-###`, `NFR-###`, `DES-###`, `AC-###`, `TEST-###`, `THR-###`, `CTRL-###`) where useful. Maintain links rather than copying the same decision into multiple documents. A requirement without an acceptance check, or a threat without a mitigation/acceptance owner, should be visible as incomplete. `python scripts/trace_check.py <project>` reports these gaps, for `REQ-###` and `NFR-###` alike, and does not count a placeholder such as `[owner]` or `TBD` as a threat's control or owner. It also reports a requirement row that still holds template text in brackets, and an `NFR-###` without a target. It reads a project's `requirements.md`, `spec.md` and `security-threat-model.md`, and exits with 1 when it finds any, so it can run in CI.
