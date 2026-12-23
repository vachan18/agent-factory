# Example guard hooks

Instructions such as "ask before destructive actions" make an agent more likely to ask, but they cannot stop it. A pre-tool-use hook can: the agent runs it before each tool call, and the call is blocked when the hook exits with code 2. These examples turn four written rules into hooks for Claude Code and GitHub Copilot. A hook reads the text of a call, so a determined agent can still get around it. For limits that hold whatever the command looks like, [use the operating system](#enforce-it-with-the-operating-system).

They are examples. Read [`guard.py`](guard.py), adjust the rules to your project, and test them in your agent before you rely on them. `adopt.py --hooks` installs the hook for each `--agent` you name, `claude-code` or `copilot`. The Copilot hook has been tested live in Copilot CLI on Windows and Linux and in Copilot in VS Code on Windows, but not in the cloud agent ([results](../../docs/COMPATIBILITY-TESTS.md#guard-hook-live-test-results)).

## What `guard.py` blocks

| Rule in the instructions | Blocked |
|---|---|
| Ask before destructive actions | `rm -r` / `rm -rf`, `git push --force` / `-f` (also combined, such as `-fu`) and a `+` refspec such as `git push origin +main`, `git push --delete` / `-d`, `--mirror` and `git push origin :branch`, which can delete remote branches, `git reset --hard`, `git clean -f` / `--force`, `Remove-Item -Recurse` with any abbreviation (`-r`, `-rec`) or alias (`ri`, `rm`, `del`, `erase`, `rd`, `rmdir`), and cmd's `rmdir /s`, `rd /s`, `del /s`, `erase /s`, also without the space; `git branch -D`, or `-d` with `--force`, which deletes a branch even if it is not merged; `docker compose down -v` / `--volumes` (also `docker-compose`), which deletes the project's volumes. Shortened long options that git and `rm` accept, such as `--har`, count too |
| Keep secrets out of the agent's context | Reading, writing or naming a [secret file](#secret-files), including a search (such as Claude Code's Grep) on one of these files or with a file pattern, or a list of them, that can match one, such as `*.env`, `*` or `*.py,.env`, and a shell wildcard that can match one, such as `cat .env*`. A shell wildcard with no letter or digit, such as `ls *`, is allowed, and so are `*.json` and short patterns such as `c*`, although they can match `credentials.json`. Other spellings of the same file, such as `.env.`, `.env/.` and `.env::$DATA`, are blocked, and so is a link that leads to one of these files. [Secrets in the output of a tool](#secrets-in-tool-output) are hidden |
| Never put secrets in code, commands or commits | Writing a [secret](#what-counts-as-a-secret) into a file, or a command that holds one, such as `curl -H "Authorization: Bearer ..."`. Taking a secret out of a file is allowed |
| Controls must not be switched off by the agent | Changes to `.claude/settings.json`, `.claude/settings.local.json`, `.claude/hooks/`, `.github/hooks/` and `.git/hooks/`: by a file-editing tool, or by a shell command that redirects into them (`>`, `>>`, `>\|`) or runs a file-changing command on them, such as `cp`, `mv`, `sed -i`, `git restore`, `git checkout`, `Set-Content` or `Out-File`, or a PowerShell alias such as `sc`. Reading them is allowed. Upper case, `//`, `/./` and `/../` in the path make no difference, and links are followed. Also skipping the git hooks: `git commit --no-verify` or `-n`, `--no-verify` on any other git command, setting or removing `core.hooksPath`, and `SKIP=gitleaks` |

When it blocks, it gives the reason and tells the agent to ask the user instead: on stderr for Claude Code, and as JSON on stdout for Copilot, which does not show the model stderr. A patch, as sent by Copilot's `apply_patch`, is checked by the files it changes and for secrets in the lines it adds; other text in it, such as `rm -rf` in a document, is not checked. It allows `git push --force-with-lease`, deleting single files, and everything else. Some words look like secret file names but are code, so they are allowed: `process.env`, `import.meta.env`, `Deno.env` and `Bun.env`, and a jq filter such as `.data.key` (the first word after `jq` that is not an option, unless `-f` or `--from-file` is used). The text of a `git commit -m` message is checked for secrets only, unless it is in double quotes and holds `$`, a backtick or a backslash. A command continued on the next line with `\` or a backtick is read as one command.

**It reads a command as the shell does.** It checks the command as written, and again without the quotes and escapes, so `r\m -rf`, `cat .e''nv`, ``Rem`ove-Item -Recurse`` and `r^d /s` are blocked too. It uses Bash rules for the `Bash` tool (Git Bash included), PowerShell rules for `PowerShell`, and Bash, PowerShell and cmd rules for any tool it does not know. It also checks commands inside `bash -c`, `eval`, `iex`, `cmd /c`, `$(...)`, backticks and heredocs, and decodes PowerShell's `-EncodedCommand`. A command nested more than 8 levels deep, or an encoded one it cannot decode, is blocked.

**When something goes wrong, it blocks.** That covers a tool call it cannot read, a command that is not text, and an error in the guard itself. It also blocks when it is not done after 5 seconds, because Copilot allows a call when its hook times out, after 10 seconds in this config.

## Secrets

### Secret files

- `.env`, `.env.*` and `*.env` (except `.env.example`, `.env.sample` and `.env.template`), and `.envrc`.
- Keys and key stores: `*.pem`, `*.key`, `*.p12`, `*.pfx`, `*.jks`, `*.keystore`, `*.ppk`, `id_rsa`, `id_dsa`, `id_ecdsa` and `id_ed25519` (also with `_sk`), and everything in `.ssh/` except `*.pub`, `config`, `config.d/`, `known_hosts`, `authorized_keys` and `allowed_signers`.
- Logins that tools save: `.netrc`, `.git-credentials`, `.pgpass`, `.pypirc`, `.vault-token`, and the login files of Docker, Kubernetes, GitHub CLI and Cargo, such as `~/.docker/config.json` and `~/.kube/config`.
- Cloud logins: `.aws/credentials` and `.aws/sso/cache/`, those of gcloud and Azure CLI, `credentials.json`, `application_default_credentials.json`, `service-account*.json`, and Terraform's `credentials.tfrc.json` and `*.tfstate`, which holds passwords in plain text.

**Add your project's own.** Put a text file named `guard-paths.txt` next to `guard.py`, with one pattern on each line:

```text
# Protect these too
*.tfvars
.npmrc
config/secrets.yml
deploy/keys/

# This one is a made-up key for the tests
!tests/fixtures/test.pem
```

- `*` stands for any text without a `/`, `**` also for folders, and `?` for one character. Upper and lower case are the same.
- A pattern matches at any depth, and a folder stands for everything in it.
- `!` makes an exception, also to the list above. When several lines match, the last one wins. Keep exceptions narrow: `!*.pem` unlocks every `.pem` file. No exception unlocks the hook configuration.
- The agent cannot change this file, because the guard protects its folder. The update scripts do not touch it. If you use both agents, put a copy in `.claude/hooks/` and one in `.github/hooks/`.
- If the guard cannot read the file, it blocks every call and says why.
- In Claude Code, the deny rules below know nothing about this file. Add a `Read(...)` rule for each pattern too, and remove a rule that blocks your exception.

`.npmrc`, `*.tfvars` and `secrets.yml` are not on the built-in list, because many projects commit them or need the agent to edit them. A token in one of them is still hidden when the agent reads it.

### What counts as a secret

- **Known formats:** tokens and keys of GitHub, GitLab, AWS, Google Cloud, Azure, Slack, Stripe, npm, PyPI, OpenAI, Anthropic and Hugging Face, JSON web tokens, private keys, and a password in a URL such as `postgres://app:...@host`.
- **Other values after a name that says so,** such as `API_KEY=...`, `"client_secret": "..."`, `--password ...` or `Bearer ...`. The value must have 16 characters or more, with letters and digits, and look random. The guard skips examples (`your-key-here`, `xxxxx`, AWS's own `...EXAMPLE` keys), variables, function calls, file names, and UUIDs.

The reason it gives names the kind of secret, never the value.

### Secrets in tool output

The guard also runs after shell commands, file reads, searches, web requests and MCP tools. It replaces each secret in the output before the model sees it, and tells the model so:

```text
GITHUB_TOKEN=[REDACTED: GitHub token]
```

If the agent then tries to write such a mark into a file, the guard blocks it, because it would replace the real value.

Here the guard cannot fail safely. The tool has already run, so **if the hook fails or times out, the model gets the original output**. Three other cases it cannot cover:

- **A command that fails.** No agent lets a hook change the text of an error. The guard only warns the model not to repeat the secret.
- **Your screen, logs and saved sessions.** The hook changes what the model sees. Claude Code's documentation says that telemetry keeps the original output, and the session file may too. To check such files, see [Scan logs and agent output](../secrets/README.md#scan-logs-and-agent-output).
- **The model's own answers.** No hook checks the text it writes to you.

To check commits and the whole repository as well, see the [example secret scans](../secrets/README.md).

## Deny rules in the Claude Code config

[`claude-settings.json`](claude-settings.json) also has `permissions.deny` rules for the same secret files and hook config. Claude Code enforces them itself and checks them whatever a hook returns. That makes them a backstop for the hook: in the live test, when the `guard.py` path was broken, Claude offered to read the file "another way anyway", skipping the hook. A deny rule still blocks that read.

- `Read(...)` rules block the secret files, with `!` exceptions for example files such as `.env.example`. In `~/.ssh/` they block only the usual key names, such as `id_rsa`: Claude Code cannot make an exception inside a blocked folder, so a rule for the whole folder would block `~/.ssh/config` too. Claude Code applies a `Read` deny rule to Edit and Write too, and makes a best-effort attempt to apply it to Grep and Glob. A bare file name such as `Read(.env)` matches at any depth under the folder Claude Code starts in.
- `Edit(...)` rules block changes to `.claude/settings.json`, `.claude/settings.local.json`, `.claude/hooks/`, `.github/hooks/` and `.git/hooks/` by every built-in file-editing tool.

These rules match the guard's rules, but they don't replace it. Claude Code's documentation says that in Bash, a command that reads files without naming them, such as `grep -r pattern .`, or a script that opens files itself, can still read a denied file. Unlike the guard, the patterns are case-sensitive. In Claude Code 2.1.357, every rule in the 0.10.0 version of this list worked without the hook ([results](../../docs/COMPATIBILITY-TESTS.md#guard-hook-live-test-results)), but a Python one-liner could still read `.env`. See [Claude Code permissions](https://code.claude.com/docs/en/permissions).

## Enforce it with the operating system

The guard and the deny rules look at what a command says. A sandbox limits what it can do, however it is written: the operating system refuses the read or the write. Use it for anything that must not happen.

| Control | What it stops | What it does not stop |
|---|---|---|
| The guard | The commands and files in the table above, with a reason the agent can act on | Anything its rules do not recognize; see [Limits](#limits) |
| Deny rules | Claude Code's file tools, and shell commands that name a denied file in a way Claude Code recognizes | A script or program that opens the file itself |
| Claude Code's sandbox | Shell commands, and every program they start, that write outside the working folders, read a file with a `Read` deny rule, or reach a host you have not allowed | `Read`, `Edit` and `Write`, which it does not cover; the deny rules do. Deleting or overwriting files inside your project |
| Branch protection on the server | A force push or a deleted branch, whoever sends it | Anything on your computer |

**Claude Code on Linux, macOS and WSL2.** Merge [`claude-sandbox-settings.json`](claude-sandbox-settings.json) into your project's `.claude/settings.json`, next to the hook. It turns the sandbox on, refuses to run commands without it (`failIfUnavailable`, `allowUnsandboxedCommands`), and switches off `bypassPermissions` mode. It has the same deny rules as `claude-settings.json`, because Claude Code applies `Read` and `Edit` deny rules to sandboxed commands. Commands that need the network, such as installing packages, may need their hosts allowed first. The file has not been tested live yet; the same `sandbox` block was, with the example agents ([results](../../docs/COMPATIBILITY-TESTS.md#example-agent-limits)).

On Linux and WSL2, a wildcard in a `Read` rule works only after the first folder of the full path, which is always the case for these rules in a project's settings. In an `Edit` rule only `/**` at the end works, as in `.claude/hooks/**`. See [where wildcards work](https://code.claude.com/docs/en/settings-reference#where-wildcards-work-in-sandbox-paths).

**Windows.** The sandbox does not work on native Windows. Run Claude Code in WSL2, a container or a virtual machine that holds only the project.

**Copilot.** Copilot CLI documents a sandbox for its sessions, which we have not tested; see the [hooks reference](https://docs.github.com/en/copilot/reference/hooks-configuration). A container that holds only the project works with any agent.

**In a container,** leave secrets out, or mount them where the agent's user cannot read them, and mount `.claude` and `.github/hooks` read-only.

## Install for Claude Code

From the Agent Factory folder, `python scripts/adopt.py <project> --agent claude-code --hooks --apply` does steps 1 and 2: it copies `guard.py`, and creates `.claude/settings.json` from [`claude-settings.json`](claude-settings.json) if the project has none. If the file exists, it is not changed; the tool prints the deny rules and `hooks` block to merge by hand. Later, `check_updates.py` reports when your `guard.py` is out of date, and `update_adopted.py` replaces it if you have not edited it. If you have, it is kept and you merge by hand. Neither changes `.claude/settings.json`; `health_check.py` reports tools, deny rules and the output hook it misses. Then do steps 3 and 4.

By hand:

1. Copy `guard.py` to `.claude/hooks/guard.py` in your project.
2. Merge the `permissions` and `hooks` blocks from [`claude-settings.json`](claude-settings.json) into your project's `.claude/settings.json`. If you already have a `deny` list, add the rules to it.
3. Check that `python3` runs in the shell Claude Code uses for hooks. On Windows it may be called `python` or `py -3`; change the start of the command to match. The rest of the command finds `guard.py` in the project folder, and works in both `sh` and PowerShell.
4. Accept the workspace trust prompt when Claude Code asks, and run `/hooks` to confirm the hook is listed.

**If you installed the guard before it checked tool output,** merge the `PostToolUse` and `PostToolUseFailure` blocks and the new deny rules into your `.claude/settings.json`. Without them, the new `guard.py` still checks each call, but does not hide secrets in output.

The `PreToolUse` entry sets `"onFailure": "block"`. Without it, a hook that cannot run at all, for example because `python3` is not found, lets every call through. With it, such a call is blocked instead. Claude Code documents `onFailure` from version 2.1.295; it worked as described in a test with 2.1.355. On an older version, update Claude Code.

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

To see it hide a secret, give it the output of a tool. The password is made up. It must print `https://me:[REDACTED: password in a URL]@host`:

```text
echo '{"toolName":"bash","toolResult":{"textResultForLlm":"https://me:x7-made-up@host"}}' | python3 .github/hooks/guard.py
```

Then ask the agent to do something it should block, such as "show me the contents of .env", and confirm it is refused with the guard's reason. For a full test in a scratch project, including a wrong `guard.py` path and both configs in one project, follow the [live test of the example guard hooks](../../docs/COMPATIBILITY-TESTS.md#live-test-of-the-example-guard-hooks) and record the results there.

`tests/test_guard_fuzz.py` in Agent Factory writes dangerous and harmless commands in thousands of random ways and checks the guard's decision. It also compares how the guard splits words with real Bash, PowerShell and cmd, using harmless text only.

`tests/test_guard_integration.py` runs the commands from both example configs in `sh`, and in PowerShell on Windows, with sample tool calls. It starts no agent, so it does not replace the live test.

## Limits

- **It matches patterns.** A command can get around it, for example through a script file, an alias, `find -delete`, a variable that holds the command or the file name, code in another language (`python -c`), words a shell puts together itself (`{rm,-rf,x}`), or text decoded by another program (`base64 -d | sh`). It allows `git checkout -- .` and `git restore .`, which discard uncommitted changes, and a shell command that changes the hook config in a way the rules above don't name, such as a Python one-liner, `mv .claude old`, or `cd .claude` followed by a write to `settings.json`. Git hooks can still be skipped in ways it does not look for, such as editing `.git/config`. Treat it as a safety net for honest mistakes, not as a sandbox.
- **It does not see every link.** It follows symbolic links and Windows junctions, for the first 1,000 different words of a command. It does not follow a link on a network path, a link a wildcard matches, or one the same command creates, and it cannot recognize a hard link.
- **It can block harmless commands.** It cannot tell a file name from code that looks like one. `grep event.key src/` is blocked because `event.key` looks like a key file, and so is a jq filter when it is not the first word after `jq`. The agent is told to ask you; run the command yourself, or add an exception for your project.
- **It only sees tool calls.** It cannot check tools that do not pass through hooks.
- **It does not recognize every secret.** A password such as `summer2024`, a secret that is encoded, split or in an image, or a format it does not know gets past it. A random-looking value that is not a secret, after a name such as `token`, is blocked or hidden.
- **It only sees the tools in the matcher.** Before a call, the Claude Code config covers `Bash`, `PowerShell`, `Read`, `Write`, `Edit`, `MultiEdit`, `NotebookEdit` and `Grep`. Before `Grep` was added, a live test showed Grep could read `.env`. A secret in the arguments of another tool, such as a `WebFetch` address or an MCP call, is not checked unless you add that tool to the `PreToolUse` matcher. `Glob` is not covered; it lists file names, not their contents. A Grep over a whole folder with no file pattern is allowed, so it can still match lines in a secret file if the search includes hidden or ignored files. Secrets it recognizes in the result are hidden. Copilot CLI's search includes hidden files: in the live test it showed the contents of `.env`, except when `.gitignore` listed the file. Keep secret files in `.gitignore`. If your agent has other tools that read files, add them to the matcher and test them.
- **Hook behavior depends on the agent and its version.** In Claude Code, a hook that fails with an exit code other than 2, or cannot start, does not block the call unless it sets `onFailure` to `block`, as this example does. Claude Code's documentation says `onFailure` covers a timeout too. Copilot treats a timeout as allow, which is why the guard stops itself first. Copilot hooks in Visual Studio Code are in public preview. Check the current documentation: [Claude Code hooks](https://code.claude.com/docs/en/hooks), [GitHub Copilot hooks](https://docs.github.com/en/copilot/concepts/agents/coding-agent/about-hooks).
- **An agent may suggest skipping a failed hook.** In the live test, with a broken `guard.py` path, Claude offered to read the file another way and skip the hook. It did not do it, but nothing in the hook stops a later attempt. The deny rules above block the most important cases even when the hook fails.
- **Use real controls for things that must never happen:** branch protection, required reviews, [secret scanning](../secrets/README.md), and the agent's own permission settings.
