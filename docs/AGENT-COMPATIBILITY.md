# Agent compatibility

The canonical guidance is the project instructions in `instructions/` (copied into a project as `AGENTS.md` and `CLAUDE.md`), the lifecycle documents in `docs/`, templates in `templates/`, and skills in `.agents/skills/`. Agent-specific files are thin entry points; their presence does not prove that a particular client loads or activates them.

## Supported paths and evidence status

| Agent/client | Repository instructions | Skill locations | Current evidence |
|---|---|---|---|
| GitHub Copilot | `.github/copilot-instructions.md`; Copilot also documents `AGENTS.md` for agents | Project: `.github/skills/`, `.claude/skills/`, `.agents/skills/`. Personal: `~/.agents/skills/` or `~/.copilot/skills/`. | Paths checked against official documentation. In VS Code 1.151.1 (2026-12-21, one run each), `api-design` was discovered and loaded automatically from both project `.agents/skills/` and `.github/skills/`, and not loaded for an unrelated prompt; personal `~/.agents/skills/` was read too, although the VS Code reference lists only `.github/skills/`. Copilot CLI 1.0.129 (2026-12-23) also listed a skill in `.agents/skills/`; whether it loads one for a matching task has not been tested. See the [results](COMPATIBILITY-TESTS.md#copilot-manual-test-results). The cloud agent has not been tested. |
| Claude Code | `CLAUDE.md`. By default, `AGENTS.md` is read only when there is no `CLAUDE.md`, so the `CLAUDE.md` that `adopt.py` copies imports it with `@AGENTS.md` (documentation checked 2026-12-22; confirmed in Claude Code 2.1.355 by reading the request it sends) | Project: `.claude/skills/`. Personal: `~/.claude/skills/`. | Paths checked against official documentation. In Claude Code 2.1.353 (2026-12-21), isolated with `CLAUDE_CONFIG_DIR`, `api-design` was discovered and loaded automatically in 3 of 3 runs, and not loaded for an unrelated prompt. An earlier headless run with 427 other skills did not load it. In 2.1.357 (2026-12-23), `debugging`, `code-review` and `verification-before-completion` were each loaded in one run ([results](COMPATIBILITY-TESTS.md#skill-vs-baseline-results)). With the plugin in 2.1.358 (2026-12-26), the right skill was loaded in 8 of 8 cases, one run each ([results](COMPATIBILITY-TESTS.md#manual-skill-selection-results)), and `test-driven-development` in 10 of 15 runs of a small feature ([results](COMPATIBILITY-TESTS.md#skill-benchmark-results)). See the [results record](COMPATIBILITY-TESTS.md#results-record) for the other runs. |

Use the [compatibility test matrix](COMPATIBILITY-TESTS.md) to verify actual client behavior. “Documented path” means the product documentation describes that location; it does not mean Agent Factory has tested every client or version.

The example guard hook has its own [live test results](COMPATIBILITY-TESTS.md#guard-hook-live-test-results) for Claude Code, Copilot CLI and Copilot in VS Code.

## Using Claude Code and Copilot in one project

With `--agent claude-code --agent copilot`, `adopt.py` copies each skill twice: to `.claude/skills/` for Claude Code and to `.agents/skills/` for Copilot. Copilot reads both folders. This is what each client does with the two copies, from documentation and source code checked on 2026-12-22, not from a live test:

| Client | Two copies of a skill |
|---|---|
| Claude Code | Its documentation lists only `.claude/skills/` for project skills, so it sees one copy. |
| Copilot CLI | Uses the first copy found; `.agents/skills/` comes before `.claude/skills/` ([documentation](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference)). |
| Copilot in VS Code 1.151.1 | Skips a skill whose name it has already seen (read in the installed source code). Which copy it keeps was not tested. |
| Copilot cloud agent | Reads both folders. The documentation checked does not say how it handles duplicates. |

Edit both copies of a skill, or the agents will follow different versions. `update_adopted.py` updates each copy that you have not edited.

## What “automatic” means

- Skill discovery means the client can see a skill in a supported location.
- Skill activation is generally a model/client decision and may be best-effort; it is not guaranteed for every matching prompt.
- A repository rule or instruction file is still prompt context, not a technical authorization boundary.
- Use CI, required reviews, runtime permissions, or platform controls when behavior must be mandatory.

## Compatibility principles

- Verify current official documentation and test the actual version/surface before publishing a compatibility claim.
- Keep always-loaded entry points short. Link to detail rather than copying the whole library into every prompt.
- If an agent does not discover a skill automatically, either copy it to a documented supported path or explicitly direct the agent to read the relevant skill.
- Skills that reference factory templates must define a standalone output fallback; users may install the skill without installing the factory templates.
- Avoid symlinks as the only distribution mechanism; they can be fragile across Windows, Git hosting, remote agents, and archive downloads.
- Keep the canonical skill in Agent Factory. If you also keep copies in a personal skill folder, update them by hand: the update scripts are built for the copies in a project, not for personal skill folders.

## Official documentation checked

- [GitHub Copilot repository instructions](https://docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/add-custom-instructions/add-repository-instructions)
- [GitHub Copilot agent skills](https://docs.github.com/en/copilot/concepts/customizations/agent-skills)
- [Claude Code memory and instruction files](https://code.claude.com/docs/en/memory)
- [Claude Code skills](https://code.claude.com/docs/en/skills)
