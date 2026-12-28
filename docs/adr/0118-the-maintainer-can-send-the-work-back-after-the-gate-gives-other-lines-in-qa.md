# 0118. The maintainer can send the work back after the gate gives other lines in `qa`

- Status: accepted
- Date: 2026-12-28

## Context

When the `implement` step's gate failed only in QA's folders (ADR 0065), `qa` gets those lines. When they are not from the same run of `deliver`, the `qa` step runs the gate again on the developer's head. If the gate now gives other lines (a failure that is not only in QA's folders), or cannot run, the step stops for the maintainer, with `gate after implement: other lines` or `gate after implement: cannot run` in the `qa` row's "Notes".

`resume` had no decision that led out of the first stop. A plain resume ran the gate again and stopped again, since the developer's head had not changed. The only way on was to edit the state file by hand. The second review of #307 found it (#310).

## Options considered

1. **A decision that sends the work back to `implement`, counted in `Rework`**: the maintainer looks at the other lines and decides that they are the developer's to fix. `deliver` runs the gate again, and sends the work back with its unmarked `FAIL` lines as findings, as any failing gate does. The round counts toward `Rework` and its limit, like every other round.
2. **The same decision, not counted in `Rework`**: the lines did not come from the client's checks or the reviews, so the round could be free. But a round is a round: the developer writes code again, and the limit exists to bound that (ADR 0030). A round that does not count could repeat without bound, by the maintainer's decision each time.
3. **No decision; the maintainer edits the state file**: it keeps `resume` smaller, but the edit is outside every check, and the History would not say why the work went back.

## Decision

Option 1. `resume` records ` (back to implement, by the maintainer's decision: <why>)` only for a stop in `qa` with `gate after implement: other lines`. On the next run, `deliver`'s `qa` step runs the gate again on the developer's head. If it still fails on unmarked lines, the step sends the work back (step 5), and the round counts toward `Rework` and its limit; at the limit, the task stops there, as it does for any round. If the gate now passes, or fails only in QA's folders, the stop no longer holds, and `qa` runs.

When the gate cannot run on that rerun, the task stops as for `cannot run`, and the decision ends: the gate's lines after the cause is put right are new, so the maintainer decides on them again. A decision acts once: after the state commit that sends the work back, it triggers nothing in a later round.

The decision is the only one of its resume, by the maintainer's decision. `resume` records nothing when another decision (an acceptance of a criterion, its withdrawal, or a request, ADR 0101) comes with it, and asks for each one in a resume of its own. Otherwise an acceptance recorded with it while the current step is `qa` would apply only in the next round's `implement`, which may stop again.

For `gate after implement: cannot run`, there is no such decision. The maintainer puts the cause right (for example, installs a tool), and a plain resume runs the gate again.

## Reasons

- The gate's lines on the developer's head are the developer's to fix, whichever step ran the gate. Sending them back the way a failing gate already does reuses step 5, so the round is recorded and limited in the same way.
- Running the gate again before sending the work back means the decision acts on what the gate gives now, not on the stop's text. After an interruption, or a usage stop, the decision is still in "History" after the newest stop other than a usage stop, and the stop's note stays on the `qa` row until the state commit that sends the work back replaces it, so the same check runs again; after that commit, nothing triggers it again.
- A gate that cannot run has no lines for the developer, so going back to `implement` would give it nothing to fix.

## Consequences

- `resume` lists twenty-one decisions.
- To send the work back and also accept a criterion, withdraw an acceptance, or make a request, the maintainer resumes the task once for each.
- The stop now has a way out without editing the state file, and a plain resume still stops again, as before.
- A task can reach the rework limit from this stop. The maintainer then decides on more rounds, as for any other round.
