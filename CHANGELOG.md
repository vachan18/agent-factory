# Changelog

Notable changes to Agent Factory. Versions follow the policy in [VERSIONING.md](docs/VERSIONING.md).

## Unreleased

### Added

- A routing skill, `using-agent-factory`, and a SessionStart hook in the Claude Code plugin that adds it to Claude's context. The skill is a table of task kinds and the skill to load for each, with rules: load only the skills a task needs, in order when it needs several, none for a quick question or small edit, and the user's and project's instructions win. Its description asks Claude to load it only when it is unclear which skill applies, so it is not loaded on every prompt or on unrelated tasks; with the plugin, the hook has already put the table in context. A new agent eval case, `using-agent-factory-positive`, checks that Claude loads it when asked which skill to use, and routes a failing test to `debugging` and the pull request to `pr-ticket-quality`; it has not been run. The plugin's `hooks/hooks.json` runs `cat` on the skill file when a session starts, is cleared or is compacted (matcher `startup|clear|compact`). Claude Code adds a SessionStart hook's plain output to Claude's context. `cat` works in Git Bash, `sh` and PowerShell, the shells Claude Code runs hooks in, so the hook needs no Python. The skill is about 3,000 characters, which every session in a project with the plugin on pays for. `scripts/validate.py` now fails when the routing skill does not name every other skill, when a plugin hook names a file that does not exist, or when a file a SessionStart hook outputs reaches Claude Code's 10,000-character cap, past which only a preview is injected. Adopted with `adopt.py --skills using-agent-factory`, the skill is copied like any other, without the hook. The hook passes `claude plugin validate`, and its command was run by hand in Git Bash, `sh` and PowerShell. Whether its text reaches Claude in a live session, and whether Claude then routes tasks better, have not been tested yet.
- A Claude Code plugin. `.claude-plugin/plugin.json` makes the repository a plugin named `agent-factory` that provides the 14 skills in `.agents/skills/`, and `.claude-plugin/marketplace.json` lists it, so `/plugin marketplace add vachan18/agent-factory` and `/plugin install agent-factory@agent-factory` install it. Plugin skills are named with the plugin first, such as `/agent-factory:debugging`. The plugin has only the skills: templates, instructions, path-scoped rules, the example subagents and the guard hook still come from `adopt.py` or by hand, because projects are expected to edit them and Claude Code loads a plugin from its own copy. The example `reviewer` subagent preloads `code-review` by its bare name, and the plugin documentation does not say whether that finds a plugin skill. `docs/GETTING-STARTED.md` has a new section, "Install the skills as a plugin", that compares the plugin with `adopt.py --skills` and says to use one of them per project, since using both lists each skill twice. `scripts/validate.py` now fails when the plugin's version differs from `VERSION`, when its `skills` path is not a folder, or when the marketplace does not list the plugin from the repository root, or gives it a version of its own. `docs/VERSIONING.md` notes that plugin users get main-branch changes at the next release. The plugin passes `claude plugin validate` (with warnings that `CLAUDE.md` at the root is not loaded as plugin context and that it has no icon) and installs from a local folder in an isolated Claude Code configuration. Installing from GitHub, and whether Claude loads the skills on matching tasks, have not been tested in a live session yet.
- A go / no-go decision at the end of stage 1. `templates/requirements.md` has a new section 11. It asks five questions, each answered with evidence: is the problem worth solving now, can it be built, are the risks acceptable, does an open question block design, and what happens if it is not built. Then a named owner records GO, CONDITIONAL GO, NO-GO or DEFER with the reason, and lists conditions with owners and dates for a CONDITIONAL GO. Approving the requirements says they are right; this decision says whether to build them. `docs/AI-SDLC.md` and `docs/ARTIFACT-MATRIX.md` add it to the stage 1 gate and start stage 2 only after GO or CONDITIONAL GO. The `requirements-discovery` skill now answers the questions and leaves the decision blank for the owner, and `specification-design` mentions the decision where a project records one. In a project that copied these two skills, or ran `--instructions`, which copies the template and both documents, `check_updates.py` reports those files as outdated. The `requirements-discovery-positive` agent eval case checks for a go / no-go section; the eval has not been run with this change.

### Fixed

- The example guard hook (`examples/hooks/guard.py`) no longer blocks code that only looks like a secret file name: `process.env`, `import.meta.env`, `Deno.env` and `Bun.env`, and a jq filter such as `.data.key`. Before, `grep -rn process.env src/` and `jq .data.key` were blocked. The jq filter is the first word after `jq` that is not an option; with `-f` or `--from-file` nothing is skipped, and a secret file elsewhere in the command is still blocked.
- The guard now blocks commands it let through:
  - a shell wildcard that can match a secret file, such as `cat .env*` or `ls *.pem`. A wildcard with no letter or digit, such as `ls *`, is still allowed.
  - `~/.aws/credentials`, in the shell and in file tools. The example Claude Code config adds a `Read(~/.aws/credentials)` deny rule.
  - `git branch -D`, and `-d` with `--force`, which delete a branch even if it is not merged.
  - `docker compose down -v` / `--volumes`, and `docker-compose`, which delete the project's volumes.

  The hooks README lists the new rules, and a new limit: words such as `event.key` in `grep event.key src/` are still blocked, because the guard cannot tell them from file names. Hook copies are not updated by `update_adopted.py`: if you installed the guard, replace `.claude/hooks/guard.py` with this version, reapply your own changes, and add the new deny rule to `.claude/settings.json`.

- `trace_check.py` passed requirements that were never filled in. On the unfilled templates it reported the six threats but not `REQ-001` or `NFR-001`, because the specification template's row already names `DES-001`, `AC-001` and `TEST-001` and the check only looked for those IDs. It now also reports:
  - a requirement row in `requirements.md` or `spec.md` that still holds template text in brackets, such as `[observable behavior]` or `[component]`. A Markdown link is not template text.
  - a `REQ-###` with no requirement text.
  - an `NFR-###` with no target. A target marked as discovery work, with who sets it, passes; `TBD` on its own does not.

  Projects with filled-in documents may see new gaps if a row still has a placeholder.

## 0.6.0 - 2026-12-22

### Added

- A `subagent` template (`templates/subagent.md`) for designing a Claude Code subagent: its one job and when it stops, a decisions table, a read-only starting file to copy into `.claude/agents/`, a reference of the frontmatter fields, what is and is not enforced (`permissionMode` is often overridden by the main conversation; `memory` adds `Read`, `Write` and `Edit`), and checks to run. Fields were checked against the Claude Code subagent documentation on 2026-12-22; the starting file has not been tested in a live session yet. `adopt.py --templates subagent` copies it to `docs/agents/subagent-template.md`, not `.claude/agents/`, where Claude Code would load the unfilled template as an agent. `--instructions` also copies it to `templates/subagent.md`.
- Example Claude Code subagents in `examples/agents/`, made from the subagent template: `reviewer` (read-only; Claude passes it the diff, and it can preload the code-review skill), `verifier` (runs the project's documented checks and reports results; its `Bash` is not limited, which the README explains) and `researcher` (searches the codebase and the web and returns sources). Each lists its tools and cannot start other subagents. The README has install steps and limits. Not installed by `adopt.py`, and not yet tested in a live session. A test checks that each example has a `name` matching its file name, a description, an explicit `tools` list without `Agent`, and is listed in the README.
- Optional `SKILL.md` frontmatter fields are documented in `.agents/skills/README.md`: the four extra fields from the Agent Skills standard (`license`, `compatibility`, `metadata`, `allowed-tools`) and the fourteen Claude Code-only fields, such as `disable-model-invocation`, `user-invocable`, `context` and `paths`. It also covers what each does, that uploads to claude.ai and the Skills API fail on Claude Code-only fields, and that `allowed-tools` grants permission rather than restricting tools. Checked against both documents on 2026-12-22. `scripts/validate.py` now fails on an unknown field (Claude Code ignores a misspelled one without an error), on wrong values for the true/false fields, `context`, `effort` and `shell`, on `compatibility` over 500 characters, and on `agent` or `background` without `context: fork`. The library's own skills still use only `name` and `description`.
- Example path-scoped rules for Claude Code in `examples/rules/`: `testing`, `migrations` and `ci-workflows`. Each has a quoted `paths` list, so it loads only when Claude works on a matching file. The README covers how to write `paths`, when rules load (not when a shell command such as `sed -i` changes a file), and that rules are guidance, not enforcement. Checked against the Claude Code memory documentation on 2026-12-22; not yet tested in a live session. `adopt.py --rules <names>` copies them to `.claude/rules/`, skipping existing files. Like templates, the copies are not recorded, because projects are expected to change their paths. A test checks that each rule's frontmatter is only a quoted `paths` list and that the README lists it.
- A "Using Claude Code" section in `docs/GETTING-STARTED.md`: one table of the Claude Code pieces (`CLAUDE.md`, skills, path-scoped rules, subagents, the guard hook and deny rules), what each is for, how to add it with `adopt.py`, and whether Claude Code enforces it or it only guides the model. It also has one example command that adds several pieces at once, and says which pieces have been tested in a live session.

## 0.5.0 - 2026-12-21

### Added

- A `lint` job in CI runs `ruff check` and `mypy` on Python 3.10, with pinned versions. The rules are in a new `pyproject.toml`: ruff's default rule set, and mypy on `scripts/` and `examples/hooks/`. Tests are not type-checked, because they load scripts with `importlib`. Mypy's first run found no runtime bugs; the scripts got small annotation fixes and two renamed loop variables so they pass.
- `permissions.deny` rules in the example Claude Code config (`examples/hooks/claude-settings.json`), installed by `adopt.py --hooks`. `Read` rules block the same secret files as the guard, except `.env.example`, `.env.sample` and `.env.template`, and `Edit` rules block changes to the hook config. Claude Code enforces them itself, whatever the hook returns, so they still apply when the hook is broken. In the live test, Claude offered to skip a broken hook by reading the file another way. The hooks README describes the rules and their limits (some Bash commands can still read a denied file), and the live test has a new case 6 that checks them with the hook removed. Not yet tested in a live session.
- `"onFailure": "block"` on the hook in the example Claude Code config. Without it, a hook that cannot run at all, for example because `python3` is not found, lets every call through. Claude Code documents the field from version 2.1.295. The live test has a new case 7 that checks it. Not yet tested in a live session.

### Fixed

- `validate.py` did not check the `#section` part of a link, so a link to a renamed or missing heading passed. A link to another Markdown file, or `#section` on its own, must now match a heading in the target file, using GitHub's heading IDs (duplicates get `-1`, `-2`), or an `<a id>` / `<a name>` anchor. Links to other kinds of file, such as `script.py#L10`, are not checked.
- `validate.py` scanned every Markdown file under the repository, so a local `.venv/` or other ignored folder with broken links failed the check. In a git checkout it now skips files git ignores, and still checks new files that are not yet added. Outside a git checkout it scans every file, except `.git/`.
- `trace_check.py` counted any text in a threat's control or owner column as an answer, so a threat whose owner was still the template placeholder `[owner]`, or `TBD`, `TODO`, `unknown`, `?` or `-`, was not reported. Such a cell no longer counts, and the gap message says so. Text with more in it still counts, such as `TBD: security team decides by May`. A bare `N/A` still counts too, as before.
- `trace_check.py` ignored non-functional requirements: `NFR-###` rows in `requirements.md`, which the template has, were never checked. They are now traced like `REQ-###`: each needs a row in `spec.md` with a `DES`, an `AC` and a `TEST`, and an `NFR-###` in `spec.md` must be defined in `requirements.md`. A project with NFRs that are not in its spec will now see gaps it did not see before. The specification template's traceability table has an `NFR-001` example row, so unfilled templates still pass, and the artifact matrix lists `NFR-###`.
- The example guard hook blocked `rm -Force`, `rm -Verbose` and other PowerShell `rm` calls as a recursive delete, because its `rm` rule matched any single-dash flag containing an `r`. The rule now matches only a bundle of `rm`'s own short options that includes `-r` or `-R`, such as `-rf` or `-fR`. PowerShell's `rm -Recurse` (and `-r`, `-rec`) is still blocked by the `Remove-Item` rule.
- `check_updates.py` reported a project's own file at an adoption path, such as its own `CLAUDE.md`, as `DIFFERS` and exited with 1 on every run. `update_adopted.py` recorded the file with an unknown origin, so it stayed `DIFFERS`, which made the check unusable in CI. `update_adopted.py --keep-local <path> --apply` now marks such a file as the project's own. `check_updates.py` reports it as `LOCAL` without asking for action, and no update replaces it, even with `--replace-conflicts`. The mark is backed up like any other update and undone with `--rollback --apply`. The `DIFFERS` and `KEPT` messages name the option.
- The example guard hook let several destructive commands and hook-config changes through. Found by testing `guard.py` with commands it did not cover:
  - Destructive commands it now blocks: `Remove-Item` with an abbreviated `-Recurse` (`-r`, `-rec`) or through an alias (`ri`, `rm`, `del`, `erase`, `rd`, `rmdir`); cmd's `rmdir /s`, `rd /s`, `del /s` and `erase /s`; `git push` with combined short flags such as `-fu`; and a force push through a `+` refspec, such as `+main`.
  - Secret files: names ending in `.env`, such as `prod.env`. A matching `Read(*.env)` deny rule is added to the example config.
  - Hook config: shell commands that change it. The guard now blocks a redirect (`>`, `>>`) into the hook config, and file-changing commands such as `cp`, `mv`, `sed -i`, `Set-Content` and `Out-File` that name it. Before, only file-editing tools were blocked. Reading the config in the shell is still allowed.

- `check_updates.py` and `update_adopted.py` trusted the paths in a project's `.agent-factory.json`. A record whose `source` pointed outside the factory, such as `~/.ssh/id_rsa`, was reported as "outdated, safe to update", and `update_adopted.py --apply` copied that file into the project (the preview printed it as a diff). The record comes from the project, so a cloned repository could do this. Every script that reads the record now refuses it unless each `source` is a relative path to a file in a factory skill folder or an instruction file, and each destination is a relative path inside the project.
- `adopt.py --instructions` copied the factory's own `AGENTS.md` and `CLAUDE.md`, which hold rules for maintaining Agent Factory (such as updating `docs/GETTING-STARTED.md`, which is not copied). Projects now get `instructions/AGENTS.md` and `instructions/CLAUDE.md`, written for a project. For a project adopted earlier, `check_updates.py` reports an unedited `AGENTS.md` or `CLAUDE.md` as outdated, and `update_adopted.py` replaces it, keeping a backup. An edited copy is reported as a conflict and kept.

## 0.4.0 - 2026-12-21

### Added

- A manual test for GitHub Copilot in `docs/COMPATIBILITY-TESTS.md`: step-by-step checks in VS Code and Copilot CLI of whether a skill installed by `adopt.py` is discovered, loaded for a matching prompt, and left unused for an unrelated one, at both `.agents/skills/` and `.github/skills/`, with a results table. VS Code's skills reference lists only `.github/skills/` for Copilot, while `adopt.py` installs to `.agents/skills/`; the test checks which one VS Code reads.
- A live test of the example guard hooks in `docs/COMPATIBILITY-TESTS.md`, linked from `examples/hooks/README.md`: steps for Claude Code, Copilot in VS Code and Copilot CLI in a scratch project, checking that blocked calls are stopped, whether you and the agent see the guard's reason, that a wrong `guard.py` path blocks every call, and whether Copilot also runs the hook in `.claude/settings.json`, with a results table.
- `adopt.py --hooks` installs the example guard hook for Claude Code: it copies `guard.py` to `.claude/hooks/` and creates `.claude/settings.json` with the hook config. An existing `.claude/settings.json` is not changed; the hooks block to add is printed instead. The copies are recorded under `hooks` in `.agent-factory.json`, which `check_updates.py` and `update_adopted.py` do not read, so local changes to the guard rules are never replaced. `--hooks` with `--agent copilot` is refused, because the Copilot hook has not been tested in a live session.

### Changed

- Recorded a Claude Code skill retest in 2.1.353, isolated from personal skills, plugins and hooks with `CLAUDE_CONFIG_DIR`: `api-design` loaded automatically in 3 of 3 runs, with all four output checks met each time, and was not loaded for an unrelated prompt. The earlier failed run had 427 other skills loaded. `docs/AGENT-COMPATIBILITY.md` now cites the result.
- Recorded a live check of the Grep fix in Claude Code 2.1.353: Grep on `.env` is now blocked, and an ordinary Grep is allowed. A folder-wide Grep was not exercised, because Claude left `.env` out on its own.
- Recorded the first live test of the example guard hooks, in Claude Code 2.1.283 and 2.1.353. All five cases passed: reading `.env`, `rm -r` and changing the hook config were blocked with the guard's reason shown, an ordinary call was allowed, and a wrong `guard.py` path blocked covered calls. An extra case found that the Grep tool can read `.env`, because `Grep` is not in the hook's matcher. Copilot was not tested.
- Recorded the first GitHub Copilot skill test, in VS Code 1.151.1. `api-design` was discovered and loaded automatically from both `.agents/skills/` (where `adopt.py --agent copilot` installs it) and `.github/skills/`, and was not loaded for an unrelated prompt. Copilot CLI was not tested. `docs/AGENT-COMPATIBILITY.md` now cites the result, and the test steps mention the credits each prompt uses and what to do when `code` opens a different program.

### Fixed

- The example Claude Code guard hook did not cover the Grep tool, so Grep could read `.env` (found in a live test). `Grep` is now in the matcher, and `guard.py` also blocks a search whose file pattern (`glob`) can match a secret file, such as `*.env` or `*`. The hooks README lists what the matcher covers, and that a Grep over a whole folder with no file pattern is still allowed.

## 0.3.0 - 2026-12-20

### Added

- `scripts/trace_check.py`: reports traceability gaps in a project. Every `REQ-###` in `requirements.md` needs a row in `spec.md` with a `DES`, `AC` and `TEST`; every `REQ-###` in `spec.md` must be defined in `requirements.md`; every `THR-###` in `security-threat-model.md` needs a control or an owner. It reads only and exits with 1 when it finds a gap.
- Example guard hooks (`examples/hooks/`) for Claude Code and GitHub Copilot. `guard.py` blocks destructive shell commands, access to secret files, and changes to the hook configuration, with install and test steps and its limits. Not installed by `adopt.py`.
- `scripts/check_updates.py`: reports which skills and instructions a project copied are out of date. It compares the project's copy, the hash recorded at adoption, and the factory's file, and reports each as outdated, edited locally, changed on both sides, new in the factory, missing, or removed from the factory. Projects without a record get a plain comparison. It reads only and exits with 1 when something needs action.
- `scripts/update_adopted.py`: updates the skills and instructions a project copied. It previews with a diff by default. With `--apply` it replaces outdated copies and adds files new to adopted skills, after backing up each replaced file to `.agent-factory-backup/<time>/`, and updates the record. Files changed on both sides are kept unless `--replace-conflicts` is given; local edits, deleted files and files removed from the factory are left alone. `--rollback --apply` restores the last backup. For a project with no record, it records the files that match the factory and keeps differing files in the record with an unknown origin, so they stay visible.

### Changed

- `adopt.py --apply` records the skills and instructions it copies, with the factory version and a line-ending-independent hash of each file, in `.agent-factory.json` in the project. Templates copied with `--templates` are not recorded, because they become the project's own documents. An unreadable record stops `adopt.py` before it copies anything.
- The validator requires content under each required skill section, not just the heading. Blank lines, subheadings and HTML comments do not count; a code block does.
- The validator's action-pin check now follows the YAML forms workflows use: it ignores `uses:` text inside `run: |` scripts, and checks `uses:` values on the next line, in `|`/`>` blocks, and inside `{ ... }` mappings.

## 0.2.0 - 2026-12-20

### Added

- MIT license.
- This changelog.
- A getting-started guide for newcomers, linked from the README. The validator fails when its skill or template tables don't match the repository, and `AGENTS.md` tells agents to update it in the same change.
- Tests for `scripts/validate.py`.
- `scripts/agent_eval.py` and `tests/agent-evals/cases.json`: a runner that checks whether Claude Code discovers, loads and follows each skill. It previews by default and caps the cost of each live run. The first recorded run is in `docs/COMPATIBILITY-TESTS.md`.
- `debugging` skill: reproduce, isolate, find the root cause, write a failing test, fix, and verify. Listed in the skill index and getting-started guide, with an eval case.
- `code-review` skill: read the change in context, check correctness, security, tests and design, confirm each finding, and report findings by severity with location, evidence and a suggested fix. Listed in the skill index and getting-started guide, with an eval case. `pr-ticket-quality` now points to it for reviewing someone else's code.
- `release` skill: confirm what is included, check release gates, choose the version number, update the changelog, plan rollout and rollback, publish only after approval, and verify afterwards. Listed in the skill index and getting-started guide, with an eval case.
- The validator requires every skill to have `When to use`, `Example`, `Done when`, and a boundaries section, so new skills keep the same structure.
- The validator requires every GitHub Action in a workflow to be pinned to a full commit SHA.
- Dependabot (`.github/dependabot.yml`) checks the pinned GitHub Actions weekly and opens one grouped PR that updates the SHAs and version comments.
- ADR template (`templates/adr.md`, `--templates adr`) for recording one significant decision, its options, and consequences. The lifecycle guide, artifact list, and specification skill already referred to ADRs, but there was no template. A test now fails if any template is missing from `adopt.py`.
- `scripts/new_adr.py`: creates a project's next numbered ADR (`docs/adr/NNNN-<title>.md`) from the project's `docs/adr/template.md`, or the factory template if there is none, with the title, `Proposed` status and today's date filled in. It previews by default and never overwrites.
- All skills now have when-to-use and when-not-to-use guidance, a weak-versus-reviewable example, and a "Done when" checklist. `api-design`, `database-design`, and `ui-ux-accessibility` also gained a full output checklist.
- The validator rejects unquoted frontmatter values that contain `: `, which are invalid YAML.

### Fixed

- The `karpathy-guidelines` description was invalid YAML (an unquoted `: `); it is now quoted.
- The `karpathy-guidelines` credit now names Karpathy's post, and says the linked repository is a third-party summary that he did not write or endorse.
- The validator reported the wrong line for link errors that came after a code block.
- The validator accepted a skill whose multi-line `description: >` had no text. Multi-line descriptions are now read in full, and empty ones are rejected.
- `CLAUDE.md` told Claude Code to read skills from `.agents/skills/`, but `adopt.py` installs Claude Code skills in `.claude/skills/`.

### Changed

- CI now runs on Python 3.10, the minimum the README states, as well as 3.12.
- CI uses `actions/checkout@v7` and `actions/setup-python@v7`, which run on Node 24 instead of the deprecated Node 20.
- CI pins `actions/checkout` (v7.0.1) and `actions/setup-python` (v7.1.0) to full commit SHAs instead of the movable `v7` tag.

## 0.1.0 - 2026-12-20

First commit: six-stage AI-SDLC guide and artifact matrix, 11 skills, 7 project templates, entry points for GitHub Copilot and Claude Code, the `adopt.py` copy tool, the `validate.py` checker, tests, and the CI workflow.
