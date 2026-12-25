# Agent Factory AI-SDLC

This lifecycle gives AI agents and human stakeholders shared stages, artifacts, and review gates. It is iterative: evidence from implementation, evaluation, monitoring, incidents, and user feedback can send work back to an earlier stage.

## Operating principles

1. Humans own product intent, risk acceptance, and approval of consequential decisions.
2. Agents may analyze, propose, implement, and verify within explicitly granted authority; they do not gain permissions from prose.
3. Keep authoritative project decisions in versioned artifacts, not only in chat history.
4. Select task-relevant context and skills; avoid loading every document into every prompt.
5. Make claims testable and trace them from need to design, implementation, verification, and monitoring.
6. Treat model output, retrieved content, repository files, and tool results as untrusted until checked.
7. Record uncertainty, evidence, and failures. Do not present an unverified result as successful.

## Stage 1 — Assisted requirements engineering

**Purpose:** Turn a user or business problem into reviewed, measurable, and appropriately scoped requirements.

**Inputs:** User/stakeholder statements, observed workflows, current-system evidence, business goals, constraints, and known risks.

**Activities:** Clarify users and needs; map workflows; distinguish outcomes from proposed solutions; elicit functional and non-functional requirements; identify assumptions, dependencies, exclusions, privacy/security/regulatory needs; define measurable success criteria; prioritize and resolve conflicts with stakeholders.

**Artifact:** Project `requirements.md`, based on `templates/requirements.md`.

**Gate:** A stakeholder confirms the problem, users, scope, priorities, constraints, success measures, and unresolved questions. Requirements are testable or explicitly marked as discovery work. A named owner records a go / no-go decision (GO, CONDITIONAL GO, NO-GO or DEFER) with the reason, in section 11 of the requirements template. Stage 2 starts only after GO or CONDITIONAL GO.

**Small changes:** Scale this stage to the request. A clear, contained, easily undone change needs no requirements document. A bounded change to something that exists can use a short note with the problem, behaviors, acceptance checks, and exclusions; the requester's confirmation is then the go decision. Risk outranks size: work that affects personal or sensitive data, access rights, money, legal or safety duties, or decisions about people, or that cannot be undone, goes through the full stage. The `requirements-discovery` skill describes how to choose.

## Stage 2 — Specification-driven design

**Purpose:** Define a design that is specific enough to guide implementation and verification before code is delegated.

**Inputs:** Approved requirements with a GO or CONDITIONAL GO decision, existing architecture/code, platform constraints, and relevant domain knowledge.

**Activities:** Select architecture and record alternatives/trade-offs; define components and trust boundaries; specify data entities/schema and lifecycle; define API/event contracts and errors; describe identity and authorization; address scalability, availability, observability, privacy, security, and migrations; derive acceptance criteria and test cases.

**Artifacts:** Project `spec.md`, based on `templates/specification.md`, and an architecture decision record for each significant decision, based on `templates/adr.md`.

**Gate:** Design decisions are reviewed by the responsible owners; requirement-to-design-to-acceptance traceability is present; security and operational risks have owners or explicit follow-up.

## Stage 3 — Context engineering

**Purpose:** Provide the right authoritative information to the right agent or task at the right time.

**Inputs:** Requirements, specification, source code, ADRs, operational docs, test results, and task state.

**Activities:** Maintain a concise context map; distinguish authoritative current docs from examples, generated content, and stale notes; select only task-specific files; summarize long histories with decisions, evidence, open questions, and next actions; isolate unrelated tasks/agents; inspect context for gaps, contradictions, and cost.

**Artifacts:** Project `context-map.md`, task-specific context bundles, and handoff notes, based on `templates/context-map.md` and `templates/handoff.md`.

**Gate:** A new agent can identify the task, source of truth, constraints, relevant files, known risks, and verification steps without relying on hidden chat history.

### Context precedence and freshness

For project-specific decisions, use this precedence unless the project explicitly defines another:

1. Explicit, current human-approved decisions and requirements.
2. Current specification/ADR and documented project policies.
3. Current source code, schemas, tests, and observed system behavior (evidence; may reveal drift from docs).
4. Current task plan and handoff summary.
5. Older chat summaries, scratch notes, examples, or generated content.

If authoritative sources conflict, do not silently choose one: report the conflict, cite the sources, and ask the decision owner. Add owner, status, and last-reviewed date to high-impact documents. A recent date alone does not make a document authoritative.

## Stage 4 — Agentic development and harness engineering

**Purpose:** Run a controlled inspect-plan-implement-verify loop with explicit scope, tools, state, and recovery.

**Inputs:** Approved specification or issue, relevant context, repository conventions, test strategy, and granted tool permissions.

**Activities:** Inspect code and tests; identify uncertainty; propose bounded tasks and dependencies; request approval where required; make focused changes; run relevant checks; inspect diffs; report outcomes and residual risks. Use parallel agents only for independent work with clear ownership and merge/verification boundaries.

**Artifact:** Project `agent-execution.md`, based on `templates/agent-execution.md`, for what agents may do. An implementation plan for each change, based on `templates/implementation-plan.md` and saved in `docs/plans/`, for the test-first tasks that build it. Claude Code subagent definitions, when a project uses them, based on `templates/subagent.md`.

**Gate:** Scope, allowed tools/data, approval points, verification, and recovery are explicit. A human reviews consequential or high-risk changes as required by project policy.

### Harness boundary

A harness is the combination of model interface, tools, permissions, execution environment, state, feedback, and verification. Markdown can describe the required behavior but cannot implement or enforce isolation, access controls, timeouts, approval gates, or recovery. Verify those protections in the selected runtime, CI, and infrastructure.

## Stage 5 — Continuous testing and evaluation

**Purpose:** Verify both conventional software behavior and AI-system behavior with repeatable evidence.

**Inputs:** Acceptance criteria, source changes, expected user outcomes, representative datasets, and policy requirements.

**Activities:** Run unit/integration/system/accessibility/performance/security checks appropriate to the change; define an evaluation set and rubric for AI outputs; measure correctness, relevance, grounding, policy compliance, tool selection/use, and task completion where applicable; retain failures and regressions; monitor deployed behavior and feed findings into requirements/specs.

**Artifacts:** Project `test-evaluation.md`, evaluation cases, and results reports, based on `templates/test-evaluation.md`.

**Gate:** Required quality bars are measurable and met; evaluation limitations and failed cases are reported; release owners approve unresolved risk.

## Stage 6 — AI safety and security

**Purpose:** Identify and reduce risks from data, models, prompts, tools, dependencies, deployment, and human use.

**Inputs:** System specification, data flows, threat boundaries, model/provider details, tools and permissions, deployment topology, and applicable policy.

**Activities:** Threat model assets, actors, trust boundaries, abuse cases, and failure modes; assess prompt injection and untrusted retrieved content; constrain tools and data access; protect secrets and personal data; scan dependencies and code, for example with Agent Factory's security scan, which can also list the packages of a release (SBOM); review the code for what scanners miss, such as missing permission checks, for example with the `security-code-review` skill; follow each vulnerability until it is fixed with a regression test, for example with Agent Factory's register; optionally, with written authorization, attack a local test copy of the running application to prove which weaknesses can be used, for example with Agent Factory's penetration test; test what a misled agent can do with its tools and settings, for example with Agent Factory's AI agent security test; sandbox execution where appropriate; require human approval for high-impact actions; log safely; define incident response and residual-risk ownership.

**Artifacts:** Project `security-threat-model.md` and tracked security findings, based on `templates/security-threat-model.md`; when an agent reviewed the code, its findings and what it did not read; when a penetration test ran, its report and who authorized it; when agents work on the project, the report of the test of their settings.

**Gate:** Controls have implementation owners and verification evidence; residual risks have an authorized acceptor; high-severity findings are resolved or block release according to project policy.

## Feedback loop after release

Monitor product and operational signals tied to success criteria, including reliability, quality, user outcomes, security events, model/provider changes, and cost. Protect and minimize telemetry. Triage findings, preserve evidence, update evaluations, and reopen requirements/specifications when the product or risk assumptions change.
