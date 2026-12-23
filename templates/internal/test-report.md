<!--
Template: test report (internal). Filled in by QA, from requirements.md and the test results.

- Always written in English.
- QA writes tests from the requirements only, never from the implementation or the developer's notes.
- Every acceptance criterion that is not removed gets a row in "Results", even if it was not tested.
- Delete these comments, and every placeholder in <angle brackets>, when you fill in the template.
-->

# Test report: <task or issue>

- Specification: <requirements version <n> | none>
- Tested commit: <branch> at <commit>
- Date: <YYYY-MM-DD>

<!--
When QA ran without a specification, keep this note and delete the line above it that names a version.
Otherwise delete the note.
-->

> [!WARNING]
> No specification was available. These tests treat the current behavior as correct: they show what the deliverable does, not what it should do.

## Summary

<!-- About three lines: how many acceptance criteria pass, fail, were partly tested, or were not tested, and the most important failure. -->

<summary>

## Results

<!--
One row per acceptance criterion that is not removed.
- Result is pass, fail, fail (accepted: <case>, by the maintainer's decision) (several accepted cases of one criterion separated by `; `; only for a case a line in the state file's "History" accepts as not met, with every other case of the criterion passing; ADR 0101 in keyturn's `docs/adr/`), partly tested (tests ran and passed for only part of the expected result, or in only some of the browsers the requirements name), or not tested. A "partly tested" or "not tested" row is also listed under "Untested areas" with what was not tested and why.
- "Tests" says where the tests for the criterion are (files or test names). QA's tests are only in the folders listed under "QA's tests" in design.md.
Without a specification, use one row per observed behavior instead, with a short name in place of the AC-n ID.
-->

| Criterion | Covers | Result | Tests |
|---|---|---|---|
| AC-<n> | R-<n> | <pass \| fail \| fail (accepted: <case>, by the maintainer's decision) \| partly tested \| not tested> | `<test file or name>` |

## Checks

<!--
How each criterion was checked, for the client's test report, which the PM writes from this section at delivery (ADR 0070 in keyturn's `docs/adr/`).
One heading per criterion in this task's scope that has a test that ran (pass, fail, or partly tested), in order. A "not tested" criterion has no heading here.
- "Steps": what the tests do, numbered, as a person would do it, in plain words (for example, "Sign up as a second account, and open the copied link"). Never the test's code, its names, or its internal calls.
  When the tests check the criterion through more than one interface (the screens, and HTTP with a clock a design answer gives), say which steps go through which.
- "Observed": what the tests saw, in plain words: the text a page showed, or what the deliverable answered where no screen shows it (for example, "the server answered that the task was not found"). Only what the tests check; never what you expect.
- "Screenshots": the files in `keyturn/client/evidence/<task>/` that show the expected result, each with what it shows, or "none" (no screen shows it, or the criterion is not done on the screens).
For a look criterion, write "See Look." after its heading instead: "Look" has what was measured and judged, and its screenshots.
Without a specification, use one heading per observed behavior, with its short name.
-->

### AC-<n>: <short title>

- Steps: <1. what the test does as a person would; 2. ...>
- Observed: <what the tests saw>
- Screenshots: `ac-<n>-<what>.png`: <what it shows> | none

## Browsers

<!--
The browsers the criteria done on the screens and the look's criteria were checked in (ADR 0082 in keyturn's `docs/adr/`).
One row per browser, system, or device the requirements name as one that must work. "Ran" is the browser the E2E tool drove that stands for it, with its version and the system it ran on, and, when it is not the named browser itself, that it has the same engine and the named browser itself did not run (the client's test report says so too), or "left to the client: <why it was not run, such as a system QA does not run on>", or "not run: <why>" for one it can run that was not downloaded or did not start.
When the requirements name none, or none the tool can run, add a row with "none named" (or "none the tool can run") and the default one that ran, with the browser whose engine it has.
Every criterion of a row that did not run is "partly tested" ("fail" or "not tested" where that applies), never "pass", and is under "Untested areas".
Without screens, replace the line and the table with "None (no screens)."
-->

- E2E tool: <the tool and its version | none: <why>>

| Named in the requirements | Ran | Criteria |
|---|---|---|
| <browser, system, or device> | <browser, version, and system; same engine as <named browser>, which did not run \| left to the client: why \| not run: why> | <AC-n, ... \| every criterion done on the screens, and the look's> |

## Failures

<!-- One heading per failed criterion: what was done, what was expected, and what happened, and in which browser, when it was not all of them. Leave "None." when nothing failed. -->

### AC-<n>: <short title>

- Steps: <what the test does>
- Expected: <from the acceptance criterion>
- Actual: <what happened>

## Look

<!--
The look's criteria, checked end to end on the screens in a real browser, with the E2E tool the design lists (ADR 0069 in keyturn's `docs/adr/`): one row per acceptance criterion that the design's "How the look's criteria are met" has a row for, in this task's scope.
- "Widths" are the design's "Checked widths": the phone and desktop widths, and each breakpoint and one pixel below it.
- "Measured" is what the tests measured in each browser under "Browsers" and its result (said once when it was the same in all of them), the values from the design's row included (for example, "4 px between each label and its field: pass").
- "Judged from the screenshots" is what no measurement covers, and QA's judgment of it from the screenshots.
- "Screenshots" names the files in `keyturn/client/evidence/<task>/` that show the criterion, each with what it shows (for example, "`sign-in-360-focus.png`: the username field marked").
- A criterion that could not be checked (no browser, no checked widths, no E2E tool) has "not tested: <why>" in "Measured" and "Judged from the screenshots", and no screenshots; it is under "Untested areas" too.
The criterion's result is in "Results" too. Without screens, replace the table and the screenshots line with "None (no screens)."
-->

- Screenshots: `keyturn/client/evidence/<task>/`

| Criterion | Widths | Measured | Judged from the screenshots | Screenshots |
|---|---|---|---|---|
| AC-<n> | <360, 599, 600, 1280 px> | <what was measured: pass \| fail \| not tested: why> | <what was judged: pass \| fail \| not tested: why> | `<page>-<width>.png`: <what it shows>, ... |

## Untested areas

<!--
Everything that was not tested, and why: criteria that cannot be tested automatically (these go to the client's acceptance guide or the security review),
missing test environments, and behavior outside the acceptance criteria.
When part of a criterion was not tested because the design leaves open how a test reaches the deliverable (how a test finds a part of it, or controls time or data),
add a line under the item that starts with "Question for the design:" and says, in your own words, what the design leaves open, never how the code is built.
With `deliver`, the architect answers it before the next round (ADR 0060 in keyturn's `docs/adr/`).
Leave "None." only when every criterion was tested.
-->

- <what was not tested>: <why>
  - Question for the design: <what the design leaves open that a test needs, only when the design leaves it open; otherwise delete this line>

## Left out by the maintainer's decision

<!--
Each test QA left out for a case that a line in the state file's "History" accepts as not met (ADR 0101 in keyturn's `docs/adr/`), or "None."
- One item per test (or part of a split test): its file and test name, the commit that left it out, and the acceptance line word for word.
- When a test was split, also name the test that now checks the criterion's other cases.
- For each case, what the deliverable did in it when the test last ran, from "Failures" of the report before the leaving-out, or that no earlier report has it.
-->

- `<test file>`: `<test name>`, left out in `<commit>` for: `criterion AC-<n> not met in this delivery (<case>), by the maintainer's decision: <why>`. Last observed in that case, at `<the developer's head that run tested>`, not checked since: <what the deliverable did>

## Working tree after the run

<!--
What `git status --porcelain` showed after the deliverable ran as "How to run" says and every test ran: every path a step of "How to run" left (a built program) or the deliverable wrote, not QA's own work (tests in QA's folders, this report, the screenshots) or what the test tools write (ADR 0081 in keyturn's `docs/adr/`).
"Clean." when it showed nothing else. Otherwise one line per path the run left, with the step of "How to run" that was running when it appeared:
the client would leave the same file when trying the deliverable, so, with `deliver`, the work goes back to the developer.
-->

- <path>: <the step of "How to run">

## Test counts

<!-- Used by the gate to detect dropped tests or coverage (phase 4). Leave a value as "not measured" if the stack cannot measure it. -->

- Tests: <number, then by runner in parentheses if more than one>
- Skipped or disabled tests: <number, and which>
- Coverage: <percentage | not measured>
