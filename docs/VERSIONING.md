# Versioning and updates

The current factory content version is recorded in the root `VERSION` file. Each released version has a matching Git tag, such as `v0.7.0`.

The Claude Code plugin's version in `.claude-plugin/plugin.json` must match `VERSION`; `scripts/validate.py` fails when they differ. Claude Code offers a plugin update only when this version changes, so users who installed the plugin get changes made on the main branch at the next release.

## Version policy

Use semantic versioning for the factory content:

- **Patch**: clarify wording, fix broken links, or correct errors without changing intended behavior or document structure.
- **Minor**: add skills, templates, optional guidance, or non-breaking lifecycle improvements.
- **Major**: remove/rename supported artifacts, change adoption or precedence expectations, or introduce other changes likely to invalidate project-local adaptations.

Until version `1.0.0`, expect content and paths to evolve. Projects should record the adopted tag or commit SHA and local deviations; do not rely on an unpinned moving branch as their source of truth.

## Update procedure

1. Run `python scripts/check_updates.py <project>` from the new factory version to list which copied skills and instructions, and the guard hook, are outdated, edited locally, or changed on both sides. Then review the [changelog](../CHANGELOG.md) and diff for those files.
2. Compare against project-local edits before adopting any file.
3. Merge only relevant changes, preserving project decisions and history. `python scripts/update_adopted.py <project>` previews the update with a diff for each file; `--apply` replaces outdated copies and backs them up first, and `--rollback --apply` undoes the last update, also one that failed partway. Files you changed since that update are first saved to `.agent-factory-backup/changed-<time>/`, and skills adopted since stay recorded. Files changed on both sides are kept unless you add `--replace-conflicts`. A guard hook changed on both sides is kept even then, so your own rules are not lost: merge it by hand, or delete it and run `adopt.py --agent claude-code --hooks --apply` for the factory's version. The Copilot hook in `.github/hooks/` works the same way once it is [recorded](../examples/hooks/README.md#install-for-github-copilot), except that you copy the factory's files by hand. After an update that replaces the Claude Code guard, run `health_check.py` to see whether `.claude/settings.json` needs changes too. A file that is your project's own, such as your own `CLAUDE.md` at a path Agent Factory also uses, can be marked with `--keep-local <path> --apply`; `check_updates.py` then reports it as `LOCAL` and no longer asks for action, and updates never replace it.
4. Revalidate the project’s agent discovery paths and run relevant tests/evaluations/security checks.
5. Update the recorded factory version and document any intentional divergence.

The factory includes a local, non-overwriting adoption CLI, a read-only update check, and a reviewed update tool with backups and rollback, but no automatic updater, migration runner, or runtime-enforced compatibility check. Adoption is a reviewed copy operation; `adopt.py` records what it copied in `.agent-factory.json`, and `check_updates.py` reports differences, and `update_adopted.py` changes project copies only when run with `--apply`.
