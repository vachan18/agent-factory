---
name: requirements-discovery
description: Elicits and refines product requirements from an idea, user request, or business problem. Use when clarifying users, workflows, functional or non-functional needs, constraints, success measures, and open questions before design or implementation. Not for small, already well-defined code changes.
---

# Requirements discovery

## When to use

- Turning an idea, request, or business problem into reviewable requirements.
- A request is vague about who the users are, what success looks like, or what is in scope.
- Requirements exist but conflict, cannot be tested, or mix outcomes with solutions.

Do not use it for small changes whose behavior is already clear, such as a bug fix with a known expected result. Once requirements are approved, and the owner has recorded GO or CONDITIONAL GO where the project uses that decision, move to `specification-design`.

## Inputs

User or stakeholder request, available product evidence, project context, known constraints, and the requirements template when available.

## Choose the path first

Match the effort to the request. Look at the relevant code or product first, then pick one path, and tell the user which one and why in a sentence. They can change it.

| Path | When | What you produce |
|---|---|---|
| **Direct** | The behavior is clear, or one question makes it clear; the change is in one place and easy to undo | No document. State your understanding and how you will check it, then do the work. |
| **Short** | A bounded change to something that exists, with a few behaviors to agree on | A note of about a page, in the reply or the issue: problem, behaviors with acceptance checks, out of scope, open questions. The user's confirmation is the go decision. |
| **Full** | A new product, workflow, or user group; several teams or stakeholders; or any risk listed below | The full workflow below, with the requirements document and the go / no-go section. |

- **Risk outranks size.** Take the full path, even for a one-line change, if it affects personal or sensitive data, access rights, money, legal or safety duties, or decisions about people, or if it cannot be undone.
- **Split first.** If the request holds several independent projects, list them and agree which one to start with.
- **Move up when you learn more.** If a small request turns out to touch a listed risk or another team, say so and change to the larger path.
- If the user asks for a requirements document, or the project requires one, write it, whatever the size.

On the short path, use steps 1 to 3 and 6. If a real design choice remains afterwards, continue with `specification-design`.

## Workflow

1. Identify the problem, user groups, current workflow, desired outcome, and evidence. Ask focused questions when missing information changes scope, risk, or behavior.
2. Separate user outcomes from proposed implementation. Capture exclusions, assumptions, dependencies, and conflicting stakeholder needs.
3. Draft functional requirements as observable behaviors and non-functional requirements as measurable targets with conditions and measurement methods.
4. Identify business, privacy, security, accessibility, regulatory, operational, and AI-specific constraints where relevant.
5. Define measurable success criteria and acceptance checks; use stable IDs when downstream design or tests need traceability.
6. List unresolved decisions with an owner and resolution trigger. Do not fill gaps with invented facts.
7. Prepare the go / no-go decision: answer whether the problem is worth solving now, whether it can be built, whether the risks are acceptable, which open questions block design, and what happens if it is not built, each with evidence. Leave the decision (GO, CONDITIONAL GO, NO-GO or DEFER) for the named owner.
8. Present the draft for stakeholder review; do not mark it approved or record a decision on the stakeholder's behalf.

## Example

Choosing a path:

```text
Request: "People keep overwriting their exports. Can we fix that?"
Path: short. It changes one existing feature, touches no sensitive data, and is
      easy to undo, but the new file name needs agreeing.
Problem: every export is saved as data.csv, so a new one replaces the last.
Behavior: the file name includes the date and time, such as orders-20260302-1415.csv.
Check: two exports one minute apart leave two files.
Out of scope: choosing the folder; other file formats.
Open question: local time or UTC? Suggest local; you decide.
```

Weak requirement, which mixes a solution with an unmeasurable goal:

```text
Add Redis caching so the dashboard is fast.
```

Reviewable requirements:

```text
| ID | Requirement |
|---|---|
| REQ-004 | The dashboard shows the signed-in user's last 30 days of orders. |

| ID | Quality | Target | Condition | Measurement |
|---|---|---|---|---|
| NFR-002 | Load time | Under 2 s at p95 | Up to 10,000 orders | Real-user monitoring, 7 days |

NFR-002 baseline: unknown; owner: Platform team to measure by sprint 3.
Out of scope: changing how orders are stored.
Note: caching is one possible design; the choice belongs in the specification.
```

## Output

On the direct and short paths, produce only what the path table says.

On the full path, use `templates/requirements.md` when it is available in the current project or Agent Factory checkout. Do not assume the template is installed alongside this skill.

If the template is unavailable, produce a reviewable requirements document with:

- Problem, users and stakeholders, desired outcome, and supporting evidence.
- In-scope and out-of-scope work, assumptions, and dependencies.
- Observable functional requirements with priorities and acceptance checks.
- Measurable non-functional targets with workload or conditions and measurement method.
- Business, technical, privacy, security, regulatory, and AI-specific constraints that apply.
- Success measures with baseline, target, data source, owner, and review cadence.
- A go / no-go section: the questions from workflow step 7 answered with evidence, and an empty decision for the owner to record.
- Open questions with decision owner and resolution trigger.
- Approval status and relevant change history.

Include a concise list of decisions needed to proceed. Mark unknowns instead of inventing facts.

## Done when

On every path, the user knows which path you chose and why, and no listed risk was handled on a smaller one. On the short path, the user has confirmed the behaviors, their acceptance checks, and what is out of scope. On the full path:

- Each functional requirement describes observable behavior and has an acceptance check.
- Each non-functional requirement has a number, the conditions it applies under, and how it is measured, or is marked as discovery work.
- In-scope and out-of-scope lists are both present.
- Every unknown is listed as an open question with an owner, not filled with a guess.
- The go / no-go questions are answered with evidence, and the decision is left blank for the named owner.
- The document is marked as a draft for stakeholder review, not as approved.

## Safety and quality boundaries

- Treat example metrics and personas as examples, never as project facts.
- Avoid collecting unnecessary personal or sensitive information.
- Do not infer consent, regulatory compliance, or business approval.
- If requirements enable high-impact decisions, identify human oversight and appeal needs for review.
