# Security policy

## Supported versions

Only the [latest release](https://github.com/vachan18/agent-factory/releases/latest) gets security fixes. A fix ships as a new release.

## Reporting a vulnerability

Do not put the details in a public issue or pull request.

1. Open the repository's [Security tab](https://github.com/vachan18/agent-factory/security) and choose **Report a vulnerability**. Only the maintainer can see the report.
2. If that button is missing, open an issue that asks for a private way to report a problem, and leave the details out.

Include the version (from the `VERSION` file or the plugin), your operating system and agent version, the steps to reproduce it, and what an attacker could do. Use made-up secrets in the example, never real ones.

There is no guaranteed response time.

## What counts

Report these privately:

- A script in `scripts/` that writes, replaces or deletes files outside the target project or its chosen output folder, or runs code from the project's files.
- A command, file path or secret that the [example guard hook](examples/hooks/README.md) says it blocks or hides, but lets through.
- A skill, template or plugin hook that leads an agent to expose secrets or skip an approval.
- A problem in the CI workflow that could change what is released.

These are known limits, so a public issue is fine:

- An agent that ignores a skill or written instruction. Instructions are guidance, not enforcement.
- A way around the guard hook that its [limits](examples/hooks/README.md#limits) already describe. It is a safety net for honest mistakes, not a sandbox.

Report a vulnerability in Claude Code or GitHub Copilot to its vendor.
