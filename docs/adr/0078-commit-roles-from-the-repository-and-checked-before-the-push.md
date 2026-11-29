# 0078. `deliver` names each commit's role from the repository alone, and `task_state.py check` refuses a document role after `conventions`

- Status: accepted
- Date: 2026-11-29
- Supersedes: [0029](0029-role-commits-passed-as-arguments.md) (only `deliver` naming the other roles' commits "from what it recorded during the run")

## Context

Found in the end-to-end rehearsal (delivery-3, #228). In the `merge` step, `deliver` has the `spec` skill send the documents for acceptance, on a run of its own, and `spec` commits `keyturn/client/approvals.md` alone. The stop's state commit listed that commit as `spec`, the skill that made it, and not as `merge`, as "The lines" in `skills/deliver/SKILL.md` says. The gate and the conditions in CI were right to refuse it: a line naming `spec`, `design`, or `conventions` after the `conventions` commit is never trusted ([ADR 0043](0043-gate-finds-a-task-s-range-in-ci.md), [ADR 0046](0046-acceptance-record-conditions-check-and-merge-script.md), [ADR 0057](0057-documents-redone-before-implement-vouched-by-the-maintainer.md)). But nothing found it before the push, so the task stopped only at the merge, waiting for the maintainer. In delivery-2 the same kind of commit had been listed as `merge`: the listing depended on how the agent read the rule ("the commits the step just made: that step" can be read as the skill that made it).

The same kind of gap was in how `deliver` lists its own state commits and the resume commit. [ADR 0029](0029-role-commits-passed-as-arguments.md) has `deliver` name the other roles' commits "from what it recorded during the run", and the skill listed the resume commit as `deliver` only "when `resume` made it in this session". After the context is summarized, or when `deliver` runs in a context of its own, the session cannot tell, while the state file's template says nothing in it may depend on the context of the session that wrote it ([Resuming Work](../design/resuming-work.md)). It fails safe (a stop to ask the maintainer), but it is the same dependence on memory.

What constrains the answer: the gate and the conditions in CI stay as they are (they already refuse the line); a task must be resumable from the repository alone; and a wrong line should stop the task where it is made, before it is pushed, not at the end of the task.

## Options considered

1. **Reword "The lines" only.** Cheapest, but the delivery-3 line came from a reading of the rule, and nothing would still check the line before CI does.
2. **Name every line from the repository, and have `task_state.py check` refuse a document role after `conventions`.** `deliver` runs the check before every state commit, so a wrong line stops the task there. A state commit is told from what it is: it changes only the state file, and its state file lists its parent as the last line of "Commits" (each of `deliver`'s state commits, and the resume commit, lists everything before it).
3. **Have the gate or the conditions accept `spec` for the sending commit.** Weakens a check that is right: a later line naming a document role could hide a change to the documents.

## Decision

Option 2. `deliver` decides each line under "Commits" from what the commit changes and from the state file at it, never from which skill made it or what the session remembers: in the `merge` step, a commit that changes only `keyturn/client/approvals.md` or only one decision card is `merge`'s, though the `spec` or `design` skill made it; every commit a role's run made in the step (the range from the head before it to the head after it) is that step's, whatever it changes, so a state-only commit a developer made stays the developer's; any other commit that changes only the state file and whose state file lists its parent as the last line (or says `None.` there, with the task's base as its parent) is a state commit, `deliver`'s, which covers the resume commit. `task_state.py check` refuses, when the `conventions` row is `done`, a line naming `spec`, `design`, or `conventions` after the line of that row's commit.

## Reasons

- The role follows from the repository, so the same task gives the same lines in any session, after a resume, a summarized context, or a context of its own.
- The check finds the delivery-3 line where it is made, and the task stops before anything is pushed, with the line to correct, instead of at the merge.
- A redo before `implement` sets the `conventions` row back, so its document commits are not refused, and once it is done again, the line of its new commit is the one compared.

## Consequences

- `skills/deliver/SKILL.md` ("The lines" and "Other roles' commits") names the lines from the repository; `skills/resume/scripts/task_state.py` has the new check, with tests.
- The check compares nothing when the `conventions` row's commit is not listed under "Commits"; the gate and the conditions in CI still check every line there.
- A commit outside a role's run that changes only the state file and lists its parent as the last line (for example, one made by hand between a stop and a resume) is taken as `deliver`'s, and the gate checks that it changes only what `deliver` may write. A deliberate forgery stays the known gap of the MVP that ADR 0029 names, closed by the sandbox.
