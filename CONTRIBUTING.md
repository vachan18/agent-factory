# Contributing

Bug reports, ideas and pull requests are welcome. For a security problem, follow the [security policy](SECURITY.md) instead of opening an issue.

## Before you start

- For anything bigger than a small fix, open an issue first, so the approach is agreed before you build it.
- Read [`AGENTS.md`](AGENTS.md). Its rules apply to people as well as agents.
- To let Claude Code use the skills while you work here, see [Use the skills while you work on this repository](#use-the-skills-while-you-work-on-this-repository).

## Make a change

1. Create a branch from an up-to-date `main`.
2. Keep the change to one purpose, and match the style around it.
3. For a change in `scripts/` or `examples/hooks/`, add a test that fails without it. The scripts use only the Python standard library and support Python 3.10.
4. When you add, rename or change the purpose of a skill or template, update [`docs/GETTING-STARTED.md`](docs/GETTING-STARTED.md). For a skill, also update the [skill index](.agents/skills/README.md) and the table in the [routing skill](.agents/skills/using-agent-factory/SKILL.md).
5. Add a line under "Unreleased" in [`CHANGELOG.md`](CHANGELOG.md) for anything a user would notice. Leave `VERSION` alone; it changes only in a release.

## Use the skills while you work on this repository

To have Claude Code follow the skills in your checkout, start it from the repository root, or from the root of a worktree, with:

```text
claude --plugin-dir .
```

It loads the plugin from your working files for that session only, so edits to a skill apply without a release or a reinstall. To load it in every session, including in VS Code, run these once from the repository root:

```text
claude plugin marketplace add ./ --scope local
claude plugin install agent-factory@agent-factory --scope local
```

They write to `.claude/settings.local.json`, which git ignores because it holds the full path of your checkout. They apply only to sessions started at the root of that checkout, not in a subfolder or another worktree. Undo them with `claude plugin uninstall agent-factory@agent-factory --scope local`. If you also have the published plugin installed, turn it off here.

There is no shared `.claude/settings.json` for this: in Claude Code 2.1.355, a relative marketplace path (`.` or `./`) loaded no skills.

## Run the checks

From the repository root:

```text
python scripts/validate.py
python -m unittest discover -s tests
ruff check .
mypy
```

One after another, the tests are slow. To run four test files at a time, as CI does, use this in Bash, or in Git Bash on Windows:

```text
ls tests/test_*.py | xargs -P 4 -n 1 python -m unittest
```

CI runs the same checks on Linux, Windows and macOS. It runs them on pull requests, not on a branch without one: open a draft pull request, or start the workflow by hand. Install the `ruff` and `mypy` versions named in [the workflow](.github/workflows/validate.yml).

Ruff checks for likely bugs, not only for style. The folders in `tests/` that hold mistakes on purpose are left out of those rules in [`pyproject.toml`](pyproject.toml): do not "fix" them.

CI also measures which lines and branches of the scripts and the guard hook the tests run. The table is in the summary of the `coverage` job. There is no minimum: use it to find code without a test. To measure it yourself, install the `coverage` version named in the workflow, then run:

```text
coverage run -m unittest discover -s tests
coverage combine
coverage report
```

`tests/test_upgrade.py` upgrades projects set up by every released version. It needs the release tags and is skipped without them; run `git fetch --tags` first.

`scripts/agent_eval.py --run` calls a model and uses your own Claude usage. It is optional; say in the pull request whether you ran it.

## Open a pull request

Fill in every section of the template. For each check, write Pass, Fail or Not run. If a section does not apply, write N/A and the reason. For a bug fix, explain the cause.

Contributions are released under the [MIT license](LICENSE).
