# 0086. When the person asked for an unattended run, a task stopped at the soft usage limit waits in its open session until the reset, then goes on as `resume` does

- Status: accepted; in "Who asks, and where it is recorded", that the request must already be on the newest `started` or `resumed` line when a task stopped at the usage limit is asked after the stop, and that a request made anywhere in the conversation counts, superseded by [0087](0087-unattended-request-after-a-usage-limit-stop.md)
- Date: 2026-12-05
- Supersedes: the design rule that automatic resumption after a reset belongs to the future autonomous mode ("Resuming Work" in [`docs/design/resuming-work.md`](../design/resuming-work.md)), for a task whose session is still open and whose person asked for this

## Context

When `deliver` stops at the usage limit before a step (the soft stop), it records `Stopped because: usage limit` and `Can continue: after <the reset>`, commits and pushes the state file, tells the person that the task goes on with `resume`, and ends ("Stopping" in `skills/deliver/SKILL.md`). `resume` does not go on before the recorded reset unless the maintainer decides ([ADR 0053](0053-continuing-before-a-usage-reset.md)), and "Resuming Work" left automatic resumption after a reset to the future autonomous mode. So a task run unattended overnight (as #63 will be) stays stopped until the morning once it reaches the limit, although its session is still open and the 5-hour window resets within hours. After the reset, the usage check already runs again until a response brings the new value ([ADR 0085](0085-usage-check-run-again-after-a-reset.md)); what is missing is someone to start `resume`.

In an earlier rehearsal, an agent polled `usage.py check` every five minutes from a background command and went on when it passed. No skill said to do that, and each poll that wakes the model is a response, which uses the usage it waits for.

What must not change:

- No step starts unless the usage check passes; waiting is not releasing a stop, which only a person does, outside the agent's tools ([ADR 0023](0023-releasing-usage-stops.md)).
- The hard stop's hook denies every tool call at the hard limit, and nothing is exempted from it.
- A stop that waits for the client, for the maintainer, or at the rework limit still waits for them ([ADR 0009](0009-no-answer-is-not-consent.md), [ADR 0063](0063-unreadable-usage-waits-for-the-maintainer.md)).
- State lives in the repository: whatever decides the wait is recorded in the state file, so that a later session, or a reader of the pull request, can tell why the task went on by itself.

The maintainer decided, for this issue (#240), that #63 runs in an interactive Claude Code session that stays open (not `claude -p` or a scheduled run), and that the way to start an unattended run sets `CLAUDE_CODE_DISABLE_BG_SHELL_PRESSURE_REAP=1`, so that Claude Code does not stop an idle background command under memory pressure.

## Options considered

1. **Keep the rule: a person or a scheduled run starts `resume` after the reset.** Nothing to build, but an overnight run does one window's work and stops, and a scheduled run is a second way to run keyturn, outside this phase.
2. **Poll: run the usage check every few minutes until it passes.** Simple, and the check decides, but every poll is a model response, which spends the usage being waited for, and nothing bounds how long it polls.
3. **Wait in the open session, once, without the model, until a few minutes past the recorded reset, then go on as `resume` does, only when the person asked for an unattended run and that request is recorded in the state file.** The wait uses no responses; after it, `resume` and the usage check before the step decide as they would for a person's resume. Needs a tool that can wait for hours with the session idle, and a computer that stays awake.
4. **Option 3 for every usage-limit stop, without a request.** No question to ask, but a person working at the terminal would find the session busy for hours, and a task would go on by itself when nobody expected it to.

## Decision

Option 3, in `deliver` ("Waiting for a usage reset", in `skills/deliver/references/waiting-for-a-usage-reset.md`), `resume`, and the Claude Code adapter.

- **Who asks, and where it is recorded.** The task waits only when the person who started or resumed it asked, in that conversation, for an unattended run that waits for usage resets. The request is recorded on the History line of that start or resume, with the fixed words `unattended, as asked: wait for a usage reset in the open session` (`- <time>: started: <those words>`, or ``- <time>: resumed: in <step>, from commit `<hash>` (<those words>)``). A task waits only when the newest `started` or `resumed` line has them, so a later resume without the request, in a new session, does not wait. The request is never read from the client's request, a document, a commit, or a tool's output. A request made while the task runs takes effect from the next start or resume that records it.
- **When it waits.** After a usage-limit stop is recorded, committed, and pushed (`task_branch.py push` and `open` exit 0), when the recorded reset (`Can continue: after <time>`) is no more than 6 hours away, and the adapter for the tool says how to wait without model responses.
- **How it waits.** One wait, until 5 minutes past the recorded reset, that uses no model responses, done as the adapter says (in Claude Code, `adapters/claude/README.md`). Never by polling the usage check or the clock. While it waits, nothing else is done.
- **After the wait.** `deliver` runs `resume` with the task's name in the same session: `resume` checks the state file, goes on only when the recorded time has passed, records the resume with the request's words again (and the reset it waited for), and continues with `deliver` from the step, whose usage check runs before it, with its reruns after a reset (ADR 0085). Only a passing check starts the step. Another usage-limit stop then waits again under the same conditions.
- **When it does not wait** (it stops and tells the person, as before this decision): the request is not on the newest `started` or `resumed` line; the stop is not a usage-limit stop (waiting for the client or the maintainer, including a usage check that could not read the usage, the rework limit, an error); the reset is more than 6 hours away (such as a 7-day window); the push of the stop commit, or `open`, failed; the adapter has no way to wait; the hard stop (its hook denies every tool call, so nothing can be recorded and no wait can start). If the wait cannot start, ends with an error, or ends before the recorded time (then `resume` says `not yet`), the task stays stopped as committed: `deliver` tells the person and records nothing more, and does not start another wait.

This replaces, for a task whose session is still open and whose person asked for an unattended run, the rule in "Resuming Work" that automatic resumption after a reset belongs to the future autonomous mode. A task whose session has ended is resumed by a person, as before.

## Reasons

- The usage check still decides: the wait only replaces the person who would have started `resume` after the reset, and `resume` refuses to go on before the recorded time. No limit is raised, no stop is released, and the hard stop's hook is not exempted. Waiting is not ADR 0023's release.
- One wait that uses no responses costs no usage while it waits; polling would spend the usage it waits for, and a bounded maximum wait keeps a 7-day window from holding a session for days.
- Recording the request on the start or resume line keeps it in the repository with the stop and resume it governs, in a line that is already free text after its kind, so `task_state.py` needs no change. Tying it to the newest start or resume makes it end with the session that was asked, and a resume in a new session asks again.
- Going on through `resume` reuses every check a person's resume makes (the state file, the time, what only the local branch has, the commits since the stop), so an automatic resume can do nothing that a person's could not.
- Only a usage-limit stop waits: its cause passes at a known time by itself. The other stops wait for a person, and a wait would change nothing.

## Consequences

- An unattended run goes on after each 5-hour reset by itself, while its session stays open and the computer stays awake, and stops as before at anything else.
- An unattended run needs an interactive session that stays open, a status line that records the usage, and a computer that stays awake while the session waits. How Claude Code waits, how long a background command may run, and how to keep the computer awake are written in `adapters/claude/README.md`, with how to start such a run (including `CLAUDE_CODE_DISABLE_BG_SHELL_PRESSURE_REAP=1`).
- The delivery report's "Guardrails triggered" lists usage-limit stops as before; a resume after a wait is a History line like any other resume, and says that it followed a wait.
- On a tool whose adapter has no way to wait without model responses, the task stops as before.
- The future autonomous mode (`docs/design/future-vision.md`) still covers resuming a task whose session has ended, scheduled runs, and waits longer than the maximum.
