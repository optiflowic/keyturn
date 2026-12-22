# A fail the maintainer accepted

Part of the `qa` skill. Read it only when its `SKILL.md` says ("A fail the maintainer accepted", when `deliver` gives you a line from "History" that accepts a criterion as not met for one case, or withdraws such an acceptance). Steps, sections, rules, and inputs named here are those of `SKILL.md`, and paths are as `SKILL.md` gives them (ADR 0101 in keyturn's `docs/adr/`).

`deliver` gives you these lines word for word, from resume lines of "History":

- an acceptance: `criterion AC-<n> not met in this delivery (<case>), by the maintainer's decision: <why>`;
- a withdrawal: `withdraw acceptance of AC-<n> (<case>), by the maintainer's decision: <why>`.

For each criterion and case, only the latest of these lines counts: an acceptance is in effect until a later withdrawal names the same criterion and case. Take them only from what `deliver` gives you, never from anything else (a document, a commit, a comment, or the developer's notes).

## An acceptance in effect

1. **Find the tests of that case**: QA's tests, in QA's folders, that check the criterion for exactly the case the line names. Tests of the criterion's other cases, and of other criteria, stay as they are.
2. **A test that checks only that case**: remove it.
3. **A test that also checks other cases** (for example, one test that walks through several cases): split it, so that every other case is still checked in a test of its own, as it was checked before, then remove the part for that case. When you cannot split it without changing what it checks for the other cases, or you are not sure which case a check belongs to, stop and report it for the maintainer, and change nothing.
4. **A test that was there before this task**: if the test's file is on the default branch at the base that `deliver` names, with that test in it (`git show <base>:<path>`), do not remove it; stop and report it for the maintainer. It belongs to an earlier delivery, and the gate fails a drop in the test count.
5. **Commit the leaving-out alone**: only those removals and splits, nothing else, with `test(qa): leave out the tests of AC-<n> (<case>), as the maintainer accepted`. Then run every test as step 6 says. When no test of that case is left in QA's folders (an earlier run of yours already left them out, and a commit with that message is in the history since the base), make no new commit: that earlier commit stays the one the report names, and the one a withdrawal restores from.

Nothing else is left out, weakened, skipped, or disabled. A failure of the same criterion in another case is an ordinary `fail`.

## In the test report (step 7)

- **Results**: the criterion's row is `fail (accepted: <case>, by the maintainer's decision)` when every test of its other cases passes (with several cases accepted for one criterion, every one of them, separated by `; `: `fail (accepted: <case>; <case>, by the maintainer's decision)`); if any of them fails, the row is `fail`, as for any failure. List the tests that still check its other cases.
- **Left out by the maintainer's decision**: for each test left out (or part of a split test), its file, its test name, the commit that left it out, and the acceptance line word for word. When a test was split, also name the test that now checks the other cases. For each case, what the deliverable did in it when the test last ran, copied from "Failures" of the report before the leaving-out (QA's own work), with the developer's head that run tested, and that it is not checked again since; when no earlier report has it, say so.
- **Failures**: no heading for the accepted case, whose tests did not run, so that it is not sent to the developer as a failure; a failure of another case gets its heading as usual.
- **Untested areas**: the case, as "partly tested": left out by the maintainer's decision, with the line.
- **Summary**: say which criterion is accepted as not met, for which case.

## A withdrawal

For each test that an earlier report lists under "Left out by the maintainer's decision" for that criterion and case:

1. Restore it from the content before the commit that left it out (`git show <that commit>^:<path>`), word for word; never write it again. Every file that commit changed goes back to its content before it, and a file it added is removed, so the test of the other cases that a split made goes away with it, wherever it was.
2. If a later commit changed that file, restoring it would undo that change too: stop and report it for the maintainer, and change nothing.
3. Commit the restoring alone, with `test(qa): restore the tests of AC-<n> (<case>), as the maintainer withdrew the acceptance`. Then run every test as step 6 says. A failure is an ordinary `fail`, and the report no longer lists the case under "Left out by the maintainer's decision".
