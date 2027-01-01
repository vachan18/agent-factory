# Getting started with Agent Factory

New here? This page explains what Agent Factory is, why you might use it, and how to set it up in your own project in about 10 minutes. You do not need any AI-agent experience to follow it.

## What is Agent Factory?

AI coding assistants such as GitHub Copilot and Claude Code are fast, but they behave like a very quick new hire on their first day. They don't know how your team works, so they can guess requirements, skip tests, change more code than asked, or claim something works without checking.

Agent Factory gives them your team's playbook. It is a set of plain Markdown files that you copy into your project:

- **Instructions** (`AGENTS.md`, `CLAUDE.md`, `.github/copilot-instructions.md`). These are the files Copilot and Claude Code are documented to read at the start of a session; check that your agent picks them up (see [agent compatibility](AGENT-COMPATIBILITY.md)). They set the ground rules, such as "don't invent facts" and "ask before risky actions."
- **Skills** (`SKILL.md` files). These are short, focused how-to guides, such as "how to design an API" or "how to write a good pull request." The agent loads one only when the task matches it, so it isn't flooded with text it doesn't need.
- **Templates**. These are fill-in documents for requirements, specs, test plans, and security reviews, so important decisions get written down the same way every time.
- **A lifecycle**: six stages from idea to release. Each stage has a skill and a template.

There is no app to run and no service to sign up for. It's text that asks your AI assistant to work like an experienced teammate.

## Why use it?

| If you are a... | Agent Factory is meant to help you... |
|---|---|
| Junior developer | Get AI help that follows good habits by default: clear goals, small changes, real tests, and honest reports of what was and wasn't checked. |
| Senior developer or tech lead | Stop re-explaining the same expectations in every prompt. Give every agent the same written rules, including what it may do without asking. |
| Product manager or product engineer | Turn ideas into clear, testable requirements and specs before anyone builds, so the AI knows what to build. |
| Anyone reviewing AI-written code | Get pull requests that state what changed, why, how it was tested, and what wasn't tested. |

These are aims, not measured results. In our small tests, Claude Sonnet 5.6 did about as well without the skills; see the [results](COMPATIBILITY-TESTS.md#skill-benchmark-results).

## What's in this repository

| Path | What it is |
|---|---|
| [`.agents/skills/`](../.agents/skills/) | The skills, one folder each |
| [`templates/`](../templates/) | Fill-in project documents |
| [`instructions/`](../instructions/), [`.github/copilot-instructions.md`](../.github/copilot-instructions.md) | Agent instructions that `adopt.py --instructions` copies into your project |
| [`AGENTS.md`](../AGENTS.md), [`CLAUDE.md`](../CLAUDE.md) | Instructions for agents working on Agent Factory itself; not copied into projects |
| [`docs/AI-SDLC.md`](AI-SDLC.md) | The six-stage lifecycle explained |
| [`scripts/adopt.py`](../scripts/adopt.py) | A tool that copies what you pick into your project |
| [`scripts/check_updates.py`](../scripts/check_updates.py) | A check that tells you which copied skills and instructions, and the guard hook, are out of date |
| [`scripts/update_adopted.py`](../scripts/update_adopted.py) | A tool that updates those copies after showing a diff, backs up what it replaces, and can roll back. `--keep-local` marks a file as your own so it is left alone |
| [`scripts/new_adr.py`](../scripts/new_adr.py) | A tool that creates your project's next numbered ADR, such as `docs/adr/0001-use-postgresql.md` |
| [`scripts/trace_check.py`](../scripts/trace_check.py) | A check that reports requirements without a design, acceptance check or test, requirements still holding template text, non-functional requirements without a target, threats without a control or owner, and IDs it could not check because they are not in a table |
| [`scripts/drift_check.py`](../scripts/drift_check.py) | A check that reports documents that link to missing files, or name files that git history shows were deleted or renamed |
| [`scripts/health_check.py`](../scripts/health_check.py) | One report on your project's setup: copied files, instructions, skills, documents, traceability, outdated file references, and whether the guard hook is set up, works and is enforced |
| [`scripts/boundary_check.py`](../scripts/boundary_check.py) | A test of what Claude Code can really do with your project's settings: read files outside the project, SSH keys and cloud credentials, change workflows, reach the network, get more permissions, or leave a process behind. It uses a scratch copy, made-up secrets and no model |
| [`scripts/security_scan.py`](../scripts/security_scan.py) | A scan for vulnerabilities with Semgrep, Bandit, Gitleaks and Trivy, which you install yourself. It writes one report without duplicates, and a SARIF file for GitHub's Security tab. With `--base` it fails only on new serious findings, and with `--sbom` it also lists your packages (CycloneDX). With `--findings` the report also shows what an agent found by reading the code, which never fails the scan |
| [`scripts/vulnerabilities.py`](../scripts/vulnerabilities.py) | A register that gives each vulnerability a number that stays, such as `AF-VULN-001`, and follows it until it is fixed with a regression test. The scan then fails when it comes back. It also writes a security changelog |
| [`scripts/review_coverage.py`](../scripts/review_coverage.py) | A record of which code the `security-code-review` skill has read, so that the next review reads only what changed. The record stays on your computer |
| [`scripts/pentest.py`](../scripts/pentest.py) | An optional penetration test. It attacks a test copy of your application on this computer, with your written permission, and reports which weaknesses could actually be used, with the request that proves each one. It tests only `localhost` |
| [`scripts/agent_security.py`](../scripts/agent_security.py) | A test of what a misled Claude Code can do with your project's settings, for ten threats such as prompt injection, memory poisoning, unsafe MCP servers and malicious skills. It uses a scratch copy, made-up secrets and no model |
| [`examples/hooks/`](../examples/hooks/) | Example hooks for Claude Code and Copilot that block destructive commands, secret files, secrets in what the agent writes, changes to GitHub workflows, to accepted security findings and to the hooks themselves, hide secrets in tool output, and sandbox settings that make the operating system enforce the limits |
| [`examples/agents/`](../examples/agents/) | Example Claude Code subagents made from the subagent template: an implementer, a reviewer, a verifier and a researcher |
| [`examples/rules/`](../examples/rules/) | Example Claude Code rules that load only for matching files: tests, database migrations, CI workflows |
| [`examples/ci/`](../examples/ci/) | An example GitHub workflow that fails a pull request when the project's Agent Factory setup breaks the rules you pick |
| [`security/`](../security/) | Where to start with security: which check to use for what, and what each one needs |
| [`security/secrets/`](../security/secrets/) | An example git hook and GitHub workflow that look for passwords, tokens and keys in commits with Gitleaks |
| [`security/scanners/`](../security/scanners/) | An example GitHub workflow that runs the vulnerability scan on each pull request and every week, shows the findings in GitHub's Security tab and keeps an SBOM, and how to read, accept, sort and follow the findings |
| [`security/pentest/`](../security/pentest/) | How to write the tests for the penetration test, run it, read its report, and run it by hand in GitHub Actions |
| [`security/agent-security/`](../security/agent-security/) | What the AI agent security test covers, how to read its report and close the gaps, and an example GitHub workflow |
| [`security/policies/`](../security/policies/) | What blocks a change, who may accept a risk, and example files for both |
| [`docs/`](.) | Deeper guides: adoption, compatibility, versioning |

## Quick start (about 10 minutes)

### 1. Check what you need

- Git, and access to this repository.
- Python 3.10 or newer. Check with `python --version`, or `python3 --version` on macOS and Linux.
- An AI coding agent: GitHub Copilot (agent mode) or Claude Code.
- A project to add it to. A Git repository is best, so you can review and undo the changes.

**On macOS and Linux,** type `python3` instead of `python`. The Python that Apple provides can be older than 3.10; if so, install a newer one from [python.org](https://www.python.org/downloads/) or with Homebrew. This goes for every command in this guide.

**In every command,** replace `path/to/your-project` with your project's folder, such as `~/my-project`, or `C:\work\my-project` on Windows.

### 2. Get Agent Factory

```text
git clone https://github.com/vachan18/agent-factory.git
cd agent-factory
```

### 3. Preview what would be copied

Run this from the `agent-factory` folder. Replace `claude-code` with `copilot` if you use Copilot.

```text
python scripts/adopt.py path/to/your-project --agent claude-code --instructions --skills karpathy-guidelines pr-ticket-quality --templates requirements
```

Nothing is copied yet. You will see a list of `WOULD COPY:` lines and a summary.

### 4. Copy it for real

Run the same command with `--apply` at the end:

```text
python scripts/adopt.py path/to/your-project --agent claude-code --instructions --skills karpathy-guidelines pr-ticket-quality --templates requirements --apply
```

The tool never overwrites anything. If a file already exists in your project, it prints `SKIP (already exists)` and leaves your file alone.

What lands in your project:

- `AGENTS.md` and the agent's own file (`CLAUDE.md` or `.github/copilot-instructions.md`).
- The skills you chose. Claude Code skills go to `.claude/skills/`, and Copilot skills go to `.agents/skills/`.
- `docs/` and `templates/` reference copies that the instructions point to.
- `requirements.md` at the project root, ready to fill in.
- With `--hooks`, the [example guard hook](../examples/hooks/). For Claude Code, it is in `.claude/hooks/guard.py` and its config in `.claude/settings.json`, which also has deny rules for secret files and the hook config. If you already have that settings file, it is not changed; the tool prints the block to add. Read the hook's README before relying on it. To protect more files in your project, list them in [`guard-paths.txt`](../examples/hooks/README.md#secret-files). To let the agent delete build folders such as `node_modules`, list them in [`guard-delete.txt`](../examples/hooks/README.md#let-the-agent-delete-build-folders). `check_updates.py` reports when a newer `guard.py` is available. For Copilot, the guard and its config go in `.github/hooks/`. [Trust the project folder](../examples/hooks/README.md#install-for-github-copilot) in Copilot CLI; it skips the hook in a folder that is not trusted.
- With `--rules` and rule names, such as `--rules testing ci-workflows`, the [example path-scoped rules](../examples/rules/) in `.claude/rules/`. Claude Code loads each one only when it works on a matching file. Change their `paths` to match your project. They are not recorded in `.agent-factory.json`.
- `.agent-factory.json`, a record of the skills, instructions and hook files copied and the factory version. Commit it: `check_updates.py` uses it later to tell you which copies are out of date.

### 5. Review and commit

Open the new files and read them, especially `AGENTS.md`. Fill in its "Project facts" section with your test and build commands; see [what to put in `AGENTS.md`](ADOPTION.md#what-to-put-in-agentsmd). Edit anything that doesn't fit your team, then commit them like any other change.

### 6. Try it

Start a new agent session in your project, so it picks up the new files, and ask something that matches a skill:

- "Fix the crash when a user has no avatar." This should follow `karpathy-guidelines`: a small change, a test, and a report of what was and wasn't run.
- "Draft a pull request description for my current branch." This should follow `pr-ticket-quality`.

If the agent doesn't seem to use a skill, name it in your request: "Use the pr-ticket-quality skill to draft the PR description."

### 7. Check the setup

Run this from the `agent-factory` folder at any time. Unless you add one of the options below, it only reads your project:

```text
python scripts/health_check.py path/to/your-project
```

Each line is `OK`, `NOTE` (worth knowing) or `ACTION` (needs a change). It reports, for example, an outdated skill, a `CLAUDE.md` that does not import `AGENTS.md`, different copies of a skill for Claude Code and Copilot, a document that still has template text, a requirement without a test, a document that names a deleted or renamed file, or a guard hook that is installed but not registered, or switched off in another settings file. A template you just copied shows as `ACTION` until you fill it in. The command exits with code 1 when anything needs action, so a script or CI job can use it. To choose which findings fail a build, use `--profile basic`, `standard` or `strict`; the [example CI check](../examples/ci/) explains them and has a GitHub workflow to copy. The command only reads files; it cannot tell whether an agent follows them.

Files cannot prove that an agent runs the guard hook either. On a project you trust, add `--run-hook` to run the hook's command with two test calls, and `--live` to start Claude Code and see the guard stop a call. `--live` uses a stand-in for the model on your computer, so it is free and needs no login. See [Is it really enforced?](../examples/hooks/README.md#is-it-really-enforced)

To see what an agent can still do with your settings, run `python scripts/boundary_check.py path/to/your-project`. It tries to read made-up credentials, change workflows, reach the network and more, in a scratch copy, and lists what worked. It is free too. See [Check your boundaries](../examples/hooks/README.md#check-your-boundaries).

`python scripts/agent_security.py path/to/your-project` does that too, and also tests ten threats that only agents have: it plants hostile text, an MCP server and a skill, and reports what got through and how to close it. See the [AI agent security test](../security/agent-security/).

A copied file that differs from Agent Factory when there is no `.agent-factory.json` is a `NOTE` here, because it may be your own file. `check_updates.py` counts it as needing action.

To check only for outdated references, run `python scripts/drift_check.py path/to/your-project`. It needs a git repository. It finds deleted and renamed files in the git history. In a shallow clone (`git clone --depth`, or the default checkout in GitHub Actions) that history is missing, so it checks links but can miss a document that names a deleted or renamed file. It says so with a `NOTE`, which does not change the exit code. Run `git fetch --unshallow` first, or set `fetch-depth: 0` in CI. It skips changelogs, `docs/adr/`, `docs/plans/`, copied skills and `templates/`, because they describe the past or are not your own text. To keep a line that names a removed file on purpose, add `<!-- drift-ignore -->` to it. It checks that files exist, not that the text still describes them correctly.

## Which skill do I need?

Start with two or three skills; you can add more later. Loading every skill into every project adds noise.

| Skill | Use it when you... |
|---|---|
| `karpathy-guidelines` | Write, fix, refactor, or review any code. A good default for everyone. |
| `debugging` | Have a failing test, crash, error, or behavior that isn't what you expected. |
| `verification-before-completion` | Are about to say work is done, fixed, or passing, or to commit or open a pull request. It asks for a fresh check and its real output first. |
| `pr-ticket-quality` | Create issues or tickets, or write pull request descriptions. |
| `code-review` | Review a diff, branch, or pull request before it is merged. |
| `receiving-code-review` | Have review comments on your own change, from a person, a bot, or a subagent. Each one is checked against the code before it is fixed or answered. |
| `finishing-a-branch` | Have a finished branch to merge, keep, or drop, or a merged one to clean up. It confirms the merge before deleting anything. |
| `release` | Prepare, tag, publish, or deploy a new version. |
| `requirements-discovery` | Have an idea or request that isn't clearly defined yet. |
| `specification-design` | Need to design a feature before building it. |
| `implementation-planning` | Have an approved design or issue and want small, test-first build tasks that another agent or person can follow. In Claude Code, it switches to plan mode to write the plan. |
| `git-worktrees` | Want to work on a second branch without touching your current files, or run several agents at once. |
| `subagent-driven-development` | Have an approved plan with several tasks and want a fresh subagent to build each one, with a review after every task. |
| `test-driven-development` | Add a feature, change behavior, or write a bug fix, and want each change driven by a test you saw fail first. |
| `api-design` | Add or change an endpoint, RPC method, or event. |
| `database-design` | Change tables, columns, indexes, or migrations. |
| `ui-ux-accessibility` | Build or change a screen, form, or user flow. |
| `context-engineering` | Hand work to another agent or person, or onboard an agent to a project. |
| `harness-engineering` | Plan multi-step or multi-agent work, or set agent permissions. |
| `testing-evaluation` | Plan tests or evaluate an AI feature, prompt, or model change. |
| `ai-security-threat-modeling` | Want to find threats in the design of any system, or build or review a feature that uses AI, retrieval, or agent tools. |
| `security-verification` | Want to scan a change or a project for vulnerabilities, or sort the findings into real problems and false alarms. |
| `security-code-review` | Want an agent to read a change or a project for security problems that scanners miss, such as a missing permission check. A second agent tries to disprove each finding. It can add them to the security report and the register, and remember which code it read. |
| `penetration-testing` | Want to attack a test copy of your application on this computer, to prove which weaknesses can really be used. |
| `agent-security-testing` | Want to know what a misled coding agent could do in your project, or whether its MCP servers, skills and settings are safe. |
| `using-agent-factory` | Want Claude to pick the right skill for each task. It holds a routing table of the other skills. The Claude Code plugin adds it to every session for you. |

Each skill file starts with "When to use" and ends with a "Done when" checklist, so you can read one in a couple of minutes.

## Templates

Templates are blank forms, not answers. Copy only the ones you need and fill them in with your team. Leave unknowns marked as unknown rather than guessing.

| Template name (for `--templates`) | Becomes | Use it to... |
|---|---|---|
| `requirements` | `requirements.md` | Agree on the problem, users, scope, and success measures. |
| `specification` | `spec.md` | Record the design: architecture, data, APIs, rollout. |
| `context-map` | `context-map.md` | Tell agents where the sources of truth are in your project. |
| `handoff` | `handoff.md` | Pass a task between agents or people without losing state. |
| `agent-execution` | `agent-execution.md` | Plan what an agent may do, and when it must stop and ask. |
| `implementation-plan` | `docs/plans/template.md` | Break one approved change into test-first tasks with files, commands and a progress log. Save each plan as `docs/plans/YYYY-MM-DD-<feature>.md`. |
| `test-evaluation` | `test-evaluation.md` | Plan tests and AI evaluations, and record their results. |
| `security-threat-model` | `security-threat-model.md` | Find and track security risks in an application or an AI feature. |
| `adr` | `docs/adr/template.md` | Record one significant decision, the options, and why. Create one per decision with `python scripts/new_adr.py path/to/your-project "Use PostgreSQL" --apply`. |
| `subagent` | `docs/agents/subagent-template.md` | Design a Claude Code subagent: its one job, tools, and limits. Save the finished file in `.claude/agents/`. |

## Adding it to an existing project

Agent Factory is built to sit alongside what you already have:

- Always run the preview first, without `--apply`.
- If your project already has an `AGENTS.md`, `CLAUDE.md`, or `.github/copilot-instructions.md`, the tool skips it. Copy the parts you want by hand instead. If you keep your own `CLAUDE.md`, add a line with `@AGENTS.md` to it: Claude Code does not read `AGENTS.md` by default when a `CLAUDE.md` exists.
- Keep your team's own rules. Where they conflict with Agent Factory, yours win.

The full checklist is in [adoption guidance](ADOPTION.md).

## Using Claude Code

Agent Factory has a few extras for Claude Code. Some are enforced by Claude Code; the others only guide the model. Know which is which before you rely on one.

| Piece | What it is for | How to add it | Enforced? |
|---|---|---|---|
| `CLAUDE.md` | Project instructions loaded in every session | `--agent claude-code --instructions` | No, guidance |
| Skills | Workflows Claude loads when a task matches | `--agent claude-code --skills <names>`, into `.claude/skills/`. Or install all of them as a [plugin](#install-the-skills-as-a-plugin) | No, guidance. Optional fields such as `allowed-tools` are described in the [skills README](../.agents/skills/README.md#frontmatter-fields) |
| [Path-scoped rules](../examples/rules/) | Instructions loaded only when Claude works on matching files, such as tests or CI workflows | `--rules <names>`, into `.claude/rules/`. Change their `paths` to fit your project | No, guidance |
| [Subagents](../examples/agents/) | Separate agents with their own context and tools, such as a read-only reviewer | Copy an example to `.claude/agents/`, or design your own with `--templates subagent` | The `tools` list is enforced; the prompt is not |
| [Guard hook and deny rules](../examples/hooks/) | Blocks destructive commands, secret files, writing secrets, and changes to the hook config. Hides secrets in tool output | `--agent claude-code --hooks` | Yes, within the limits in its README |

For Copilot, use `--agent copilot`: it installs the instructions, skills and guard hook. The path-scoped rules and subagents here are made for Claude Code.

For example, to add the instructions, one skill, the guard hook and the testing rule in one step:

```text
python scripts/adopt.py path/to/your-project --agent claude-code --instructions --skills code-review --hooks --rules testing --apply
```

Each piece has a README with its limits. The guard hook, skill loading, path-scoped rules and example subagents have been tested in Claude Code sessions, some with a stand-in for the model; see [compatibility tests](COMPATIBILITY-TESTS.md).

### Install the skills as a plugin

Instead of copying skills with `adopt.py`, you can install all of them as a Claude Code plugin. In Claude Code, run:

```text
/plugin marketplace add vachan18/agent-factory
/plugin install agent-factory@agent-factory
```

Or from a terminal: `claude plugin marketplace add vachan18/agent-factory`, then `claude plugin install agent-factory@agent-factory`. The install goes to your user settings by default, so the skills are available in every project. Add `--scope project` to the install to record it in the project's `.claude/settings.json` instead. Each collaborator still runs the install command once in their own clone.

Plugin skills are named with the plugin first, such as `/agent-factory:debugging`. Get a new release with `/plugin marketplace update agent-factory`.

The plugin also has a SessionStart hook. When a session starts, is cleared or is compacted, it adds the `using-agent-factory` skill to Claude's context: a routing table that tells Claude which skill to load for which task, and to load none for a quick question or a small edit. A small change to what the code does is different: in code that has tests, the table names `test-driven-development` for it. This makes Claude more likely to use the right skill, but it is still guidance, not a guarantee. It adds about 6,000 characters to every session in every project where the plugin is on. The hook runs `cat`, which works in Git Bash, `sh` and PowerShell, so it needs no Python. If you adopt skills with `adopt.py` instead, you can copy `using-agent-factory` like any other skill, but nothing adds it to each session.

If you also have the [Superpowers](https://github.com/obra/superpowers) plugin, you can keep both on. The routing skill tells Claude to use Agent Factory's skill when both have one for the job, and a Superpowers skill when Agent Factory has none, such as `superpowers:writing-skills`, or when its skill did not solve the problem. This is guidance too: Superpowers adds its own instructions to each session, so Claude may still pick its skill first. If that happens, name the skill you want.

Choose one way per project:

| | Plugin | `adopt.py --skills` |
|---|---|---|
| Which skills | All of them, with the routing skill added to every session | Only the ones you pick |
| Can you edit them | No: Claude Code loads its own copy, which an update replaces | Yes: they are files in your project |
| Updates | `/plugin marketplace update` | `check_updates.py` and `update_adopted.py`, with a diff and backups |
| Also installs | Nothing else. Templates, instructions, rules, subagents and the guard hook still come from `adopt.py` or by hand | The other `adopt.py` options |

If you use both, Claude sees each skill twice, such as `debugging` and `agent-factory:debugging`. Remove one. To pin a release instead of following the main branch, add the marketplace with a tag, such as `vachan18/agent-factory@v0.14.0`. Tags before the first release that includes the plugin do not have it.

The plugin passes `claude plugin validate`, and installs from GitHub and from a local folder. In a Claude Code 2.1.358 session, all 26 skills were listed and the hook ran and returned the routing skill; see the [results record](COMPATIBILITY-TESTS.md#results-record). **Claude often loads the matching skill, but not always.** With Claude Sonnet 5.6, it loaded the right one in all eight [skill-selection cases](COMPATIBILITY-TESTS.md#manual-skill-selection-results), with one run each. On a small feature whose prompt did not mention tests, it loaded `test-driven-development` in 10 of 15 [benchmark runs](COMPATIBILITY-TESTS.md#skill-benchmark-results). A few skills copied into a project have been tested; see [agent compatibility](AGENT-COMPATIBILITY.md#supported-paths-and-evidence-status).

## What it does not do

- **It is guidance, not enforcement.** An instruction such as "ask before deleting files" makes the agent more likely to ask, but it can't technically stop it. For things that must never happen, use real controls: branch protection, required reviews, CI checks, and the agent's own permission settings. The [example hooks](../examples/hooks/) turn a few of these rules into checks that run before each tool call, and explain how to [enforce limits with the operating system](../examples/hooks/README.md#enforce-it-with-the-operating-system).
- **Skills are picked by the AI.** Agents usually load a matching skill on their own, but not every time. Name the skill in your request when it matters.
- **It doesn't update itself.** Copies in your project stay as they are until you update them: `check_updates.py` lists which are out of date, and `update_adopted.py` updates them after showing a diff. See [versioning](VERSIONING.md).

## Common questions

**The agent ignores a skill.** Start a new session after adding files. Check that the skill is in the right folder for your agent (`.claude/skills/` for Claude Code, `.agents/skills/` for Copilot), then name the skill in your prompt.

**The tool says `SKIP (already exists)`.** A file or folder with that name is already in your project. The tool never overwrites, so compare the two by hand and merge what you want. A `WARNING:` line below it means that what is there looks wrong, such as an empty file or a folder in place of a file. Remove or rename it, then run the command again.

**`check_updates.py` does not list files that I copied.** In version 0.13.0 and older, `adopt.py` could stop partway without recording what it had copied. To record those files, move `.agent-factory.json` out of the project if there is one, then run `python scripts/update_adopted.py <project>` to preview, and again with `--apply`. Files that differ from the factory are kept, and then show as `DIFFERS`, because their origin is no longer known. Mark your own files with `--keep-local` again.

**The tool says "target must be an existing project directory".** Create the folder first, or check the path. Put the path in quotes if it contains spaces.

**Can I edit the skills and templates?** Yes. Once copied, they're your project's files. If you installed a skill for both Claude Code and Copilot, make the same edit in `.claude/skills/` and `.agents/skills/`, or the two agents will follow different versions. If an improvement would help everyone, suggest it back to Agent Factory.

**Does it work with other AI tools?** The skills use the open `SKILL.md` folder format, but only Copilot and Claude Code are set up and documented here. See [agent compatibility](AGENT-COMPATIBILITY.md).

## Where to go next

- [The six-stage lifecycle](AI-SDLC.md): the process behind the skills and templates.
- [Adoption guidance](ADOPTION.md): the detailed checklist for new and existing projects.
- [Agent compatibility](AGENT-COMPATIBILITY.md): where each agent looks for files.
- [Changelog](../CHANGELOG.md): what changed in each version.
- [Contributing](../CONTRIBUTING.md): how to report a bug, suggest an improvement or open a pull request.
- [Security policy](../SECURITY.md): how to report a security problem privately.
