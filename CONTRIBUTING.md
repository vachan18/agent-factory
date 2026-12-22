# Contributing

Bug reports, ideas and pull requests are welcome. For a security problem, follow the [security policy](SECURITY.md) instead of opening an issue.

## Before you start

- For anything bigger than a small fix, open an issue first, so the approach is agreed before you build it.
- Read [`AGENTS.md`](AGENTS.md). Its rules apply to people as well as agents.
- To let Claude Code use the skills while you work here, see [the README](README.md#use-the-skills-while-you-work-on-this-repository).

## Make a change

1. Create a branch from an up-to-date `main`.
2. Keep the change to one purpose, and match the style around it.
3. For a change in `scripts/` or `examples/hooks/`, add a test that fails without it. The scripts use only the Python standard library and support Python 3.10.
4. When you add, rename or change the purpose of a skill or template, update [`docs/GETTING-STARTED.md`](docs/GETTING-STARTED.md). For a skill, also update the [skill index](.agents/skills/README.md) and the table in the [routing skill](.agents/skills/using-agent-factory/SKILL.md).
5. Add a line under "Unreleased" in [`CHANGELOG.md`](CHANGELOG.md) for anything a user would notice. Leave `VERSION` alone; it changes only in a release.

## Run the checks

From the repository root:

```text
python scripts/validate.py
python -m unittest discover -s tests
ruff check .
mypy
```

CI runs the same checks on Linux and Windows. Install the `ruff` and `mypy` versions named in [the workflow](.github/workflows/validate.yml).

`scripts/agent_eval.py --run` calls a model and uses your own Claude usage. It is optional; say in the pull request whether you ran it.

## Open a pull request

Fill in every section of the template. For each check, write Pass, Fail or Not run. If a section does not apply, write N/A and the reason. For a bug fix, explain the cause.

Contributions are released under the [MIT license](LICENSE).
