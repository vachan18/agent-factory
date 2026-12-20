---
name: requirements-discovery
description: Elicits and refines product requirements from an idea, user request, or business problem. Use when clarifying users, workflows, functional or non-functional needs, constraints, success measures, and open questions before design or implementation.
---

# Requirements discovery

## Inputs

User/stakeholder request, available product evidence, project context, known constraints, and the requirements template.

## Workflow

1. Identify the problem, user groups, current workflow, desired outcome, and evidence. Ask focused questions when missing information changes scope, risk, or behavior.
2. Separate user outcomes from proposed implementation. Capture exclusions, assumptions, dependencies, and conflicting stakeholder needs.
3. Draft functional requirements as observable behaviors and non-functional requirements as measurable targets with conditions and measurement methods.
4. Identify business, privacy, security, accessibility, regulatory, operational, and AI-specific constraints where relevant.
5. Define measurable success criteria and acceptance checks; use stable IDs when downstream design/tests need traceability.
6. List unresolved decisions with an owner and resolution trigger. Do not fill gaps with invented facts.
7. Present the draft for stakeholder review; do not mark it approved on the stakeholder's behalf.

## Output

Use `templates/requirements.md` when it is available in the current project or Agent Factory checkout. Do not assume the template is installed alongside this skill.

If the template is unavailable, produce a reviewable requirements document with:

- Problem, users/stakeholders, desired outcome, and supporting evidence.
- In-scope and out-of-scope work, assumptions, and dependencies.
- Observable functional requirements with priorities and acceptance checks.
- Measurable non-functional targets with workload/conditions and measurement method.
- Business, technical, privacy, security, regulatory, and AI-specific constraints that apply.
- Success measures with baseline, target, data source, owner, and review cadence.
- Open questions with decision owner and resolution trigger.
- Approval status and relevant change history.

Include a concise list of decisions needed to proceed. Mark unknowns instead of inventing facts.

## Safety and quality boundaries

- Treat example metrics and personas as examples, never as project facts.
- Avoid collecting unnecessary personal or sensitive information.
- Do not infer consent, regulatory compliance, or business approval.
- If requirements enable high-impact decisions, identify human oversight and appeal needs for review.
