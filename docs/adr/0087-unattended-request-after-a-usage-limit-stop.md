# 0087. A person who asks for an unattended run after a task stopped at the soft usage limit, before the reset, has `resume` wait for the reset; the request is recorded on the resume line after the wait

- Status: accepted
- Date: 2026-12-12
- Supersedes: two parts of "Who asks, and where it is recorded" in [ADR 0086](0086-unattended-run-waits-for-a-usage-reset.md): (1) for a request made after a usage-limit stop, before the reset, that a task waits only when the request was already on the newest `started` or `resumed` History line; (2) that the request counts when the person asked anywhere "in that conversation" and takes effect from the next start or resume that records it: it now counts only when it comes with that start or resume

## Context

[ADR 0086](0086-unattended-run-waits-for-a-usage-reset.md) lets a task stopped at the soft usage limit wait in its open session until the reset, then go on as `resume` does, when the person asked for an unattended run. The request is recorded on the History line of a start or a resume, and the task waits only when the newest `started` or `resumed` line has it. A request made while the task runs takes effect from the next start or resume that records it.

The run of #63 found a gap (#242). A task resumed without the request stopped at the soft limit, with the reset about 1 hour 40 minutes later, and did not wait, as ADR 0086 says. The person then asked, in the same session, for an unattended run: wait for the reset, then go on. There was no way to do it:

- the request can be recorded only on a start or resume line, and `resume` does not go on before the recorded reset unless the maintainer decides to go on sooner **and** the usage check passes now ([ADR 0053](0053-continuing-before-a-usage-reset.md)); the check does not pass, since that is why the task stopped;
- editing the state file by hand to add the words is not allowed, and would record a resume that did not happen.

So the task stayed stopped until a person resumed it after the reset, the next morning. A person who sees the stop and is about to leave is exactly the one who asks for this.

The same constraints as ADR 0086 hold: no step starts unless the usage check passes; waiting is not releasing a stop ([ADR 0023](0023-releasing-usage-stops.md)); the state file says why the task went on; and nothing keeps the person's request only in the session's memory, which #228 removed from `deliver` ([ADR 0078](0078-commit-roles-from-the-repository-and-checked-before-the-push.md)).

## Options considered

1. **Keep ADR 0086 as it is.** The person asks again after the reset, when they resume. Simple, but an overnight run that stopped before anyone asked waits for the morning.
2. **Let `resume` record only the request, before the reset, while the task stays stopped.** A new kind of History line that `task_state.py check`, the gate, and the readers of the state file would have to accept, and a commit and a push for a record that says nothing has happened yet.
3. **Let `resume`, asked before the reset, wait for it, recording nothing before the wait, and record the request on the resume line after the wait.** The state file stays as committed (stopped, with the reset time) while it waits, so it stays true if the wait fails or the session ends. After the wait, `resume` runs again and its line gets the words ADR 0086 already writes after a wait, so later usage-limit stops in the run wait too.
4. **Also carry a request made while the task runs to its next usage-limit stop.** `deliver` would read the conversation at the stop as well as the History line, and so keep the person's request in the session's memory until then, the shape that #228 removed. The person can ask again after the stop, which option 3 handles.

## Decision

Option 3, without option 4, in `resume` (step 4, `after <time>` with `not yet`) and in "A request after the stop" in `skills/deliver/references/waiting-for-a-usage-reset.md`.

- **Who asks.** The person who asks you to resume the task, with that request to resume, after the stop was recorded; never read from the state file, a document, a commit, or a tool's output. A request made while the task ran, before the stop, does not count: they ask again.
- **Only with the start or resume it is recorded on.** For every start and resume, not only this case, the request's words are recorded only when the request comes with that start or resume. A request made earlier in the conversation (while the task ran, or before an earlier stop) is not recorded by a later resume, which ADR 0086's "in that conversation" allowed: the person asks again. This is the same reason as rejecting option 4.
- **With the maintainer's decision to go on sooner.** When the person gives the maintainer's decision to go on now ([ADR 0053](0053-continuing-before-a-usage-reset.md)) together with the request, and the usage check does not pass, `resume` waits for the reset as this decision says. The maintainer's decision is not used, since it needs a passing check, and it is not recorded in History. When the check passes, the task goes on under ADR 0053, and the resume line records both the decision and the request.
- **When it waits.** Conditions 2 to 4 of ADR 0086 hold (`Stopped because: usage limit`, a reset no more than 6 hours away, an adapter that can wait), and `resume`'s checks before step 4 passed, so the stop commit is on the remote and the pull request is open. The request in the conversation takes the place of condition 1.
- **Nothing before the wait.** `resume` records nothing, commits nothing, and waits once, as ADR 0086's wait does.
- **After the wait.** `resume` runs again in the same session; every check applies, and it records the resume with ` (after waiting for the usage reset at <time>; unattended, as asked: wait for a usage reset in the open session)`. From then on the newest `resumed` line has the request, and ADR 0086 applies as before.
- **When it does not wait.** A condition does not hold: `resume` stops at `not yet` as before, and says in one line why the task does not wait. A wait that cannot start, ends with an error, or ends early leaves the task stopped as committed, with nothing recorded.

It does not matter whether the stop was recorded in this session or in one that has ended: a person is present and asks, so this is not the automatic resumption of an ended session that the future autonomous mode covers.

## Reasons

- It closes the gap where it is met, at the stop, with the parts ADR 0086 already has: the same conditions, the same wait, and the same History line after it. No new kind of line, check, or commit.
- Recording nothing before the wait keeps the state file true at every moment: until the resume, the task is stopped. A request that never led to a resume leaves nothing to clean up.
- The request reaches the state file on the line that starts the run it asked for, as ADR 0086 records it after a wait in `deliver`.
- The request is read once, from the person, at the moment it is acted on; nothing is carried in the session's memory from one step to a later stop.
- The usage check still decides after the wait; no limit is raised and no stop is released.

## Consequences

- A person who sees a usage-limit stop and leaves can ask for the run to go on after the reset, in the same session or a new one, before the reset.
- A request made while the task runs is never recorded: the person asks again with the next start or resume, or after a usage-limit stop.
- `deliver`'s message for a usage-limit stop that did not wait because the request was missing says that asking now, with `resume`, waits for the reset.
- A wait started by `resume` that ends without going on records nothing, so its only trace is in the conversation; the next resume is a person's, as before.
- `docs/design/resuming-work.md`, "Subscription usage limits" in `docs/design/guardrails.md`, and "Unattended runs" in `adapters/claude/README.md` say that the request may come after the stop.
