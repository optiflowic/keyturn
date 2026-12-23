# 0102. The maintainer may have the design changed instead of the gate's workflow, as a decision of its own

- Status: accepted
- Date: 2026-12-24
- Supersedes: in [0092](0092-design-compared-with-the-gate-s-workflow.md), that the design never bends to fit the workflow (it does when the maintainer decides so)

## Context

Since [ADR 0092](0092-design-compared-with-the-gate-s-workflow.md), a task stops in the `design` step when the gate's workflow does not run what the design decided, with the change for the maintainer to make. The stop offers one way on: change the workflow.

The maintainer may rather change the design. For example, the design has the workflow provide a database for the tests, and the maintainer wants the tests to start it themselves. Nothing carried that decision to `design` (#263): `resume` had no decision to record for it, `deliver` gave `design` nothing but the maintainer's decision for one repository ([ADR 0094](0094-design-decides-the-repository-s-shape.md)), and on a resume without a change to the workflow, `design` compared again, found the same difference, and the task stopped in the same place.

Two questions came with it: whether this is the redo before `implement` ([ADR 0057](0057-documents-redone-before-implement-vouched-by-the-maintainer.md)) or a decision of its own, and what happens when the client has already agreed to a decision that changes.

## Options considered

1. **A decision of its own**, recorded by `resume` on its "History" line and given by `deliver` to `design`, like the decision for one repository (ADR 0094). The task is still in the `design` step, so nothing is set back and no vouch is needed: the documents are not fixed until `implement` starts ([ADR 0031](0031-documents-fixed-once-implement-starts.md)).
2. **The redo before `implement`** (ADR 0057). The redo sets back steps that are `done`, and needs a vouch in `KEYTURN_DOCUMENTS` once `conventions` is done again, because by then the document roles' commits are read from a fixed version of the state file. At this stop the `design` step is not done (or `deliver` set it back for the comparison before `conventions`), so there is nothing to set back, and the vouch would guard against nothing.
3. **Leave it**: the maintainer changes the workflow although they would rather not, or sets the task aside and starts it again with the wish in the request.

## Decision

Option 1.

- **The decision.** `resume` records `(design changed instead of the gate's workflow, by the maintainer's decision: <what, and why>)` on its "History" line, only when the task stopped in `design` waiting for the maintainer for the workflow's change (also when the stop came from the check before `conventions`), and only on the maintainer's word, in one line, as they gave it.
- **`deliver`** gives that line, word for word, to the next run of `design`, and to no other role; a newer line replaces an earlier one. `design` writes the outcome (`followed`, or `not followed` and why) on a line of "The gate's workflow" that names the decision's time, and commits it on every run with it; the decision is used once `design.md` has that line, and no other commit to `design.md` uses it up.md` after the line uses it up. What waits for the client then stops the task as in any `design` step; after that, the design is compared with the workflow again, and a difference that is left stops the task again with what is left.
- **`design`** changes the design as the decision says, and only as far as it says: it is the only case in which a choice changes because of the workflow. Each changed choice is a decision with its ADR (a new one that supersedes an accepted ADR), whose "Context" names the maintainer's decision. The decision never overrides the approved requirements, the threat model's mitigations, or keyturn's rules: when following it would break one of them, or what it asks is unclear, `design` changes no choice and records it as not followed, with why; `deliver` then stops again for the workflow, and tells the person why.
- **The client's earlier agreement.** A changed decision under "Must agree" goes back to waiting, and the design summary is sent again, also when the client agreed to the earlier one: the agreement was to that decision, not to the new one ("Changing the design" in `design`, [ADR 0076](0076-design-summary-status-says-what-the-client-saw.md)). A changed decision the client need not agree to reaches them in the summary sent for information again ([ADR 0077](0077-summary-sent-for-information-confirmed-before-conventions.md)).

## Reasons

- The decision for one repository is the same shape: a stop in `design` for the maintainer, a line in "History", and a rerun of `design` with it. Reusing it keeps `resume` and `deliver` simple.
- The architect still never bends the design to the workflow on its own: only the maintainer, who also decides what the workflow runs, can trade one for the other, and the design records why in an ADR.
- The client agrees to each decision as written, so a changed decision is theirs to agree to again, whoever asked for the change.

## Consequences

- `resume` has seventeen decisions; `deliver`'s "After the design" and `design`'s "The gate's workflow" say what each does with this one.
- The maintainer can use the decision to make the tests do something the workflow would otherwise have done, for example start a service. `design` checks it against the requirements and the threat model, and `conventions`, QA, and the gate check what is built from it, as for any other design; nothing here changes the workflow or what makes it a check.
- A decision that the client has to agree to again costs a round with the client.
- `docs/design/roles.md` ("Architect") says it.
