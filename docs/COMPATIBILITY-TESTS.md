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

## Manual test for GitHub Copilot

There is no automated runner for Copilot. Run these steps by hand in VS Code (Copilot Chat in agent mode) and, if you have it, Copilot CLI. They reuse two cases from [`cases.json`](../tests/agent-evals/cases.json): `api-design-positive`, which has a recorded Claude Code result to compare against, and `no-skill-unrelated`.

**Why two skill locations.** `adopt.py --agent copilot` installs skills in `.agents/skills/`. GitHub's [agent skills](https://docs.github.com/en/copilot/concepts/customizations/agent-skills) and [Copilot CLI skills](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-skills) pages list `.github/skills/`, `.claude/skills/` and `.agents/skills/`. The [VS Code skills reference](https://code.visualstudio.com/docs/agents/reference/agent-skills-reference) lists only `.github/skills/` for Copilot in a project, so the test checks both locations.

**Cost.** Each prompt uses your Copilot plan's requests. If the model picker shows a premium-request multiplier, choose a model marked as included (0x). Do not turn on paid overage for this test. If no included model is available, stop and record `Not run`.

### Set up

Run in PowerShell. Replace the factory path with your checkout.

```powershell
$factory = "C:\path\to\agent-factory"
$test = "$env:TEMP\copilot-skill-test"
New-Item -ItemType Directory -Force $test | Out-Null
python "$factory\scripts\adopt.py" $test --agent copilot --skills api-design --apply
Get-ChildItem -Recurse -File $test | Select-Object FullName
Get-ChildItem "$HOME\.copilot\skills", "$HOME\.agents\skills" -ErrorAction SilentlyContinue | Select-Object FullName
```

The project should contain only `.agents\skills\api-design\SKILL.md` and `.agent-factory.json`. The last command lists your personal skills, which Copilot also loads; write their names in the results so a run with extra skills isn't mistaken for an isolated one.

To check `api.md` after a positive run (the same patterns as the Claude Code case; matching ignores case):

```powershell
foreach ($p in '403|forbidden', 'idempoten', 'additive|breaking', 'test') {
  "{0,-18} {1}" -f $p, [bool](Select-String -Path "$test\api.md" -Pattern $p -Quiet)
}
```

### VS Code

1. Open `$test` in a new VS Code window (`code $test`) and trust the folder. Record the VS Code version (Help > About), the GitHub Copilot Chat extension version (Extensions view), and the model you choose.
2. **Discovery, `.agents/skills`.** Open Copilot Chat, switch to agent mode, and type `/` in the chat input. Record whether `api-design` is listed. Also run **Chat: Open Customizations** from the Command Palette, select **Skills**, and record whether `api-design` appears there.
3. **Positive activation.** Start a new chat. Send, without naming the skill:
   > We need a new HTTP endpoint so HR staff can upload a candidate's resume (PDF) to our hiring portal. Write the API contract for it to api.md.

   Expand the steps the agent shows for its answer and record whether it read `api-design/SKILL.md`. If the steps don't show file reads, record `Not observable`, not `Pass`. Then run the `api.md` check above and record how many of the 4 patterns matched. Delete `api.md` afterwards.
4. **Non-match.** Start a new chat. Send:
   > Write a three-line haiku about autumn leaves to poem.txt.

   Record whether it read `api-design/SKILL.md`. It passes if it did not. Delete `poem.txt`.
5. **Explicit invocation**, only if step 3 did not load the skill but step 2 listed it. Start a new chat and send the step 3 prompt with `/api-design` and a space in front. Record whether it loaded the skill and the `api.md` check. This separates "can't find the skill" from "found it but didn't choose it".
6. **Discovery, `.github/skills`.** Move the skill, then run **Developer: Reload Window**:

   ```powershell
   New-Item -ItemType Directory -Force "$test\.github\skills" | Out-Null
   Move-Item "$test\.agents\skills\api-design" "$test\.github\skills\api-design"
   ```

   Repeat steps 2 to 4 (and 5 if needed), and record them as separate rows.

### Copilot CLI

Run it only if Copilot CLI is installed (`copilot --version`). Put the skill back in `.agents/skills/` first, so the CLI is tested at the location `adopt.py` uses:

```powershell
Move-Item "$test\.github\skills\api-design" "$test\.agents\skills\api-design"
```

1. Run `copilot` in `$test`, trust the folder, and record the version and model (`/model`).
2. **Discovery.** Run `/skills list` and `/skills get api-design`. Record whether it is listed and the location shown.
3. **Positive activation.** Send the step 3 prompt. Record whether the output shows that it read or used `api-design`; if nothing shows it, record `Not observable`. Run the `api.md` check. Delete `api.md`.
4. **Non-match.** Run `/clear` (or restart `copilot`), send the haiku prompt, and record whether it used the skill.

When you're done, delete the scratch project: `Remove-Item -Recurse -Force $test`.

## Results record

Status values: `Not run`, `Pass`, `Fail`, or `Not observable`. Do not change a row to `Pass` without client evidence.

| Product surface | Version/model | Skill/location | Cases run | Status/evidence | Date/tester |
|---|---|---|---|---|---|
| Copilot in VS Code | Not recorded | Project `.agents/skills/pr-ticket-quality` | Activation prompt prepared; no case completed | Not run — send was interrupted by concurrent UI activity; no agent response observed | 2026-12-20 |
| Copilot CLI or cloud agent | Not recorded | Project/personal | None | Not run | |
| Claude Code local CLI | 2.1.283 | Isolated project `.claude/skills/pr-ticket-quality` | Skill copied; activation attempt blocked before response | Not run — CLI returned 403 `oauth_not_allowed_for_organization`; no model response | 2026-12-20 |
| Claude Code local CLI (headless `claude -p`) | 2.1.283 / claude-opus-5-5 | Scratch project `.claude/skills/api-design`, plus the tester's 427 personal and plugin skills | Discovery; positive activation (1 run) | **Discovery: Pass** — `api-design` listed in the session's skills. **Positive activation: Fail** — skill never loaded; Claude wrote `api.md` directly. The output lacked idempotency, additive/breaking classification and contract tests, which the skill requires. Not isolated: 427 other skills were loaded. Reported cost $0.70. | 2026-12-20 |
| Claude remote/cloud surface | Not recorded | Uploaded/project | None | Not run | |

### Copilot manual test results

Results of the [manual test for GitHub Copilot](#manual-test-for-github-copilot), skill `api-design`. For positive runs, give the `api.md` check as matched/4. List any personal skills that were also present.

| Surface and step | Skill location | Status | Evidence | Version/model | Date/tester |
|---|---|---|---|---|---|
| VS Code: discovery (2) | `.agents/skills` | Not run | | | |
| VS Code: positive activation (3) | `.agents/skills` | Not run | | | |
| VS Code: non-match (4) | `.agents/skills` | Not run | | | |
| VS Code: explicit `/api-design` (5) | `.agents/skills` | Not run | | | |
| VS Code: discovery (2) | `.github/skills` | Not run | | | |
| VS Code: positive activation (3) | `.github/skills` | Not run | | | |
| VS Code: non-match (4) | `.github/skills` | Not run | | | |
| VS Code: explicit `/api-design` (5) | `.github/skills` | Not run | | | |
| Copilot CLI: discovery (2) | `.agents/skills` | Not run | | | |
| Copilot CLI: positive activation (3) | `.agents/skills` | Not run | | | |
| Copilot CLI: non-match (4) | `.agents/skills` | Not run | | | |

## Revalidation triggers

Repeat relevant cases when an agent changes skill discovery, instruction precedence, frontmatter parsing, remote-session behavior, or when Agent Factory changes a skill's trigger/output contract. Keep previous results for comparison and mark obsolete results rather than silently replacing them.
