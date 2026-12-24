# 0103. A reply to a design summary sent for information that asks for anything is taken up as a change request

- Status: accepted
- Date: 2026-12-24
- Relates to: [0013](0013-confirming-translations-into-english.md), [0031](0031-documents-fixed-once-implement-starts.md), [0077](0077-summary-sent-for-information-confirmed-before-conventions.md), [0100](0100-an-agreement-with-conditions-is-sent-again.md)

## Context

A design summary with nothing under "Must agree" is sent to the client for information ([ADR 0077](0077-summary-sent-for-information-confirmed-before-conventions.md)). The client is asked nothing, but may reply, for example "fine, but the README must say that the tests need Docker". `design` recorded only the date the summary reached the client, "and nothing else", and neither `deliver` nor `resume` had a place for the reply: the client's words were dropped without a trace, and the client believed they were accepted (#281).

[ADR 0100](0100-an-agreement-with-conditions-is-sent-again.md) settled the same question for decisions the client must agree to: any answer but a plain agreement is not agreement, and no role judges whether a condition only adds something. The open questions here were how to tell an acknowledgement from a request without judging the client's words, and where the reply is recorded until `spec` takes it up.

## Options considered

1. **Any reply but a plain acknowledgement is a change request for `spec`**, passed on in the session, or recorded by `resume` on its "History" line. `spec` already takes "an answer that asks for changes" ("Changing requirements"), with the back-translation in English-only mode, and the task already waits for a new version's approval in the `design` step.
2. **`design` takes the reply up** as an answer that changes a decision. A reply may ask for something the requirements do not have (the README example), which `design` cannot add, and it would have to judge which replies are its own.
3. **Leave it to the maintainer** to turn the reply into a new request. The client's words would still be lost when the maintainer forgets, and the task would go on as if nothing was said.

## Decision

Option 1.

- **What counts.** A reply that only says the client received the summary or agrees, with no condition, change, question, or addition, is an acknowledgement, and changes nothing. Any other reply, and one the agent is unsure about, is a change request. Nobody judges whether it changes anything.
- **In the session.** When the person passes a reply on while `deliver` handles the summary, `deliver` runs `spec` with the client's words first, so that they are in the branch in the new version before anything else is recorded, then has `design` record the summary as sent for information when it is not yet (a reply means it reached the client). The task waits for the new version's approval in the `design` step, as for any change. A reply other than an acknowledgement passed on once the step is done stops the task, so that `resume` records it; in English-only mode, the stop leaves out words not in English, which `resume` has confirmed first.
- **Later.** `resume` records ` (client's reply to the design summary of requirements version <v>: <their words>)`, only while the current step is `design` and `implement` has not started, in English. In English-only mode, a reply not in English is recorded only once the client has confirmed its English by the back-translation ([ADR 0013](0013-confirming-translations-into-english.md)): `resume` has `localize` write it into English and stops, recording nothing, until the person says that the client confirmed it. There is no exception to ADR 0013 (the maintainer's decision): the state file never holds a translation the client has not confirmed. `deliver` takes it up as above, until a commit changes the requirements or a stop says that it asks for none. When the current step is later, before `implement`, a reply other than an acknowledgement is the maintainer's redo of `spec` ([ADR 0057](0057-documents-redone-before-implement-vouched-by-the-maintainer.md)), whose line names it as the client's reply, so that `deliver` gives the words to `spec` as the client's change; once `implement` has started, it is a request for a later task ([ADR 0031](0031-documents-fixed-once-implement-starts.md)).
- **English-only mode.** Words passed on in the session are confirmed by `spec`, by back-translation, before it uses them, as for any change to requirements the client has seen; words on a "History" line were confirmed before `resume` recorded them, so `spec` takes them as they are.
- **No change to the requirements.** When `spec` finds that the reply asks for none (for example, it is only about a choice in the design), it sends no version, and the task stops in `design` for the maintainer (also on the redo of `spec`) with the reply in `Can continue`, and the maintainer looks at it. They may decide that `design` takes it as an answer that changes a decision, a decision of its own that `resume` records in a fixed form with the words as the stop gives them (the maintainer's decision). `design` then reworks the decisions the reply is about, as it does for an agreement with conditions ([ADR 0100](0100-an-agreement-with-conditions-is-sent-again.md)): it writes what the client asked into each, moves it under "Must agree", and sends it again, so that the client agrees to the decision as written. A reply about no decision of the summary stops the task again, and the maintainer tells the client. Otherwise the maintainer tells the client that nothing changes, and the task resumes with no decision.

## Reasons

- It follows ADR 0100: the client's words are never weighed by an agent; what is not plainly an acknowledgement goes to the role that asks the client.
- It reuses what exists: `spec`'s "Changing requirements", the wait for a new version in the `design` step, and the redo before `implement`.
- The words reach the branch either in the new requirements version or on a "History" line, so a later session does not lose them.

## Consequences

- `resume` has two more decisions (the reply, and the reply given to `design`); `deliver`'s "The summary sent for information", `spec`'s "Changing requirements", and `design`'s step 9 (items 5 and 7) name it.
- A reply that is only thanks with a remark costs a round with `spec` and the client. It is accepted: the client sees their words taken up.
- A reply passed on only in a session that stops before `spec` commits it is lost, as any word given only in a session; the person passes it on again when they resume.
- A reply that reaches the maintainer after `implement` has started is not lost, but waits for a later task; the maintainer tells the client.
