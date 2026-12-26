---
name: using-agent-factory
description: Routes a task to the Agent Factory skill that fits it, or to none. Use when it is unclear which Agent Factory skill, if any, applies to a task, or when asked which skill to use. Not for doing the task itself, and not needed when its routing table is already in context or the task is unrelated to software work.
---

# Using Agent Factory

Agent Factory skills are installed. Before you act on a task, check the table below. When a row matches, load that skill with the Skill tool first and say which one you loaded. In the Claude Code plugin the skill names start with `agent-factory:`, such as `agent-factory:debugging`.

## When to use

- At the start of a session, and when the user starts a new task.
- When a task changes kind partway through, such as a bug fix that turns into a design change.

## Routing

| When the task is to... | Load |
|---|---|
| Fix a failing test, crash, error, or unexpected behavior | `debugging` |
| Say work is done, fixed, or passing, or commit, push, or open a pull request | `verification-before-completion` |
| Review a diff, branch, or pull request | `code-review` |
| Address review comments or findings on your own change | `receiving-code-review` |
| Merge, hand over, keep, discard, or clean up a finished branch | `finishing-a-branch` |
| Create an issue or ticket, or write a pull request description | `pr-ticket-quality` |
| Prepare, tag, publish, or deploy a release | `release` |
| Clarify an idea or request that is not clearly defined | `requirements-discovery` |
| Design a feature or system before building it | `specification-design` |
| Turn an approved specification or issue into step-by-step build tasks | `implementation-planning` |
| Isolate work from the current checkout, or run several branches or agents at once | `git-worktrees` |
| Build an approved plan that has several tasks, using subagents | `subagent-driven-development` |
| Add a feature, change behavior, or write a bug fix in code that has tests, even when the change is small | `test-driven-development` |
| Add or change an endpoint, RPC method, or event | `api-design` |
| Change tables, columns, indexes, or migrations | `database-design` |
| Build or change a screen, form, or user flow | `ui-ux-accessibility` |
| Hand work to another agent or person, or onboard an agent | `context-engineering` |
| Plan multi-step or multi-agent work, or set agent permissions | `harness-engineering` |
| Plan tests, or evaluate an AI feature, prompt, or model change | `testing-evaluation` |
| Find threats in the design of a system, or build or review a feature that uses AI, retrieval, or agent tools | `ai-security-threat-modeling` |
| Scan code for vulnerabilities, or sort the findings of a security scan | `security-verification` |
| Find security problems by reading the code of a change or a project | `security-code-review` |
| Attack a local test copy of an application to prove which weaknesses are real | `penetration-testing` |
| Test what a misled coding agent can do with a project's settings, MCP servers and skills | `agent-security-testing` |
| Write, refactor, or review code, when no row above fits | `karpathy-guidelines` |

- Load only the skills the task needs. A task can need more than one, in order: a bug fix that ends in a pull request uses `debugging`, then `verification-before-completion`, then `pr-ticket-quality`.
- After a specification is approved, if the build has more than one step, load `implementation-planning` and get the plan approved before writing code. A build order inside the specification is not a plan. Skip this only if the user says to skip the plan.
- If the task is a quick question or a small edit you can make and check directly, work without a skill. Do the same if no row fits and no other installed skill does.
- A skill that is not installed cannot be loaded. Say so instead of guessing its contents.

## With Superpowers

[Superpowers](https://github.com/obra/superpowers) is a separate plugin with skills for some of the same jobs. When both are installed, they work together:

- **A row above fits:** load the Agent Factory skill, not the Superpowers one for the same job. For example, a new project starts with `requirements-discovery`, not `superpowers:brainstorming`. Loading both gives two processes, two sets of documents and two approvals for one task.
- **No row fits:** load the Superpowers skill that does, such as `superpowers:dispatching-parallel-agents` for several unrelated problems at once, `superpowers:executing-plans` to carry out a plan without subagents, or `superpowers:writing-skills` to write a skill.
- **You followed the Agent Factory skill and are still stuck:** say so, then load the Superpowers skill for the same job as a second approach, such as `superpowers:systematic-debugging` after three failed fixes. Keep the documents, evidence and approvals you already have; do not start over.
- **A Superpowers skill names another one as the next step:** check the table first. After `superpowers:executing-plans`, use `finishing-a-branch`.
- **The user names a skill:** use that one.

If Superpowers is not installed, ignore this section. Do not install it or turn it on yourself.

## Example

```text
User: The checkout test fails since yesterday's merge. Fix it and open a PR.
Agent: Loading debugging to find the cause, verification-before-completion before
       saying it is fixed, then pr-ticket-quality for the PR.
```

```text
User: What does the --apply flag do?
Agent: (answers from the code; no skill fits a quick question)
```

## Done when

- The task was checked against the routing table before any other action.
- Each matching skill was loaded before the work it covers, and named to the user.
- No skill was loaded that the task did not need.

## Boundaries

- The user's instructions and the project's `CLAUDE.md` or `AGENTS.md` win over this table and over any skill.
- Skills are guidance, not enforcement. Loading one does not add permissions, approvals, or security controls.
