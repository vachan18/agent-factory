# Example path-scoped rules for Claude Code

A rule is a Markdown file in `.claude/rules/`. A rule with `paths` frontmatter loads only when Claude works on a matching file, so its instructions do not take up context the rest of the time. A rule without `paths` loads at the start of every session, like `CLAUDE.md`.

These three rules are examples. Their `paths` guess at common layouts. Change them to match your project before you rely on them. In Claude Code 2.1.355, each loaded only for files that match its `paths` ([results](../../docs/COMPATIBILITY-TESTS.md#example-rules-and-subagents)); how closely Claude follows them has not been tested.

| Rule | Loads for | Covers |
|---|---|---|
| [`testing`](testing.md) | `tests/`, `test_*.py`, `*_test.py`, `*.test.*`, `*.spec.*` | Not weakening tests, tests that fail without the change, reporting test runs |
| [`migrations`](migrations.md) | `migrations/`, `db/migrate/`, `alembic/versions/` | Not editing applied migrations, reversibility, avoiding long locks |
| [`ci-workflows`](ci-workflows.md) | `.github/workflows/`, `.github/actions/` | Pinned actions, least permissions, secrets, script injection |

The behavior below was checked against the [Claude Code memory documentation](https://code.claude.com/docs/en/memory#path-specific-rules) on 2026-12-22.

## Install

From the Agent Factory folder, `python scripts/adopt.py <project> --rules testing migrations --apply` copies the rules you name to `.claude/rules/` in your project. Existing files are skipped. The copies are not recorded in `.agent-factory.json`, because you are expected to change them, so `check_updates.py` and `update_adopted.py` ignore them.

By hand: copy the files to `.claude/rules/` in your project, or to `~/.claude/rules/` for every project on your machine. Subfolders such as `.claude/rules/backend/` work too.

## Write `paths`

```markdown
---
paths:
  - "src/api/**/*.ts"
  - "src/**/*.{ts,tsx}"
---
```

- `paths` is a YAML list or a comma-separated string of glob patterns. It is the only field Claude Code reads from a rule; it ignores any other field without an error.
- Quote every pattern. In YAML, a value that starts with `*` or `{` is not plain text, so an unquoted `**/*.ts` breaks the frontmatter.
- If the frontmatter does not parse, Claude Code loads the rule as if it had no `paths`: in every session. Run `claude --debug` to see the error.
- Patterns are relative to the folder that contains the rule's `.claude` folder. `**/*.ts` matches `.ts` files at any depth; `/*.md` matches only files in that folder itself.

## Limits

- **Rules are guidance, not enforcement.** Claude Code treats them as context, like `CLAUDE.md`. For something that must never happen, use permission rules or a hook, such as the [example guard hook](../hooks/README.md).
- **A rule loads only when Claude uses the Read, Write or Edit tool on a matching file**, or reads one with a single-file shell command such as `cat`. If Claude changes a file with a shell command such as `sed -i`, the rule does not load. Put instructions that must always apply in `CLAUDE.md` or a rule without `paths`.
- **User and project rules do not override each other.** If they conflict, Claude may follow either, so keep them consistent.
- **A symlinked rule outside the project loads only after you approve external imports, and then only if it has no `paths`.**
- **Other agents.** VS Code's Copilot documentation says it also reads Claude rules files that use `paths`. That has not been tested. Copilot's own format is `.github/instructions/*.instructions.md` with an `applyTo` pattern.
