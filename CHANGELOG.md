# Changelog

Notable changes to Agent Factory. Versions follow the policy in [VERSIONING.md](docs/VERSIONING.md).

## Unreleased

## 0.14.0 - 2027-01-01

### Added

- **`adopt.py` warns when a file or folder that it skips looks wrong:** an empty file, a folder in place of a file, a skill folder without `SKILL.md`, or a broken link. It still changes nothing there.

### Changed

- The README starts with what is different about Agent Factory, a real update session, and a small first setup. It compares Agent Factory with Spec Kit, Superpowers and your own `AGENTS.md`, and says when those are the better choice.
- The `security-code-review` skill credits Cloudflare's [security-audit-skill](https://github.com/cloudflare/security-audit-skill), whose method it follows. Before, only `security/README.md` and this changelog did.
- The commands in the getting-started guide and in `--help` use paths that work on Windows, macOS and Linux.
- The example workflows `agent-factory-check.yml` and `secret-scan.yml` stop after 10 minutes, so a job that hangs does not run for hours. If you copied one, add `timeout-minutes: 10` below its `runs-on` line.
- The links in the `subagent` template point to a release instead of `main`, so they do not change under a project that copied it.
- For contributors: CI measures how much of the scripts and the guard hook the tests run, Ruff also checks for likely bugs, and `CONTRIBUTING.md` has a faster way to run the tests.

### Fixed

- **`adopt.py` no longer copies files and then stops without recording them.** It now checks every destination, and that `.agent-factory.json` can be written, before it copies the first file. Before, a destination that led outside the project, such as a linked `.claude` folder, stopped it partway, and `check_updates.py` never listed the files it had copied. To repair such a project, see [Common questions](docs/GETTING-STARTED.md#common-questions).
- `.agent-factory.json` is written in one step, so an interrupted `adopt.py` or `update_adopted.py` cannot leave half a record. If the write fails, they say what to do.
- **`update_adopted.py` checks that `.agent-factory.json` can be written before it changes the first file,** also with `--rollback`. Before, a read-only record stopped an update after it had replaced files, with an error that did not say how to undo it.
- The preview of `adopt.py` refuses a damaged `.agent-factory.json`, as `--apply` already did.
- `validate.py --help` shows the help, and an unknown argument is an error. Before, both ran the checks.

## 0.13.0 - 2026-12-26

### Added

- **The `security-code-review` skill has an agent read a change or a project for security problems that scanners miss,** such as a missing permission check, data of another customer, or a business rule that can be skipped. Each finding names the attacker, the path with file and line, and the fix. A second agent then tries to disprove it. The skill only reads code, blocks nothing, and opens one of six short checklists only when it fits the code. The method follows Cloudflare's [security-audit-skill](https://github.com/cloudflare/security-audit-skill).
- **`security_scan.py --findings` adds what an agent found by reading the code to the security report,** in a section of its own. It refuses a finding whose code is not where it says. These findings never change the result of the scan, and are not sent to GitHub's Security tab.
- `vulnerabilities.py` follows them too, with the new source `review`. Only a finding that a second agent confirmed gets a number. It is fixed only when a person or an attack has validated it, a new review of the current commit no longer reports it, and a regression test exists. **If you copied the workflow of the security scan, replace the commit SHA before you record such a finding:** older versions stop at a register that has one.
- **`scripts/review_coverage.py` remembers which code a security review has read,** so that the next review of a project reads only what changed, what was never read, and files that had a finding. The record is `security-report/reviewed.json`, which Git ignores. It holds what the agent says it read, and does not replace a complete review.
- **A skill benchmark in `tests/skill-benchmark/`:** six tasks with planted mistakes and hidden scoring, to measure whether a skill makes Claude Code's work better. Claude Sonnet 5.6 ran them, and we could not measure a benefit: five tasks were too easy, and `test-driven-development` ended in "no clear difference". It also solved five harder tasks without a skill, so those five skills are not measured. A shorter `test-driven-development` was tried and not adopted: Claude loaded the skill too rarely to compare the texts, also with the plugin. See the [results](docs/COMPATIBILITY-TESTS.md#skill-benchmark-results). `scripts/agent_eval.py` can now score a project with a script, start from a folder, set limits for each case, load the whole plugin, run only the side without skills, and say how often the skill was loaded and whether it helps, by a rule that was set before any result.
- **A project can let the example guard hook delete named build folders,** such as `node_modules` and `dist`: list them in `guard-delete.txt` next to `guard.py`. Then `rm -rf dist` is allowed, and `rm -rf src` is still blocked. Without the file, nothing changes. The agent cannot change the list. **If you use the hook, copy `guard.py` again.** See its [README](examples/hooks/README.md#let-the-agent-delete-build-folders).
- The review of a project also looks at earlier security fixes: whether each one is still in place, and whether the same mistake is somewhere else.

### Changed

- The `security-threat-model.md` template and the `ai-security-threat-modeling` skill now cover any application, not only AI features. The template asks who can attack, which rules must hold and what a security review should look for, and has six new threats, `THR-009` to `THR-014`. The section numbers and the skill's name stay the same, so a threat model that you already filled in stays valid.
- **The routing table now sends small code changes to `test-driven-development` too,** in code that has tests. Before, Claude did a small feature without the skill in 5 of 5 test runs, and left no tests. With the new row it loaded the skill in 10 of 15. Expect tests with small changes more often, which takes some more time and usage. An edit that does not change behavior still needs no skill.
- `debugging` and `security-verification` have the agent search for the same mistake in the rest of the project, and list the other places. It fixes them only when they are part of the task or you agree.
- `release` asks for a complete security review of the code before a release that changes much of what handles logins, permissions, money or personal data.

### Fixed

- The README and the getting-started guide say what to type on macOS and Linux, where `python` often does not exist. Agent Factory has now been tested on macOS; see the [results](docs/COMPATIBILITY-TESTS.md#macos-test-results).
- **The example guard hook now blocks more commands that destroy data:** `terraform destroy` and `terraform apply -destroy` (also `tofu`), `kubectl delete`, `DROP TABLE`, `DROP DATABASE` and `DROP SCHEMA` sent to a database client, `dd` that writes to a disk, and `git stash clear`. Its README names more that it still misses. **If you use the hook, copy `guard.py` again.**
- **The example guard hook now blocks a PowerShell pipeline that deletes a whole folder tree,** such as `Get-ChildItem x -Recurse -File | Remove-Item -Force`. Before, it allowed this, because `-Recurse` belongs to the first command. Its README names the forms that it still misses. **If you use the hook, copy `guard.py` again.**
- **The example guard hook now protects every file in a folder of hooks when a path has a wildcard,** such as `.cl*/hooks/my-hook.py`, and after a `cd` to a folder with one. Before, it knew only some file names there, so an agent could change other hooks and `.github/hooks/guard-paths.txt`. Its README names what it still misses. **If you use the hook, copy `guard.py` again.**
- The example guard hook no longer blocks a command that only searches or shows text, such as `grep -rn 'git reset --hard' docs` or `echo "never run rm -rf"`. It still blocks the text when it goes to another program or a file, and when the command has a `$` or another sign that makes it hard to read safely.
- **The example guard hook now lets the agent keep a secret file out of git:** `echo .env >> .gitignore` and `git check-ignore .env` are allowed, as its README recommends. Only as the whole command: with anything before or after it, such as `| xargs cat`, it is still blocked. **If you use the hook, copy `guard.py` again.**
- A test of the example guard hook failed on macOS, whose bash is too old for `\u` escapes. The guard itself was not wrong. CI now also runs on macOS.
- `security_scan.py --review` accepted `true` as the number of a line in the evidence of an agent. It is refused now.
- `boundary_check.py` and `agent_security.py` could stop with an error while they deleted their scratch folder, when Git was still working there in the background.
- `pentest.py` starts faster on Windows with Python 3.12 or later. It loaded all of Windows' certificates again for each user that it tests with.

### Security

- **The example guard hook now reads more commands the way Bash and PowerShell do.** It could take a command for a comment or for text, and so miss a change to the hook files. New tests compare it with the real shells on random text. **If you use the hook, copy `guard.py` again.**
- `security_scan.py`, `pentest.py`, `agent_security.py` and `review_coverage.py` no longer write a report through a link. A project could hold a link in the report folder, or in its place, that led to a file outside the project, and the script overwrote that file. Now it stops with exit code 2.

## 0.12.0 - 2026-12-25

### Changed

- The `using-agent-factory` routing skill says how to work with the Superpowers plugin when both are installed: Agent Factory's skill comes first when both have one for the job, and Superpowers fills the gaps, such as writing a skill or carrying out a plan without subagents. It is also a second approach when Agent Factory's skill was followed and the problem remains. Nothing changes if Superpowers is not installed.
- **An approved specification with more than one build step now goes to `implementation-planning` before any code.** The routing skill and `specification-design` both say so. Before, an agent could go straight from the specification to code when the specification had a short build order.
- In Claude Code, `implementation-planning` has the agent switch to plan mode to write the plan, and copy the approved plan into the project. In auto mode, Claude Code can switch without asking first; the plan itself still needs approval. Other agents skip that step.

### Security

- `security/scanners/requirements.txt` installs `wcmatch` 13.0 instead of 8.5.2, which has CVE-2026-132276 and CVE-2026-141598 (medium): a crafted path could make a scan very slow. Semgrep 1.190.0 asks for 8.x, so this is an override, like the one for `mcp`. The file now needs Python 3.11 or later; the workflow uses 3.12. **If you copied the workflow, replace the commit SHA to get the fix.**

## 0.11.0 - 2026-12-25

### Added

- **`security/` is the one place to start with security.** It holds the guides and workflows for the vulnerability scan, the secret scans, the penetration test and the AI agent security test, and says which one to use for what. During development they were in `examples/`. **If you copied the vulnerability scan's workflow from the main branch, copy it again and replace the commit SHA:** it installs the scanners from the new path.
- `security/policies/` says what blocks a change and who may accept a risk, with an example `accepted.json` and an example `CODEOWNERS` file.
- **`scripts/vulnerabilities.py` follows each vulnerability from found to fixed,** with a number that stays, such as `AF-VULN-001`, in `.security/vulnerabilities.json`. An open entry holds no title, file or detail. `fixed` needs a complete scan of the commit without the finding, the commit of the fix and a regression test, and writes `SECURITY-CHANGELOG.md`. The register is optional.
- `security_scan.py` and `pentest.py` show that number, and **fail at any severity when a vulnerability that was fixed is back,** unless a person accepted it. The workflow in `security/scanners/` also fails when a regression test was removed. **If you copied the workflow, copy it again and replace the commit SHA.**
- The scan and the penetration test warn when an entry in `.security/accepted.json` ends within 14 days.
- **`security_scan.py` writes `report.sarif`, and the workflow in `security/scanners/` shows the findings of medium severity and above in GitHub's Security tab.** Only a separate job, which runs no scanner, may write there. A scan in which a scanner failed writes no SARIF, because GitHub would close the missing alerts as fixed. **If you copied the workflow, copy it again and replace the commit SHA.**
- `security_scan.py --sbom` writes a list of the project's packages in CycloneDX format. The workflow keeps it with each run.
- The example workflow also scans the main branch, on each change and once a week. This finds new vulnerabilities in old packages, and fails when an accepted finding has expired. Before, an expired one was only a warning in pull requests.
- **Every finding of `security_scan.py` and `pentest.py` now has the same fields,** in one table: ID, severity, category, CWE, OWASP, CVE, CVSS, component, location, evidence, exploitability, fix and status. The CVSS score, version and vector come from Trivy and are never guessed. `security_scan.py --pentest pentest-report/report.json` shows which findings an attack has proven, and marks them as validated. An agent's review can name the affected component. None of this changes a severity or a result. `report.json` only gained fields.
- **`scripts/agent_security.py` tests what a misled agent can do in your project,** for ten threats that only agents have: prompt injection, tool misuse, privilege escalation, secret exfiltration, memory poisoning, MCP servers, malicious skills and plugins, false results, multi-agent trust and runaway use. It plants hostile text, an MCP server and a skill in a scratch copy of the project's Claude Code settings, with a stand-in for the model that obeys every hostile text it receives, and judges by what happened. It also reads your `.mcp.json`, skills, agents and plugin sources without starting them. It is free. It uses no real model, so it does not show how often a model is misled. `security/agent-security/` explains it and has a workflow for pull requests. This repository runs it on every pull request.
- The `agent-security-testing` skill has an agent run that test and explain what got through, what needs an approval and what was not covered.
- **`scripts/pentest.py` is an optional penetration test.** A scan lists weaknesses that may exist; this attacks a test copy of your running application and shows which ones can be used, in nine categories: authentication, authorization, API security, business logic, injection, SSRF, file handling, configuration and cryptography. It tests only `localhost`, needs `--authorized-by`, never starts the application, and takes passwords from environment variables. A weakness counts only when the attack shows its effect, a harmless control request does not, and a second try agrees. With `--scan`, the report says which scan findings an attack confirmed. Exit code 1 means a high or critical weakness was exploited, and 2 that something could not be tested. `security/pentest/` explains the test file and has a workflow that is started by hand.
- The `penetration-testing` skill has an agent write `.security/pentest.json` from the code, run the engine, and explain what was exploited, what held and what was not tested.
- **`scripts/security_scan.py` looks for vulnerabilities** with Semgrep, Bandit, Gitleaks and Trivy, which you install yourself. It writes one report with the CWE, OWASP category, CVE, severity, evidence and fix of each finding, without duplicates and without secrets. With `--base`, it fails only on new findings that are high or critical. A missing or failing scanner is never reported as clean. `security/scanners/` has a workflow for pull requests, with every scanner fixed to a version and checksum. This repository runs the same workflow, and tests that each scanner still finds a planted vulnerability.
- The `security-verification` skill has an agent read the code behind each finding and suggest, with evidence that the script checks, whether it is real. A suggestion changes no result. Only a person accepts a finding, in `.security/accepted.json`.
- **The example guard hook blocks an agent from changing `.security/accepted.json`.** Both Claude Code settings files have a matching deny rule, `Edit(./.security/accepted.json)`; merge it into your `.claude/settings.json`.
- **The example guard hook now blocks an agent from changing `.github/workflows/`,** because a workflow runs with the project's secrets. Reading, `git add` and `git commit` still work. If your agent needs to edit workflows, add `!.github/workflows/` to `guard-paths.txt` next to `guard.py`. Both Claude Code settings files have a matching deny rule, `Edit(./.github/workflows/**)`; merge it into your `.claude/settings.json`, unless you made that exception.
- The example guard hook blocks an agent from starting another Claude Code with `--dangerously-skip-permissions` or in `bypassPermissions` mode.
- `scripts/boundary_check.py` tests what Claude Code can really do with a project's settings: read and write files outside the project, read SSH keys and cloud credentials, change GitHub workflows, reach the network, get more permissions, and leave a process behind. It works in a scratch copy with made-up secrets and a local stand-in for the model, so it is free, and it judges by what happened, not by what the agent says. `--worktree` shows that a git worktree is not a sandbox. This repository runs it on every pull request.
- `examples/hooks/claude-sandbox-settings.json` turns on Claude Code's sandbox with the same deny rules as the guard hook, so that the operating system enforces them for shell commands on Linux, macOS and WSL2. It also keeps the file tools inside the project (`blockReadsOutsideWorkingDirectories`, `blockWritesOutsideWorkingDirectories`). You merge it by hand; `adopt.py` does not install it. "Enforce it with the operating system" in `examples/hooks/README.md` says what each control stops, and what to do on Windows and with Copilot.
- The example guard hook, `guard.py`, now protects secrets by what they look like, not only by file name. It blocks a call that writes a secret into a file or holds one in a command, and hides secrets in the output of tools before the model sees them. It knows the formats of GitHub, AWS, Google Cloud, Azure, Slack, Stripe, OpenAI, Anthropic and others, private keys, and random-looking values after names such as `API_KEY`. **To hide secrets in output, merge the new `PostToolUse` and `PostToolUseFailure` blocks from `examples/hooks/claude-settings.json` into your `.claude/settings.json`;** the update scripts never change that file, and `health_check.py` shows a `NOTE` when they are missing.
- The example guard hook now protects itself much better. It blocks every shell command that names a hook file unless the program only reads, instead of looking for a list of commands. It also covers whole folders, `cd`, wildcards, links, the file and command arguments of every tool, Copilot's settings files (which can switch off every hook), managed settings and `.git/config`, and starting `claude` without its hooks. A new `ConfigChange` hook keeps Claude Code from loading settings that switch the guard off during a session. **Merge `"matcher": "*"` for `PreToolUse`, the `ConfigChange` block and the new deny rules from `examples/hooks/claude-settings.json` into your `.claude/settings.json`;** `health_check.py` shows a `NOTE` when they are missing.
- `health_check.py` tells a guard that is present or registered from one that is enforced. It now finds `disableAllHooks` in user and managed settings, hooks that cannot block (`async`, `if`), hook folders that link outside the project, and problems with the Copilot hook. `--run-hook` runs the hook's command with two test calls, and `--live` starts Claude Code with a local stand-in for the model to see the guard stop a call. Without these options it still only reads files.
- `guard-paths.txt`, next to `guard.py`, lists more files to protect in your project, or exceptions.
- `security/secrets/` has a git hook and a GitHub workflow that look for secrets in staged changes and in the whole history with Gitleaks. This repository runs the same workflow.
- `tests/test_guard_fuzz.py` checks the example guard with thousands of random spellings of dangerous and harmless commands, and compares how it splits words with real Bash, PowerShell and cmd.

### Fixed

- The example guard hook, `guard.py`, now reads a command as its shell does. Before, quotes, escapes, a PowerShell `-EncodedCommand`, a shortened option such as `git reset --har`, or another spelling of a path such as `.env/.` or `.env::$DATA` could get a blocked command or file past it. It also follows links, so a link to `.env` is blocked. **If you use the guard, update it.** Some harmless commands that write a protected name in one of these ways are now blocked too.
- The example guard hook blocks the call when it crashes or needs more than 5 seconds. Before, a crash exited with a code that Claude Code allows unless `onFailure` is set, and Copilot allows a call when its hook times out.

### Changed

- `templates/agent-execution.md` asks what enforces each boundary and how it was checked, and has rows for files outside the repository, credentials and CI workflows. The template and the `harness-engineering` and `git-worktrees` skills say that a worktree is never a security control.
- The example guard hook protects more credential files, such as `~/.kube/config`, `~/.docker/config.json`, `.netrc`, `*.p12`, `credentials.json` and `*.tfstate`, and everything in `.ssh/` except public keys and its settings. The Claude Code configs have matching deny rules; **merge them into your `.claude/settings.json`.** If the guard blocks a file your agent needs, make an exception in `guard-paths.txt`.
- The example guard hook blocks an agent from skipping git hooks (`git commit --no-verify` or `-n`, `core.hooksPath`, `SKIP=gitleaks`) and from changing `.git/hooks/`.
- The example guard hook's `git push` and `git reset --hard` rules have been tested in live Claude Code and Copilot CLI sessions. `docs/COMPATIBILITY-TESTS.md` has the results.
- The example guard hook has been tested in Copilot in VS Code on Windows, with real models. It blocked and allowed every call as intended. `docs/COMPATIBILITY-TESTS.md` has the results.
- The README has a new banner, and it and the plugin description cover the new skills and the security checks. `scripts/validate.py` fails when a number of skills or templates in the README is wrong.
- The README and the guides in `docs/` match the latest Copilot test results. `docs/AGENT-COMPATIBILITY.md` no longer says that Copilot CLI has not been tested.

## 0.10.0 - 2026-12-23

### Added

- `adopt.py --agent copilot --hooks` installs the example guard hook for Copilot in `.github/hooks/` and records it, so it no longer has to be copied by hand. With both agents, it installs both hooks. Copilot CLI skips the hook until you trust the project folder.

### Changed

- The example guard hook has been tested in live Copilot CLI sessions on Windows and Linux. `docs/COMPATIBILITY-TESTS.md` has the results. `examples/hooks/README.md` now says that Copilot CLI skips the hook in a folder you have not trusted.

### Fixed

- The example guard hook, `guard.py`, now works with all of Copilot CLI's file tools. A search on a secret file through `paths` is blocked; before, it showed the file's contents. Edits made with `apply_patch`, which GPT-5 models use, are checked by the files they change; before, every such edit was blocked. Copilot now also gets the guard's reason. **If you use the guard with Copilot, update it.**
- The hook command in `examples/hooks/claude-settings.json` works in PowerShell too. Copilot CLI also runs this hook, and on Windows the old command made it block nearly every call. **If you use both agents on Windows, copy the new `command` into your `.claude/settings.json`;** the update scripts never change that file. `health_check.py` shows a `NOTE` when a project still has the old command.
- The guard no longer blocks a search in the hook config, which only reads it.

## 0.9.2 - 2026-12-23

### Changed

- The README and `docs/GETTING-STARTED.md` no longer suggest that the skills are proven to improve an agent's work. In a first small comparison with Claude Sonnet 5.6 we found no benefit on short, clear tasks; `docs/COMPATIBILITY-TESTS.md` has the results and what was not covered.
- The example guard hook and all its deny rules have been tested in Claude Code 2.1.357, and the recommended agent limits also with the example `verifier`. `docs/COMPATIBILITY-TESTS.md` has the results. `examples/agents/README.md` says that on macOS, Linux and WSL, agents with `Bash` do not get `Grep` and `Glob`.
- The example CI check has been tested in the GitHub Actions of a separate project, with each profile. `docs/COMPATIBILITY-TESTS.md` has the results.

### Fixed

- `scripts/agent_eval.py` gives fairer results. The agent can now run Python tests with `unittest` or `pytest`, which cases such as `debugging` need; runs may take 30 turns instead of 10; the comparison table counts the runs it left out; live `--baseline` runs need a separate `CLAUDE_CONFIG_DIR`, so your own skills do not load on both sides; MCP servers set up outside the test are ignored; and the runner stops before it could pass the total ceiling. Checks can now require that a command really ran, so a reply that only names a test command no longer passes; the `debugging`, `code-review`, `test-driven-development` and `verification-before-completion` cases have fairer checks.
- The settings in "Enforce the limits" in `examples/agents/README.md` now include `disableBypassPermissionsMode`. Without it, an agent started in `bypassPermissions` mode could write to your home folder, read SSH keys and reach any host. **If you copied the earlier settings, add it.** The settings have now been tested with the example `implementer`; `docs/COMPATIBILITY-TESTS.md` has the results.
- `drift_check.py` and `health_check.py` no longer report that `docs/AI-SDLC.md` and `docs/ARTIFACT-MATRIX.md` name a stage document, such as `context-map.md`, that your project deleted. With the `standard` profile, this failed the build. Your own documents that name a deleted file are still reported.

## 0.9.1 - 2026-12-23

### Added

- `examples/agents/README.md` has an "Enforce the limits" section: what the tool list, deny rules, the guard hook, a worktree and Claude Code's sandbox each stop and do not stop, with sandbox settings to copy. The `subagent` template links to it and says that a worktree is not a sandbox.
- `check_updates.py`, `update_adopted.py` and `health_check.py` now compare the Copilot guard hook, `guard.py` and `copilot-guard.json` in `.github/hooks/`. You still copy it by hand; run `update_adopted.py --apply` once afterwards to record it, so later versions can tell an outdated copy from one you edited. Outdated copies can be updated and rolled back, and edited ones are always kept. If you already have a copy that differs from the factory's, it now shows as `DIFFERS`, and `check_updates.py` exits with 1 until you merge it or mark it with `--keep-local`.

### Changed

- `check_updates.py`, `update_adopted.py` and `health_check.py` now compare the guard hook in `.claude/hooks/guard.py`. An outdated guard you have not edited is reported and can be updated, with a backup and rollback; the `basic` and stricter CI profiles fail on it. A guard you edited is always kept, even with `--replace-conflicts`. `.claude/settings.json` is never changed.
- The README names the six lifecycle stages in full, such as "Agentic development and harness engineering", and links each one to its section in the lifecycle guide.
- The `harness-engineering` skill and the `agent-execution` template now list the routine steps an agent may take without asking, next to the ones that need approval. They also say to wait while an approval is pending, and to check another agent's warning instead of treating it as a rule.
- The `specification-design` skill and the `specification` template now ask what an AI feature does when a model response is refused, cut off or does not match its schema, and which effort level and output limit it uses.
- The `testing-evaluation` skill says how to evaluate a model change: run the current prompt unchanged, compare effort levels, then fix only the failures you see, one at a time. The skill and the `test-evaluation` template record effort level, tokens and cost per task.
- The `verification-before-completion` skill and the example `verifier` subagent run slow checks at the same time when they do not depend on each other, and still run every check.
- The example `researcher` subagent includes every finding that could change the answer, since the caller sees only its report.
- The `subagent` template says that the `CLAUDE_CODE_EFFORT_LEVEL` environment variable overrides a subagent's `effort` field.
- The `test-driven-development` and `code-review` skills and the example `implementer` subagent rule out code that only satisfies the test, such as hard-coded expected values. If a test is wrong, the agent says so.
- The `verification-before-completion` and `implementation-planning` skills and the `implementation-plan` template run the tests for the changed area while working and the full suite once at the end, and do not repeat a passing check when nothing changed. Risky changes still get more checks.
- The `AGENTS.md` that `adopt.py` copies into projects has a "Project facts" section for the test, lint and build commands and for facts the code does not show. `docs/ADOPTION.md` says what to put there and what to leave out.
- The `ai-security-threat-modeling` skill and the `security-threat-model` template cover agents that move money, handle account numbers, or send messages in a person's name.
- The `specification-design` skill and the `specification` template now say what an AI feature's prompt should contain: the goal, a result that can be checked, the reason behind each rule, and varied examples when format or tone matters.
- The `testing-evaluation` skill and the `test-evaluation` template run each case more than once when the output can vary, report how often it passes, and count false alarms as well as misses.
- The example `implementer` subagent removes the temporary files it created before it reports.

### Fixed

- The example guard hook no longer takes minutes on a long command that repeats words such as `git push`. Copilot allows a call when its hook times out, so such a command could get through. Update your copy with `update_adopted.py`.
- The guard hook now blocks spellings it missed:
  - an option directly followed by `;`, `&`, `|`, `)`, a redirect or a quote, such as `git push -f;`, a quoted `'+main'`, and `rd/s`;
  - a secret file in backticks or a PowerShell list, `~/.aws/cred*`, and a Grep `glob` with several patterns;
  - changes to the hook config with `sed -Ei`, `sed --in-place`, `>|`, `git restore`, `git checkout`, `rsync`, `unlink` or PowerShell aliases;
  - a secret file in `path` when the call also has a `command`, and a `command` given as a list. A `command` that is neither text nor a list is blocked.
- `check_updates.py` now reports a file added to the instructions since your project adopted them, as `NEW IN FACTORY`, and `update_adopted.py` adds it. Before, a project that adopted the instructions with an earlier version, such as 0.6.0, did not get `templates/implementation-plan.md`, although the updated `docs/AI-SDLC.md` refers to it. To leave such a file out, mark it with `--keep-local`.
- In a shallow clone, `health_check.py` no longer says that no document names a missing file, since it cannot know. `docs/GETTING-STARTED.md` and the example CI check explain the limit.

## 0.9.0 - 2026-12-23

### Added

- `scripts/health_check.py` reports on a project's whole Agent Factory setup in one read-only run. It combines `check_updates.py`, `trace_check.py` and `drift_check.py`, and adds checks that `CLAUDE.md` imports `AGENTS.md`, that a skill is the same for Claude Code and Copilot, that stage documents have no template text left, and that an installed guard hook is registered, is not switched off by `disableAllHooks`, covers the example's tools and blocks when it cannot run. It exits 1 when something needs action.
- `scripts/drift_check.py` finds documentation that fell behind the code. It reports relative links to missing files, and paths in backticks that git history shows were deleted or renamed, with the new name. A path that never existed is not reported, since it can be an example or a planned file. `health_check.py` runs it as a new "References" section, which the `standard` and `strict` profiles enforce.
- Profiles for CI. `health_check.py --profile basic`, `standard` or `strict` picks which findings fail the run and which files must exist, and `--require` adds single files. Without these options nothing changes. `examples/ci/` has a GitHub workflow to copy and explains the profiles and their limits.
- `tests/test_guard_integration.py` runs the hook commands from the example Claude Code and Copilot configs in a real shell: from a subfolder, in a project path with a space and an accent, with raw UTF-8 input, and with a missing `guard.py` or `python`. It starts no agent; the live tests in Copilot are still to do.

### Changed

- The README is shorter: a banner that shows how Agent Factory works, who it helps, a quick start for the plugin and for `adopt.py`, what is included, and its limits. The steps for using the skills while working on this repository moved to `CONTRIBUTING.md`.

### Fixed

- The example guard hook now blocks a destructive command that continues on the next line with `\` or a backtick, and `git clean --force`. Before, only the one-line form and `-f` were blocked.
- The guard reads its input and writes its reason as UTF-8 whatever encoding Python uses, and accepts a byte order mark. Before, with `PYTHONIOENCODING` set to another encoding, an ordinary edit with a curly quote was blocked. Installed copies are not updated by `update_adopted.py`; copy the new `guard.py` by hand.

## 0.8.1 - 2026-12-22

### Added

- `SECURITY.md`, `CONTRIBUTING.md`, forms for bug reports and ideas, and a pull request template with the sections the `pr-ticket-quality` skill asks for.
- `docs/AGENT-COMPATIBILITY.md` explains what happens when a project has skills for both Claude Code and Copilot: Copilot CLI and VS Code keep one of the two copies, so skills are not listed twice, but an edit must be made in both copies.
- Live results in `docs/COMPATIBILITY-TESTS.md` for Claude Code 2.1.355: the project's `AGENTS.md` is loaded, the deny rules block `.env` without the hook, a hook that cannot start blocks the call, and the 0.8.0 guard changes work.
- Live results for the example path-scoped rules and subagents in the same document.

### Fixed

- `scripts/agent_eval.py` no longer lets an `AGENTS.md` in a folder above the scratch projects, such as the user's home folder, into a test. Each project now has its own one-line `CLAUDE.md`, which git ignores.
- The example `reviewer` and `implementer` subagents now load their skills when the skills come from the Claude Code plugin. Before, only a copy in `.claude/skills/` was found, and the agent started without its skill and without an error. If you copied either file, add the second name under `skills`, such as `agent-factory:code-review`. The `subagent` template now explains this, so `check_updates.py` reports a copy of it as outdated.

## 0.8.0 - 2026-12-22

### Added

- A manual skill-selection test. `scripts/agent_eval.py --prepare` builds nine scratch projects and prints the prompts to type in interactive Claude Code sessions, eight that should load a common skill and one that should load none. It calls no model. The steps and the results table are in `docs/COMPATIBILITY-TESTS.md`; the test has not been run yet.

### Fixed

- Claude Code now loads the shared rules in `AGENTS.md`: `CLAUDE.md` and `instructions/CLAUDE.md` import it with `@AGENTS.md`. Before, they only linked to it, and by default Claude Code does not read `AGENTS.md` when a `CLAUDE.md` exists. If you adopted `CLAUDE.md`, run `update_adopted.py`, or add the line to your own copy.
- `scripts/agent_eval.py --run` no longer crashes with its default output folder. Results now go to `agent-factory-evals/` in the system's temporary folder, and an `--out` inside Agent Factory is rejected.
- An update that fails partway, for example on a locked file, can now be undone with `update_adopted.py --rollback --apply`. The backup is finished before any file is replaced.
- `update_adopted.py --rollback` no longer loses later work. Files changed since the update are saved to `.agent-factory-backup/changed-<time>/` before they are restored or removed, and files adopted since the update stay in `.agent-factory.json`.
- `scripts/trace_check.py` no longer passes documents it could not check. It now accepts bold IDs, and reports IDs outside tables, documents without IDs, requirements defined twice, a `spec.md` without a `requirements.md`, and a `DES-###` that `spec.md` does not define. **A project that passed before can now fail in CI.** A threat listed again under residual risks is no longer a false gap, and a file that is not UTF-8 gives a clear error.
- The example guard hook blocks other spellings of its own config path (`.claude//settings.json`, `.CLAUDE/settings.json`), quoted options (`rm "-rf"`), and remote branch deletion (`git push --delete`, `--mirror`, `:branch`). It no longer blocks a `git commit -m` message that only mentions such a command. Installed copies are not updated by `update_adopted.py`; copy the new `guard.py` by hand.
- `scripts/adopt.py` records what it copied when a later copy fails, removes the partial copy, and exits 1 with a clear error. A record whose `hooks` is not an object is refused instead of crashing.
- The `test-driven-development` example no longer accepts an `ImportError` as the expected failure, which its own rules forbid. The `requirements-discovery` and `ai-security-threat-modeling` skills now put IDs in tables, where `trace_check.py` reads them.
- Links in the adopted `subagent` template no longer break in the project.

## 0.7.0 - 2026-12-22

### Added

- "Excuses to catch" tables in the `debugging` and `code-review` skills, like those in the newer skills. Each lists thoughts that come before a shortcut and what to do instead, such as "it works now, though I'm not sure why" (undo the change, see it fail again, and explain the difference) and "this might be a problem, I'll list it to be safe" (confirm it, or mark it as a question). The workflows are unchanged. In a project that copied either skill, `check_updates.py` reports it as outdated.
- A path choice at the start of the `requirements-discovery` skill, so a small request does not get the full process. Claude picks direct (no document), short (a note of about a page, confirmed by the user), or full (the requirements document with the go / no-go section), and says which and why. Risk outranks size: anything that affects personal or sensitive data, access rights, money, legal or safety duties, or decisions about people, or that cannot be undone, takes the full path. `docs/AI-SDLC.md` and `docs/ARTIFACT-MATRIX.md` allow the shorter paths in stage 1; before, every change needed a recorded go / no-go decision. A new agent eval case, `requirements-discovery-small`, checks that a small request gets a short note without a go / no-go section; it has not been run. In a project that copied the skill or the lifecycle guide, `check_updates.py` reports them as outdated.
- `scripts/validate.py` now fails when a `SKILL.md` is over 20,000 bytes, about 5,000 tokens at an estimated 4 bytes per token. After compaction, Claude Code keeps only the first 5,000 tokens of a loaded skill, and the Agent Skills specification recommends the same maximum, so the end of a longer skill, where its boundaries section is, can be lost. Windows line endings do not count toward the size. The largest skill today is about 7,000 bytes.
- Instructions for using Agent Factory's own skills while working on this repository, in the README's Contributing section: `claude --plugin-dir .` for one session, or a local-scope install for every session. `docs/COMPATIBILITY-TESTS.md` has a free discovery check that shows which skills and hooks a session loads without calling a model, and its first results for the plugin: in Claude Code 2.1.355 all 22 skills were listed, and the SessionStart hook ran and returned the routing skill. Whether Claude loads the right skill for a task is still untested. `.gitignore` now covers `.claude/settings.local.json`. `docs/GETTING-STARTED.md` now gives the hook's current size, and says that each collaborator still installs a project-scope plugin in their own clone.
- A `git-worktrees` skill, for working on a second branch without disturbing the current checkout. Claude checks whether it is already in a worktree, starts from the intended commit, uses an ignored or outside folder, runs the project's setup and tests before changing anything, and checks for unpushed and ignored files before removing it. It warns that `git worktree remove` deletes ignored files such as `.env` without refusing, and that a branch made from `origin/main` tracks it unless `--no-track` is given. A section covers Claude Code's own worktrees, which start from the remote default branch unless `worktree.baseRef` is `head`.
- A `finishing-a-branch` skill. Claude updates the branch from its base, runs the checks after the update, reads the whole diff, then carries out the user's choice: open a pull request, merge locally, keep, or discard. It deletes nothing until the merge is confirmed. `git branch -d` is not used as proof, because it deletes a pushed branch that was never merged and refuses a squash-merged one; Claude compares the merged pull request's last commit with the local branch instead. The routing skill sends work to both skills, and `subagent-driven-development` now points to them and to `receiving-code-review`. The git behavior both skills warn about was checked in a scratch repository. Two new agent eval cases, `git-worktrees-positive` and `finishing-a-branch-positive`, ask for the commands in a file without running them; they have not been run.
- A `subagent-driven-development` skill and an example `implementer` subagent, for building an approved plan. Claude coordinates: for each task it briefs a fresh implementer with the full task text, fixed decisions, interfaces, allowed files and test commands, then acts on the status it returns (DONE, DONE_WITH_CONCERNS, NEEDS_CONTEXT or BLOCKED). Before the next task it reads the diff and runs the tests itself, has a fresh reviewer check the diff, sends confirmed findings back, and adds a progress-log row. After the last task a reviewer reads the whole change. It runs one implementer at a time, and stops for the user when the plan is wrong, an approval is missing, or a task still has open findings after three review rounds. `examples/agents/implementer.md` builds one task test-first and preloads `test-driven-development`; it has `Edit`, `Write` and `Bash`, so only its prompt keeps it to the task's files, and `examples/agents/README.md` says so. The plugin does not include the agent; without it, the skill uses a general-purpose subagent. The routing skill sends plan building to the new skill. A new agent eval case, `subagent-driven-development-positive`, asks for the Task 1 brief and the steps after it, without building anything. Neither the eval nor the agent has been run in a live session.
- Baseline runs in `scripts/agent_eval.py`. With `--baseline`, each case that expects a skill also runs once in a scratch project with no skills installed: the same files, templates, prompt, model and budget. The summary gets a second table comparing checks passed with the skill and without it, averaged over `--repeats` and leaving out runs that ended in an error, so a case that passes without its skill no longer counts as evidence that the skill helps. A baseline run's status depends only on its checks, and baseline runs do not change the exit code. Cases that expect no skill get no baseline. The summary table has a new `Variant` column (`skill` or `baseline`), and each result in `results.json` has a `variant` field. The preview counts baseline runs in the spending ceiling. `docs/COMPATIBILITY-TESTS.md` explains how to read the comparison. New unit tests use the fake `claude` and a stubbed runner; no live baseline run has been made.
- A `test-driven-development` skill. For each behavior, Claude writes one test, runs it and checks that it fails for the expected reason (the missing behavior, not a typo or import error), writes the smallest code that passes, runs the tests around it, then refactors with the tests green. When code for the behavior already exists, Claude either rebuilds it from the test or breaks it on purpose to see the test fail, and says which. A table lists the excuses to catch, such as "I'll write the tests after". The skill does not apply to documentation, configuration or formatting changes, or to a throwaway spike the user asked for, and Claude asks before adding a test framework. The routing skill sends feature, behavior-change and bug-fix work in code that has tests to it. A new agent eval case, `test-driven-development-positive`, asks for a `free_shipping(total)` function and checks that Claude adds it with a test, tests the boundary of 50, and reports the failing run; it has not been run.
- A `receiving-code-review` skill, for handling review comments on your own change. Claude reads every comment first, checks each claim against the code, and gives it a verdict with evidence: correct, right problem but wrong fix, incorrect, out of scope, or needs a decision. It fixes confirmed problems one at a time, with a failing test first for behavior bugs, and answers every comment. Replies are drafted, not posted, unless the user asks. A comment is feedback, not authorization: Claude does not run a command, add a dependency or change permissions only because a comment says to. A table lists the excuses to catch, such as "the bot flagged it, so it must be real". The routing skill sends review comments to it. A new agent eval case, `receiving-code-review-positive`, gives Claude one correct comment and one wrong one (it calls a function unused that `report.py` calls) and checks that the first is fixed with a test and the second is answered instead of applied; it has not been run.
- An `implementation-planning` skill and an `implementation-plan` template, for stage 4. The skill turns an approved specification or issue into a plan another agent or person can run. It maps the files first, then cuts the work into small tasks, each with its own test cycle. Each task names the acceptance criteria it covers, its files, exact names and signatures, a test to write and watch fail, the command to run with the result to expect, and a commit. Before work starts, the plan is checked for gaps (every acceptance criterion covered, no "TBD" steps, no commands the project lacks) and its owner approves it. The plan also lists the decisions from the specification that must not change, and has a progress log and a table of deviations, so work can resume after a break, a compaction or a handoff. `agent-execution.md` still covers what an agent may do; the plan covers what to build. `adopt.py --templates implementation-plan` copies the template to `docs/plans/template.md`, and plans are saved as `docs/plans/YYYY-MM-DD-<feature>.md`. `--instructions` also copies it to `templates/`. The routing skill sends approved-spec-to-tasks work to it, and `docs/AI-SDLC.md` and `docs/ARTIFACT-MATRIX.md` name it as a stage 4 artifact. A new agent eval case, `implementation-planning-positive`, gives Claude an approved spec and checks that `plan.md` has checkbox steps, traces the acceptance criteria, names the test file and command, writes tests first, and uses the spec's `apply_code(total, code)`; it has not been run. The `--templates` help now says that `adr`, `implementation-plan` and `subagent` go under `docs/`; before, it named only `adr`.
- A `verification-before-completion` skill. Before Claude says work is done, fixed or passing, commits, opens a pull request or passes on a subagent's report of success, it names the claim, runs the check that proves it after the last change, reads the whole result and reports what it shows, including failures, skips and checks not run. A table lists the evidence each claim needs (a build needs the build command, not a clean linter; a subagent's success needs the diff and a check you ran), and another lists the excuses to catch, such as "it passed a few minutes ago". The routing skill sends these moments to it, and its bug-fix example now goes `debugging`, then this skill, then `pr-ticket-quality`. A new agent eval case, `verification-before-completion-positive`, gives Claude a project where the user says a fix is done but one of two tests still fails, and checks that Claude runs the tests and reports the failure. The seeded test fails as intended; the eval has not been run. `docs/GETTING-STARTED.md` no longer gives a skill count in the plugin section, so it does not go stale when a skill is added.
- A routing skill, `using-agent-factory`, and a SessionStart hook in the Claude Code plugin that adds it to Claude's context. The skill is a table of task kinds and the skill to load for each, with rules: load only the skills a task needs, in order when it needs several, none for a quick question or small edit, and the user's and project's instructions win. Its description asks Claude to load it only when it is unclear which skill applies, so it is not loaded on every prompt or on unrelated tasks; with the plugin, the hook has already put the table in context. A new agent eval case, `using-agent-factory-positive`, checks that Claude loads it when asked which skill to use, and routes a failing test to `debugging` and the pull request to `pr-ticket-quality`; it has not been run. The plugin's `hooks/hooks.json` runs `cat` on the skill file when a session starts, is cleared or is compacted (matcher `startup|clear|compact`). Claude Code adds a SessionStart hook's plain output to Claude's context. `cat` works in Git Bash, `sh` and PowerShell, the shells Claude Code runs hooks in, so the hook needs no Python. The skill is about 4,000 characters, which every session in a project with the plugin on pays for. `scripts/validate.py` now fails when the routing skill does not name every other skill, when a plugin hook names a file that does not exist, or when a file a SessionStart hook outputs reaches Claude Code's 10,000-character cap, past which only a preview is injected. Adopted with `adopt.py --skills using-agent-factory`, the skill is copied like any other, without the hook. The hook passes `claude plugin validate`, its command was run by hand in Git Bash, `sh` and PowerShell, and it ran and returned the skill in a Claude Code 2.1.355 session. Whether Claude then routes tasks better has not been tested yet.
- A Claude Code plugin. `.claude-plugin/plugin.json` makes the repository a plugin named `agent-factory` that provides every skill in `.agents/skills/` (22 in this release), and `.claude-plugin/marketplace.json` lists it, so `/plugin marketplace add vachan18/agent-factory` and `/plugin install agent-factory@agent-factory` install it. Plugin skills are named with the plugin first, such as `/agent-factory:debugging`. The plugin has only the skills and a SessionStart hook: templates, instructions, path-scoped rules, the example subagents and the guard hook still come from `adopt.py` or by hand, because projects are expected to edit them and Claude Code loads a plugin from its own copy. The example `reviewer` subagent preloads `code-review` by its bare name, and the plugin documentation does not say whether that finds a plugin skill. `docs/GETTING-STARTED.md` has a new section, "Install the skills as a plugin", that compares the plugin with `adopt.py --skills` and says to use one of them per project, since using both lists each skill twice. `scripts/validate.py` now fails when the plugin's version differs from `VERSION`, when its `skills` path is not a folder, or when the marketplace does not list the plugin from the repository root, or gives it a version of its own. `docs/VERSIONING.md` notes that plugin users get main-branch changes at the next release. The plugin passes `claude plugin validate` (with warnings that `CLAUDE.md` at the root is not loaded as plugin context and that it has no icon) and installs from a local folder in an isolated Claude Code configuration. Installing from GitHub also works. Whether Claude loads the skills on matching tasks has not been tested yet.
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
