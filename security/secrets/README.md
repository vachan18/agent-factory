# Example secret scans

Three checks for passwords, tokens and private keys, each at a different moment. Use all three: each one misses something that another can catch.

| When | Check | What it stops |
|---|---|---|
| While the agent works | The [example guard hook](../../examples/hooks/README.md) | The agent reading a secret file, writing a secret into a file or command, and reading a secret in the output of a tool |
| At each commit | [`pre-commit`](pre-commit), a git hook that runs Gitleaks on the staged changes | A secret entering the git history on your computer |
| On each push and pull request | [`secret-scan.yml`](secret-scan.yml), a GitHub workflow that runs Gitleaks on every commit | A merge that would add a secret, whoever made the commit. It cannot undo the push |

[Gitleaks](https://github.com/gitleaks/gitleaks) is free, under the MIT license, and works offline: it sends nothing it finds to anyone. `adopt.py` does not install these files.

If your repository is on GitHub, also turn on [push protection](https://docs.github.com/en/code-security/secret-scanning/introduction/about-push-protection), where your plan has it. It refuses a push that holds a token it recognizes.

## Install the git hook

1. [Install Gitleaks](https://github.com/gitleaks/gitleaks#installing) and check that `gitleaks version` runs. The hook was tested with 8.30.1.
2. From your project, copy the hook and make it executable:

   ```text
   cp <agent-factory>/security/secrets/pre-commit .git/hooks/pre-commit
   chmod +x .git/hooks/pre-commit
   ```

   If you already have a `pre-commit` hook, add the `gitleaks git` line to it instead. The guard hook blocks an agent from changing `.git/hooks/`, so do this yourself.
3. Test it with a made-up token. Stage a file that holds `ghp_` followed by 36 random letters and digits, and run `git commit`. It must stop.

Git does not copy hooks when someone clones the project, so everyone installs it once. When Gitleaks is missing, the hook stops the commit instead of letting it through unchecked.

The guard hook blocks an agent from skipping git hooks with `--no-verify`, `git commit -n`, `core.hooksPath` or `SKIP=gitleaks`. You can still use these yourself.

## Install the workflow

1. Scan your history on your computer first: `gitleaks git --redact --verbose .` If it finds something, see the next section. Otherwise the workflow fails from the first run.
2. Copy [`secret-scan.yml`](secret-scan.yml) to `.github/workflows/` in your project.
3. Open a pull request and check that the job runs. Then make it a required check for your main branch. Until you do, a failed scan does not stop a merge.

The workflow downloads one fixed version and checks its SHA-256 before it runs it. Dependabot does not update that version. To update it, change `VERSION`, and `SHA256` to the `linux_x64.tar.gz` value in the release's checksums file.

## When it finds something

**A real secret: replace it first.** Revoke or change it where it was issued, because anyone who saw the commit can use it. Deleting it from the file is not enough: it stays in the git history, in clones and in forks. Then take it out of the code, read it from an environment variable or a secret store, and check the service's logs for use you do not recognize. Rewriting the history is a separate decision, which affects everyone who has a clone.

**A false alarm:** copy the `Fingerprint` that Gitleaks prints into a file named `.gitleaksignore`, one on each line. That accepts one finding in one commit. Prefer it to an exception for a whole file. Review changes to `.gitleaksignore` and `.gitleaks.toml` like changes to the scan itself: an agent, or anyone else, can use them to hide a finding.

## Scan logs and agent output

Logs, build output and saved agent sessions can hold secrets too. Before you share or commit such a folder, scan it:

```text
gitleaks dir <folder> --redact --verbose
```

Claude Code keeps its sessions in `~/.claude/projects/`, and Copilot CLI in `~/.copilot/`. The guard hides secrets from the model, not from these files. `--redact` keeps the secret out of Gitleaks's own output.

## Limits

- **It finds formats and random-looking values.** A password such as `summer2024`, a secret in an image or an encrypted file, or one that is split over several lines can get past it.
- **A git hook is easy to skip**, by a person or by a program the guard does not recognize. The workflow is the check that counts.
- **The workflow runs after the push.** On a public repository, treat a secret it finds as stolen.
- **A pull request can change the workflow.** Require a review from an owner for `.github/workflows/`, `.gitleaksignore` and `.gitleaks.toml`.
