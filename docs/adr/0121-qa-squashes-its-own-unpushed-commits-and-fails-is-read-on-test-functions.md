# 0121. QA may squash its own commits that are not pushed, and the `react-spa` profile reads `fails` only on a test function

- Status: accepted
- Date: 2026-12-28
- Relates to: [0028](0028-gate-interface.md), [0029](0029-role-commits-passed-as-arguments.md), [0064](0064-qa-runs-the-gate-on-its-tests-and-fixes-them.md), [0065](0065-gate-marks-failures-only-in-qa-s-folders.md), [0078](0078-commit-roles-from-the-repository-and-checked-before-the-push.md)

## Context

When other roles' commits are in the range, the gate checks suppressions commit by commit, so a line added in one commit and removed in a later one is still found (`check_suppressions` in `gates/gate.py`, with the commits `deliver` names, [ADR 0029](0029-role-commits-passed-as-arguments.md)). In the third end-to-end run, QA's first commit had a line that the `react-spa` profile counts as a suppression: a call of a method named `fails`, which the pattern `\.fails\b` matches. QA's later commit could not clear it. QA undid its own two commits, which were not pushed yet, with `git reset --soft`, and made them again as one. The `qa` skill neither allowed nor forbade that (#322).

Two things to decide: what QA does with such a finding in an earlier commit of its own, and whether `\.fails\b` can count fewer plain names without letting a real `fails` through.

## Options considered

1. **QA squashes its own commits that are not pushed, and the pattern is narrowed.** QA folds its commits of this run into one, only when every commit since the tested commit is its own and none is on `origin`. The pattern reads `fails` on Vitest's test functions, after any chain of modifiers, and on any name called with a string first.
2. **QA never rewrites a commit; it reports such a finding to the maintainer.** History stays as it was made, but a finding QA has already fixed stops the task, and the maintainer can only tell QA to fix what is already fixed.
3. **The gate checks QA's commits on the range's end result only.** This would clear the case without a rewrite, but it would also let QA (or a role passed as QA) add a suppression and remove it later, which the commit-by-commit check finds. The issue leaves this out of scope.

## Decision

Option 1, by the maintainer's decision.

- **QA's commits.** After the gate on QA's commits fails on a suppression in an earlier commit of QA's that a later one removed, QA squashes its commits: once, and only when every commit since the tested commit is one QA made in this run (only its `test(qa):` commits) and none is on `origin` (`git branch -r --contains <commit>` prints nothing; QA never fetches or pushes, and `deliver` pushes only after its run, ADR 0116). When either cannot be checked, QA does not squash, and reports the finding. It runs `git reset --soft <the tested commit>`, commits once, and runs the gate again; that run is one more than QA's three, so a squash needed after the third run still fits. It never squashes or rewrites another role's commit or a pushed one: it reports the finding instead. `deliver` lists every commit of the step's range as QA's ([ADR 0078](0078-commit-roles-from-the-repository-and-checked-before-the-push.md)), so it lists the one commit. It reads that range from the repository after QA's run. A resume may have listed earlier `qa` commits in a state commit, but that state commit is in the range and is not QA's, so QA does not squash then.
- **The pattern.** `\.fails\b` is replaced by four patterns: `fails` after `it`, `test`, `describe`, or `suite` and any chain of modifiers between them (`test.concurrent.fails`, `test.skipIf(isCI()).fails`, `test['concurrent'].fails`, `test?.fails`, `test.extend<F>({}).fails`, with spaces around the dots, and one level of calls nested in a modifier's arguments); `.fails(` called on the result of a call (`}).fails(`, the end of a `test.extend({...})` over several lines); `.fails(` on any name when its first argument is a string literal (a test function from `test.extend`); and `.fails` at the start of a line (a chain continued there). `it['fails']` and `const { fails } = it` are read as before. A plain property or method named `fails` (`job.fails`, `api.fails(3)`) is no longer counted, unless it is called with a string first (`logger.fails('x')`), called on the result of a call (`load(x).fails(3)`), or follows a name `it`, `test`, `describe`, or `suite` (`x.test.fails`): those are still counted, as before.

## Reasons

- A push is the point after which others may have the commit, so QA's commits before it are QA's own to tidy. Limiting the squash to every commit since the tested commit being QA's keeps it from touching the developer's work or a state commit.
- The squash leaves the end result the same, and the gate runs again on the one commit, so a suppression that is still in the end result still fails.
- Most ways Vitest writes `fails` on a test function that the old pattern found are still found. The profile's `README.md` names those that are not: on a test function held in a variable or imported under another name (`t.fails(name, fn)`), or only read (`const f = myTest.fails`), when its first argument is not a string literal, a comment between the name and `.fails`, and calls nested two levels deep in a modifier's arguments. In return, a plain name stops failing the gate.

## Consequences

- `skills/qa/references/running-the-gate.md` says when QA squashes, and `skills/qa/SKILL.md`'s outputs allow one commit after it.
- `profiles/react-spa/profile.json` has the four patterns, with tests in `gates/test_gate.py` for each form that is found and for plain names that are not, and its `README.md` names what is not found.
- A QA run resumed after its commits were pushed cannot squash them: such a finding stops for the maintainer, as before.
