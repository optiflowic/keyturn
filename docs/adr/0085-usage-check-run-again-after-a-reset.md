# 0085. After a window resets with no newer value yet, `deliver` runs the usage check again before it stops

- Status: accepted
- Date: 2026-12-05

## Context

`deliver` runs the adapter's usage check before every step, and no step starts unless the check has a current value below the soft limit for every window the plan has ("Subscription usage limits" in [`docs/design/guardrails.md`](../design/guardrails.md#subscription-usage-limits)). A check that cannot read the usage stops the task waiting for the maintainer ([ADR 0063](0063-unreadable-usage-waits-for-the-maintainer.md)).

In a rehearsal (#222), a task stopped for a usage limit. After the recorded reset had passed, `usage.py check` stopped it three times with `stop: 5-hour window: not in the last recording; treat it as unknown`. Claude Code's status line writes the record, and `usage.py` dropped a window from the record once its reset had passed, so after a reset the record had no value for the window until the status line ran again with one, and the check could not tell this case from a window Claude Code never sent. Under ADR 0063 the task then waited for the maintainer, so a task run unattended overnight stopped at a usage limit and could not go on after the reset by itself.

What must not change: no step starts on an unknown usage; the hard stop's hook still blocks tool calls at the hard limit; an agent never releases its own stop ([ADR 0023](0023-releasing-usage-stops.md)); and a stop the maintainer must decide on still waits for them when its cause is not a reset that has passed (ADR 0063).

## Options considered

1. **Record such a stop as a usage-limit stop**, with `Can continue: after <the reset>`. That time has already passed, so `resume` would go on at once, hit the same stop, and commit another one: the loop ADR 0063 removed.
2. **Let `resume` make the session produce a new value after the reset, then run the check.** It needs a usage-limit stop to resume from (option 1's problem), and changes `resume`, which follows the state file rather than the usage.
3. **Tell the reset apart in the check, and have `deliver` run the check again a fixed number of times before it stops.** `usage.py` keeps a window in the record past its reset until a newer value replaces it, and `check` prints a stop line of its own for it, in a fixed form that ends with `no newer value yet; check again after a response`, documented as part of the check's output (`adapters/claude/README.md`). When every stop line has that form, `deliver` runs the check again, up to three times, each after a response of its own that only tells the person the check runs again (not the response that runs the check), since the status line records a new value only after a response, and runs after it. Only a passing check starts the step; if none passes, the task waits for the maintainer as ADR 0063 says.

## Decision

Option 3, in `usage.py` and in `deliver` step 2.1. A window over its limit still makes a usage-limit stop, and every other unknown (no record, a window never sent, a recording older than the maximum age while the window has not reset, a wrong setting, a check that fails) waits for the maintainer as before. `resume` does not change. This adds to ADR 0063 and replaces no part of it.

## Reasons

- The check, not the agent, still decides whether a step starts: a rerun only asks again, and a value that never comes leaves the task waiting for the maintainer, as before.
- The reset is told apart by the record (the window's own reset time has passed), not by the agent guessing from wording, and the line that marks it is a documented form of the adapter's output, like `can continue after <time>`.
- Three reruns are enough for a value that arrives with the next responses, and bound what a run that cannot produce a value (for example, a headless run, where the status line may not run) costs: three short checks, then the stop ADR 0063 records.
- A window past its reset counts as unknown everywhere else, so keeping it in the record does not let the hook block on an old value, nor `release` lift a stop on one.

## Consequences

- A task stopped for a usage limit, resumed after the reset (by a person or a scheduled run), goes on by itself once a response brings the new value, instead of waiting for the maintainer.
- A record keeps a window past its reset until Claude Code sends that window again. A window the plan leaves out (`KEYTURN_PLAN_WINDOWS`, [ADR 0024](0024-windows-a-plan-has-are-a-setting.md)) still does not stop the check.
- The stop line's form is part of the adapter's interface: changing it means changing `deliver` with it. Another tool's adapter that cannot tell a reset apart prints no such line, and its unknowns wait for the maintainer.
- Whether one response is enough for the status line to bring the window back after a reset is checked by a trial around a real reset (#222); if it is not, the reruns end in the stop ADR 0063 records, as before this decision.
- "Rating findings" (step 5 of `deliver`) moves to `skills/deliver/references/rating-findings.md`, to keep `skills/deliver/SKILL.md` within its interim size limit ([ADR 0071](0071-size-limits-for-agents-md-and-skills.md)).
