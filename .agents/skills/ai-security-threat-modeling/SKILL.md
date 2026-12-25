---
name: ai-security-threat-modeling
description: Threat-models an application, AI feature, or coding agent, including who can attack, which rules must hold, data flows, prompts, retrieval, and tools; maps risks to controls and verification. Use for the security design of any system, AI feature reviews, or agent harness reviews. Not for finding flaws in code, active penetration testing, or fixing one known vulnerability.
---

# Security and AI threat modeling

## When to use

- Designing or reviewing an application that has accounts, private data, payments, or several customers, with or without AI.
- Designing or reviewing an AI feature that uses prompts, retrieval, tools, or external actions.
- Reviewing a coding-agent harness, its permissions, and its data access.
- Before release, when a feature handles sensitive data or can take actions on a user's behalf.

Do not use it to find flaws by reading code, which is covered by `security-code-review`, for active penetration testing, which needs explicit authorization and is covered by `penetration-testing`, for testing the settings of a coding agent by attack, which is covered by `agent-security-testing`, or for fixing one known, already-understood vulnerability.

## Workflow

1. Establish system purpose, assets, data classifications, actors, deployment boundaries, identities, and external actions, and for AI also the model and provider, retrieval sources, and tools. For each actor, write what they control and what they are trusted to do. Write the rules that must hold, and where each one is enforced.
2. Draw data and control flows and mark trust boundaries and privileged operations.
3. Analyze abuse cases as applicable. For any application: access to data of another user or tenant, broken login or session, skipped or repeated business rules, data leakage, privilege escalation, supply-chain compromise, denial of service, and unexpected cost. For AI also: prompt injection, untrusted retrieved content, unsafe tool invocation, poisoned memory, context that reaches another user, and an approval used for a different action. If the agent can move money or act for a person, also analyze unapproved payments, changed financial records, exposed account numbers, and messages sent in someone's name.
4. Map each material risk to preventive and detective controls, implementation owner, verification evidence, and residual risk.
5. Review least privilege, sandboxing, secret handling, data minimization, dependency and static analysis, human approval, audit, monitoring, and incident response. For payments, prefer a tool that only requests the payment, with a person releasing it. If the agent is meant to pay, the runtime must require a person's approval for each payment call.
6. Verify controls in the runtime, CI, identity system, or infrastructure. Distinguish implemented controls from policy text.
7. Escalate high-impact unresolved risks to the authorized owner; do not approve residual risk for them.

## Example

Weak threat entry:

```text
Risk: prompt injection. Mitigation: tell the model to ignore malicious instructions.
```

Reviewable threat entry:

```text
THR-003 Prompt injection through retrieved support tickets.
Path: attacker writes a ticket -> retrieval adds it to context -> model calls refund_order.
Impact: unauthorized refunds. Likelihood: medium (tickets are public input).
CTRL-005 refund_order requires human approval in the UI (enforced by the tool server; verified by test T-88).
CTRL-006 the agent's service account can refund at most 50 USD (enforced by the payments API).
Prompt wording: guidance only, not counted as a control.
Residual: low; accepted by: Head of Support; review on any new tool.
```

## Output

Give each threat a table row, with its ID first and its control and owner in their own columns, as in the template. The example above shows what a row must say, not its layout.

Use `templates/security-threat-model.md` when it is available in the current project or Agent Factory checkout. Do not assume the template is installed alongside this skill.

If the template is unavailable, produce a threat model containing:

- System purpose, assets, data classes, components, and trust boundaries.
- Actors, with what each one controls and is trusted to do, and the rules that must hold, with where each is enforced.
- Data and control flows, privileged operations, and for AI the model and provider, retrieval sources, and tools.
- Applicable threats and abuse cases with impact, likelihood or severity, and evidence.
- Controls with implementation owners, verification evidence, status, and residual risk.
- Privacy and data handling, security tests, incident response, and recovery.
- Explicit residual-risk acceptance authority and review trigger.
- Guidance for later security reviews: which findings are wanted, which are not and why, and what proof they need.

Keep assessed controls distinct from proposed or prose-only controls.

## Done when

- Every trust boundary that untrusted input crosses, including into a model or a tool, has at least one threat entry.
- Each material threat has a control with an owner, or an explicit risk acceptance by a named authority.
- Each control is labelled enforced (and where) or prose only; prompt wording is never counted as enforced.
- Each enforced control has verification evidence or a test that will produce it.
- Residual risks are listed with who may accept them and when to review.

## Boundaries

- Do not perform intrusive testing against systems without explicit authorization and scope.
- Do not disclose secrets or sensitive data in reports or prompts.
- Do not claim a system is secure or compliant solely because a checklist is complete.
