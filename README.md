![Agent Factory: skills, templates and security checks for AI agents. 26 skills, 10 templates and agent rules support six stages: requirements, design, context, build, test and secure. Each stage has its own document, and findings from test and secure go back to requirements and design.](docs/assets/agent-factory-banner.webp)

# Agent Factory

Agent Factory gives AI coding agents your team's playbook: skills, document templates and rules that guide work from idea to release. It is plain Markdown for **Claude Code** and **GitHub Copilot**, plus small Python scripts that copy it into your project and check the result. Optional security checks look for problems in your code, your running application and your agent's settings; the scanners they use are installed separately. There is no service to run.

It follows a six-stage AI software development lifecycle (AI-SDLC): AI-assisted requirements engineering, specification and design, context engineering, agentic development and harness engineering, testing and evaluation, and safety and security.

## Why use it

AI agents are fast, but they can guess requirements, skip tests, or say "done" without checking. Agent Factory asks them to work the way a careful teammate would.

| If you are a... | It asks the agent for |
|---|---|
| Developer | Small, focused changes, tests written with the code, and honest reports of what was checked |
| Tech lead | The same written expectations in every session and project, without repeating them in prompts |
| Product owner or product engineer | Clear, testable requirements and designs before anyone builds |

## Quick start

**Claude Code: install every skill as a plugin**

```text
/plugin marketplace add vachan18/agent-factory
/plugin install agent-factory@agent-factory
```

Then describe your task as usual, such as "Fix the failing checkout test". Claude usually picks a matching skill; you can also name one.

**Copilot, or only the parts you choose: copy files into your project**

You need Git and Python 3.10 or newer.

**On macOS and Linux,** type `python3` instead of `python`, and a path such as `~/my-project` instead of `C:\path\to\project`. The Python that Apple provides can be older than 3.10; if so, install a newer one from [python.org](https://www.python.org/downloads/) or with Homebrew.

```text
git clone https://github.com/vachan18/agent-factory.git
cd agent-factory
python scripts/adopt.py C:\path\to\project --agent copilot --instructions --skills debugging code-review --templates requirements
```

This only shows a preview. Add `--apply` to copy the files. Existing files are never overwritten.

[Getting started](docs/GETTING-STARTED.md) walks through both options in about 10 minutes.

## How it works: the six-stage AI-SDLC

Each stage has skills for the agent and a document your team fills in and reviews.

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
