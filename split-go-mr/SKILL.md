---
name: split-go-mr
description: Split large Go code changes or pull requests into smaller, reviewable Merge Requests (MRs). Ensures non-test Go code per MR is under 300 lines, keeps changes strictly within a single business/technical domain, creates one dedicated branch per MR (no worktrees), and allows branch switching and commits to materialize each MR.
---

# Split Go MR

Decompose large Go pull/merge requests into small, domain-isolated, reviewable MRs adhering to strict size and compilation constraints, then materialize each MR on its own branch via branch switching and commits.

## Constraints & Requirements

- **One Branch Per MR**: Each MR MUST be developed and committed on its own dedicated branch. Branch naming convention: `mr/<index>-<domain>-<short-title>` (e.g. `mr/01-user-auth-add-login`). Branches are stacked: MR N's branch is created from MR N-1's branch (MR 1 from the base branch), so each branch's diff contains only its own MR's changes and stays reviewable.
- **No Worktree**: NEVER use `git worktree` (add/list/move/remove/prune) under any circumstance. All branch operations MUST be done in the current working directory with `git switch` / `git checkout`.
- **Branch Switching & Commits Allowed**: You are authorized to run `git switch`, `git checkout`, `git add`, and `git commit` to materialize each MR. Do NOT push branches or submit MRs automatically unless the user explicitly asks.
- **Clean Working Tree Discipline**: Before switching branches, make sure no uncommitted user changes would be lost. Commit them into the correct MR or `git stash` them first. NEVER discard user changes (`git checkout --`, `git reset --hard`, `git clean -fd` are forbidden on user files).
- **Strict Domain Isolation**: An MR **MUST NOT** cross business or technical domain boundaries. Each MR must focus strictly on a single bounded context or domain (e.g., separate `billing`, `user`, `notification`, or independent infrastructure modules into distinct MR sequences).
- **Size Limit**: Non-test Go code (`*.go` excluding `*_test.go`) MUST NOT exceed **300 lines** of changes (added + modified) per MR.
- **Permissible Refactoring for Splittability**: If a monolithic file, function, or tightly coupled block exceeds the line budget or crosses domain boundaries and cannot be cleanly decomposed as-is:
  - You are permitted to make minor refactorings (e.g., extract private helper methods, decompose large functions, split god-structs/files, introduce intermediate adapters/interfaces), provided they **do not change existing business behavior or semantics**.
  - Document any refactoring explicitly in the MR report.
- **Test Exemption**: Test files (`*_test.go`), documentation (`*.md`), configs, and generated files (`.pb.go`, mocks) do not count toward the 300-line budget, but must accompany the code they verify.
- **Runnable at Each Step**: After each MR is committed on its branch, `go build ./...` and `go test ./...` MUST pass before moving to the next MR.
- **Unused Annotation**: Annotate any unreferenced types, functions, or methods with `//nolint:unused` to pass CI linting, removing the comment in the subsequent consuming MR.

## Workflow

### 1. Identify Domains & Boundaries

1. Group changed files and symbols by **Domain / Bounded Context** (e.g., `pkg/domain/order`, `pkg/domain/payment`).
2. Identify cross-domain dependencies. Cross-domain interactions must be handled via interfaces or dedicated integration MRs after both domains' foundations are independently staged.
3. Confirm the base branch (default: current branch; otherwise the branch the user specifies). Inspect `git status` and protect any pre-existing uncommitted changes.

### 2. Dependency Tree & Line Budget Planning

Within each domain, construct a bottom-up sequence:
1. **Domain Models & Interfaces**: Core entities, error definitions, repository interfaces.
2. **Infrastructure & Persistence**: Adapters, client implementations, database queries.
3. **Core Business Logic**: Domain services, use cases, orchestrations.
4. **Transport & Entrypoints**: Handlers, routes, CLI, gRPC endpoints.

If any single step exceeds the 300-line budget:
- Subdivide by feature slice, sub-resource, or action.
- Apply non-functional refactoring (file splitting, helper extraction) to make the code modular enough to stay under 300 lines.

### 3. Handle Premature Definitions (`//nolint:unused`)

When earlier MRs introduce declarations consumed in later MRs:
- Tag with `//nolint:unused // Pending consumption in MR-X`.
- Remove the comment in the specific target MR where the call site is introduced.

### 4. Materialize Each MR on Its Own Branch

For each planned MR, in dependency order:

1. Create the branch from its parent:
   `git switch -c mr/<index>-<domain>-<short-title> <parent-branch>`
   (MR 1's parent is `<base-branch>`; MR N's parent is MR N-1's branch.)
2. Stage ONLY the files in this MR's scope (`git add <paths>`), then commit with a conventional message, e.g. `git commit -m "feat(<domain>): <action>"`.
3. Verify on this branch: `go build ./...` and `go test ./...` MUST pass before proceeding.
4. Record the executed MR details using the report template below.
5. Continue to the next MR from the current branch.

Do not create multiple working directories; all of this happens in the current checkout.

### 5. Report Format

Output the executed MRs using this template:

#### Overview
- **Base Branch**: `<base-branch>`
- **Total MRs**: `N`
- **Domains Covered**: List of identified isolated domains.
- **Branching Strategy**: stacked branches, one branch per MR, no worktree.

#### Detailed Breakdown

**MR [Index]: [Domain Name] - [Concise Action Title]**
- **Branch**: `mr/<index>-<domain>-<short-title>` (from `<parent-branch>`)
- **Domain**: Single domain name (e.g., `user-auth`)
- **Go Line Diff**: `+X / -Y` (excluding `*_test.go`)
- **Key Files & Scope**:
  - `path/to/file1.go`
  - `path/to/file1_test.go`
- **Refactoring Applied (if any)**: Non-functional changes made to satisfy the size limit or decoupling requirements.
- **Unused Symbols Tagged**: Symbols tagged with `//nolint:unused`.
- **Commit**: `<short-sha>`
- **Validation**:
  - Compile (`go build ./...`): Yes
  - Tests (`go test ./...`): Yes
- **Downstream Dependencies**: Next MRs that depend on this; their merge target is this MR's branch.

### 6. Pre-Completion Checklist

- [ ] One dedicated branch per MR; no two MRs share a branch.
- [ ] No `git worktree` command was used at any point.
- [ ] Only `git switch`/`checkout`, `git add`, and `git commit` were used; no automatic push or MR submission.
- [ ] No pre-existing uncommitted user changes were lost during branch switches.
- [ ] Every MR is strictly confined to one domain (zero cross-domain leakage).
- [ ] Non-test `.go` diff <= 300 lines for every MR.
- [ ] Any refactoring preserves existing behavior.
- [ ] `go build ./...` and `go test ./...` pass on every MR branch.
