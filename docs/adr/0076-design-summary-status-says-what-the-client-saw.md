# 0076. The design summary's status says what the client saw, and a rewrite never keeps `agreed`

- Status: accepted
- Date: 2026-11-29

## Context

Found in the end-to-end rehearsal of a look change (delivery-3). The design summary of the earlier delivery said `Status: agreed` and "Based on requirements version 2". For requirements version 3, `design` rewrote it: a new "Summary", a new decision, and a new test tool. `Status: agreed` stayed, so the document read as if the client had agreed to a summary they had never seen.

The template had three statuses: `draft`, `waiting for agreement`, and `agreed`. `skills/design/SKILL.md` set `agreed` in two cases: when the client agreed to every decision under "Must agree", and when nothing needed agreement. "Changing the design" set back only the "Agreement" of a changed decision that needs agreement. So `agreed` meant two things, and nothing said what a rewritten summary's status is.

What constrains the answer:

- The status must not say something that has not happened: not that the client agreed, and not that the summary was sent.
- A summary with nothing to agree to still reaches the client, for information (step 7 of the `design` skill), and [ADR 0077](0077-summary-sent-for-information-confirmed-before-conventions.md) records when it did.
- Decisions the client agreed to keep their agreement while they do not change ([ADR 0031](0031-documents-fixed-once-implement-starts.md) keeps the documents as agreed).

## Options considered

1. **Keep three statuses, and set a rewrite back to `waiting for agreement`.** Small, but wrong when nothing waits: the client is told to agree to nothing.
2. **Add `sent for information`, set by `design` when it rewrites the summary.** Says it was sent when nobody has sent it yet, the same kind of error as before.
3. **Five statuses, each set when what it says has happened**: `draft`, `waiting for agreement`, `not yet sent (for information)`, `sent for information on <YYYY-MM-DD>`, and `agreed`.

## Decision

Option 3.

| Status | When it is set | By |
|---|---|---|
| `draft` | while it is written | `design` |
| `waiting for agreement` | anything under "Must agree", or a decision card, waits for the client | `design`, step 7 and "Changing the design" |
| `not yet sent (for information)` | written or rewritten, with nothing waiting for agreement and no card, before anyone has said that it reached the client | `design`, step 7 and "Changing the design" |
| `sent for information on <YYYY-MM-DD>` | the person who sends it said it reached the client (ADR 0077), or the last card is answered, nothing is under "Must agree", and the answers left the summary as it was sent with the cards: the client had it, so the date is the answer's | `design`, step 9 |
| `agreed` | the client's answer is recorded, no card waits, every decision under "Must agree" is agreed, and the answers changed nothing in the summary but the recorded answers: the version the client saw. When an answer changed the summary otherwise (for example, "Summary" after an answer on who maintains the deliverable), the status is `not yet sent (for information)`, and decisions that did not change keep "Agreement: agreed" | `design`, step 9 only |

When the last card is answered, nothing is under "Must agree", and the answers changed the summary, the status is `not yet sent (for information)`: the client has not seen the new content, and ADR 0077 asks for it to be sent.

- Writing or rewriting the summary (a new requirements version, a rerun that changes it, or an answer that changes a decision) never keeps `agreed` or `sent for information on <date>`: the status goes to `waiting for agreement` or `not yet sent (for information)`.
- A rerun that changes nothing in the summary leaves its status as it is.
- A decision the client agreed to in an earlier version, which did not change, keeps "Agreement: agreed".

## Reasons

- Each status says only what has happened, so a client, a later session, or `resume` reading it is never told that the client saw or agreed to something they did not.
- `agreed` comes only from the client's answer, so it has one meaning again.
- Splitting "not yet sent" from "sent on <date>" gives ADR 0077 a record in the document itself, next to the state file's.

## Consequences

- `templates/client/design-summary.md` lists the five statuses. A summary written before this decision may still say `agreed` with nothing under "Must agree"; it is set back the next time `design` rewrites it.
- `skills/design/SKILL.md` sets the status in step 7, "Changing the design", and step 9, and reports whether the summary changed.
- `resume`'s check that the client agreed (`Status: agreed`) is unchanged.
