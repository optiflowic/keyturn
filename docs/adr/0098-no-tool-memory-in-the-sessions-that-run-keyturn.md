# 0098. A task's requests and decisions live in the task branch, and the sessions that run keyturn have no tool memory

- Status: accepted
- Date: 2026-12-22
- Relates to: [0011](0011-task-state-file.md), [0088](0088-credentials-kept-from-agents-and-the-processes-they-start.md)

## Context

In the run of #63, while a task was stopped, the maintainer asked the orchestrating agent for things for the next round (how QA's tests start their database, what the README says, how the gate is run). The agent saved them in Claude Code's auto memory, not in the repository. A resume on another machine, or with another tool, would have lost them; the next resume found them and moved them into "History" by hand (#253). In the same run, every role subagent mentioned notes about the run that it found in the person's memory, although each role is meant to work from its own context ("Each role in its own context" in `deliver`).

keyturn's design resumes a task from what is in the repository ([ADR 0011](0011-task-state-file.md), [Resuming Work](../design/resuming-work.md)), and `AGENTS.md` keeps keyturn's own rules out of a tool's memory, but a project does not read keyturn's `AGENTS.md`, and nothing in the skills said it for a task.

Claude Code turns auto memory off with the setting `autoMemoryEnabled: false` (or the variable `CLAUDE_CODE_DISABLE_AUTO_MEMORY`), for a whole session; there is no setting for one subagent, and a subagent definition without `memory` still sees the session's memory instructions while auto memory is on.

## Options considered

1. **A rule in `deliver` and `resume`, and auto memory off in `adapters/claude/environment-settings.json`**: the rule holds in every tool; the setting is in the file the person already passes, with `--settings`, only to the sessions that run keyturn ([ADR 0088](0088-credentials-kept-from-agents-and-the-processes-they-start.md)), so their own sessions keep their memory.
2. **The rule, and the setting in `permission-settings.json`**: that file is copied into the project's settings, so the person's own sessions in the project would lose their memory too.
3. **The rule alone**: the subagents would still read notes from earlier sessions.

## Decision

Option 1. `deliver` and `resume` each have the rule "The task lives in its branch": what a later round or session of the task needs (a decision, a request, a plan) goes in the task branch, never in memory the tool keeps across sessions, and when it has no place there, the task stops, waiting for the maintainer, with it in `Can continue` ("Stopping" in `deliver`), so that it is in the branch even then. Requests about the session itself (an unattended run, ADR 0087) are not covered. `environment-settings.json` sets `autoMemoryEnabled` to `false`, a key next to ADR 0088's `env`, which it extends.

## Reasons

- The rule is in the skills, so it holds in every tool; the setting closes the case the rule cannot, the roles reading notes that an earlier session wrote.
- `environment-settings.json` is already the file for what only the sessions running keyturn need, and the README already says to pass it at their start.

## Consequences

- In a session started with the settings, the person's own requests to that session are not remembered across sessions either: they go in the task branch, as the rule says, or in the project's instructions.
- Where a request goes, when the state file has no field for it, is decided by #248; until then, such a request (for example, one for a role in the next round, as in #63) stops the task for the maintainer each time, and a resume cannot record it either, so the maintainer goes on without it or sets the task aside. That is a known gap, not the intended end state.
- Not tried yet on a real run: that `autoMemoryEnabled` in a `--settings` file, and `CLAUDE_CODE_DISABLE_AUTO_MEMORY`, turn auto memory off for the session and its subagents, as Claude Code's documentation says. The trial in `docs/trying-locally.md` checks it; if it does not hold, this ADR is revisited.
- A session started without the settings keeps auto memory on; the rule in the skills still applies there. Through Amazon Bedrock, where `environment-settings.json` is not used, the README says to set `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1` instead.
