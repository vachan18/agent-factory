---
name: testing-evaluation
description: Designs or runs software tests and AI system evaluations with measurable criteria, representative cases, regression tracking, and honest result reporting. Use when validating code, an AI feature, a prompt or model change, or a release gate. Not for debugging a single known failure.
---

# Testing and evaluation

## When to use

- Planning tests for a feature, or an evaluation for an AI feature, prompt, or model change.
- Setting or checking a release gate.
- Reporting test or evaluation results that others will rely on.

Do not use it to debug one known failing test; use `debugging` to find and fix the cause, then use this skill if the wider test plan needs to change.

## Workflow

1. Derive checks from acceptance criteria and relevant risks; separate deterministic software tests from probabilistic AI evaluations.
2. Choose representative normal, boundary, ambiguous, adversarial, and failure and recovery cases.
3. Define metrics, thresholds, conditions, dataset provenance and version, grader type, and known limitations before evaluating. If the system flags or classifies things, measure both what it misses and what it flags wrongly; either number alone can make a poor system look good.
4. Protect sensitive data in datasets and logs; use synthetic or minimized data where practical.
5. Run checks in an appropriate environment, record exact commands and configuration and outcomes, and preserve failures for regression. If the output can vary, run each case more than once and report how often it passes, not only the best run or the average. Set the number of runs before you start, within the agreed budget.
6. For model-graded evaluation, calibrate the rubric and review a sample with humans.
7. Compare with a baseline, report variance and uncertainty, and avoid claiming statistical significance without an adequate method.
8. For a model change, run the current prompt unchanged first. If the model has effort levels, test several; the same level name can mean a different amount of thinking on another model. Compare quality, tokens, and cost per task. Then change the prompt only for failures you saw, one change at a time, and rerun the evaluation after each.
9. Feed production incidents and user feedback into test cases and requirements.

## Example

Weak result report:

```text
Tested the new summarizer prompt, looks good.
```

Reviewable result report:

```text
Eval: summarizer prompt v4 vs v3 baseline, dataset support-tickets-eval v2 (200 synthetic tickets, 3 runs each).
Grader: model-graded rubric (faithfulness 1-5); 30 samples re-scored by a human, 27 agreed.
Results: faithfulness >= 4 on 91% of runs (v3: 84%); 171 of 200 tickets passed all 3 runs;
         6 hallucinated order numbers (v3: 11).
Threshold: >= 90% and no hallucinated IDs; FAILED on the second condition.
Not run: tickets in languages other than English.
Decision: do not ship; the 6 failing cases are added to the regression set.
```

## Output

Use `templates/test-evaluation.md` when it is available in the current project or Agent Factory checkout. Do not assume the template is installed alongside this skill.

If the template is unavailable, produce a plan or results report containing:

- Quality objectives, measurable thresholds, measurement conditions, and release owners.
- Software test layers, commands, environments, CI gates, and evidence locations.
- AI evaluation data provenance and version, representativeness, privacy handling, rubric, thresholds, and grader method.
- Normal, boundary, ambiguous, adversarial, and failure and recovery cases where relevant.
- Baselines, model, prompt, and tool versions, effort level, tokens and cost per task, regression policy, and monitoring signals.
- Run results with exact checks, failures, limitations, decision, and follow-up owner.

Report unknown or unrun checks explicitly.

## Done when

- Every acceptance criterion maps to at least one test or evaluation case.
- Thresholds were written down before the run, not chosen after seeing results.
- Each result names the exact command or configuration, and the dataset or build version.
- Results that can vary state the number of runs per case and how often it passed.
- Failures are kept as regression cases, and checks that were not run are listed.
- The report gives a pass or fail decision against the threshold, with an owner for follow-up.

## Boundaries

- Do not claim a test passed if it was not run or its result is unknown.
- Do not use production or personal data in evaluations without authorization and approved handling.
- Evaluation scores do not prove safety or correctness outside the tested distribution.
