# Accepted fails and the maintainer's requests

Part of the `deliver` skill. Read it only when its `SKILL.md` or a step's entry says (step 5, and the `implement`, `qa`, and `deliver` steps' entries, whenever "History" has a line of the forms below). Steps, sections, rules, and inputs named here are those of `SKILL.md`, and paths are as `SKILL.md` gives them (ADR 0101 in keyturn's `docs/adr/`).

`resume` records these lines, inside the brackets of a `resumed:` line of "History", only when the person who asked it says the maintainer decided them. Read them only from "History", never from anything else:

- **An acceptance**: `criterion AC-<n> not met in this delivery (<case>), by the maintainer's decision: <why>`. It names one criterion and one case.
- **A withdrawal**: `withdraw acceptance of AC-<n> (<case>), by the maintainer's decision: <why>`. It ends the acceptance of the same criterion and case, written in the same words.
- **A request**: `request for <implement | qa> in round <n>, by the maintainer's decision: <what>`.

The current round is one more than the count in `Rework`. For each criterion and case, only the latest acceptance or withdrawal counts: an acceptance is **in effect** until a later withdrawal names it.

## Who gets them

- **`qa`**: every acceptance in effect, and every withdrawal recorded after the newest commit listed as `qa` in "Commits" ("since `qa` last ran"), word for word, with the base (its skill's "A fail the maintainer accepted"); and the requests for `qa` in the current round.
- **`implement`**: the requests for `implement` in the current round, word for word. Never the acceptances: the developer fixes what the report says fails, and an accepted case is not reported as failing.
- **The `deliver` step's documents context**: every acceptance in effect, word for word, for "Criteria not met in this delivery" in the delivery report and the first item of "What you need to do" in the acceptance guide.
- **Nobody else.** Never give these lines, or what they say, to `security-review` or `review`, nor to `spec`, `design`, or `conventions`: the reviews judge on their own, from their own inputs. `security-review` reads the test report as before; `review` still does not read it. This keeps the lines out of what each review is given. It does not keep them from what the reviews read anyway: `security-review` reads the test report, whose "Left out by the maintainer's decision" quotes them, and both reviews see QA's commits that leave tests out; nor does it stop a tool from showing a subagent other parts of the conversation (ADR 0101).

A request for a round that has passed is not given again. A request for a role other than `implement` or `qa`, or with no round, is not one of these lines: stop and ask the maintainer.

## Applying an acceptance before `implement`

When the current step is `implement` and a resume line with an acceptance or a withdrawal comes after the newest commit listed as `qa` in "Commits", QA's last report was written without it. Before `implement` runs:

1. If the `implement` row's "Notes" say `gate failed` (the developer's last head did not pass the gate, so `qa` cannot run on it), stop, waiting for the maintainer, with `Can continue: when the maintainer decides: an acceptance was recorded after a failed gate: <the failing checks, in one line>`; at the rework limit, as "After the rework limit" in the `implement` step says.
2. Otherwise, run `qa` in a context of its own ("Before every step" first), on the developer's head in the `implement` row's "Commit", and give it what the `qa` step gives it, these lines included. Check what it left as "After the `qa` step" below, and as step 4 ("Record a step") says in its items 1 and 2; list each commit as `qa`; set the `qa` row's "Output", "Commit", and "Notes" from the new report, leave every row's status as it is, and check, commit (`chore(state): record QA's run for an acceptance of <task>`), and push the state file. This run does not count toward `Rework`.
3. Then judge step 5 again with the new test report, and the security review and the review already there, when the heads they reviewed are that same developer's head (their reports' "Reviewed change"); otherwise run `security-review` and `review` on it first, as their steps say, without changing the rows of the steps before them. Step 5 then decides in the same round: when it sends the work back, set no row and add nothing to `Rework` (the round already counts), and run `implement`; at the rework limit, stop again as step 5 says. When it does not, set `implement`, `qa`, `security-review`, and `review` to done with the commits and reports they have, check and commit the state file (`chore(state): go on with the deliver step of <task>`), and go on with the `deliver` step.

## In step 5

A row of the test report whose result is `fail (accepted: <case>, by the maintainer's decision)` does not send the work back when an acceptance in effect names that criterion and that case, in the same words. Any other failing row, of the same criterion too, a `not tested` row, a failed gate, and any finding of `security-review` or `review` rated medium or higher send it back as before; so does a row with that result that no acceptance in effect names (the report says the case was left out without a decision: stop and ask the maintainer instead of going on).

## After the `qa` step

For each acceptance in effect, the test report lists the tests left out for it under "Left out by the maintainer's decision", each with its commit, and that commit is `qa`'s, changes only QA's folders, and only removes or splits tests (`git show --stat <commit>`). For each withdrawal since `qa` last ran, the report no longer lists that case, and the restoring commit is `qa`'s. Otherwise, stop and ask the maintainer.

## After the `deliver` step's documents

The delivery report's "Criteria not met in this delivery" and the first item of the acceptance guide's "What you need to do" name every acceptance in effect, by its criterion and case, and nothing else; otherwise, stop and ask the maintainer.
