# Walking the criteria through the design

Part of the `design` skill: the first part of its step 6. Read it on every run that writes or changes the design. Steps, sections, rules, and inputs named here are those of `SKILL.md`, and paths are as `SKILL.md` gives them.

The requirements say what a person sees; the design says what is kept, changed, and deleted. The two can contradict each other while each reads well on its own: a criterion wants a person who lost their access to be told so, and a mitigation deletes the record that says who they are. So follow each criterion through the design, step by step, before anything is sent (ADR 0095 in keyturn's `docs/adr/`). Do it after the threat model: its mitigations delete, revoke, and block too.

Write the result in "Walk through the criteria" in `design.md`, in three parts.

## 1. Each criterion, from its start to its result

One row for each outcome a criterion names (a criterion that says what happens after signing in and after signing out has two), for every criterion that is not removed, except those with a row under "How the look's criteria are met". Follow it as it happens, with the records as each step leaves them, not as you mean the design to work. In every row:

- **Starts from**: the state before, with the records that make it so.
- **What is done**: each step as the route with its method and path (`DELETE /api/members/{id}`), the page with its path and the request it makes (`/tasks`, which calls `GET /api/tasks`), or the command with its arguments, exactly as "Structure" gives them, and what each step changes in the records. Opening or reloading a page is a step, and so is time passing.
- **Answer**: what the last step gets: the status and the result (for a command, the exit code and the output), and what the person sees. When the last step makes no request, `no request:` and what the page shows.
- **Decided from**: the record the answer is chosen by, with the value it has at that moment: the entity and field of "Data model", or where else the design keeps it (a cookie, the page's own state, a file). A record that is not there is a value too: `sessions`: no row with the cookie's token. `none: <why>` only when the answer is the same whatever the state.

A row does not pass when any cell is empty, when a cell says only that it was checked or is met ("ok", "checked", "as designed", "see above"), when the route, page, command, or record is not in "Structure" or where the design keeps its data, when the answer has no status or no result, or when the steps before it leave the record with another value than the row says, or delete a record the row reads.

## 2. What ends or takes away a state

One row for each thing the deliverable does, or lets happen with time, that deletes, ends, revokes, or replaces something a later answer depends on. Look for them in the routes that change something, in "Data model", and in every mitigation of the threat model: deleting (also what is deleted with it), signing out, losing a right or being removed by someone else, a changed password, an expiry, a limit or a block that starts or ends, a cleanup job, and a restart that loses what is only in memory. In every row: what ends it and where that comes from (R-n, T-n, or an ADR), what is left of the record, the next answer the person affected gets (route or page, status, and result), and the criteria it touches: each one that starts from, passes through, or ends in what was taken away, or `none: <why>`. A cell does not pass for the same reasons as above. Nothing ends anything: `None: <why>`, instead of the table.

Then look again at the row of each criterion named here. This part finds what the first one misses when a criterion was followed only along the path you had in mind.

## 3. What does not fit

A criterion does not fit when the answer in its row is not the one it names, when a row of part 2 takes away what it needs, or when two criteria need different answers from the same state. Finish both parts first, so that everything that does not fit is found at once. Then, for each:

1. **Something is only missing** (a route, a field, a page), or the design can be changed so that the criterion, read the only way its words allow, holds, with every mitigation as strong as before, every other criterion still met, and no accepted ADR broken (a new ADR may supersede one). Change the design, the ADRs, and the threat model, and walk again every row the change touches. Nothing is asked. For example, a person's sessions are marked as revoked instead of deleted: every request with one is still refused, and the answer can say why.
2. **The criterion can be read in more than one way**, and the design does not give what every reading asks for. Do not pick the reading, not even the one the design already meets: it is a question for `spec`. It counts only when the criterion's own words allow both readings, and a person in the situation the criterion describes would see something different under each. When you think that other words in the approved requirements settle it, say so in the question, with the place: `spec` answers that without asking the client.
3. **No design meets it** as item 1 asks, or only one whose cost or size does not fit the project. Never weaken a mitigation, and never leave the criterion for QA to find: it is a question for `spec`. Ask no decision card about the same point, also where step 5 would ask one for the threat: a card is for what is left when every criterion is met. So is a requirement the walk shows cannot be met, with or without a criterion (then `R-<n>` in place of `AC-<n>` below). A requirement that no criterion covers and that is only open in its details is not a question for `spec`: decide it, or ask on a card, as step 4 says.

**A question for `spec`** says, for someone who does not read code: the criterion (AC-n) and its requirement; for item 2, each reading and what the person would see under each, and which one the design meets or could meet; for item 3, why it cannot be met, and what could be met instead, word for word as a criterion, with what it costs. Ask all of them at once.

While any question waits, write it in full under "Open questions" in `design.md`, since a later session has only what is committed: `AC-<n>: <the question, in one line>: spec answers; nothing is sent to the client before that`, and below it everything the question says. Then do the other checks of step 6, commit the design, the ADRs, and the threat model, and stop before step 7: write and send no design summary and no card, and report the questions (step 8). The criterion's row keeps the answer the design gives now, followed by `does not fit: see "Open questions"`. Cards and decisions that are ready wait too, since the answer may change them: where a threat or an ADR links to a card that is not written yet, write `a decision card, written once spec has answered` in place of the link, and the link with the card. An earlier summary or card that is already committed stays as it is. On your own (without `deliver`), report them to whoever runs `spec`; when there are no approved requirements, ask the person who gave you what to build, and write their answer as the reading.

**When the answer comes**, in a later run:

- **A reading**, with the place in the approved requirements or the client's answer that settles it: open that place, and check that it says so. If it does, write it under "How a criterion is read", remove the open question, and design for it. If it does not, report that, and stop as above.
- **A new approved version**: follow "Changing the design", and remove the open question and any reading of a criterion the version changed.

Then walk again. When the same criterion still does not fit, report it, and say that `spec` was already asked.

## A card or an agreement that waits

Walk with the recommended option of each card, and with each decision as proposed. When you write a card (step 7), see for every other option that touches a criterion whether the criterion would still fit; when it would not, say in the option that it changes that requirement. When the client's answer differs from what you walked with, walk the rows it touches again before you commit the answer.
