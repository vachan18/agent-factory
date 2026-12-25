# Agent Factory skills

Skills are focused workflows loaded when relevant. Keep the description and instructions scoped; do not treat a skill as a substitute for project-specific requirements, approved architecture, or enforced security controls.

This library uses the open `SKILL.md` folder pattern. Product discovery differs: verify the supported project skill directory for the agent and client surface. For example, Copilot documents `.agents/skills`, while Claude Code documents `.claude/skills`; see [agent compatibility](../../docs/AGENT-COMPATIBILITY.md).

Every skill needs `##` sections named `When to use`, `Example`, and `Done when`, plus a boundaries section whose heading contains "Boundaries" or "safety". Headings inside code blocks do not count. `scripts/validate.py` fails when one is missing.

Keep each `SKILL.md` to 20,000 bytes or less, about 5,000 tokens; `scripts/validate.py` fails above that. After compaction, Claude Code keeps only the first 5,000 tokens of a loaded skill, so the end of a longer one, where its boundaries are, can be lost. Move long reference material to a separate file in the skill's folder.

Skills that mention factory templates include a standalone output fallback. Use a template only when it is available in the current project or factory checkout. Discovery and automatic selection are best-effort; do not treat a skill as a mandatory policy gate.

Skills in this library:

- `using-agent-factory`
- `karpathy-guidelines`
- `requirements-discovery`
- `specification-design`
- `implementation-planning`
- `git-worktrees`
- `subagent-driven-development`
- `test-driven-development`
- `context-engineering`
- `harness-engineering`
- `testing-evaluation`
- `ai-security-threat-modeling`
- `security-verification`
- `security-code-review`
- `penetration-testing`
- `agent-security-testing`
- `pr-ticket-quality`
- `api-design`
- `database-design`
- `ui-ux-accessibility`
- `debugging`
- `verification-before-completion`
- `code-review`
- `receiving-code-review`
- `finishing-a-branch`
- `release`

## Frontmatter fields

Every skill here sets `name`, which must match its folder name, and `description`, at most 1,024 characters. Quote a value that contains `: `. The skills in this library set no other fields, so they work in every agent that reads `SKILL.md`.

The other fields are optional. They were checked against the [Agent Skills specification](https://agentskills.io/specification) and the [Claude Code skills documentation](https://code.claude.com/docs/en/skills) on 2026-12-22.

| Field | Where it works | What it does |
|---|---|---|
| `license` | Agent Skills standard | License for the skill. Claude Code accepts it but does not act on it. |
| `compatibility` | Agent Skills standard | Environment requirements, at most 500 characters. Claude Code accepts it but does not act on it. |
| `metadata` | Agent Skills standard | A map of your own keys and values. Claude Code does not act on it. |
| `allowed-tools` | Agent Skills standard (experimental; support varies) | Tools Claude can use without asking permission once the skill is invoked. It does not limit other tools. |
| `when_to_use` | Claude Code only | Extra trigger phrases, added to `description` in the skill listing. |
| `argument-hint` | Claude Code only | Autocomplete hint for arguments, such as `[issue-number]`. Quote it in YAML. |
| `arguments` | Claude Code only | Names for positional arguments, used as `$name` in the skill. |
| `disable-model-invocation` | Claude Code only | `true`: only you can start the skill, with `/name`. It also cannot be preloaded into a subagent. |
| `user-invocable` | Claude Code only | `false`: hidden from the `/` menu; only Claude can start it. |
| `disallowed-tools` | Claude Code only | Tools Claude Code denies while the skill is active. |
| `model` | Claude Code only | Model for the turn when you run the skill with `/name`, or `inherit`. |
| `effort` | Claude Code only | `low`, `medium`, `high`, `xhigh` or `max`. |
| `context` | Claude Code only | `fork` runs the skill in a forked subagent. |
| `agent` | Claude Code only | Subagent type for `context: fork`. |
| `background` | Claude Code only | `false` waits for the forked subagent's result. Only with `context: fork`. |
| `hooks` | Claude Code only | Hooks that run while the skill is active. |
| `paths` | Claude Code only | Glob patterns for the files that activate the skill. |
| `shell` | Claude Code only | `bash` or `powershell`, for commands injected into the skill. |

Before you add a field, know these limits:

- **Claude Code ignores a misspelled field without an error.** Field names use hyphens, except `when_to_use`. `scripts/validate.py` fails on a field not in this table, and on wrong values for the true/false fields, `context`, `effort` and `shell`.
- **Uploads reject Claude Code-only fields.** Uploading a skill to claude.ai, the Skills API, or packaging it with `package_skill.py` fails with a hard error on any field outside the first four rows plus `name` and `description`. How Copilot and other agents treat these fields has not been checked.
- **`allowed-tools` grants permission; it does not restrict.** Claude Code applies a project skill's `allowed-tools` even in a folder you have never trusted, in a `-p` run. Review this field in any skill before you run Claude Code in its repository. Use `disallowed-tools` to block tools.

To use a Claude Code-only field in your project, add it to your copy in `.claude/skills/`, not to the shared copy. `check_updates.py` will then report the copy as changed; `update_adopted.py --keep-local` marks it as your own.
