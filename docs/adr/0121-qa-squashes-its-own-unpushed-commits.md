# 0121. QA may squash its own commits that are not pushed, and the suppression patterns stay as they are

- Status: accepted
- Date: 2026-12-28
- Relates to: [0028](0028-gate-interface.md), [0029](0029-role-commits-passed-as-arguments.md), [0064](0064-qa-runs-the-gate-on-its-tests-and-fixes-them.md), [0065](0065-gate-marks-failures-only-in-qa-s-folders.md), [0078](0078-commit-roles-from-the-repository-and-checked-before-the-push.md), [0116](0116-state-commits-pushed-before-the-next-role-stop-or-script.md)

## Context

When other roles' commits are in the range, the gate checks suppressions commit by commit, so a line added in one commit and removed in a later one is still found (`check_suppressions` in `gates/gate.py`, with the commits `deliver` names, [ADR 0029](0029-role-commits-passed-as-arguments.md)). In the third end-to-end run, QA's first commit had a line that the `react-spa` profile counts as a suppression: a call of a method named `fails`, which the pattern `\.fails\b` matches. QA's later commit could not clear it. QA undid its own two commits, which were not pushed yet, with `git reset --soft`, and made them again as one. The `qa` skill neither allowed nor forbade that (#322).

Two things to decide: what QA does with such a finding in an earlier commit of its own, and whether `\.fails\b` should count fewer plain names.

## Options considered

1. **QA renames the name and squashes its own commits that are not pushed; the pattern stays.** QA folds its commits of this run into one, only when every commit since the tested commit is its own and none is on `origin`.
2. **The same, with the pattern narrowed** to `fails` on Vitest's test functions and their chains of modifiers. A plain name such as `job.fails` would stop failing the gate. But a test function under another name (`import { test as t }`, then `t.fails(name, fn)`) would no longer be found, which opens a way around the check.
3. **QA never rewrites a commit; it reports such a finding to the maintainer.** History stays as it was made, but a finding QA has already fixed stops the task, and the maintainer can only tell QA to fix what is already fixed.
4. **The gate checks QA's commits on the range's end result only.** This would clear the case without a rewrite, but it would also let QA (or a role passed as QA) add a suppression and remove it later, which the commit-by-commit check finds. The issue leaves this out of scope.

## Decision

Option 1, by the maintainer's decision.

- **The pattern stays `\.fails\b`.** When it, or another suppression pattern, matches a name of QA's that suppresses nothing, QA renames it in its tests.
- **QA's commits.** After the gate on QA's commits fails on a suppression (or such a name) in an earlier commit of QA's that a later one removed, QA squashes its commits, once, and only when every commit since the tested commit is one QA made in this run (only its `test(qa):` commits) and none is on `origin` (`git branch -r --contains <commit>` prints nothing; QA never fetches or pushes, and `deliver` pushes only after its run, ADR 0116). When either cannot be checked, QA does not squash, and reports the finding. It runs `git reset --soft <the tested commit>`, commits once, with any other fix of its own in the same commit, and runs the gate again; that run is one more than QA's three, so a squash needed after the third run still fits. It never squashes or rewrites another role's commit or a pushed one: it reports the finding instead.
- `deliver` lists every commit of the step's range as QA's ([ADR 0078](0078-commit-roles-from-the-repository-and-checked-before-the-push.md)), so it lists the one commit. It reads that range from the repository after QA's run. A resume may have listed earlier `qa` commits in a state commit, but that state commit is in the range and is not QA's, so QA does not squash then.

## Reasons

- A push is the point after which others may have the commit, so QA's commits before it are QA's own to tidy. Limiting the squash to every commit since the tested commit being QA's keeps it from touching the developer's work or a state commit.
- The squash leaves the end result the same, and the gate runs again on the one commit, so a suppression that is still in the end result still fails.
- A false positive on a plain name costs QA a rename; a pattern that misses a renamed test function would let a real suppression through. The first is the cheaper mistake.

## Consequences

- `skills/qa/references/running-the-gate.md` says when QA renames and when it squashes, and `skills/qa/SKILL.md`'s outputs allow one commit after a squash.
- A plain property or method named `fails` in a `react-spa` part still fails the gate, for the developer too, who renames it in the same way.
- A QA run resumed after its commits were pushed cannot squash them: such a finding stops for the maintainer, as before.
- Under "QA fixing its tests", a run resumed after a session ended takes the current head as the tested commit, so the earlier session's unpushed `qa` commits are outside QA's own gate range. A suppression added and removed across them is not seen by QA, but `deliver`'s final gate finds it, so it is not missed (#118).
