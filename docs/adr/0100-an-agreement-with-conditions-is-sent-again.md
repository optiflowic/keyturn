# 0100. An agreement with conditions is written into the decision and sent to the client again

- Status: accepted
- Date: 2026-12-23

## Context

A decision under "Must agree" in the design summary is agreed only when the client writes `agreed` ([ADR 0074](0074-decisions-the-client-asked-to-be-consulted-on-need-agreement.md)). In the run of #63, the client answered one with conditions ("agreed, if the access key can reach only this table, and the README says so"). `design` had no rule for it: it neither counted as agreed nor as "not agreed with what the client wants changed", and `resume` would not go on, since no entry was `agreed` (#249).

A first version of this fix had the architect record the conditions and mark the decision agreed when every condition only adds something. The maintainer decided against it: whether a condition only adds is a judgment the client's words do not settle, and a wrong one records an agreement the client did not give ([ADR 0009](0009-no-answer-is-not-consent.md)).

## Options considered

1. **Always send it again**: the conditions are written into the decision and its ADR, as the client gave them, and the client is asked to agree to the decision as written. One more round with the client, but no judgment on their words.
2. **Mark it agreed when every condition only adds something, else send it again**: saves a round when the architect judges right; records an agreement the client did not give when it judges wrong.
3. **Ask the client to answer again with a plain yes or no**: the conditions would be lost, or come back as a change request.

## Decision

Option 1. Any answer under "Agreement" but a plain `agreed` (or that word in the summary's language) is not agreement. `design` writes each condition into the decision and its ADR (in English-only mode, the English the client confirmed with `localize`), applies it to the design and the threat model, sets "Agreement" back to `waiting`, and sends the summary again; it never judges whether a condition only adds something. `resume` goes on when no entry waits or is empty and one has such an answer, so that `design` does this; in English-only mode, an answer not in English counts only once the client has confirmed its English, and until then the task keeps waiting.

## Reasons

- Only the client can say that the decision as written is what they agreed to; one more round costs less than a wrong agreement.
- The conditions are kept in the client's words, so the second round is a check, not a new question.
- `resume` going on lets `design` do the work; holding it until the English is confirmed keeps an unconfirmed answer from changing the design (ADR 0013).

## Consequences

- An answer with conditions always costs the client a second look at the summary.
- A decision whose conditions conflict with the requirements is reworked as for any other "not agreed" answer; a change to a requirement goes to `spec`.
- On a machine without the client's confirmation under `.keyturn/i18n/inbound/` (it is not committed), `resume` keeps waiting and tells the person to have the English confirmed there.
