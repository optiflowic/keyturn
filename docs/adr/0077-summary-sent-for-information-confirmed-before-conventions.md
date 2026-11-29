# 0077. A design summary sent for information is confirmed as delivered to the client before `conventions`

- Status: accepted
- Date: 2026-11-29

## Context

Found in the end-to-end rehearsal of a look change (delivery-3). `design` changed the design summary for requirements version 3 (a new decision on the styling method, and a new test tool), with nothing under "Must agree" waiting and no card. `deliver` recorded the step as done and went straight on to `conventions` and `implement`. The person running `deliver` was never asked to send the summary, so the client learned nothing about how their screens would be styled, although the summary answered the recommendation they had asked for on a decision card.

`skills/design/SKILL.md` step 7 says that such a summary is sent for information only, but `skills/deliver/SKILL.md` stopped after `design` only when something waits for the client. Delivering documents to the client is the maintainer's part: keyturn has no channel of its own to the client until the client portal (phase 8).

What constrains the answer:

- The client gives no answer to a summary sent for information, so the task must not wait for one ([ADR 0031](0031-documents-fixed-once-implement-starts.md): the client may still object, which goes through "Changing the design" before `implement`).
- What a later session or `resume` needs must be in the repository ([ADR 0011](0011-task-state-file.md)).
- `task_state.py check` accepts `Stopped because: waiting for the maintainer` only with `Can continue: when the maintainer decides: <what>`; a new reason or form would change the script and `resume`.

## Options considered

1. **Only tell the person, and go on.** Nothing is recorded, and a session that ends loses it, as in the rehearsal.
2. **Always stop**, and go on through `resume` once the maintainer says it was sent. Recorded, but a person who sends it at once still needs a resume each time.
3. **Ask, and stop only when there is no answer.** `deliver` asks the person to send it; when they say in the same session that it reached the client, it is recorded and the task goes on; otherwise the task stops, waiting for the maintainer, and `resume` records it later.

## Decision

Option 3.

- After `design`, when its report says the design summary changed and its status is `not yet sent (for information)` ([ADR 0076](0076-design-summary-status-says-what-the-client-saw.md)), `deliver` does not go on to `conventions`. It tells the person to send the summary (in English-only mode, its translation) to the client, with what changed in it, from `design`'s report.
- **In the same session**: when the person says it reached the client, `deliver` has `design` set the status to `sent for information on <date>` (its step 9), writes `summary sent for information <time>, by the maintainer` in the `design` row's "Notes", the way "History" names who decided, and records the step as done.
- **Otherwise** the task stops in `design`, with the row `in progress`: `Stopped because: waiting for the maintainer`, `Can continue: when the maintainer decides: the design summary of requirements version <v> reached the client (sent for information)`. Nothing is added to "Open questions": the client is asked nothing.
- **On a resume**: the maintainer's word that it reached the client is recorded on the resume's History line, ` (design summary of requirements version <v> sent to the client, by the maintainer's decision)`. `deliver` reruns `design`, which leaves an unchanged summary as it is, then has it set the status as above, with the History line's time. The word counts only when the summary at the head is the same as at the commit the resume started from, the version the maintainer decided on (a rewrite committed by an interrupted run counts as a change), and only from a resume after the latest stop in `design` waiting for the maintainer, so a later stop (for example, for usage) does not lose it, and a summary rewritten after it is asked about again.
- **Going on without sending it.** The maintainer may decide that the task goes on although the summary was not sent (for example, the client cannot be reached, or was told another way). `resume` records it on the History line, ` (design summary of requirements version <v> not sent, by the maintainer's decision: <why>)`, under the same conditions as the word that it was sent. The summary's status stays `not yet sent (for information)`, the `design` row's "Notes" say `summary not sent, by the maintainer's decision`, and the step is done, with the commit of its outputs it already had (the rerun commits nothing). The delivery report then says in its "Summary" the summary's last state, with a link to it: that it was not sent before the work went on, and why, while its status still says so; or, when a later version was sent or agreed after all, that date. So the client learns it at the latest when they decide on the delivery, and is never told it was not sent when it was.
- A rerun of `design` that leaves the summary unchanged, with its status already `sent for information on <date>` or `agreed`, needs no new confirmation.

## Reasons

- The person who delivers documents to the client is asked at the point where it matters, and the record survives the session either way.
- A person who sends it at once loses no time; a session that ends before they do leaves a stop that `resume` explains.
- The stop uses the reason and the form of `Can continue` that `task_state.py check` and `resume` already accept, so no script changes.

## Consequences

- `skills/deliver/SKILL.md` ("design", "After it", and the delivery report's "Summary"), `skills/design/SKILL.md` (step 7, its report, and step 9), and `skills/resume/SKILL.md` (the maintainer's decisions, and the History line) say it.
- A summary that was never sent is not hidden: the status keeps saying so, and the delivery report tells the client.
- `docs/design/resuming-work.md` says it.
- When the client portal exists (phase 8), it may record the delivery itself; this decision then needs revisiting.
