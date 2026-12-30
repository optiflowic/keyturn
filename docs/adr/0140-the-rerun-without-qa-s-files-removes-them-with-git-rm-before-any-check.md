# 0140. The rerun without QA's files removes them with `git rm` in its clone, before any check runs there

- Status: accepted
- Date: 2026-12-30
- Supersedes: in [0138](0138-the-gate-checks-out-the-base-and-the-head-in-shared-clones.md), "Git in a clone only before its checks": that the gate runs only the clone and the checkout in a clone (in the clone for the rerun without QA's files, it also runs `git rm`, before any check runs there)

## Context

When a profile check fails in a part that holds some of QA's files, the gate checks the head again with QA's files removed, and marks the failure as QA's when the check passes there ([ADR 0065](0065-gate-marks-failures-only-in-qa-s-folders.md)). It used to remove them with `git rm`, in a new worktree, so they were gone from the disk and from the index.

[ADR 0138](0138-the-gate-checks-out-the-base-and-the-head-in-shared-clones.md) moved the checkouts into shared clones, and allowed only the clone and the checkout as Git commands in a clone, so that nothing a check writes to a clone's Git folder (its hooks, or a setting that runs a program) runs in the gate. The first version of that change removed QA's files from the rerun's checkout without Git: from the disk only, so the clone's index still listed them.

Checks read the index. `react-spa`'s `files` and `lint` list a part's files with `git ls-files`. A check that reads the index in the rerun then sees QA's files listed but missing, and can fail where the first run failed only because of them: a failure that is QA's goes to the developer. The runs compared before the change gave the same results, but nothing kept a check from reading the index.

## Options considered

1. **`git rm` in the rerun's clone, with hooks off, before any check runs there.** The files go from the disk and the index, as before ADR 0138. The clone is new, made by the gate a moment before, and no check has run in it, so nothing in its Git folder was written by a check: ADR 0138's reason holds for this command as for the checkout.
2. **The files removed from the disk only.** No Git command in the clone but the two, and the index is wrong for any check that reads it.
3. **An index without QA's files built in the project's repository** (a temporary index file and `git read-tree`), then copied. It writes objects in the project's repository, which ADR 0138 keeps unchanged.

## Decision

Option 1, by the maintainer's decision.

- In the clone for the rerun without QA's files, after the checkout and before any check runs there, the gate runs `git rm` on QA's files (as the head's tree lists them, read in the project's repository), with hooks off (`-c core.hooksPath=/dev/null`) and fsmonitor off, with literal pathspecs read from standard input. It is the clone's last Git command, as the checkout is in the other clones.
- Everything else in ADR 0138 holds: no Git command runs in a clone once a check has run there, and the project's repository is not changed.
- The gate's tests check that, in the rerun, QA's files are gone from the disk and from the index.

## Reasons

- A check sees the rerun as a repository without QA's files, as it saw the first run as one with them: the disk and the index agree, as they did before ADR 0138.
- The reason ADR 0138 limits Git in a clone is that a check could have written something there that Git would run. Before any check runs, the clone holds only what the gate made, so `git rm` there runs nothing a check wrote.
- Option 3 would write in the project's repository, which ADR 0138 keeps unchanged.

## Consequences

- `gates/gate.py` goes back to `git rm` for the rerun, in the pull request that carries out ADR 0138, which bumps the plugin's version.
- A later step that wants another Git command in a clone needs the same condition (before any check runs there, with hooks off), and an ADR of its own.
