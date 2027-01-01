![Agent Factory: skills, templates and security checks for AI agents. 26 skills, 10 templates and agent rules support six stages: requirements, design, context, build, test and secure. Each stage has its own document, and findings from test and secure go back to requirements and design.](docs/assets/agent-factory-banner.webp)

# Agent Factory

[![CI](https://github.com/vachan18/agent-factory/actions/workflows/validate.yml/badge.svg?branch=main)](https://github.com/vachan18/agent-factory/actions/workflows/validate.yml)
[![Latest release](https://img.shields.io/github/v/release/vachan18/agent-factory)](https://github.com/vachan18/agent-factory/releases/latest)
[![License: MIT](https://img.shields.io/github/license/vachan18/agent-factory)](LICENSE)

**Skills, templates and a guard hook for Claude Code and GitHub Copilot. You copy the parts you want into your project, change them as you like, and still get updates.**

- **Your edits survive updates.** Agent Factory records what it copied. An update replaces only the files you did not change. You can preview it as a diff, and undo it with one command.
- **One set of skills for two agents.** The same files can be copied for Claude Code and GitHub Copilot, so a team that uses both follows one playbook. See [what has been tested](docs/AGENT-COMPATIBILITY.md) in each.
- **A guard that blocks, not only advises.** The optional [guard hook](examples/hooks/) stops commands such as `rm -rf src`, `git push --force` and `cat .env` before they run. It has [limits](examples/hooks/README.md#limits).

It is plain Markdown and small Python scripts, with no service to run. Optional [security checks](security/) look for problems in your code, your running application and your agent's settings; the scanners they use are installed separately.

## See it work

A project copied three skills and the guard from version 0.12.0, and added a rule of its own to the `code-review` skill. This is a real session, shortened where you see `...`:

```text
$ python scripts/check_updates.py my-project
Last recorded with Agent Factory 0.12.0; the factory is now 0.13.0.
CONFLICT: .claude/skills/code-review/SKILL.md (changed in both the factory and your project; merge by hand)
OUTDATED: .claude/hooks/guard.py (the factory changed it and you have not; safe to update)
OUTDATED: .claude/skills/debugging/SKILL.md (the factory changed it and you have not; safe to update)
Summary: 1 conflict, 2 outdated, 1 up to date.

$ python scripts/update_adopted.py my-project --apply
KEPT (changed in both your project and the factory; merge by hand, ...): .claude/skills/code-review/SKILL.md
REPLACED: .claude/hooks/guard.py
REPLACED: .claude/skills/debugging/SKILL.md
...
Backup: .agent-factory-backup/20270101-201053. Undo with --rollback --apply.

$ python scripts/update_adopted.py my-project --rollback --apply
RESTORED: .claude/hooks/guard.py
RESTORED: .claude/skills/debugging/SKILL.md
RESTORED: .agent-factory.json from 20270101-201053
Rolled back the update from 20270101-201053.
```

Without `--apply`, the update changes nothing and shows the diff.

## Why use it

AI agents are fast, but they can guess requirements, skip tests, or say "done" without checking. Agent Factory asks them to work the way a careful teammate would.

| If you are a... | It asks the agent for |
|---|---|
| Developer | Small, focused changes, tests written with the code, and honest reports of what was checked |
| Tech lead | The same written expectations in every session and project, without repeating them in prompts |
| Product owner or product engineer | Clear, testable requirements and designs before anyone builds |

## Quick start

**Start small: three skills and the guard hook**

You need Git and Python 3.10 or newer. On macOS and Linux:

```text
git clone https://github.com/vachan18/agent-factory.git
cd agent-factory
python3 scripts/adopt.py ~/my-project --agent claude-code --skills debugging code-review verification-before-completion --hooks
```

On Windows, the last line is:

```text
python scripts/adopt.py C:\path\to\project --agent claude-code --skills debugging code-review verification-before-completion --hooks
```

This only shows a preview. Add `--apply` to copy the files. Existing files are never overwritten. For Copilot, use `--agent copilot`. Add more skills, `--instructions` or `--templates` when you need them.

**Before you add `--apply`, check that `python3 --version` works,** also on Windows: in Claude Code, the guard blocks every call when it cannot start. If yours has another name, leave out `--hooks` and follow the guard's [install steps](examples/hooks/README.md#install-for-claude-code).

The Python that Apple provides can be older than 3.10; if so, install a newer one from [python.org](https://www.python.org/downloads/) or with Homebrew.

**Or install every skill as a Claude Code plugin**

```text
/plugin marketplace add vachan18/agent-factory
/plugin install agent-factory@agent-factory
```

The plugin has no guard hook, templates or instructions, and you cannot edit its skills.

Either way, describe your task as usual, such as "Fix the failing checkout test". The agent usually picks a matching skill; you can also name one.

[Getting started](docs/GETTING-STARTED.md) walks through both options in about 10 minutes.

## How it works: the six-stage AI-SDLC

For larger work, the skills follow a six-stage AI software development lifecycle (AI-SDLC). Each stage has skills for the agent and a document your team fills in and reviews.

| Stage | What it settles | Main document |
|---|---|---|
| [1. AI-assisted requirements engineering](docs/AI-SDLC.md#stage-1--assisted-requirements-engineering) | The problem, the users and how success is measured | `requirements.md` |
| [2. Specification and design](docs/AI-SDLC.md#stage-2--specification-driven-design) | Architecture, data, APIs and acceptance criteria | `spec.md` |
| [3. Context engineering](docs/AI-SDLC.md#stage-3--context-engineering) | Which sources the agent should trust and read | `context-map.md` |
| [4. Agentic development and harness engineering](docs/AI-SDLC.md#stage-4--agentic-development-and-harness-engineering) | What the agent may do, and the plan it follows | `agent-execution.md` |
| [5. Testing and evaluation](docs/AI-SDLC.md#stage-5--continuous-testing-and-evaluation) | Software tests and checks on AI behavior | `test-evaluation.md` |
| [6. Safety and security](docs/AI-SDLC.md#stage-6--ai-safety-and-security) | Threats, controls and who owns each risk | `security-threat-model.md` |

The stages are not a waterfall: findings from tests, security reviews or production can reopen earlier ones. Small changes don't need every stage. See the [lifecycle guide](docs/AI-SDLC.md).

## What's included

- **[26 skills](docs/GETTING-STARTED.md#which-skill-do-i-need)** for everyday work such as debugging, code review, API design, test-driven development and releases.
- **[10 templates](docs/GETTING-STARTED.md#templates)** for requirements, designs, plans, tests, security and decisions.
- **[Agent instructions](instructions/)** that set ground rules for Claude Code and Copilot.
- **[Examples](examples/)**: a guard hook for Claude Code and Copilot that blocks risky commands and access to secret files, Claude Code subagents, rules for specific file types, and a CI check.
- **[Security](security/)**: where to start with security. It has a vulnerability scan and secret scans that use established scanners, a review that has an agent read your code for what scanners miss, a register that follows each vulnerability until it is fixed, a penetration test for a local test copy of your application, a test of what a misled coding agent could do in your project, and policies for who may accept a risk.
- **[Scripts](docs/GETTING-STARTED.md#whats-in-this-repository)** to copy files in, find and apply updates, check that requirements and threats are followed through, find documents that name missing files, report on the health of your setup, test what Claude Code can really reach with your project's settings, and run the security checks.

## How it compares

Checked on 2027-01-01 against the documentation of [Spec Kit](https://github.com/github/spec-kit) 1.5.1 and [Superpowers](https://github.com/obra/superpowers) 7.1.0. They change often, so check their current pages too.

| | Agent Factory | Spec Kit | Superpowers | Your own `AGENTS.md` |
|---|---|---|---|---|
| What it is | Skills, templates and checks to pick from | A toolkit for structured processes, such as spec-driven development | A complete development method, built from skills | Instructions you write |
| Agents | Claude Code and GitHub Copilot | [About 40](https://github.github.io/spec-kit/integrations/index.html) | [16 listed](https://github.com/obra/superpowers#installation) | Agents that read the file |
| How you get it | Copied files, or a Claude Code plugin | Its `specify` command line tool | A plugin or extension for each agent | You write it |
| You edited a file, and an update comes | Your file is kept, and the others are updated | The upgrade [stops](https://github.github.io/spec-kit/integrations/cli.html#upgrade-an-integration), unless you use `--force` | Updates [depend on the agent](https://github.com/obra/superpowers#updating), and are often automatic | No updates |
| Undo an update | A backup for each update, restored with one command | A failed upgrade is undone. Its [guide](https://github.github.io/spec-kit/upgrade.html) says to commit or back up your own changes first | Not described in its README | Git |
| Blocks risky commands | An example guard hook | Extensions can [react to tool calls](https://github.github.io/spec-kit/extensions/api.html#extension-runtime-events). We found no ready-made guard in its documentation | No. Its [hook](https://github.com/obra/superpowers/blob/main/hooks/hooks.json) loads the skills when a session starts | No |

**When another choice is better:**

- **Spec Kit:** you want a guided path from specification to code, another agent, or its extensions and presets. It is far more widely used.
- **Superpowers:** you want one complete method that starts by itself, or another agent. It is also far more widely used. You can [use it together with Agent Factory](docs/GETTING-STARTED.md#install-the-skills-as-a-plugin).
- **Your own `AGENTS.md`:** a few rules are all you need.

## What it does not do

- **It has not been shown to improve an agent's results.** In our small tests, Claude Sonnet 5.6 did about as well without the skills, also in a benchmark of six harder tasks. Most of those were still too easy to show a difference. Larger projects and other models have not been compared. See the [results](docs/COMPATIBILITY-TESTS.md#skill-benchmark-results).
- **It guides agents; it does not control them.** An agent can miss a skill or ignore an instruction: in one test with the plugin, Claude loaded the matching skill in 10 of 15 runs. For hard limits, use CI, required reviews and permissions.
- **It does not make decisions for you.** Templates are blank forms for your team to complete.
- **It does not update copied files by itself.** You run the update script and review the changes.

## Learn more

- [Adopt it in an existing project](docs/ADOPTION.md)
- [Which agents are supported](docs/AGENT-COMPATIBILITY.md) and [what has been tested](docs/COMPATIBILITY-TESTS.md)
- [Changelog](CHANGELOG.md) and [versioning policy](docs/VERSIONING.md)
- [Contributing](CONTRIBUTING.md) and [reporting a security problem](SECURITY.md)

Released under the [MIT license](LICENSE).
