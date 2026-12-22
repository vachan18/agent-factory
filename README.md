# Agent Factory

Agent Factory is a versioned library of AI-assisted software-development lifecycle guidance, project-document templates, and task-specific skills. It helps teams create consistent project context without pretending that one generic specification can describe every project.

**New to Agent Factory?** Read [Getting started](docs/GETTING-STARTED.md). It explains what this is and why to use it, and walks you through adding it to your project in about 10 minutes.

## What this repository provides

- A six-stage AI-SDLC workflow: assisted requirements, specification-driven design, context engineering, agentic development and harness guidance, continuous testing and evaluation, and AI safety/security.
- Copy-and-customize templates for project-specific artifacts.
- A small set of progressive-disclosure skills under `.agents/skills/`, which Claude Code can also install as a plugin: `/plugin install agent-factory@agent-factory` after `/plugin marketplace add vachan18/agent-factory`. See [Install the skills as a plugin](docs/GETTING-STARTED.md#install-the-skills-as-a-plugin).
- Thin agent entry points for GitHub Copilot and Claude Code.
- A safe adoption CLI for copying selected skills, templates, and instructions into an existing project, plus a check and a reviewed update tool for those copies.
- `scripts/trace_check.py`, which reports requirements and threats that are not traced to a design, test, control or owner, and requirements still holding template text or without a target.
- [Example guard hooks](examples/hooks/) for Claude Code and Copilot.
- [Example subagents](examples/agents/) for Claude Code: an implementer, a reviewer, a verifier and a researcher.
- [Example path-scoped rules](examples/rules/) for Claude Code: tests, database migrations and CI workflows.
- A documented release/versioning policy in [VERSIONING.md](docs/VERSIONING.md).

It does **not** automatically install or update itself in other repositories, run an agent harness, enforce security controls, or replace engineering judgment. Adoption and updates are reviewed copy operations that you run, not an automatic updater or executable harness.

Use Python 3.10 or newer to preview an adoption:

```text
python scripts/adopt.py C:\path\to\project --agent copilot --skills api-design --templates requirements specification
```

The CLI is a dry run unless `--apply` is provided. Existing files or skill directories are skipped, never overwritten. It records what it copied in `.agent-factory.json`; `python scripts/check_updates.py C:\path\to\project` later reports which copies are out of date, and `python scripts/update_adopted.py C:\path\to\project` updates them with a preview, backups, and `--rollback`. `--agent claude-code --hooks` installs the [example guard hook](examples/hooks/) in `.claude/hooks/`; if the project already has `.claude/settings.json`, it prints the settings to add (deny rules for secret files and the hook config, and the hooks block) instead of changing the file. Hook copies are recorded but not checked or updated, because projects are expected to adjust their rules. `--rules testing ci-workflows` copies [example path-scoped rules](examples/rules/) to `.claude/rules/`; like templates, they are not recorded. Run `python scripts/adopt.py --help` for all options. A GitHub Actions workflow is configured to check local Markdown file links and heading anchors, skill frontmatter/index consistency, and adoption behavior; run the same checks locally with `python scripts/validate.py` and `python -m unittest discover -s tests -v`. CI also runs `ruff check .` and `mypy` (settings in `pyproject.toml`).

## Start here

1. Read [the AI-SDLC guide](docs/AI-SDLC.md) and [the artifact matrix](docs/ARTIFACT-MATRIX.md).
2. For a new project, copy the relevant templates from `templates/` into that project and complete them with stakeholders. Do not copy blank factory documents as if they were project decisions.
3. Adopt the project instructions in `instructions/` (`AGENTS.md`, and `CLAUDE.md` for Claude Code) and only the agent-specific adapter files you need; `adopt.py --instructions` copies them. The root `AGENTS.md` and `CLAUDE.md` are rules for working on Agent Factory itself, not for your project. See [adoption guidance](docs/ADOPTION.md) and [agent compatibility](docs/AGENT-COMPATIBILITY.md).
4. Add only task-relevant skills to the project in a location supported by its coding agent. Do not load the entire skill library into every task.
5. For an existing project, review proposed additions and merge them with local instructions; never blindly overwrite project-specific context.

## Lifecycle at a glance

| Stage | Main artifact |
|---|---|
| 1. Assisted requirements engineering | `requirements.md` |
| 2. Specification-driven design | `spec.md` |
| 3. Context engineering | `context-map.md` and task context |
| 4. Agentic development and harness engineering | `agent-execution.md` and reviewed implementation plan |
| 5. Continuous testing and evaluation | `test-evaluation.md` and recorded results |
| 6. AI safety and security | `security-threat-model.md` and tracked mitigations |

Stages are iterative, not a one-way waterfall. Findings from tests, production monitoring, security review, or users can reopen requirements and specifications.

## Scope and limitations

Templates are prompts for project-specific decisions, not completed requirements or assurance. Agent instructions influence behavior but do not enforce permissions, sandboxing, approvals, or security controls. Implement and verify those controls in the actual toolchain and environment.

Skill discovery and automatic activation are also best-effort and vary by agent, client surface, and version. A skill being present in a supported directory does not guarantee that an agent will select it for every matching request. For mandatory behavior, add an enforceable control such as CI policy, required review, or platform configuration. See the [compatibility test matrix](docs/COMPATIBILITY-TESTS.md).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for the steps and checks, and [SECURITY.md](SECURITY.md) to report a security problem privately.

Keep the canonical guidance agent-neutral where possible. Update the lifecycle guide, relevant templates, skill index, and affected adapters together. Validate changes against the checklist in [adoption guidance](docs/ADOPTION.md), and verify product-specific conventions against the current official documentation before changing adapters.

### Use the skills while you work on this repository

To have Claude Code follow the skills in your checkout, start it from the repository root, or from the root of a worktree, with:

```text
claude --plugin-dir .
```

It loads the plugin from your working files for that session only, so edits to a skill apply without a release or a reinstall. To load it in every session, including in VS Code, run these once from the repository root:

```text
claude plugin marketplace add ./ --scope local
claude plugin install agent-factory@agent-factory --scope local
```

They write to `.claude/settings.local.json`, which git ignores because it holds the full path of your checkout. They apply only to sessions started at the root of that checkout, not in a subfolder or another worktree. Undo them with `claude plugin uninstall agent-factory@agent-factory --scope local`. If you also have the published plugin installed, turn it off here.

There is no shared `.claude/settings.json` for this: in Claude Code 2.1.355, a relative marketplace path (`.` or `./`) loaded no skills.
