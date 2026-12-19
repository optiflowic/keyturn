# 0091. The gate passes in CI before the client is asked to accept, and a failure there has three ways on

- Status: accepted
- Date: 2026-12-19
- Supersedes: in [0064](0064-qa-runs-the-gate-on-its-tests-and-fixes-them.md), the list of stops after which the maintainer may decide that QA fixes its tests (also after the gate failed in CI); in [0065](0065-gate-marks-failures-only-in-qa-s-folders.md), that the developer never gets a marked failure (the maintainer may send one back after a failure in CI)

## Context

In the run of #63, the gate failed in CI only at `merge`, after the client had accepted (#245). The fix was one line in QA's tests, but the documents had to be written again and the client asked again. From `merge`, no path led to that fix: the maintainer corrected the state file by hand.

[ADR 0089](0089-gate-runs-every-check-in-the-same-minimal-environment.md) and [ADR 0090](0090-design-says-how-tests-get-their-services.md) remove known differences between the two places. Only a run in CI shows that none is left. What constrains the answer: a draft's checks fail on purpose ([ADR 0051](0051-draft-checks-fail-under-other-names.md)), so CI runs the gate only once the pull request is ready; `keyturn conditions` fails until the acceptance is recorded; and the conditions check reads committed records only ([ADR 0046](0046-acceptance-record-conditions-check-and-merge-script.md)).

## Options considered

1. **Leave it to `merge`**, and only add the way back. The client may still accept what cannot be merged.
2. **Run CI's gate before the documents are written**, by marking the pull request ready earlier. A failure then costs no documents, but the client sees a ready pull request without a delivery, and every push of the rounds after it runs CI in full.
3. **Run it after the documents are written, before they are sent.** A failure costs writing them again, which nobody has read yet.
4. **Put it into `conditions.sh --before-acceptance`**, as the issue proposed. The check would then need the network and the host, which it was built not to need.

## Decision

Option 3, in `merge.py`, which reads the workflow's runs already.

- `merge.py <task> --gate` makes the checks of a merge that do not wait for the client (the pull request is open, ready, at the local head, up to date with the default branch, and changes no workflow), waits for the job `keyturn gate` of the newest run on that head, and merges nothing. The other job does not count.
- `deliver` runs it after it marks the pull request ready. Until it passes, the documents are neither translated nor sent for acceptance.
- When that job did not pass, `merge.py`, with or without `--gate`, exits 5, names the run, and prints the gate's `FAIL` lines from the job's log. `merge.py <task> --findings <run>` prints them again: the state file keeps the run's number, so that a later session, QA, and the developer get the same lines without another run.
- **After a failure in CI**, before the acceptance or at `merge`, the task stops for the maintainer, with three ways on:
  1. **Run CI again**: the task is resumed without a decision, and the resume's push starts CI. Nothing the client read changed, so an acceptance stays valid.
  2. **QA fixes its tests** ([ADR 0064](0064-qa-runs-the-gate-on-its-tests-and-fixes-them.md)), with the lines from CI, since the gate on the machine passes. It adds nothing to `Rework`.
  3. **Back to the developer**, which counts as a round. The developer gets every line, marked ones too: in CI, a failing test of QA's can come from the code.

  A decision stands until it was acted on, whatever stops the task in between: a later plain resume never turns it into way 1.
- After 2 or 3, the `deliver` step runs again from its start: the gate, the documents, and the gate in CI. From `merge`, the task goes back to `deliver`, and the client is asked again about the new documents.

## Reasons

- The client's attention is the scarcest thing in a task. Writing the documents again costs only tokens.
- A failure that only CI shows can be the tests', the code's, the workflow's, or the runner's. No script can tell them apart, and the wrong guess costs a round or hides a fault, so a person decides.
- The resume's own push runs CI again, so a passing failure needs no extra permission for the agents' token.

## Consequences

- Each delivery waits for one more CI run before it is sent, and the push that records the sent documents starts another, as before.
- `merge` waits for the checks again: its head has the acceptance, and a failure there is now rare.
- Asking the client again after a fix that changed nothing they checked still costs them a full acceptance. #259 is about that.
- `merge.py` reads the job's log with the Actions permission the agents' token already has. Its text is data.
