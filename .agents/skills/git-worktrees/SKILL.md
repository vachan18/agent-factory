---
name: git-worktrees
description: Sets up a separate git worktree so work on one branch cannot disturb another, with the right base commit, a tested starting point, and a safe removal. Use when starting work while the current checkout has changes to keep, or when running several branches, sessions, or agents at once. Not for a normal single-branch change, or for merging and closing a finished branch.
---

# Git worktrees

A worktree is a second folder, with its own branch checked out, that shares one repository. It keeps files apart. It does not keep anything else apart: the stash, branches, and git config are shared, and so are databases, ports, and services your project uses.

## When to use

- The current checkout has uncommitted work that must stay as it is.
- Two or more branches, sessions, or agents will change files at the same time.
- The user or the plan asks for an isolated workspace.

For one change at a time in a clean checkout, a normal branch is simpler. To merge, open a pull request for, or discard finished work, use `finishing-a-branch`.

## Workflow

1. **Check where you are.** Run `git status` and `git worktree list`. If `git rev-parse --git-dir` and `git rev-parse --git-common-dir` point to different folders, you are already in a linked worktree; work there instead of nesting another.
2. **Choose the base commit.** For independent work, run `git fetch` and start from the remote default branch, such as `origin/main`. For work that builds on commits not merged yet, start from that branch.
3. **Choose the folder.** Use the project's convention if it has one. Otherwise use a folder next to the repository, or one inside it that git ignores; confirm with `git check-ignore -q <path>`. If it is not ignored, ask before you change `.gitignore`.
4. **Create it.** Use your tool's own worktree support if it has it, and check which commit it starts from. Otherwise run:

   ```text
   git worktree add <path> -b <branch> --no-track origin/main
   ```

   Without `--no-track`, the new branch tracks `origin/main`, and a later push or pull may target the wrong branch.
5. **Set it up.** A new worktree has only tracked files: no installed dependencies, build output, or `.env`. Run the project's documented setup. Ask before you copy files that hold secrets.
6. **Test the starting point.** Run the project's tests before you change anything. If they fail, tell the user, so old failures are not blamed on the new work.
7. **Work only in that folder.** Check the path before you edit or run git. If two worktrees use the same database, port, or service, give each its own or run them one at a time.

### Removing a worktree

1. Leave the folder first, and run the commands from another checkout.
2. Run `git -C <path> status --short --ignored`, and `git -C <path> log --oneline @{upstream}..` for commits not pushed. If there is no upstream, compare with the base branch.
3. Run `git worktree remove <path>`. Git refuses if there are modified or untracked files. **It does not refuse, or warn, for ignored files:** a local `.env` or database file is deleted with the folder. Save anything needed first.
4. The branch still exists. To delete it, use `finishing-a-branch`.

If someone deleted the folder by hand, `git worktree prune` clears the leftover record.

### In Claude Code

Checked against the [worktree documentation](https://code.claude.com/docs/en/worktrees) on 2026-12-22.

- `claude --worktree <name>` starts a session in `.claude/worktrees/<name>/`, on a branch named `worktree-<name>`. During a session, asking Claude to work in a worktree does the same.
- It starts from the remote default branch, **not your current commit**. Set `worktree.baseRef` to `"head"` in the settings to start from local `HEAD`. Subagents with `isolation: worktree` follow the same rule.
- Add `.claude/worktrees/` to `.gitignore`. List ignored files to copy, such as `.env`, in `.worktreeinclude`.

## Example

Risky:

```text
Stashed your changes, switched to main, and made the hotfix there.
```

Isolated:

```text
Your checkout has 4 modified files on feat/export; I left them alone.
Ran: git fetch; git worktree add ../shop-hotfix -b fix/tax-rounding --no-track origin/main
Setup: npm ci. Baseline: npm test, 212 passed.
Working in ../shop-hotfix. It has no .env, and the tax tests do not need one.
```

## Output

Tell the user:

- The worktree's path, its branch, and the commit it starts from.
- The setup you ran and the baseline test result.
- What is still shared with other worktrees and could clash.
- On removal: what you checked, and anything ignored or not pushed that was there.

## Done when

- The work happens on its own branch in its own folder, and the original checkout is unchanged.
- The base commit is the intended one, and the baseline test result is known.
- A removed worktree had no uncommitted, unpushed, or ignored files that anyone still needed.

## Boundaries

- Do not stash, reset, clean, or commit someone else's changes to make room.
- Do not use `--force` to remove a worktree unless the user has seen what would be lost and agreed.
- Do not remove a worktree you did not create, or one another session may be using, without asking.
- Never treat a worktree as a security sandbox. It does not limit what an agent can read, run, or reach, and a shell command in it can write to the main checkout. Use an operating-system sandbox, a container, or a virtual machine for that.
