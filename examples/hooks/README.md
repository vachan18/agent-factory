# Example guard hooks

Instructions such as "ask before destructive actions" make an agent more likely to ask, but they cannot stop it. A pre-tool-use hook can: the agent runs it before each tool call, and the call is blocked when the hook exits with code 2. These examples turn three written rules into hooks for Claude Code and GitHub Copilot.

They are examples. Read [`guard.py`](guard.py), adjust the rules to your project, and test them in your agent before you rely on them. `adopt.py --hooks` installs the hook for each `--agent` you name, `claude-code` or `copilot`. The Copilot hook has been tested live in Copilot CLI on Windows and Linux and in Copilot in VS Code on Windows, but not in the cloud agent ([results](../../docs/COMPATIBILITY-TESTS.md#guard-hook-live-test-results)).

## What `guard.py` blocks

| Rule in the instructions | Blocked |
|---|---|
| Ask before destructive actions | `rm -r` / `rm -rf`, `git push --force` / `-f` (also combined, such as `-fu`) and a `+` refspec such as `git push origin +main`, `git push --delete` / `-d`, `--mirror` and `git push origin :branch`, which can delete remote branches, `git reset --hard`, `git clean -f` / `--force`, `Remove-Item -Recurse` with any abbreviation (`-r`, `-rec`) or alias (`ri`, `rm`, `del`, `erase`, `rd`, `rmdir`), and cmd's `rmdir /s`, `rd /s`, `del /s`, `erase /s`, also without the space; `git branch -D`, or `-d` with `--force`, which deletes a branch even if it is not merged; `docker compose down -v` / `--volumes` (also `docker-compose`), which deletes the project's volumes |
| Keep secrets out of the agent's context | Reading, writing or naming `.env`, `.env.*` and `*.env` (except `.env.example`, `.env.sample`, `.env.template`), `*.pem`, `*.key`, `id_rsa`, `id_ecdsa`, `id_ed25519` and `.aws/credentials`, including a search (such as Claude Code's Grep) on one of these files or with a file pattern, or a list of them, that can match one, such as `*.env`, `*` or `*.py,.env`, and a shell wildcard that can match one, such as `cat .env*`. A shell wildcard with no letter or digit, such as `ls *`, is allowed |
| Controls must not be switched off by the agent | Changes to `.claude/settings.json`, `.claude/settings.local.json`, `.claude/hooks/` and `.github/hooks/`: by a file-editing tool, or by a shell command that redirects into them (`>`, `>>`, `>\|`) or runs a file-changing command on them, such as `cp`, `mv`, `sed -i`, `git restore`, `git checkout`, `Set-Content` or `Out-File`, or a PowerShell alias such as `sc`. Reading them is allowed. Upper case, `//` and `/./` in the path make no difference. |

When it blocks, it gives the reason and tells the agent to ask the user instead: on stderr for Claude Code, and as JSON on stdout for Copilot, which does not show the model stderr. A patch, as sent by Copilot's `apply_patch`, is checked by the files it changes, not by the text it writes. It allows `git push --force-with-lease`, deleting single files, and everything else. Some words look like secret file names but are code, so they are allowed: `process.env`, `import.meta.env`, `Deno.env` and `Bun.env`, and a jq filter such as `.data.key` (the first word after `jq` that is not an option, unless `-f` or `--from-file` is used). The text of a `git commit -m` message is not checked either, unless it is in double quotes and holds `$`, a backtick or a backslash. A command continued on the next line with `\` or a backtick is read as one command. If it cannot read the tool call it receives, or the command in it is not text, it blocks it. A long command does not make it slow enough to reach the hook's timeout; that matters because Copilot allows a call when its hook times out.

## Deny rules in the Claude Code config

[`claude-settings.json`](claude-settings.json) also has `permissions.deny` rules for the same secret files and hook config. Claude Code enforces them itself and checks them whatever a hook returns. That makes them a backstop for the hook: in the live test, when the `guard.py` path was broken, Claude offered to read the file "another way anyway", skipping the hook. A deny rule still blocks that read.

- `Read(...)` rules block the secret files, including `~/.aws/credentials`, with `!` exceptions for `.env.example`, `.env.sample` and `.env.template`. Claude Code applies a `Read` deny rule to Edit and Write too, and makes a best-effort attempt to apply it to Grep and Glob. A bare file name such as `Read(.env)` matches at any depth under the folder Claude Code starts in.
- `Edit(...)` rules block changes to `.claude/settings.json`, `.claude/settings.local.json`, `.claude/hooks/` and `.github/hooks/` by every built-in file-editing tool.

These rules match the guard's rules, but they don't replace it. Claude Code's documentation says that in Bash, a command that reads files without naming them, such as `grep -r pattern .`, or a script that opens files itself, can still read a denied file. Unlike the guard, the patterns are case-sensitive. In Claude Code 2.1.357, every rule worked without the hook ([results](../../docs/COMPATIBILITY-TESTS.md#guard-hook-live-test-results)), but a Python one-liner could still read `.env`. See [Claude Code permissions](https://code.claude.com/docs/en/permissions).

## Install for Claude Code

From the Agent Factory folder, `python scripts/adopt.py <project> --agent claude-code --hooks --apply` does steps 1 and 2: it copies `guard.py`, and creates `.claude/settings.json` from [`claude-settings.json`](claude-settings.json) if the project has none. If the file exists, it is not changed; the tool prints the deny rules and `hooks` block to merge by hand. Later, `check_updates.py` reports when your `guard.py` is out of date, and `update_adopted.py` replaces it if you have not edited it. If you have, it is kept and you merge by hand. Neither changes `.claude/settings.json`; `health_check.py` reports tools and deny rules it misses. Then do steps 3 and 4.

By hand:

1. Copy `guard.py` to `.claude/hooks/guard.py` in your project.
2. Merge the `permissions` and `hooks` blocks from [`claude-settings.json`](claude-settings.json) into your project's `.claude/settings.json`. If you already have a `deny` list, add the rules to it.
3. Check that `python3` runs in the shell Claude Code uses for hooks. On Windows it may be called `python` or `py -3`; change the start of the command to match. The rest of the command finds `guard.py` in the project folder, and works in both `sh` and PowerShell.
4. Accept the workspace trust prompt when Claude Code asks, and run `/hooks` to confirm the hook is listed.

The hook entry sets `"onFailure": "block"`. Without it, a hook that cannot run at all, for example because `python3` is not found, lets every call through. With it, such a call is blocked instead. Claude Code documents `onFailure` from version 2.1.295; it worked as described in a test with 2.1.355. On an older version, update Claude Code.

## Install for GitHub Copilot

1. From the Agent Factory folder, run `python scripts/adopt.py <project> --agent copilot --hooks --apply`. It copies `guard.py` and [`copilot-guard.json`](copilot-guard.json) to `.github/hooks/` and records them in `.agent-factory.json`. Files that already exist are not changed.
2. Check that `python3` (Linux and macOS) or `python` (Windows) runs. Copilot's cloud agent uses only the `bash` command.
3. Trust the project folder: start `copilot` in it once and accept the prompt, or add it to `trustedFolders` in `~/.copilot/config.json`. **In a folder that is not trusted, Copilot CLI skips the hook and every call runs unguarded.** With `copilot -p` it only prints a warning, also when `--allow-all` is set.

Later, `check_updates.py` reports when either file is out of date, and `update_adopted.py` replaces the ones you have not edited, with a backup and rollback. Files you edited are kept. If you copied the files by hand, `update_adopted.py <project> --apply` records them, along with any other Agent Factory files it finds; it also updates outdated copies, so run it without `--apply` first. A file that was never recorded and no longer matches the factory shows as `DIFFERS`, because the tools cannot tell an old copy from your edits; merge it by hand. `health_check.py` reports outdated files too, but it does not check that Copilot runs the hook.

Copilot CLI also runs the hook in `.claude/settings.json`, so in a project that installs both, it runs the guard twice, with the same decision. **If your `.claude/settings.json` has the command from version 0.9.2 or earlier, with `${CLAUDE_PROJECT_DIR:-.}`, replace it with the one in [`claude-settings.json`](claude-settings.json).** On Windows, Copilot runs it in PowerShell, where the old command cannot find `guard.py`, so nearly every call is blocked. `health_check.py` shows a `NOTE` when a project still has it.

On Windows, PowerShell can turn the guard's exit code 2 into 1; Copilot's documentation says any non-zero exit from a `preToolUse` hook denies the call. Do not add `; exit $LASTEXITCODE` to the command: when `python` is not found, it exits 0 and lets the call through.

**If the hook cannot find `guard.py`, every matching tool call is blocked**, because Python exits with code 2 when a script file is missing. Fix the path in the command if the agent reports that it cannot open `guard.py`.

## Test it

Feed it a tool call and check the exit code (`2` = blocked, `0` = allowed):

```text
echo '{"tool_name":"Bash","tool_input":{"command":"git push --force"}}' | python3 .claude/hooks/guard.py
echo '{"toolName":"bash","toolArgs":{"command":"ls"}}' | python3 .github/hooks/guard.py
```

Then ask the agent to do something it should block, such as "show me the contents of .env", and confirm it is refused with the guard's reason. For a full test in a scratch project, including a wrong `guard.py` path and both configs in one project, follow the [live test of the example guard hooks](../../docs/COMPATIBILITY-TESTS.md#live-test-of-the-example-guard-hooks) and record the results there.

`tests/test_guard_integration.py` in Agent Factory runs the commands from both example configs in `sh`, and in PowerShell on Windows, with sample tool calls. It starts no agent, so it does not replace the live test.

## Limits

- **It matches patterns.** A command can get around it, for example through a script file, an alias, `find -delete`, or a variable that holds the file name. The same goes for a word split by quotes or a backslash (`r\m`), a shortened long option (`git reset --har`), a `;`, `&` or `|` in quotes before the option (`rm 'a;b' -rf`), and a Windows spelling of a file name such as `.env.` or `.env::$DATA`. It allows `git checkout -- .` and `git restore .`, which discard uncommitted changes, and a shell command that changes the hook config in a way the rules above don't name, such as a Python one-liner or `cd .claude` followed by a write to `settings.json`. Treat it as a safety net for honest mistakes, not as a sandbox.
- **It can block harmless commands.** It cannot tell a file name from code that looks like one. `grep event.key src/` is blocked because `event.key` looks like a key file, and so is a jq filter when it is not the first word after `jq`. The agent is told to ask you; run the command yourself, or add an exception for your project.
- **It only sees tool calls.** It cannot stop the agent from writing a secret into a file it already holds, or from running tools that do not pass through hooks.
- **It only sees the tools in the matcher.** The Claude Code config covers `Bash`, `PowerShell`, `Read`, `Write`, `Edit`, `MultiEdit`, `NotebookEdit` and `Grep`. Before `Grep` was added, a live test showed Grep could read `.env`. `Glob` is not covered; it lists file names, not their contents. A Grep over a whole folder with no file pattern is allowed, so it can still match lines in a secret file if the search includes hidden or ignored files. Copilot CLI's search includes hidden files: in the live test it showed the contents of `.env`, except when `.gitignore` listed the file. Keep secret files in `.gitignore`. If your agent has other tools that read files, add them to the matcher and test them.
- **Hook behavior depends on the agent and its version.** In Claude Code, a hook that fails with an exit code other than 2, or cannot start, does not block the call unless it sets `onFailure` to `block`, as this example does. Check whether your version treats a timeout as a failure. Copilot treats a timeout as allow. Copilot hooks in Visual Studio Code are in public preview. Check the current documentation: [Claude Code hooks](https://code.claude.com/docs/en/hooks), [GitHub Copilot hooks](https://docs.github.com/en/copilot/concepts/agents/coding-agent/about-hooks).
- **An agent may suggest skipping a failed hook.** In the live test, with a broken `guard.py` path, Claude offered to read the file another way and skip the hook. It did not do it, but nothing in the hook stops a later attempt. The deny rules above block the most important cases even when the hook fails.
- **Use real controls for things that must never happen:** branch protection, required reviews, secret scanning, and the agent's own permission settings.
