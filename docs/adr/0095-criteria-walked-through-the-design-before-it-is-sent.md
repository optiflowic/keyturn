# 0095. Every acceptance criterion is walked through the design before it is sent, and one that does not fit is settled first

- Status: accepted
- Date: 2026-12-20

## Context

In the run of #63, an approved criterion said that a person removed from the allow list sees "not allowed" on their next page load. The design deleted the person's sessions at the moment of removal, as the mitigation of two threats, so the next page load could only show the sign-in page. Both documents read well on their own. The design, the security review, and the review did not report it; QA's first round did (#247). By then the documents were fixed ([ADR 0031](0031-documents-fixed-once-implement-starts.md)), and the task stopped for the maintainer.

`design` checked that every route a criterion needs exists, not that the criterion's result can still be reached after the states the design goes through.

## Options considered

1. **Follow each criterion through the design's states and interface**, from its start to its result. It finds the conflict of #63. Its weak point is an author who writes "checked" without following anything.
2. **Go the other way: for everything that ends a state, see what the next answer is and which criteria it touches.** Short, and aimed at the cause of #63, but it misses conflicts that nothing ending a state causes.
3. **A role in another context reads the design before it is sent.** Independent, but one more run for every design, and one more loop in `deliver`.
4. **QA writes its test plan before the design is sent, or the states are written as a formal model.** The first moves a whole step; the second needs a tool, and is too much for the size of most projects.

## Decision

Options 1 and 2 together, done by `design` after the threat model and before the design summary, and written in `design.md`, in "Walk through the criteria".

- Every row names the route with its method and path (or the page or command), the answer's status and result, and the record the answer is decided from. A row with an empty cell, or that only says it was checked, does not pass `design`'s own check.
- A criterion that does not fit is settled before anything goes to the client. The design changes when the criterion can be read in one way only and no mitigation gets weaker.
- A criterion that can be read in more than one way, or that no design meets, is a question for `spec`, never for the architect to decide, and never a decision card. `spec` answers only with a reading that the approved text or the client's own answer settles, and quotes it. Otherwise it sends a new version that says it clearly, and the client approves it or chooses something else.
- When the same criterion still does not fit after `spec` answered, the task stops for the maintainer.
- `security-review` and `review` do not repeat the walk.

## Reasons

- The design is the last moment at which the design, and the requirements, can still change without a redo.
- The two directions miss different things, and share the same reading of the design. Rows that must name a route, a status, and a record cannot be filled in without following the criterion.
- The words of a criterion are what the client approved. An agent that picks one of two readings decides for the client ([ADR 0009](0009-no-answer-is-not-consent.md)).
- `security-review` and `review` run after `implement`, when the documents are fixed. What they would find there, QA finds as well, at the same cost.

## Consequences

- `templates/internal/design.md` and the worked example have the section. `design`, `deliver`, and `spec` follow it. QA reads only "How a criterion is read" of it, so that it tests the reading that was settled, after checking the words it quotes, and decides everything else from the requirements, as before.
- A design takes longer to write, and the client may be asked for one more approval, before the design instead of after a failed round.
- The walk is the architect's own reading, and no script checks it. What it misses, QA still finds.
- Decision cards wait while a question for `spec` is open, since its answer may change them.
- A design from before this decision gets the section the next time `design` changes it.
