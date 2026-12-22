---
name: finishing-a-branch
description: Closes out a finished branch by checking it, bringing it up to date with its base, carrying out the user's choice to open a pull request, merge, keep, or discard, and cleaning up only after the merge is confirmed. Use when work on a branch is complete, or when a merged branch needs cleaning up. Not for publishing a release or writing the pull request text.
---

# Finishing a branch

Two mistakes cost the most here: merging work that was not tested together with the latest base, and deleting work that was not merged. This workflow checks for both.

## When to use

- The work on a branch is complete and needs to be merged, handed over, kept, or dropped.
- A pull request was merged and its branch or worktree is still around.

To write the pull request text, use `pr-ticket-quality`. To tag or publish a version, use `release`.

## Workflow

1. **Look at the state.** Find the branch, its base, uncommitted changes, commits not pushed, an existing pull request, and whether you are in a linked worktree. If uncommitted changes are not yours, ask what to do with them.
2. **Bring it up to date.** Run `git fetch`. If the base has moved, merge or rebase, whichever the project uses. Do not rebase a branch others may have pulled unless the user agrees. Resolve a conflict by understanding both sides; if you cannot tell which is right, ask.
3. **Check the result.** Use `verification-before-completion`. Run the full checks after the update, since both sides can pass alone and fail together. If they fail, stop here and report it.
4. **Read the whole diff** against the base with `git diff <base>...HEAD`. Look for unrelated changes, debug output, and secrets.
5. **Get the user's choice.** If they already said what they want, do that. Otherwise offer these four and wait:

   | Choice | What happens |
   |---|---|
   | Open a pull request | Push the branch and open it, or update the one that exists. Keep the branch and worktree for review fixes. |
   | Merge locally | Merge into the updated base, then run the checks again on the merged result before you delete anything. Only if the project allows merging without a pull request. |
   | Keep it | Change nothing. Report the branch, the path, and what is left. |
   | Discard it | Show what would be lost, then ask for a clear confirmation that names the branch. |

6. **Clean up only after a confirmed merge or discard.** See below.

### Confirm the merge before you delete

`git branch -d` is not proof of a merge:

- It **deletes an unmerged branch** if the branch was pushed, because it compares with the upstream branch. It only prints a warning.
- It **refuses a merged branch** after a squash or rebase merge, because the commits are different.

So check it yourself:

- **Pull request:** the hosting service shows it as merged, and its last commit is your local branch's last commit. With GitHub: `gh pr view <number> --json state,headRefOid`, compared with `git rev-parse <branch>`. If your branch has a newer commit, that commit was not merged.
- **Local or ordinary merge:** after a fetch, `git merge-base --is-ancestor <branch> <base>` exits 0.

Then, in this order:

1. Switch to the main checkout and update the base branch.
2. If the branch has a worktree, remove it as described in `git-worktrees`. It deletes ignored files such as `.env` without a warning, and git will not delete a branch that is still checked out.
3. Delete the local branch with `git branch -d <branch>`. If git refuses after a squash merge you confirmed above, tell the user why, and use `-D` only if they agree.
4. Delete the remote branch only if the user asked for it or the project does this as a rule.

## Example

Unsafe:

```text
PR is up, so I removed the worktree and deleted the branch.
```

Safe:

```text
feat/export was 3 commits behind main. Merged origin/main, no conflicts.
Ran npm test after the merge: 218 passed. The diff has only the export files.
You asked for a PR: pushed and opened #84. Branch and worktree kept for review.
```

Later:

```text
#84 is MERGED; its last commit 7d10b3e matches local feat/export.
Removed ../shop-export (no local or ignored files left in it) and deleted the
local branch. Git refused -d because #84 was squash-merged; you agreed to -D.
```

## Output

- The branch, its base, and whether it is up to date.
- The checks run after the update, with their results.
- What was done: the pull request link, the merge commit, or what was kept or discarded.
- What was cleaned up and the evidence that it was merged, and what is still there.

## Done when

- The checks passed on the branch after it was updated from its base, or the failure was reported and nothing was merged.
- The user's choice was carried out, and no other.
- Nothing was deleted before its merge was confirmed or the user agreed to discard it.
- The user knows which branches and worktrees remain.

## Boundaries

- Do not push, merge, or open a pull request unless the user asked for it. A finished task is not that request.
- Do not force-push, and do not push to the default branch, without explicit approval.
- Do not discard work on a general "clean up"; it needs a confirmation that names the branch.
- Do not delete branches or worktrees you did not create without asking.
