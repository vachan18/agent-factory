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
| Add a feature, change behavior, or write a bug fix in code that has tests | `test-driven-development` |
| Add or change an endpoint, RPC method, or event | `api-design` |
| Change tables, columns, indexes, or migrations | `database-design` |
| Build or change a screen, form, or user flow | `ui-ux-accessibility` |
| Hand work to another agent or person, or onboard an agent | `context-engineering` |
| Plan multi-step or multi-agent work, or set agent permissions | `harness-engineering` |
| Plan tests, or evaluate an AI feature, prompt, or model change | `testing-evaluation` |
| Build or review a feature that uses AI, retrieval, or agent tools | `ai-security-threat-modeling` |
| Scan code for vulnerabilities, or sort the findings of a security scan | `security-verification` |
| Attack a local test copy of an application to prove which weaknesses are real | `penetration-testing` |
| Test what a misled coding agent can do with a project's settings, MCP servers and skills | `agent-security-testing` |
| Write, refactor, or review code, when no row above fits | `karpathy-guidelines` |

- Load only the skills the task needs. A task can need more than one, in order: a bug fix that ends in a pull request uses `debugging`, then `verification-before-completion`, then `pr-ticket-quality`.
- If no row fits, or the task is a quick question or a small edit you can make and check directly, work without a skill.
- A skill that is not installed cannot be loaded. Say so instead of guessing its contents.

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
