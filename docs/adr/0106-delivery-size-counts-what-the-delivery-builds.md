# 0106. The size of a delivery counts the criteria it builds: on a change to accepted requirements, those added or changed since the last delivery merged

- Status: accepted
- Date: 2026-12-24
- Replaces part of: [0070](0070-client-test-report-and-acceptance-without-required-checks.md) (which criteria "The size of a delivery" counts)

## Context

[ADR 0070](0070-client-test-report-and-acceptance-without-required-checks.md) limits a delivery to about ten acceptance criteria, and `deliver` checks it before `design`, counting every criterion of the approved version that is not removed. A change request to requirements already delivered and accepted keeps the earlier criteria in the same file, so in the second end-to-end run a change of one or two criteria to a set of more than ten stopped in `design` as "more than about ten for one delivery", and the maintainer had to decide "one delivery" every time (#288). The limit is there so that the client does not read a test report bigger than one delivery should have; the criteria accepted before are not what this delivery builds.

What constrains the answer: the count must be mechanical, from committed files, with no agent judging which criteria matter; the earlier version must be the one the client accepted, not merely one that was approved; and it must still be readable after the task branch is squash-merged and deleted.

## Options considered

1. **Count the criteria added or changed since the requirements at the task's base**: a task is merged into the default branch only once the client accepts it, so `keyturn/client/requirements.md` at `<base>`, where the task branch left the default branch, is the version of the last accepted delivery. A criterion counts when that version has none with its ID, has it removed, or has a different text.
2. **Count against the documents commit of the newest `accepted` row in `approvals.md`**: names the accepted delivery exactly, but that commit is on the task branch, which is squash-merged and may be deleted, so it often cannot be read later.
3. **Count those changed since the previous approved version**: simpler to find, but a version approved and never delivered (a task closed before its acceptance) would hide its criteria from the count.
4. **Keep counting every criterion, and let the maintainer decide each time**: what happens now.

## Decision

Option 1. The issue proposed option 2; the first review found that its commit does not survive the squash merge. `deliver` counts the criteria of the version in `Requirements version` that are not removed and are new or changed since `keyturn/client/requirements.md` at `<base>`. A criterion is an `### AC-<n>` heading with its lines up to the next heading, compared with trailing spaces left out, so a retitle counts, and renumbered IDs count as new. A changed requirement with unchanged criteria adds nothing. With no file at `<base>` (a first delivery), every criterion that is not removed counts, as before. The stop names both counts: `requirements version <v> has <n> acceptance criteria to deliver (<m> in all), more than about ten for one delivery`. The count is written in the `spec` row's "Notes" on every run, and the delivery documents and the report to the maintainer read it from there.

## Reasons

- It counts what this delivery builds and QA checks for the first time; the accepted criteria were judged in their own delivery.
- The default branch holds only accepted deliveries (the merge waits for the acceptance, ADR 0046), and `<base>` is always readable: the task branch starts from it.
- A text comparison per ID is mechanical; a changed word counts, so nothing is left out by judgment.

## Consequences

- `deliver`'s `design` step, its delivery documents and its last report, `resume`'s decision for one delivery, and `docs/design/documents.md` change.
- A criterion whose text changed only in wording still counts, so a large rewrite of accepted criteria still stops for the maintainer.
- QA still tests every criterion that is not removed, and the client's test report still has every one ([ADR 0070](0070-client-test-report-and-acceptance-without-required-checks.md)), with nothing that marks the new ones. So the limit no longer keeps the test report of a change to large requirements to one delivery's reading: with 25 accepted criteria and 2 changed, the check passes and the client reads 27. Shortening the report for the accepted criteria (for example, one table of those checked again) would be a decision of its own.
- The count trusts the default branch to hold only accepted deliveries. A commit that reached it around the scripts (on a plan without branch protection, [ADR 0048](0048-default-branch-guarded-in-three-layers.md) detects it but does not prevent it) would make the count leave out criteria the client never accepted.
- Criteria another task merges after this task starts are not in this task's requirements, so they are not counted: `deliver` never merges the default branch into a task branch, and stops for the maintainer when the branch has a merge ([ADR 0031](0031-documents-fixed-once-implement-starts.md)), so `<base>` does not move during the task.
- The count is made once, in the `design` step, and written in the `spec` row's "Notes"; the delivery documents and the last report read it from there.
