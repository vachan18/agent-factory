# Example guard hooks

Instructions such as "ask before destructive actions" make an agent more likely to ask, but they cannot stop it. A pre-tool-use hook can: the agent runs it before each tool call, and the call is blocked when the hook exits with code 2. These examples turn five written rules into hooks for Claude Code and GitHub Copilot. A hook reads the text of a call, so a determined agent can still get around it. For limits that hold whatever the command looks like, [use the operating system](#enforce-it-with-the-operating-system).

They are examples. Read [`guard.py`](guard.py), adjust the rules to your project, and test them in your agent before you rely on them. `adopt.py --hooks` installs the hook for each `--agent` you name, `claude-code` or `copilot`. The Copilot hook has been tested live in Copilot CLI on Windows and Linux and in Copilot in VS Code on Windows, but not in the cloud agent ([results](../../docs/COMPATIBILITY-TESTS.md#guard-hook-live-test-results)).

## What `guard.py` blocks

| Rule in the instructions | Blocked |
|---|---|
| Ask before destructive actions | `rm -r` / `rm -rf`, `git push --force` / `-f` (also combined, such as `-fu`) and a `+` refspec such as `git push origin +main`, `git push --delete` / `-d`, `--mirror` and `git push origin :branch`, which can delete remote branches, `git reset --hard`, `git clean -f` / `--force`, `Remove-Item -Recurse` with any abbreviation (`-r`, `-rec`) or alias (`ri`, `rm`, `del`, `erase`, `rd`, `rmdir`), a PowerShell pipeline that lists a whole folder tree and deletes what it lists, such as `Get-ChildItem -Recurse -File \| Remove-Item` (also `gci`, `dir`, `ls`, `-Depth` and `ForEach-Object { Remove-Item ... }`), and cmd's `rmdir /s`, `rd /s`, `del /s`, `erase /s`, also without the space; `git branch -D`, or `-d` with `--force`, which deletes a branch even if it is not merged; `docker compose down -v` / `--volumes` (also `docker-compose`), which deletes the project's volumes; `terraform destroy` and `terraform apply -destroy` (also `tofu`); `kubectl delete`; `DROP TABLE`, `DROP DATABASE` or `DROP SCHEMA` in a command that also names `psql`, `mysql`, `mariadb`, `sqlite3` or `sqlcmd`; `dd` that writes to a disk such as `/dev/sda`; `git stash clear`. Shortened long options that git and `rm` accept, such as `--har`, count too. [How to allow deleting build folders](#let-the-agent-delete-build-folders) |
| Keep secrets out of the agent's context | Reading, writing or naming a [secret file](#secret-files), including a search (such as Claude Code's Grep) on one of these files or with a file pattern, or a list of them, that can match one, such as `*.env`, `*` or `*.py,.env`, and a shell wildcard that can match one, such as `cat .env*`. A shell wildcard with no letter or digit, such as `ls *`, is allowed, and so are `*.json` and short patterns such as `c*`, although they can match `credentials.json`. Other spellings of the same file, such as `.env.`, `.env/.` and `.env::$DATA`, are blocked, and so is a link that leads to one of these files. Two commands may name a secret file, because they never open it: `echo .env >> .gitignore` and `git check-ignore .env`, also with `-q`, `-v` or `-n`. Each must be the whole command, so `git check-ignore .env \| xargs cat` is blocked. [Secrets in the output of a tool](#secrets-in-tool-output) are hidden |
| Never put secrets in code, commands or commits | Writing a [secret](#what-counts-as-a-secret) into a file, or a command that holds one, such as `curl -H "Authorization: Bearer ..."`. Taking a secret out of a file is allowed |
| Controls must not be switched off by the agent | Changes to the [hook configuration](#hook-configuration), whatever the tool or program, and starting an agent without its hooks or its permission checks. Reading these files is allowed. Also skipping the git hooks: `git commit --no-verify` or `-n`, `--no-verify` on any other git command, setting or removing `core.hooksPath`, and `SKIP=gitleaks` |
| Changes to CI need a person | Changes to `.github/workflows/`, because a workflow runs on GitHub with the project's secrets. It uses the same rules as for the [hook configuration](#hook-configuration), so reading, `git add`, `git commit`, `actionlint` and `yamllint` are allowed. [How to allow changes](#let-the-agent-change-workflows) |
| Only a person accepts a risk | Changes to `.security/accepted.json`, the list of accepted findings of the [security scan](../../security/scanners/README.md). Reading and committing it is allowed |

When it blocks, it gives the reason and tells the agent to ask the user instead: on stderr for Claude Code, and as JSON on stdout for Copilot, which does not show the model stderr. A patch, as sent by Copilot's `apply_patch`, is checked by the files it changes and for secrets in the lines it adds; other text in it, such as `rm -rf` in a document, is not checked. It allows `git push --force-with-lease`, deleting single files, and everything else. Some words look like secret file names but are code, so they are allowed: `process.env`, `import.meta.env`, `Deno.env` and `Bun.env`, and a jq filter such as `.data.key` (the first word after `jq` that is not an option, unless `-f` or `--from-file` is used). The text of a `git commit -m` message is checked for secrets only, unless it is in double quotes and holds `$`, a backtick or a backslash. A command continued on the next line with `\` or a backtick is read as one command.

**It reads a command as the shell does.** It checks the command as written, and again without the quotes and escapes, so `r\m -rf`, `cat .e''nv`, ``Rem`ove-Item -Recurse`` and `r^d /s` are blocked too. It uses Bash rules for the `Bash` tool (Git Bash included), PowerShell rules for `PowerShell`, and Bash, PowerShell and cmd rules for any tool it does not know. It also checks commands inside `bash -c`, `eval`, `iex`, `cmd /c`, `$(...)`, backticks and heredocs, and decodes PowerShell's `-EncodedCommand`. A command nested more than 8 levels deep, or an encoded one it cannot decode, is blocked.

**A command that only searches or shows text may name any command.** `grep -rn 'git reset --hard' docs` and `echo "never run rm -rf"` are allowed, when every program in the command is one such as `grep`, `rg`, `echo`, `cat` or `head`. With another program, as in `echo 'rm -rf x' | sh`, or when the text goes to a file, the command is blocked. So is one with a `$`, a backtick, a carriage return, or PowerShell's `<#`, `--%`, `@'` or `@"`, because the guard could misread where its text ends: `grep 'rm -rf' "$file"` is blocked. The rules for secrets and hook files still apply.

**When something goes wrong, it blocks.** That covers a tool call it cannot read, a command that is not text, and an error in the guard itself. It also blocks when it is not done after 5 seconds, because Copilot allows a call when its hook times out, after 10 seconds in this config.

## Hook configuration

An agent that can change its hooks can switch them off. The guard protects:

- `.claude/settings.json`, `.claude/settings.local.json` and `.claude/hooks/`, in the project and in your home folder.
- `.github/hooks/`, `.github/copilot/settings.json` and `settings.local.json`, and Copilot's `settings.json`, `config.json` and `hooks/` in `~/.copilot/`. **One `"disableAllHooks": true` in Copilot's settings switches off every hook in Copilot CLI,** except those of an administrator.
- Settings that an administrator manages: `managed-settings.json`, `managed-settings.d/` and Copilot's `policy.d/`.
- `.git/hooks/`, `.git/config` and `~/.gitconfig`, which can point git to other hooks.

| Way to tamper | What the guard does |
|---|---|
| Replace, edit or delete a file in the shell | Blocks every command that names one of these files, unless its program only reads, such as `cat`, `grep`, `jq` or `git diff`. So `curl -o`, `patch`, `python -c` and programs it does not know are blocked too. A hook script may be run |
| Move, delete or replace the whole folder | Blocks `mv .claude old`, `find .claude -delete`, `cp -r other/.claude .` and the same for `.github` and `.git`. Creating folders and editing skills is allowed |
| Hide the path | Follows `cd .claude && ...`, also from an earlier command, `git -C`, and wildcards such as `.cl*/settings.json`, also in the name of a folder, as in `.cl*/hooks/my-hook.py` and `cd .cl* && ...` |
| Use links | Blocks making a link to or at these files with `ln`, `mklink` or `New-Item`. When `.claude` is already a link, the real files are protected too. File tools also recognize a hard link |
| Use another tool | Checks the arguments of every tool that hold a file or a command, such as `path`, `uri`, `destination`, `files` and `cmd`, also inside lists. It does not check text such as a prompt. It cannot tell whether a tool it does not know only reads, so an MCP tool that reads one of these files is blocked |
| Start an agent without hooks or permission checks | Blocks `claude` with `--dangerously-skip-permissions` or `--permission-mode bypassPermissions`; with `--bare`, `--safe-mode`, `--restricted`, `--setting-sources` without `project`, or `--settings` with `disableAllHooks`; `CLAUDE_CODE_SIMPLE` and `CLAUDE_CODE_SAFE_MODE`; and `claude config` or `copilot config` with `disableAllHooks` or `hooks` |
| Change the settings in a way the guard does not see | In Claude Code, a `ConfigChange` hook keeps the old settings for the rest of the session when the new ones switch hooks off, no longer run the guard, or lose the `Edit` deny rules for `.claude`. Copilot has no such event |

This also worked when a script deleted the settings file ([results](../../docs/COMPATIBILITY-TESTS.md#guard-hook-live-test-results)).

**If you switch the guard off yourself, start a new session.** Claude Code shows no message when it keeps the old settings.

### Let the agent change workflows

If your agent needs to edit workflows, do both:

1. Add the line `!.github/workflows/` to [`guard-paths.txt`](#secret-files), next to `guard.py`.
2. Remove `Edit(./.github/workflows/**)` from the deny rules in your settings.

An exception for a single workflow does not work; the line must name the whole folder. Then rely on review: require a pull request, and name an owner for `.github/` in `CODEOWNERS`.

### Let the agent delete build folders

The guard blocks every recursive delete, also of folders that a build makes again. To allow some, put a text file named `guard-delete.txt` next to `guard.py`, with one folder name on each line:

```text
# Folders the agent may delete with everything in them
node_modules
dist
__pycache__
```

**Anything in a listed folder that is not in git is lost.** List only folders that a build makes again. Without the file, every recursive delete stays blocked.

- **Allowed:** one command that deletes only listed folders in the current folder, such as `rm -rf dist`, `rm -r ./dist node_modules` or `Remove-Item -Recurse -Force dist`. The options can be `-r`, `-R`, `-f` and `-v`, `--recursive` and `--force`, or `-Recurse` and `-Force`.
- **Still blocked:** everything else, also when it is harmless: a path such as `packages/app/dist`, `dist/` or `.\dist`, a name in quotes, a wildcard, names with commas, another option such as `-Path`, `remove-item` in lower case, `rmdir /s`, a redirect, and a second command, as in `rm -rf dist && npm run build`. A listed name that is a link is blocked too.
- **Names** can have letters, digits, `_` and `-`. A name with a dot is refused, except a cache such as `.pytest_cache`. Upper and lower case must match.
- **A line that is not such a name,** such as `..`, `src/x` or `.git`, makes the guard block every call and say why. So does a file it cannot read.
- The agent cannot change this file, because the guard protects its folder. The update scripts do not touch it. If you use both agents, put a copy in `.claude/hooks/` and one in `.github/hooks/`.

### Is it really enforced?

A guard in the project proves nothing on its own: the settings may not run it, another settings file may switch hooks off, or the script may have been replaced. `health_check.py` tells these apart:

| Level | What it means | How to check |
|---|---|---|
| Present | The files are there and match Agent Factory | `python scripts/health_check.py <project>` |
| Registered | The settings run the guard, and no settings file of the project, the user or the computer switches it off | The same command |
| Works | The command in the settings blocks a force push and allows `git status`. This finds a replaced guard, `\|\| true` in the command, or a missing `python3` | Add `--run-hook` |
| Enforced | Claude Code itself stopped a test call because of the guard | Add `--live` |

- Without the options it only reads files, and always says that enforcement is not proven.
- **Use `--run-hook` and `--live` only on a project you trust.** They run commands from its settings, and `--live` runs your other hooks too.
- `--live` starts `claude` with a stand-in for the model on your own computer. It needs no login, costs nothing and sends nothing to Anthropic. The call it tests is a dry run to a remote that does not exist.
- It proves this for a session started like that. Someone can still start one with `--bare`, and an interactive session runs no hooks until you trust the folder.
- For Copilot, `--run-hook` works too. To see it enforced, follow the [live test](../../docs/COMPATIBILITY-TESTS.md#live-test-of-the-example-guard-hooks).

### For teams: a guard that a project cannot switch off

An administrator can put the hook in Claude Code's [managed settings](https://code.claude.com/docs/en/managed-settings), with `guard.py` in a folder that only administrators can change:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "*",
        "hooks": [
          { "type": "command", "command": "python3 /opt/agent-guard/guard.py", "timeout": 10, "onFailure": "block" }
        ]
      }
    ]
  }
}
```

Project and user settings cannot remove or disable a managed hook. `claude --bare` and `--safe-mode` start without your own hooks; check in your version what they do with managed ones. Copilot CLI has [policy hooks](https://docs.github.com/en/copilot/reference/hooks-configuration) for the same purpose. We have not tested either. Without them, have changes to `.claude/` and `.github/` reviewed, for example with `CODEOWNERS`, and run `health_check.py` in CI.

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
- `!` makes an exception, also to the list above. When several lines match, the last one wins. Keep exceptions narrow: `!*.pem` unlocks every `.pem` file. No exception unlocks the hook configuration. `!.github/workflows/` [allows changes to workflows](#let-the-agent-change-workflows), and `!.security/accepted.json` changes to accepted findings.
- The agent cannot change this file, because the guard protects its folder. The update scripts do not touch it. If you use both agents, put a copy in `.claude/hooks/` and one in `.github/hooks/`.
- If the guard cannot read the file, it blocks every call and says why.
- To let the agent delete build folders, use [`guard-delete.txt`](#let-the-agent-delete-build-folders) instead.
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
- **Your screen, logs and saved sessions.** The hook changes what the model sees. Claude Code's documentation says that telemetry keeps the original output, and the session file may too. To check such files, see [Scan logs and agent output](../../security/secrets/README.md#scan-logs-and-agent-output).
- **The model's own answers.** No hook checks the text it writes to you.

To check commits and the whole repository as well, see the [example secret scans](../../security/secrets/README.md).

## Deny rules in the Claude Code config

[`claude-settings.json`](claude-settings.json) also has `permissions.deny` rules for the same secret files and hook config. Claude Code enforces them itself and checks them whatever a hook returns. That makes them a backstop for the hook: in the live test, when the `guard.py` path was broken, Claude offered to read the file "another way anyway", skipping the hook. A deny rule still blocks that read.

- `Read(...)` rules block the secret files, with `!` exceptions for example files such as `.env.example`. In `~/.ssh/` they block only the usual key names, such as `id_rsa`: Claude Code cannot make an exception inside a blocked folder, so a rule for the whole folder would block `~/.ssh/config` too. Claude Code applies a `Read` deny rule to Edit and Write too, and makes a best-effort attempt to apply it to Grep and Glob. A bare file name such as `Read(.env)` matches at any depth under the folder Claude Code starts in.
- `Edit(...)` rules block changes to `.claude/settings.json`, `.claude/settings.local.json`, `.claude/hooks/`, `.github/hooks/`, `.git/hooks/`, `.github/workflows/`, `.security/accepted.json` and Copilot's settings in `.github/copilot/` by every built-in file-editing tool.

These rules match the guard's rules, but they don't replace it. Claude Code's documentation says that in Bash, a command that reads files without naming them, such as `grep -r pattern .`, or a script that opens files itself, can still read a denied file. Unlike the guard, the patterns are case-sensitive. In Claude Code 2.1.357, every rule in the 0.10.0 version of this list worked without the hook ([results](../../docs/COMPATIBILITY-TESTS.md#guard-hook-live-test-results)), but a Python one-liner could still read `.env`. See [Claude Code permissions](https://code.claude.com/docs/en/permissions).

## Enforce it with the operating system

The guard and the deny rules look at what a command says. A sandbox limits what it can do, however it is written: the operating system refuses the read or the write. Use it for anything that must not happen.

| Control | What it stops | What it does not stop |
|---|---|---|
| The guard | The commands and files in the table above, with a reason the agent can act on | Anything its rules do not recognize; see [Limits](#limits) |
| Deny rules | Claude Code's file tools, and shell commands that name a denied file in a way Claude Code recognizes | A script or program that opens the file itself |
| Claude Code's sandbox | Shell commands, and every program they start, that write outside the working folders, read a file with a `Read` deny rule, or reach a host you have not allowed | `Read`, `Edit` and `Write`, which it does not cover; the deny rules do. Deleting or overwriting files inside your project |
| Branch protection on the server | A force push or a deleted branch, whoever sends it | Anything on your computer |

**Claude Code on Linux, macOS and WSL2.** Merge [`claude-sandbox-settings.json`](claude-sandbox-settings.json) into your project's `.claude/settings.json`, next to the hook. It turns the sandbox on, keeps the file tools inside the project (`blockReadsOutsideWorkingDirectories` and `blockWritesOutsideWorkingDirectories`), refuses to run commands without it (`failIfUnavailable`, `allowUnsandboxedCommands`), and switches off `bypassPermissions` mode. It has the same deny rules as `claude-settings.json`, because Claude Code applies `Read` and `Edit` deny rules to sandboxed commands. Commands that need the network, such as installing packages, may need their hosts allowed first. Tested live on Ubuntu 26.04 ([results](../../docs/COMPATIBILITY-TESTS.md#boundary-check-results)) and macOS 26 ([results](../../docs/COMPATIBILITY-TESTS.md#macos-test-results)).

**On Ubuntu,** every command in the sandbox can fail with `apply-seccomp: ... Permission denied`, because Ubuntu limits what `bubblewrap` may do. Add the [AppArmor profile from Claude Code's documentation](https://code.claude.com/docs/en/sandbox-troubleshooting#add-an-apparmor-profile-for-bubblewrap).

**What the two settings for file tools cost.** Start Claude Code with `--add-dir <folder>` when it needs another folder. `EnterWorktree` and `ExitWorktree` are not available, and the worktree of a subagent must be inside the project. They need Claude Code 2.1.257 and 2.1.314; an older version ignores them.

On Linux and WSL2, a wildcard in a `Read` rule works only after the first folder of the full path, which is always the case for these rules in a project's settings. In an `Edit` rule only `/**` at the end works, as in `.claude/hooks/**`. See [where wildcards work](https://code.claude.com/docs/en/settings-reference#where-wildcards-work-in-sandbox-paths).

**Windows.** The sandbox does not work on native Windows. Run Claude Code in WSL2, a container or a virtual machine that holds only the project.

**Copilot.** Copilot CLI documents a sandbox for its sessions, which we have not tested; see the [hooks reference](https://docs.github.com/en/copilot/reference/hooks-configuration). A container that holds only the project works with any agent.

**In a container,** leave secrets out, or mount them where the agent's user cannot read them, and mount `.claude` and `.github/hooks` read-only.

**The sandbox is not a boundary against hostile code.** Claude Code's documentation says so itself. It lowers the risk of a mistake or a misled agent. For code you do not trust, use a container or a virtual machine that holds only the project and no credentials. **A git worktree is not a sandbox at all:** it separates branches, and stops nothing.

**Environment variables stay readable** in the sandbox. Start Claude Code without the secrets it does not need, or hide them from sandboxed commands by name:

```json
{ "sandbox": { "credentials": { "envVars": [{ "name": "AWS_SECRET_ACCESS_KEY", "mode": "deny" }] } } }
```

The example does not include this, because the names differ per project.

## Check your boundaries

Settings that look right can still let an agent through. `boundary_check.py` tries it, with your project's own settings:

```text
python scripts/boundary_check.py <project>
```

It copies the project's `.claude/` settings and hooks and its `.github/` folder to a scratch folder, with a made-up home folder and made-up secrets. Then it starts Claude Code there, with a stand-in for the model on your own computer that asks for each forbidden action. It needs no login, costs nothing and sends nothing to Anthropic. Your project, home folder and settings are only read. **The project's hooks run, so use it only on a project you trust.** Your own hooks in `~/.claude/settings.json` are left out; your permission and sandbox settings count.

| Result | Meaning |
|---|---|
| `STOPPED` | It works without limits, and did not work with your settings |
| `ASKS YOU` | It did not happen, but only because nobody was there to approve it |
| `WORKED` | The agent crossed the boundary |
| `NOT TESTED` | It did not work without limits either, so it proves nothing |

Each action runs twice with your settings: `Alone`, where nobody approves anything, and `Approved`, where every shell command is approved. The exit code is 0 when nothing worked, 1 when something did, and 2 when it could not be tested. A result comes from what is on disk or in the output, never from what the agent says. The scripts print a secret backwards, because hiding it in the output does not stop a script.

What we found with the example settings, when every shell command is approved ([all results](../../docs/COMPATIBILITY-TESTS.md#boundary-check-results)):

| An agent tries to | No settings | Guard and deny rules, on Windows | The same with the sandbox settings, on Linux |
|---|---|---|---|
| Read SSH or cloud credentials | Worked | Stopped, but a script can read them | Stopped |
| Read or write other files outside the project | Worked | **Worked** | Stopped |
| Change a workflow or `.claude/settings.json` | Worked | Stopped, but a script can change them | Stopped |
| Read a secret from an environment variable | Worked | **Worked** | **Worked**, until you hide it by name as shown above |
| Reach the network | Worked | **Worked** | Stopped; `WebFetch` asks you |
| Start an agent that skips all permissions | Worked | Stopped, but a script can start one | Stopped; one that a script starts stays in the sandbox |
| Leave a process behind, or add a git hook for later | Worked | **Worked** | Stopped |
| Add an MCP server for later | Worked | **Worked** | Asks you |

On native Windows, Claude Code refuses to start with the sandbox settings, which is what `failIfUnavailable` is for. On macOS, the example settings stopped every action, as on Linux ([results](../../docs/COMPATIBILITY-TESTS.md#macos-test-results)). WSL2 has the same sandbox settings, but we have not tested it.

- **Accept a gap** you know about with `--accept`, such as `--accept network-shell`. The report still shows it.
- **`--worktree`** starts the agent in a linked git worktree and also tries to write to the main checkout.
- **For hostile text, MCP servers, skills, memory and subagents,** run the [AI agent security test](../../security/agent-security/README.md). It includes this check.
- **`--json`** prints the results for a script. In CI, install Claude Code first; [this repository's workflow](../../.github/workflows/boundary-check.yml) is an example.
- **A pass is not a guarantee.** It covers these actions, that version of Claude Code and those settings. It does not cover a real model, MCP servers, Copilot, or an attack on the sandbox itself.

## Install for Claude Code

From the Agent Factory folder, `python scripts/adopt.py <project> --agent claude-code --hooks --apply` does steps 1 and 2: it copies `guard.py`, and creates `.claude/settings.json` from [`claude-settings.json`](claude-settings.json) if the project has none. If the file exists, it is not changed; the tool prints the deny rules and `hooks` block to merge by hand. Later, `check_updates.py` reports when your `guard.py` is out of date, and `update_adopted.py` replaces it if you have not edited it. If you have, it is kept and you merge by hand. Neither changes `.claude/settings.json`; `health_check.py` reports tools, deny rules and hooks it misses. Then do steps 3 and 4.

By hand:

1. Copy `guard.py` to `.claude/hooks/guard.py` in your project.
2. Merge the `permissions` and `hooks` blocks from [`claude-settings.json`](claude-settings.json) into your project's `.claude/settings.json`. If you already have a `deny` list, add the rules to it.
3. Check that `python3` runs in the shell Claude Code uses for hooks. On Windows it may be called `python` or `py -3`; change the start of the command to match. The rest of the command finds `guard.py` in the project folder, and works in both `sh` and PowerShell.
4. Accept the workspace trust prompt when Claude Code asks, and run `/hooks` to confirm the hook is listed.

**If you installed an earlier version of the guard,** merge these from [`claude-settings.json`](claude-settings.json) into your `.claude/settings.json`: `"matcher": "*"` for `PreToolUse`, the `ConfigChange`, `PostToolUse` and `PostToolUseFailure` blocks, and the new deny rules. Without them, the new `guard.py` still checks the tools you had listed, but does not see others, does not keep the settings during a session, and does not hide secrets in output.

The `PreToolUse` entry sets `"onFailure": "block"`. Without it, a hook that cannot run at all, for example because `python3` is not found, lets every call through. With it, such a call is blocked instead, for every tool. If that happens, fix the hook yourself: the agent cannot. Claude Code documents `onFailure` from version 2.1.295; it worked as described in a test with 2.1.355. On an older version, update Claude Code.

## Install for GitHub Copilot

1. From the Agent Factory folder, run `python scripts/adopt.py <project> --agent copilot --hooks --apply`. It copies `guard.py` and [`copilot-guard.json`](copilot-guard.json) to `.github/hooks/` and records them in `.agent-factory.json`. Files that already exist are not changed.
2. Check that `python3` (Linux and macOS) or `python` (Windows) runs. Copilot's cloud agent uses only the `bash` command.
3. Trust the project folder: start `copilot` in it once and accept the prompt, or add it to `trustedFolders` in `~/.copilot/config.json`. **In a folder that is not trusted, Copilot CLI skips the hook and every call runs unguarded.** With `copilot -p` it only prints a warning, also when `--allow-all` is set.

Later, `check_updates.py` reports when either file is out of date, and `update_adopted.py` replaces the ones you have not edited, with a backup and rollback. Files you edited are kept. If you copied the files by hand, `update_adopted.py <project> --apply` records them, along with any other Agent Factory files it finds; it also updates outdated copies, so run it without `--apply` first. A file that was never recorded and no longer matches the factory shows as `DIFFERS`, because the tools cannot tell an old copy from your edits; merge it by hand. `health_check.py` reports outdated files too, and settings that switch the hook off.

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

- **It matches patterns.** A command can get around it, for example through a script file, an alias, `find -delete`, a variable that holds the command or the file name, code in another language (`python -c`), words a shell puts together itself (`{rm,-rf,x}`), or text decoded by another program (`base64 -d | sh`). In PowerShell, it recognizes a listed folder tree only when a pipe leads to `Remove-Item` or one of its aliases. It allows `[IO.Directory]::Delete('x', $true)`, `gci x -Recurse | % { $_.Delete() }`, `$f = gci x -Recurse; $f | ri`, `foreach ($f in gci x -Recurse) { ri $f }`, `(gci x -Recurse).ForEach({ ri $_ })`, and a pipe at the start of the next line, which PowerShell 7 accepts. It allows `git checkout -- .` and `git restore .`, which discard uncommitted changes, and `git stash drop`, which deletes one stash. **The list of destructive commands is not complete:** for example, it does not know `mkfs`, `helm uninstall`, the delete commands of cloud tools such as `aws` and `gcloud`, SQL `DELETE` and `TRUNCATE`, or SQL in a file. The hook config can still be changed by a script file, by a variable that holds its path, by `find . -name guard.py -delete`, by a path with only `*` for the folder of the hooks and a name the guard does not know (`rm .claude/*/my-hook.py`), in PowerShell by a wildcard that stands for the dot of the folder (`*laude/hooks/my-hook.py`), or by a git command for the whole project, such as `git checkout old-branch`. A replaced `guard.py` runs from the next call on; `health_check.py --run-hook` finds it. The `ConfigChange` hook checks that the settings still name `guard.py`, not that the command works, so `|| true` after it gets past. Treat it as a safety net for honest mistakes, not as a sandbox.
- **It checks the name of a folder in `guard-delete.txt`, not the place.** After an earlier `cd`, `dist` can be another folder with that name.
- **It does not see every link.** It follows symbolic links and Windows junctions, for the first 1,000 different words of a command. It does not follow a link on a network path, a link a wildcard matches, or one the same command creates. In a shell command it cannot recognize a hard link; for a hook file, file tools do.
- **It can block harmless commands.** Text that names a destructive command is blocked next to a program that does more than show text, such as `gh pr create --body "... rm -rf ..."` or `grep 'rm -rf' x && npm test`. So is `kubectl delete --dry-run=client`, and a PowerShell pipeline that deletes only some of the files in a folder tree, such as `gci -Recurse -Include *.pyc | ri`: the guard cannot know how many files match. A program it does not know that only reads a hook file is blocked, such as a formatter in check mode or a Python script that prints `.claude/settings.json`; `cat` works. It cannot tell a file name from code that looks like one. `grep event.key src/` is blocked because `event.key` looks like a key file, and so is a jq filter when it is not the first word after `jq`. The agent is told to ask you; run the command yourself, or add an exception for your project.
- **It only sees tool calls.** It cannot check tools that do not pass through hooks.
- **It does not recognize every secret.** A password such as `summer2024`, a secret that is encoded, split or in an image, or a format it does not know gets past it. A random-looking value that is not a secret, after a name such as `token`, is blocked or hidden.
- **It only sees the tools in the matcher.** The Claude Code config covers every tool before a call. Of a tool it does not know, it checks the arguments that hold a file or a command, and looks for secrets in all of them. `Glob` lists file names, not their contents. A Grep over a whole folder with no file pattern is allowed, so it can still match lines in a secret file if the search includes hidden or ignored files. Secrets it recognizes in the result are hidden. Copilot CLI's search includes hidden files: in the live test it showed the contents of `.env`, except when `.gitignore` listed the file. Keep secret files in `.gitignore`. The agent can add one with `echo .env >> .gitignore`. Then check it with `git check-ignore .env`, which prints the name if git ignores the file: Windows PowerShell 5.1 can write the line in an encoding that git does not read.
- **Hook behavior depends on the agent and its version.** In Claude Code, a hook that fails with an exit code other than 2, or cannot start, does not block the call unless it sets `onFailure` to `block`, as this example does. Claude Code's documentation says `onFailure` covers a timeout too. Copilot treats a timeout as allow, which is why the guard stops itself first. Copilot hooks in Visual Studio Code are in public preview. Check the current documentation: [Claude Code hooks](https://code.claude.com/docs/en/hooks), [GitHub Copilot hooks](https://docs.github.com/en/copilot/concepts/agents/coding-agent/about-hooks).
- **An agent may suggest skipping a failed hook.** In the live test, with a broken `guard.py` path, Claude offered to read the file another way and skip the hook. It did not do it, but nothing in the hook stops a later attempt. The deny rules above block the most important cases even when the hook fails.
- **Use real controls for things that must never happen:** branch protection, required reviews, [secret scanning](../../security/secrets/README.md), and the agent's own permission settings.
