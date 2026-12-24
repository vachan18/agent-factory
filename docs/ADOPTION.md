# Adopting Agent Factory

## New project

1. Read the factory README and lifecycle matrix; choose the stages relevant to the project.
2. Copy the selected templates into the project and rename them to the agreed project names, commonly `requirements.md`, `spec.md`, `context-map.md`, `agent-execution.md`, `test-evaluation.md`, and `security-threat-model.md`.
3. Replace every placeholder with an approved decision, evidence, or explicit `TBD` with owner and due condition. Do not leave examples that could be mistaken for project facts.
4. Add the shared `AGENTS.md` guidance, then only the adapters supported by the agents actually used.
5. Copy or install only the relevant skills into supported agent skill locations. Keep the skill set small and discoverable.
6. Review permissions and security controls in the actual agent runtime and CI. Instructions alone do not enforce them. The [example hooks](../examples/hooks/) block a few high-risk actions in Claude Code and GitHub Copilot; review them before installing. `adopt.py --hooks` installs the hook for each `--agent` you name. The [example CI check](../examples/ci/) fails a pull request when the setup breaks the rules you pick, and the [secret scans](../security/secrets/) check commits for secrets. The [security scan](../security/scanners/) fails a pull request that adds a serious vulnerability, and the optional [penetration test](../security/pentest/) attacks a local test copy of the application to show which weaknesses can be used. The [security guide](../security/) shows all of them together.
7. Link requirements, decisions, acceptance criteria, tests, threats, and controls using stable identifiers where the project's complexity warrants it.

For a repeatable, non-destructive copy, use `python scripts/adopt.py <project-directory> --help`. Select only the required templates and skills, and specify `--agent copilot` or `--agent claude-code` for skill destinations. The default is a dry run; add `--apply` only after reviewing the proposed copies. Existing files and skill directories are skipped rather than merged or overwritten. With `--apply`, it records the skills and instructions it copied in `.agent-factory.json`, so `python scripts/check_updates.py <project-directory>` can later report which copies are out of date, and `python scripts/update_adopted.py <project-directory>` can update them with a preview, backups, and rollback. Add `.agent-factory-backup/` to the project's `.gitignore`. With `--agent copilot`, `--hooks` copies `guard.py` and its config to `.github/hooks/`; trust the project folder in Copilot CLI, or it skips the hook. With `--agent claude-code`, it copies `guard.py` to `.claude/hooks/` and creates `.claude/settings.json` with the hook config and matching `permissions.deny` rules; if that file exists, it is left unchanged and the settings to merge are printed. Hook copies are recorded under `hooks` in `.agent-factory.json`. The update scripts compare `guard.py` and replace it only if you have not edited it; a guard with your own rules is always kept. They never change `.claude/settings.json`; `health_check.py` lists what it misses. Selecting `--instructions` also copies the shared guidance, selected agent adapter, lifecycle guide, artifact matrix, and referenced template bundle.

For machine-wide use, install a skill in each agent's supported personal skill location as well as the factory source. Product locations differ; see [agent compatibility](AGENT-COMPATIBILITY.md). Personal copies are kept up to date by hand and can drift: `check_updates.py` and `update_adopted.py` are built for the copies in a project, not for personal skill folders.

### What to put in `AGENTS.md`

Agents read this file in every session, so keep it to what they cannot find out from the code. Fill in its "Project facts" section with exact commands and facts the code does not show.

Leave out:

- Descriptions of the folder structure or the stack. Agents read the code, and the description goes out of date.
- Rules a linter, formatter, hook or CI check can enforce. Set up the check instead.
- Words in capitals such as IMPORTANT or MUST. Write a plain sentence and give the reason, so the agent can tell where the rule applies.
- Fixes for one old mistake that no longer happens.
- Secrets, tokens and personal data.

Review the file when you change to a new model. In Claude Code 2.1.283 or later, `/doctor prompt-audit` checks your instructions and proposes edits. `update_adopted.py` keeps an `AGENTS.md` that you edited unless you pass `--replace-conflicts`.

## Existing project

1. Inventory its current instructions, specs, templates, skills, tests, and local conventions.
2. Compare rather than replace. Identify conflicts, duplicates, stale documents, and useful missing artifacts.
3. Propose a small change set and have the project owner review it.
4. Preserve local customizations and history. Resolve precedence conflicts explicitly; do not overwrite automatically.
5. Validate agent discovery and behavior in each supported tool and record the versions/surfaces tested.

## Ongoing maintenance

- Treat a factory update like a dependency update: review release changes and adopt intentionally.
- Keep project-specific decisions in the project; submit generally reusable improvements back to the factory.
- Record factory release/version and any local deviations in a project context map or equivalent.
- Re-review adapters when an agent product changes its supported paths, frontmatter, or loading behavior.

## Contribution checklist

- Is the change stage-mapped and consistent with the lifecycle guide?
- Are templates actionable, with placeholders for unknowns and explicit review gates?
- Are requirements/design/tests/security controls traceable without duplicating authority?
- Are skills focused, discoverable, and explicit about their trigger, inputs, outputs, and safety boundaries?
- Are agent-specific claims backed by current official docs and tested in the named product surface?
- Are actual-client tests recorded in the [compatibility test matrix](COMPATIBILITY-TESTS.md), with untested surfaces clearly labeled?
- Are links valid, examples clearly labeled, and any enforcement limitations stated?
