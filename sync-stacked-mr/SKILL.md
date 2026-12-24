---
name: sync-stacked-mr
description: Commit and push a fixed MR branch in a stacked Git branch chain (e.g. mr/01 -> mr/02 -> ... -> mr/N), then sequentially rebase all downstream MR branches onto the updated stack with conflict resolution, worktree awareness, and verification.
---

# Sync Stacked MR

Commit and push updates on the current MR branch inside a stacked branch chain (such as branches created by `split-go-mr`), then cleanly rebase every downstream branch onto the updated stack so each MR keeps only its own delta.

## Constraints & Safeguards

- **Stage Only Scoped Files**: Run `git status -s` first. Stage only the files belonging to the fix (`git add <paths>`); never blindly `git add -A` when untracked or unrelated files exist.
- **Protect User State**: Never run `git reset --hard`, `git clean -fd`, or `git checkout --` on user changes. Preserve pre-existing untracked files and uncommitted work in other branches/worktrees.
- **Explicit Push Scope**: Push **only** the branch(es) the user asked to push (typically the fixed current MR branch). Do **not** push or force-push downstream branches unless the user explicitly requests it.
- **Always Use `--onto` With Verified Old Parent**: Before rebasing any downstream branch, inspect its commit history to find its exact old parent SHA so only that branch's own commits are replayed (never replaying already-merged or pre-rebase duplicate commits).
- **Respect Checked-Out Worktrees**: Run `git worktree list` first. If a downstream branch is currently checked out in another worktree, execute its `git rebase --onto ...` inside that worktree rather than trying to check it out in the main repository.
- **Windows PowerShell Compatibility**:
  - Do not use `&&` / `||`; chain with `;` and check `$LASTEXITCODE`.
  - Set `$env:GIT_EDITOR = "true"` before `git rebase --continue` so Git does not fail on a non-interactive editor (`'false'`).
  - Run `golangci-lint` per package directory (passing files from different directories in one call fails typechecking).

## Workflow

### 1. Pre-Check Tests, Lint & Status

1. Confirm the current branch and changed files:
   `git branch --show-current; git status -s`
2. Run relevant unit tests (and `golangci-lint run ./<pkg>` per modified package directory if installed) and confirm zero new failures/issues.
3. Inspect the topology of the current branch and every downstream branch, plus any active worktrees:
   ```powershell
   git worktree list
   git log --oneline -n 4 <current-branch>
   git log --oneline -n 4 <downstream-branch-1>
   git log --oneline -n 4 <downstream-branch-2>
   ```
   Record each downstream branch's exact **old parent commit SHA** (`<old-parent>`), i.e., the commit right before that branch's own commit(s).

### 2. Commit & Push Current Branch

1. Stage only the intended files and commit with a clear conventional commit message:
   ```powershell
   git add <path1> <path2> ...
   git commit -m "<type>(<scope>): <concise summary>"
   ```
2. Push the current branch (if the user asked to push):
   ```powershell
   git push origin <current-branch>
   ```
   Record the new commit SHA and any MR URL returned by the remote.

### 3. Sequentially Rebase Downstream Branches

For each downstream branch `B` in stack order (whose new parent is the updated branch `P` and whose recorded pre-rebase base is `<old-parent>`):

1. If `B` is checked out in a separate worktree `<wt-path>`, run the rebase in `<wt-path>`; otherwise run it in the main repo:
   ```powershell
   $env:GIT_EDITOR = "true"
   git rebase --onto <P> <old-parent> <B>
   ```
2. **If a conflict occurs**:
   - Inspect conflicted files (`git status -s`) and read both sides carefully.
   - Distinguish temporary compatibility logic/assertions kept in the earlier MR from intentional behavior changes introduced in `B` (e.g., an earlier MR preserves legacy fallback behavior while the downstream MR wires in the new flow and updates test assertions accordingly).
   - Ensure test mocks satisfy any stricter error/contract checks introduced in the updated parent MR.
   - Re-run affected tests on the resolved tree (`go test ./<pkg>/...`) **before** continuing.
   - Stage resolved files and continue:
     ```powershell
     git add <resolved-paths>
     git rebase --continue
     ```
3. Stop immediately if any rebase fails unexpectedly rather than skipping or forcing.

### 4. Restore & Verify

1. Verify the tip branch of the stack builds and passes relevant tests (e.g. `go build ./...` and `go test ./<affected-pkgs>/...`).
2. Print the resulting linear history:
   ```powershell
   git log --oneline --decorate -n <stack-depth + 2> <tip-branch>
   ```
3. Confirm no temporary files or unintended edits remain (`git status -s`).

### 5. Report Format

Provide a concise summary containing:
- **Pushed branch(es)**: branch name, new short SHA, commit message, MR link (if printed).
- **Updated stack table**: branch name | new short SHA | status (`pushed` / `local`, conflict resolved or clean).
- **Conflict resolutions (if any)**: which files conflicted and why the chosen resolution matches the downstream MR's contract.
- **Verification**: exact build/test/lint commands run and results.
- **Reminder**: explicitly note that downstream branches remain local and unpushed until requested.
