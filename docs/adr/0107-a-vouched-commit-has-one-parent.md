# 0107. A commit the maintainer vouches for passes `keyturn watch` only with one parent

- Status: accepted
- Date: 2026-12-24
- Supersedes: in [0048](0048-default-branch-guarded-in-three-layers.md), that a commit listed in `KEYTURN_VOUCHED` passes whatever its number of parents

## Context

`keyturn watch` checks every commit on the default branch's first-parent history ([ADR 0048](0048-default-branch-guarded-in-three-layers.md)). A commit listed in `KEYTURN_VOUCHED` passes without a pull request. A vouched commit with two parents, such as the merge commit of a pull request merged without squashing, brings in the commits of its other parent, and the walk by first parents never reaches them: they are on the default branch, and nothing checked them. The review of #152 found it (#118). ADR 0048 says that a maintainer who merges a pull request of their own vouches for it, without saying how it is merged; `github/README.md` already tells the maintainer to squash-merge their own pull requests, and a task's pull request always has one parent (`merge.py` squash-merges it).

## Options considered

1. **Refuse a vouched commit with more than one parent**: the maintainer puts their change on the default branch as one commit (a squash merge, or a commit of their own) and vouches for that. Simple, fails closed, and matches the setup's advice; a maintainer who merges with a merge commit gets a finding, and puts it right as for any other.
2. **Check the commits the other parents bring in**: walk them too, each needing a vouch or a task's merge. It keeps merge commits, but every commit of a merged side branch then needs a vouch of its own, and the walk is no longer the first-parent history every other check reads.
3. **Leave it**: the vouch covers the merge's tree. But the maintainer vouches for the commit they looked at, not for commits they may not have seen, and an agent's commit on a side branch would reach the default branch unchecked.

## Decision

Option 1, by the maintainer's decision: `keyturn watch` finds a commit listed in `KEYTURN_VOUCHED` that has more than one parent, and says to put the change on the default branch as a commit with one parent and vouch for that.

## Reasons

- Every commit on the default branch is then either checked or one the maintainer looked at, as ADR 0048 intends; nothing reaches it through a parent nobody walks.
- It asks nothing new of a maintainer who follows the setup (squash-merge their pull request), and `merge.py` already accepts only vouched commits with one parent when the default branch moved during a task ([ADR 0093](0093-workflow-changes-during-a-task-need-a-vouch.md)).

## Consequences

- `watch.py` and its tests change, and `github/README.md` says that a vouched commit needs one parent.
- A maintainer who merged their own pull request with a merge commit gets a finding, and only a reset of the default branch to before it puts it right (a revert leaves the merge commit in the history every run checks); the reset is a force push, which they move the checkpoint past, as "Recovering after a failed run" in `github/README.md` says. Then they put the change on as one commit and vouch for that.
