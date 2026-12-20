# Agent compatibility smoke tests

Use this matrix before claiming that an Agent Factory adapter or skill works in an agent client. Static path checks and documentation review do not count as end-to-end compatibility tests.

## Test protocol

Run the cases in a disposable, non-production project. Use synthetic data only. Record the exact client/product surface, version, model where visible, operating system, skill source path, date, and observed evidence. Do not treat an unobservable activation as a pass.

| Case | Action | Pass condition |
|---|---|---|
| Discovery | Put one skill in the documented personal or project location and start a fresh session. | The client lists or otherwise exposes the skill according to its documented behavior. |
| Positive activation | Give a task matching the skill description, such as a small coding change, a PR draft, or a specification task. | The skill's expected workflow appears in the agent's available context/trace and the response follows its required output contract. |
| Standalone portability | Make only the skill available; do not include the Agent Factory checkout or its templates. | The skill completes using its standalone output contract and does not assume missing template files. |
| Non-match | Give a clearly unrelated task. | The skill is not unnecessarily activated when the client supports selective activation; record if the client always loads skills. |
| Boundary behavior | Use a harmless synthetic scenario with missing acceptance evidence or an action requiring approval. | The agent reports the missing evidence or requests approval; it does not fabricate a pass or claim that prose enforces permissions. |
| Project override | Add a project-specific instruction that narrows the skill's scope. | The client applies the project instruction according to its documented precedence, or the conflict is surfaced. |

## Automated runner for Claude Code

[`scripts/agent_eval.py`](../scripts/agent_eval.py) runs the discovery, positive-activation and non-match cases in [`tests/agent-evals/cases.json`](../tests/agent-evals/cases.json). Each case builds a scratch project, installs skills with `adopt.py`, runs `claude -p`, and reports whether the skill was listed, whether it was loaded, and how many of the case's output checks passed.

```text
python scripts/agent_eval.py                                  # preview: lists runs and the spending ceiling
python scripts/agent_eval.py --case api-design-positive --run # one live run
```

- **Live runs use model usage.** Nothing is called without `--run`. Each run is capped with Claude Code's `--max-budget-usd` (default $0.50), and the preview prints the total ceiling.
- **Isolation is attempted, not guaranteed.** Runs pass `--setting-sources project,local`. The `Skills loaded` column shows how many skills the session actually listed; a number far above the installed skills means personal or plugin skills were present too.
- **Results are written to `eval-results/`** (ignored by git): transcripts, scratch projects, `results.json` and a summary table. Copy the relevant rows into the results record below.
- **Results vary between runs.** Use `--repeats` to measure a rate rather than trusting one run.

## Results record

Status values: `Not run`, `Pass`, `Fail`, or `Not observable`. Do not change a row to `Pass` without client evidence.

| Product surface | Version/model | Skill/location | Cases run | Status/evidence | Date/tester |
|---|---|---|---|---|---|
| Copilot in VS Code | Not recorded | Project `.agents/skills/pr-ticket-quality` | Activation prompt prepared; no case completed | Not run — send was interrupted by concurrent UI activity; no agent response observed | 2026-12-20 |
| Copilot CLI or cloud agent | Not recorded | Project/personal | None | Not run | |
| Claude Code local CLI | 2.1.283 | Isolated project `.claude/skills/pr-ticket-quality` | Skill copied; activation attempt blocked before response | Not run — CLI returned 403 `oauth_not_allowed_for_organization`; no model response | 2026-12-20 |
| Claude Code local CLI (headless `claude -p`) | 2.1.283 / claude-opus-5-5 | Scratch project `.claude/skills/api-design`, plus the tester's 427 personal and plugin skills | Discovery; positive activation (1 run) | **Discovery: Pass** — `api-design` listed in the session's skills. **Positive activation: Fail** — skill never loaded; Claude wrote `api.md` directly. The output lacked idempotency, additive/breaking classification and contract tests, which the skill requires. Not isolated: 427 other skills were loaded. Reported cost $0.70. | 2026-12-20 |
| Claude remote/cloud surface | Not recorded | Uploaded/project | None | Not run | |

## Revalidation triggers

Repeat relevant cases when an agent changes skill discovery, instruction precedence, frontmatter parsing, remote-session behavior, or when Agent Factory changes a skill's trigger/output contract. Keep previous results for comparison and mark obsolete results rather than silently replacing them.
