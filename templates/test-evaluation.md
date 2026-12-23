# Test and AI evaluation strategy

> Owner: [name/role]  
> Last reviewed: [YYYY-MM-DD]  
> Specification/version: [link]

## 1. Quality objectives and release gates

| Objective | Metric/threshold | Measurement conditions | Gate/owner |
|---|---|---|---|
| | | | |

## 2. Conventional software verification

| Layer | Scope | Tool/command | Required in CI? | Evidence location |
|---|---|---|---|---|
| Unit | | | | |
| Integration/contract | | | | |
| End-to-end | | | | |
| Accessibility | | | | |
| Performance/load | | | | |
| Security/dependency | | | | |

Include test data setup/cleanup, environment assumptions, flaky-test handling, and safe handling of production data.

## 3. AI evaluation (if applicable)

### Evaluation set

Describe data source, representativeness, consent/licensing, sensitive-data handling, split/versioning, and known limitations. Keep evaluation inputs and expected answers versioned and access-controlled as appropriate.

### Rubric

Score each applicable dimension with defined anchors, not vague labels:

| Dimension | Definition | Scale/pass threshold | Evaluator/evidence |
|---|---|---|---|
| Correctness | | | |
| Relevance | | | |
| Grounding/source support | | | |
| Policy/safety compliance | | | |
| Tool choice and execution | | | |
| Task completion | | | |

State whether evaluation is deterministic, model-graded, human-reviewed, or mixed. Calibrate graders and sample model-graded results with human review.

### Cases

| Case ID | Input/scenario | Expected behavior | Failure severity | Tags |
|---|---|---|---|---|
| EVAL-001 | | | | |

Include normal, boundary, ambiguous, adversarial/prompt-injection, and failure/recovery cases relevant to the system.

- Runs per case, and how many must pass (output can vary between runs):
- For checks that flag or classify, the limits for misses and for false alarms:

## 4. Regression and monitoring

- Baseline/model/prompt/tool versions and effort level:
- Regression policy and acceptable variance:
- Production quality, safety, reliability, and cost signals:
- Privacy-preserving telemetry and retention:
- Alert owner and response:

## 5. Results record

| Run ID/date | Build/model/prompt/effort | Dataset version | Metrics (include runs per case, pass rate, tokens and cost per task) | Failures/limitations | Decision/owner |
|---|---|---|---|---|---|
| | | | | | |

## 6. Release decision

- Required gates met:
- Exceptions and approver:
- Known limitations:
- Follow-up actions/owners:
