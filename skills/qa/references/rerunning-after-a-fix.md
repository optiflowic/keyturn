# Rerunning after a fix

Part of the `qa` skill. Read it only when its `SKILL.md` says ("Rerunning after a fix", when the developer has fixed a failure, or the requirements have changed). Steps, sections, rules, and inputs named here are those of `SKILL.md`, and paths are as `SKILL.md` gives them.

When the developer has fixed a failure, or the requirements have changed:

- Read the existing report and the tests in QA's folders (both QA's own work, never the developer's); keep the tests. Read "How to run" again, since it may have changed. Rerun every test, not only the ones that failed, and take the screenshots again (step 6).
- If the approved version changed, add or change tests for the criteria that changed, and remove the tests of a criterion only when it is marked removed, or a test that reaches the deliverable only through a withdrawn design answer ("Inputs"); say so in "Summary", because the test count drops.
- Never change a test to match new behavior unless its acceptance criterion changed.
- Write the report again from the template, with the new tested commit, and commit as in step 8.
