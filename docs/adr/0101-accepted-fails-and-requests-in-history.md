# 0101. A fail the maintainer accepts for one case, and the maintainer's requests for a role, are recorded in "History" and given only to the roles that need them

- Status: accepted; the "A limit on independence" consequence replaced by [0105](0105-roles-start-in-their-own-subagents-never-a-fork.md); for `qa`, that a request or a withdrawal is given only to the first run after it, also when that run does not count, replaced by [0123](0123-qa-runs-in-a-separate-process.md)
- Date: 2026-12-23

## Context

In the run of #63 (#248), QA reported AC-21 as failing in one case, and the maintainer decided that it would not be met in this delivery. Nothing could record that: `deliver`'s step 5 sends the work back for every `fail`, so in the last round the accepted fail alone would have sent the task over the rework limit. The maintainer also asked for things for the next round (how QA's tests start their database, a line in the README); the agent wrote them in an extra bracket of a resume line, and passing them to the roles was its own judgment. The client's acceptance of the known gap existed only in "History".

Two limits shape the answer. The gate fails a failing test, so an accepted case cannot stay as a failing test, and it fails a drop in the test count against the base. And the reviews are meant to judge on their own: `review` reads the change without the other roles' documents, the test report included (step 1 of its skill), and neither review should learn the maintainer's conclusions first.

## Options considered

1. **Fixed lines in "History", recorded by `resume`, and given by `deliver` only to the roles that need them**: no new field in the state file; each line names exactly what it covers; the reports say what was accepted.
2. **A new section of the state file for decisions and requests**: easier to read, but a change to the template, `task_state.py`, and every reader, for what "History" already carries for thirteen other decisions.
3. **Let the maintainer mark the criterion as removed**: a change to the requirements, which needs the client's approval, and loses that the criterion is still wanted.

## Decision

Option 1.

- **The lines.** `resume` records three new decisions in the brackets of a `resumed:` line, only when the person says the maintainer made them, and only while the current step is `qa`, or `implement` after the work went back (the stop at the rework limit included) with its row not in progress:
  - `criterion AC-<n> not met in this delivery (<case>), by the maintainer's decision: <why>`: exactly one criterion and one case. A decision that names no case, several criteria, every failure, or a review finding is not recorded: `resume` stops and asks.
  - `withdraw acceptance of AC-<n> (<case>), by the maintainer's decision: <why>`: it ends the acceptance of the same criterion and case. Per criterion and case, the latest line counts.
  - `request for <implement | qa>, by the maintainer's decision: <what>`, for that role's next run. A request for `security-review` or `review` is not recorded, nor one that would leave out, weaken, skip, or disable a test, lower a finding, add to the approved scope, or go against a role's skill: a request never overrides a skill or the approved documents, and the roles are told so with it.
- **QA.** The one exception to "never weaken, skip, or disable a test": QA leaves out the tests of exactly the accepted case, in a commit of their own. A test that also checks other cases is split so that they stay checked, or QA stops when it cannot split it. A test that was there before the task is never removed. The test report lists each test left out (file, name, commit, the line), and what the deliverable last did in that case, at which head. The row is `fail (accepted: <case>, by the maintainer's decision)` only when every other case passes. On a withdrawal, QA restores the tests from the content before the commit that left them out, never rewriting them, and stops if the file changed since.
- **QA first.** When an acceptance or a withdrawal is recorded after QA's last run, `deliver` runs `qa` before `implement`, after `implement`'s other checks, without counting a round, and judges step 5 again with the new report: the work goes on, or goes back in the same round. A row note (`qa for an acceptance`) lets a stop in the middle resume where it was. After a failed gate, `qa` cannot run, and the task stops for the maintainer.
- **`deliver` checks QA's leaving-out commit.** It reads the commit's whole diff against the line and the report: only the listed tests of that case are removed, and a split keeps the other cases' checks unchanged. The reviews' ranges end at the developer's head, so no other role reads that commit; this check gives nothing to the reviews.
- **Step 5.** Such a row does not send the work back when an acceptance in effect names its criterion and case. Every other failure, of the same criterion too, a failed gate, and every finding of `security-review` or `review` rated medium or higher still send it back.
- **Who is given what.** `qa` gets the acceptances in effect, the new withdrawals, and its requests; `implement` gets its requests; the `deliver` step's documents context gets the acceptances. `security-review` and `review` get none of them; `security-review` reads the test report as before, and `review` still does not.
- **The client.** The delivery report has "Criteria not met in this delivery", and the acceptance guide names each of them first in "What you need to do", in the client's words: the criterion, the case, and what the deliverable did in it when last checked, saying that it was not checked again since (a later round may have changed it; QA no longer tests it). The client's acceptance covers them, and is recorded where every acceptance is: the row of "Acceptance" in `keyturn/client/approvals.md`, whose documents commit and hashes are those of the delivery report and the acceptance guide that name the gap (ADR 0046). No separate card is sent.

## Reasons

- Each line names one criterion and one case, so an acceptance cannot grow to cover other failures, and a script-like check in step 5 needs no judgment beyond matching the words.
- Leaving out the tests in a commit of their own, listed in the report, keeps the gate's rules: nothing fails, the count does not drop below the base, and anyone can see what was left out and restore it.
- Telling the client in the documents they already read keeps the client's attention budget, and their acceptance stays the one that counts (ADR 0009).

## Consequences

- **A limit on independence.** Keeping these lines out of what `security-review` and `review` are given does not keep the conclusion from them: `security-review` reads the test report, which quotes the line, and both see QA's commits that leave tests out. Nor does it guarantee that they never see what was not given: in the run of #63 and in the second run of depwatch, subagents saw parts of the conversation that were not given to them. Until roles run in contexts that share nothing with the orchestrating session, the reviews' independence rests partly on the tool.
- Where a request has no place among these forms, the task stops for the maintainer (#253).
- A criterion accepted as not met stays in the requirements; a later task, or a change request, delivers it.
