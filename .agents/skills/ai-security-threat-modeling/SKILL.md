---
name: ai-security-threat-modeling
description: Threat-models AI-enabled applications, coding agents, prompts, retrieval, tools, and data flows; maps risks to controls and verification. Use for security design, AI feature reviews, or agent harness reviews.
---

# AI security and threat modeling

## Workflow

1. Establish system purpose, assets, data classifications, actors, deployment boundaries, model/provider, retrieval sources, tools, identities, and external actions.
2. Draw data/control flows and mark trust boundaries and privileged operations.
3. Analyze abuse cases including prompt injection, untrusted retrieved content, data leakage, unsafe tool invocation, privilege escalation, supply-chain compromise, denial of service, and unexpected cost as applicable.
4. Map each material risk to preventive/detective controls, implementation owner, verification evidence, and residual risk.
5. Review least privilege, sandboxing, secret handling, data minimization, dependency/static analysis, human approval, audit, monitoring, and incident response.
6. Verify controls in the runtime, CI, identity system, or infrastructure. Distinguish implemented controls from policy text.
7. Escalate high-impact unresolved risks to the authorized owner; do not approve residual risk for them.

## Output

Use `templates/security-threat-model.md` when it is available in the current project or Agent Factory checkout. Do not assume the template is installed alongside this skill.

If the template is unavailable, produce a threat model containing:

- System purpose, assets, data classes, actors, components, and trust boundaries.
- Data/control flows, privileged operations, model/provider, retrieval sources, and tools.
- Applicable threats/abuse cases with impact, likelihood or severity, and evidence.
- Controls with implementation owners, verification evidence, status, and residual risk.
- Privacy/data handling, security tests, incident response, and recovery.
- Explicit residual-risk acceptance authority and review trigger.

Keep assessed controls distinct from proposed or prose-only controls.

## Boundaries

- Do not perform intrusive testing against systems without explicit authorization and scope.
- Do not disclose secrets or sensitive data in reports or prompts.
- Do not claim a system is secure or compliant solely because a checklist is complete.
