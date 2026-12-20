---
name: testing-evaluation
description: Designs or runs software tests and AI system evaluations with measurable criteria, representative cases, regression tracking, and honest result reporting. Use when validating code, an AI feature, a prompt/model change, or a release gate.
---

# Testing and evaluation

## Workflow

1. Derive checks from acceptance criteria and relevant risks; separate deterministic software tests from probabilistic AI evaluations.
2. Choose representative normal, boundary, ambiguous, adversarial, and failure/recovery cases.
3. Define metrics, thresholds, conditions, dataset provenance/version, grader type, and known limitations before evaluating.
4. Protect sensitive data in datasets and logs; use synthetic or minimized data where practical.
5. Run checks in an appropriate environment, record exact commands/configuration and outcomes, and preserve failures for regression.
6. For model-graded evaluation, calibrate the rubric and review a sample with humans.
7. Compare with a baseline, report variance and uncertainty, and avoid claiming statistical significance without an adequate method.
8. Feed production incidents and user feedback into test cases and requirements.

## Output

Use `templates/test-evaluation.md` when it is available in the current project or Agent Factory checkout. Do not assume the template is installed alongside this skill.

If the template is unavailable, produce a plan or results report containing:

- Quality objectives, measurable thresholds, measurement conditions, and release owners.
- Software test layers, commands, environments, CI gates, and evidence locations.
- AI evaluation data provenance/version, representativeness, privacy handling, rubric, thresholds, and grader method.
- Normal, boundary, ambiguous, adversarial, and failure/recovery cases where relevant.
- Baselines, model/prompt/tool versions, regression policy, and monitoring signals.
- Run results with exact checks, failures, limitations, decision, and follow-up owner.

Report unknown or unrun checks explicitly.

## Boundaries

- Do not claim a test passed if it was not run or its result is unknown.
- Do not use production or personal data in evaluations without authorization and approved handling.
- Evaluation scores do not prove safety or correctness outside the tested distribution.
