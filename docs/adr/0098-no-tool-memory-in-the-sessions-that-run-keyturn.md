# 0098. A task's requests and decisions live in the task branch, and the sessions that run keyturn have no tool memory

- Status: accepted
- Date: 2026-12-22
- Relates to: [0011](0011-task-state-file.md), [0088](0088-credentials-kept-from-agents-and-the-processes-they-start.md), [0101](0101-accepted-fails-and-requests-in-history.md)

## Context

In the run of #63, while a task was stopped, the maintainer asked the orchestrating agent for things for the next round (how QA's tests start their database, what the README says, how the gate is run). The agent saved them in Claude Code's auto memory, not in the repository. A resume on another machine, or with another tool, would have lost them; the next resume found them and moved them into "History" by hand (#253). In the same run, every role subagent mentioned notes about the run that it found in the person's memory, although each role is meant to work from its own context ("Each role in its own context" in `deliver`).

keyturn's design resumes a task from what is in the repository ([ADR 0011](0011-task-state-file.md), [Resuming Work](../design/resuming-work.md)), and `AGENTS.md` keeps keyturn's own rules out of a tool's memory, but a project does not read keyturn's `AGENTS.md`, and nothing in the skills said it for a task.

Claude Code turns auto memory off with the setting `autoMemoryEnabled: false` (or the variable `CLAUDE_CODE_DISABLE_AUTO_MEMORY`), for a whole session; there is no setting for one subagent, and a subagent definition without `memory` still sees the session's memory instructions while auto memory is on.

## Options considered

1. **A rule in `deliver` and `resume`, and auto memory off in `adapters/claude/environment-settings.json`**: the rule holds in every tool; the setting is in the file the person already passes, with `--settings`, only to the sessions that run keyturn ([ADR 0088](0088-credentials-kept-from-agents-and-the-processes-they-start.md)), so their own sessions keep their memory.
2. **The rule, and the setting in `permission-settings.json`**: that file is copied into the project's settings, so the person's own sessions in the project would lose their memory too.
3. **The rule alone**: the subagents would still read notes from earlier sessions.

## Decision

Option 1. `deliver` and `resume` each have the rule "The task lives in its branch": what a later round or session of the task needs (a decision, a request, a plan) goes in the task branch, never in memory the tool keeps across sessions. A maintainer's request for `implement` or `qa` has its place: `resume` records it in "History" in the form of [ADR 0101](0101-accepted-fails-and-requests-in-history.md), and the task goes on. Any other request with no place there, and in `deliver` a request made while the task runs, stops the task, waiting for the maintainer, with it in `Can continue` ("Stopping" in `deliver`), so that it is in the branch even then. A request for `security-review` or `review` is the exception: those roles judge on their own and read the state file, so it is written nowhere in the branch; it is refused, and the task stays as it was. Requests about the session itself (an unattended run, ADR 0087) are not covered. `environment-settings.json` sets `autoMemoryEnabled` to `false`, a key next to ADR 0088's `env`, which it extends.

## Reasons

- The rule is in the skills, so it holds in every tool; the setting closes the case the rule cannot, the roles reading notes that an earlier session wrote.
- `environment-settings.json` is already the file for what only the sessions running keyturn need, and the README already says to pass it at their start.

## Consequences

- In a session started with the settings, the person's own requests to that session are not remembered across sessions either: they go in the task branch, as the rule says, or in the project's instructions.
- A request for `implement` or `qa` does not stop the task: ADR 0101 gives it a line in "History". A request for `security-review` or `review` is refused and recorded nowhere, since a later session needs nothing of it and the reviewers would read it in the state file. A request for any other role, or one that ADR 0101 does not let `resume` record, still stops the task for the maintainer, who goes on without it, has it done another way, or sets the task aside. `deliver` itself records no such line, so a request made while a task runs stops it, and `resume` records it.
- Tried by the maintainer (Claude Code, an interactive session in auto mode started with `--settings environment-settings.json`, at 2fc7f3d): `/memory` showed "Auto-memory off, for this session only, set by --settings"; asked to remember something, the session created no memory folder; `keyturn:reviewer`, started as a subagent, said it was given no memory instructions; and a fork could not start ("Agent type 'fork' not found").
- Not tried yet: `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1` in an interactive session, the setting for Bedrock (in #286, a headless `claude -p` started with it reported no memory paths, but no interactive session was tried); and the flow that records a request in "History" in a real run. The trial in `docs/trying-locally.md` checks both; if either does not hold, this ADR is revisited.
- A session started without the settings keeps auto memory on; the rule in the skills still applies there. `CLAUDE_CODE_DISABLE_AUTO_MEMORY=0` in the starting environment forces auto memory on despite the setting, so the README says never to start these sessions with it. Through Amazon Bedrock, where `environment-settings.json` is not used, the README says to set `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1` instead.
