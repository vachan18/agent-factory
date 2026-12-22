---
paths:
  - ".github/workflows/**/*"
  - ".github/actions/**/*"
---

# CI workflows

- Pin third-party actions to a full commit SHA, with the version in a comment.
- Give each workflow or job the least `permissions` it needs, starting from `contents: read`.
- Do not put secrets in workflow files or print them in logs.
- Do not put untrusted event data, such as a pull request title or branch name, directly in a `run:` script. Pass it through an environment variable.
- Treat `pull_request_target` and `workflow_run` triggers as running untrusted code with the repository's credentials.
- Ask before changing triggers, permissions or secrets.
