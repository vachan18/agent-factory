# AI system security and threat model

> Owner: [name/role]  
> Status: Draft | Reviewed | Accepted | Superseded  
> Last reviewed: [YYYY-MM-DD]  
> Related specification: [link/version]

## 1. System and assets

- Purpose and deployment environment:
- Data/assets and classification:
- Users, operators, providers, and third parties:
- Model(s), prompts, retrieval sources, tools, and external actions:

## 2. Trust boundaries and data flows

Add a diagram and describe where user input, retrieved content, model output, tools, secrets, and sensitive data cross a boundary. Identify who can read, write, invoke, approve, and audit each component.

## 3. Threat and abuse cases

Consider at least the relevant cases below; mark non-applicable with rationale.

| ID | Asset/boundary | Threat or abuse case | Likelihood/impact | Existing control | Gap/owner |
|---|---|---|---|---|---|
| THR-001 | | Prompt injection / instruction override | | | |
| THR-002 | | Unauthorized tool/action or privilege escalation | | | |
| THR-003 | | Sensitive data disclosure or unsafe retention | | | |
| THR-004 | | Untrusted retrieval/output influencing decisions | | | |
| THR-005 | | Dependency, model, or supply-chain compromise | | | |
| THR-006 | | Abuse, denial of service, or unexpected cost | | | |
| THR-007 | | Agent moves money or changes financial records without a person's approval | | | |
| THR-008 | | Agent sends a message in a person's name that they did not approve, or hides that an assistant wrote it | | | |

## 4. Required controls and evidence

| ID | Control | Implementation owner | Verification/evidence | Status |
|---|---|---|---|---|
| CTRL-001 | Least privilege for tools, identities, and data | | | |
| CTRL-002 | Sandbox/isolation and bounded execution | | | |
| CTRL-003 | Secrets management and data minimization | | | |
| CTRL-004 | Dependency and static analysis checks | | | |
| CTRL-005 | Prompt-injection-aware handling of untrusted content | | | |
| CTRL-006 | Human approval for high-impact actions | | | |
| CTRL-007 | Safe audit logging, monitoring, and incident response | | | |
| CTRL-008 | Agent can only request a payment and a person releases it; if it is meant to pay, a person approves each payment call | | | |
| CTRL-009 | A person approves each message sent in their name, or the message says an assistant wrote it | | | |
| CTRL-010 | Full account, card, and government ID numbers are masked in output, files, and logs unless the task needs them | | | |

Do not treat prompt wording as an authorization control. Enforce access and approval in the runtime, identity layer, CI, or deployment platform.

## 5. Privacy and data handling

- Data collected and purpose:
- Data sent to model/provider/tools:
- Retention, deletion, residency, and access:
- Redaction/minimization and consent:
- Telemetry and audit-log protections:

## 6. Security verification

| Check | Method/tool | Frequency/gate | Evidence/result |
|---|---|---|---|
| Threat-specific tests | | | |
| Dependency/SBOM scanning | [for example the Agent Factory security scan, with `--sbom`] | | |
| Static analysis/secrets scanning | [for example the Agent Factory security scan] | | |
| Access-control and sandbox tests | | | |
| Penetration test of a test copy | [for example the Agent Factory penetration test; who authorized it] | | |
| Coding-agent settings: tools, MCP servers, skills, memory | [for example the Agent Factory AI agent security test, which uses no real model] | | |
| Prompt-injection/abuse evaluation | | | |

## 7. Incident and recovery plan

- Detection and escalation owner:
- Containment/disable/rollback mechanism:
- Evidence preservation and notification obligations:
- Recovery and post-incident review:

## 8. Residual risk and approval

| Risk ID | Residual risk | Mitigation or rationale | Accepting authority | Review trigger/date |
|---|---|---|---|---|
| | | | | |

List accepted scan findings and penetration-test weaknesses here too, with the ID from `.security/accepted.json`, and the `AF-VULN` number if the project keeps a register of vulnerabilities.
