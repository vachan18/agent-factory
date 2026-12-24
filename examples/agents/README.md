# Example subagents for Claude Code

Four finished subagent files made from the [subagent template](../../templates/subagent.md). Each does one job, lists its tools explicitly, and cannot start other subagents. Use them as they are or as a starting point for your own.

They are examples. In Claude Code 2.1.355, all four start with the tools they list; how well they do the job with a real model has not been tested ([results](../../docs/COMPATIBILITY-TESTS.md#example-rules-and-subagents)). Read each file, adjust it to your project, and run the checks in section 6 of the template before you rely on it.

| Agent | Job | Tools | Cannot |
|---|---|---|---|
| [`implementer`](implementer.md) | Builds one task from an approved plan, test-first, and reports a status with test evidence | `Read`, `Edit`, `Write`, `Grep`, `Glob`, `Bash` | Start other subagents. `Bash` and file edits are not limited; see [Limits](#limits) |
| [`reviewer`](reviewer.md) | Reviews a change and reports findings ranked by severity | `Read`, `Grep`, `Glob` | Edit files, or run git, tests or any other command |
| [`verifier`](verifier.md) | Runs the project's documented checks and reports pass or fail | `Bash`, `Read`, `Grep`, `Glob` | Use the file-editing tools. `Bash` is not limited; see [Limits](#limits) |
| [`researcher`](researcher.md) | Answers one question from the codebase and the web, with sources | `Read`, `Grep`, `Glob`, `WebFetch`, `WebSearch` | Edit files or run commands |

All four use `model: inherit`, so they run on the model of the conversation that starts them. Change it if you want a cheaper or stronger model for one job.

## Install

1. Copy the files you want to `.claude/agents/` in your project (shared through version control) or to `~/.claude/agents/` (only you, in every project). `adopt.py` does not install them.
2. `reviewer` loads the code-review skill and `implementer` loads the test-driven-development skill. The Agent Factory plugin provides both. Without the plugin, install the ones you need in `.claude/skills/`, for example with `python scripts/adopt.py <project> --agent claude-code --skills code-review test-driven-development --apply`. Each file lists its skill twice, because a plugin skill needs its full name, such as `agent-factory:code-review`. Claude Code skips a name it cannot find and shows no error, so a missing skill is easy to overlook. If you don't want them, delete the `skills` field.
3. Ask Claude to use the agent by name, for example "use the reviewer agent on my last commit", and confirm it starts. Claude Code picks up new files in these folders within a few seconds; if it does not find the agent, restart Claude Code.

## Enforce the limits

A prompt such as "do not push" is a request. These controls are enforced by Claude Code. They were checked against its [subagent](https://code.claude.com/docs/en/sub-agents) and [sandbox](https://code.claude.com/docs/en/sandboxing) documentation on 2026-12-23, and the deny rule and the sandbox were tested with `implementer` and `verifier` in Claude Code 2.1.355 on Linux ([results](../../docs/COMPATIBILITY-TESTS.md#example-agent-limits)).

| Control | What it stops | What it does not stop |
|---|---|---|
| The `tools` list | Every tool that is not listed | Anything a listed tool can do. It cannot allow only some `Bash` commands |
| `permissions.deny` in the project's settings, such as `Bash(git push *)` | Matching calls, in the main conversation and in every subagent | The same action written another way, such as in a script |
| The [example guard hook](../hooks/README.md) | The destructive commands, secret files and hook changes it lists, in subagents too | What its patterns miss; see its limits |
| `isolation: worktree` in the agent's file | File edits to your main checkout, and most git commands that point at it | Other shell commands that write outside the worktree, such as `cp` or a redirect. **Never treat it as a sandbox** |
| The sandbox | Shell commands, in subagents too, that write outside the working folders and a few others, such as a temporary folder, or reach hosts you have not allowed | `Read`, `Edit` and `Write`, which it does not cover. Shell commands can still read most files, but not SSH keys. In `bypassPermissions` mode, commands reach any host |
| `disableBypassPermissionsMode` | `bypassPermissions` mode, in which `Write` and `Read` work anywhere on the computer and the network is open | Anything you approve when Claude Code asks |

For `implementer` and `verifier`, which have `Bash`, use these together. This goes in `.claude/settings.json`; merge it with what is there:

```json
{
  "sandbox": {
    "enabled": true,
    "failIfUnavailable": true,
    "allowUnsandboxedCommands": false
  },
  "permissions": {
    "deny": ["Bash(git push *)"],
    "disableBypassPermissionsMode": "disable"
  }
}
```

- To test your settings instead of trusting them, run [`boundary_check.py`](../hooks/README.md#check-your-boundaries).
- `failIfUnavailable` matters: without it, commands run outside the sandbox when it cannot start.
- `disableBypassPermissionsMode` matters: without it, someone who starts Claude Code in `bypassPermissions` mode gets an agent that can write to your home folder, read your SSH keys with `Read`, and reach any host.
- To block other hosts without being asked, even in `bypassPermissions` mode, also set `sandbox.network.strictAllowlist` to `true` in your own `~/.claude/settings.json`. Claude Code ignores it in the project's file.
- To let the agent run tests and commit without asking each time, add `"autoAllowBashIfSandboxed": true` to `sandbox`. The sandbox still applies.
- If you allow the host of your git remote, a push from inside a script can work: the deny rule only sees the command itself. Protect the branch on the server too.
- The sandbox works on macOS, Linux and WSL2. **It does not work on native Windows**: run Claude Code in WSL2, or in a container or virtual machine. A container with Docker's default settings does not let the sandbox start its commands, so they all fail; it must allow unprivileged user namespaces. On native Windows, treat an agent with `Bash` as able to do anything you can.
- These settings also apply to the main conversation. Commands that need the network, such as installing packages, may need their hosts allowed first.
- `isolation: worktree` is not set in `implementer`, because its worktree starts from the default branch and would miss earlier tasks on your branch. To use it, set `worktree.baseRef` to `"head"` in the settings, and merge the agent's work back yourself.

## Limits

- **`implementer` can change any file and run any command.** Its prompt limits it to the files in its task and tells it not to push, install or deploy, but a prompt is not enforced. Run it on a branch, read its diff, and add deny rules or the [example guard hook](../hooks/README.md) for anything that must not happen. The `subagent-driven-development` skill describes how to brief it and check its work. On Windows, if Claude Code runs commands with its `PowerShell` tool, add `PowerShell` to `tools`.
- **`reviewer` cannot see the diff by itself.** It has no `Bash`, so it cannot run `git diff`. Claude has to pass the diff or the changed files in the task. This keeps it read-only; adding `Bash` would let it run any command.
- **`verifier` can run any command.** Claude Code's `tools` list cannot limit which commands `Bash` runs. Its prompt tells it not to edit files, install packages, push or deploy, but a prompt is not enforced. Add deny rules or the [example guard hook](../hooks/README.md) for anything that must not happen. On Windows, if Claude Code runs commands with its `PowerShell` tool, add `PowerShell` to `tools`.
- **`researcher` reads untrusted web pages.** A page can contain text written to steer the agent. Its prompt says to treat pages as data, and it has no tools to edit files or run commands, which limits what such text can make it do. Check its sources before you act on its answer.
- **On macOS, Linux and WSL, `implementer` and `verifier` search with `Bash`.** Claude Code leaves out `Grep` and `Glob` there for an agent that has `Bash`. Agents without `Bash` still get them.
- **Delegation is best-effort.** Claude decides from the `description` whether to hand work to an agent, and this can change between versions. For work that must use one, name it in the request.
- **`permissionMode` is not set.** Each agent runs in the main conversation's mode. See section 5 of the template for why it is not a safety control.
