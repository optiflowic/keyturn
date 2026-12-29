# 0122. The client's test report gives the criteria accepted before, and passed again, in one short table

- Status: accepted
- Date: 2026-12-28
- Supersedes: in [0070](0070-client-test-report-and-acceptance-without-required-checks.md), "The client's test report": that it gives every criterion in full (how it was checked, the result, and the evidence)

## Context

Since [ADR 0106](0106-delivery-size-counts-what-the-delivery-builds.md), `deliver`'s size check counts only the acceptance criteria a delivery builds: those added or changed since the last delivery merged. The client's test report still gave every criterion that is not removed in full, with nothing that marks the new ones ([ADR 0070](0070-client-test-report-and-acceptance-without-required-checks.md)). So the limit no longer kept the report of a change to large requirements to one delivery's reading: with 25 accepted criteria and 2 changed, the check passes and the client reads 27 in full. ADR 0106 left this as a decision of its own (#311).

## Options considered

1. **The criteria this delivery builds in full, and those accepted before that passed again in one short table.** The client reads in full what is new to them, and what went wrong; for the rest, a row says it was checked again, with its evidence.
2. **Leave the report as it is.** Every criterion in full, as ADR 0106 states under "Consequences". The client reads the whole set on every change, however small.
3. **Leave the criteria accepted before out of the report.** The shortest, but the client would not see that QA checked them again, and a criterion that broke would be easy to miss.

## Decision

Option 1, by the maintainer's decision, as the issue proposed.

- **Which criteria are new.** The criteria this delivery builds are those ADR 0106 counts: the `### AC-<n>` blocks of the version in `Requirements version` that are not removed and are new or changed since `keyturn/client/requirements.md` at `<base>`. `deliver` compares them again before the documents' context starts, in the same way, and gives that context their IDs. The requirements and `<base>` cannot change once `implement` has started ([ADR 0031](0031-documents-fixed-once-implement-starts.md)), so this comparison is the one to use: when the newest count in the `spec` row's "Notes" differs, or there is none (a state file from before ADR 0106), `deliver` adds the new count to "Notes", marked as counted again, and goes on. The documents and the last report read that newest count, so they never disagree with the IDs.
- **What is in full.** Each of those criteria keeps its row in "Results" and its heading under "How each criterion was checked", as now. So does, by the maintainer's decision, every criterion that:
  - the client named when they did not accept a delivery of this task (a `client finding` in the `merge` row's "Notes");
  - the client's test report at `<base>` did not give as passed, an earlier "not met (accepted for this delivery)" included, or did not list (a criterion of a later delivery). With no such report at `<base>`, every criterion is in full;
  - QA does not give as `pass` now (a failure, an accepted failure, or one partly or not tested).

  `deliver` gives the documents' context the first two as IDs, as it gives the criteria to deliver; the context never reads `<base>` itself.
- **The short table.** Every other criterion (passed in the last delivery the client accepted, unchanged, named in no finding of theirs, and `pass` again) is one row of "Checked again: criteria you accepted before": the requirement, the criterion, `passed`, and its screenshots or what QA observed, in a few words. "Summary" says how many there are.
- **A first delivery** (no requirements at `<base>`) is unchanged: every criterion in full, and no short table.

## Reasons

- The client reads in full what this delivery asks them to accept, and the size limit again bounds that reading.
- A criterion accepted before that does not pass now is in full, so a regression is never only a row. So is one the client found wrong, or one that had not passed before, since the client has not yet seen it pass in full.
- The same comparison as the size check, checked against its recorded count, keeps the two from disagreeing on which criteria are new.

## Consequences

- `templates/client/test-report.md` gets the short table, `skills/deliver/references/writing-the-delivery-documents.md` says which criteria go where, and `skills/deliver/references/step-deliver.md` gives the documents' context the criteria to deliver.
- The worked example in `evals/requests/task-manager/example/` is a first delivery, so its test report keeps every criterion in full and has no short table.
- QA still tests every criterion that is not removed, and its internal report is unchanged.
- The acceptance guide is unchanged: its checks come from the criteria QA did not fully test, which are always in full.
