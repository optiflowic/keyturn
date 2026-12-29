# 0108. The reviews and the back-translations run in a separate process, started by a script that fixes how

- Status: accepted; that `qa` stays in a subagent until #312 decides, superseded by [0123](0123-qa-runs-in-a-separate-process.md)
- Date: 2026-12-26
- Replaces part of: [0105](0105-roles-start-in-their-own-subagents-never-a-fork.md) (that `review`, `security-review`, and the back-translations start in subagents, and its revised limit)
- Relates to: [0013](0013-confirming-translations-into-english.md), [0035](0035-subagent-tools-and-models.md), [0052](0052-permission-rules-allow-the-github-scripts.md), [0088](0088-credentials-kept-from-agents-and-the-processes-they-start.md), [0101](0101-accepted-fails-and-requests-in-history.md)

## Context

[ADR 0105](0105-roles-start-in-their-own-subagents-never-a-fork.md) started every role in its own subagent and denied forks, and expected that a role then starts with only what the orchestrating session writes in its prompt. The trial of #280 showed that it does not hold. With forks stopped, `keyturn:reviewer`, started from an interactive session in auto mode, answered with a code word that its prompt did not hold. Its context had a system reminder headed "What the user said to the coordinator session that started this agent, copied in when this agent was spawned", with the maintainer's message in it word for word (#286). Four open reports on anthropics/claude-code (#118256, #118552, #119180, #119977) describe the same thing: in auto and plan mode, not in manual or acceptEdits, since Claude Code 2.1.347. No setting stops it. keyturn's unattended runs use auto mode ([ADR 0087](0087-unattended-request-after-a-usage-limit-stop.md)).

So `review` and `security-review` can read what the maintainer expects, and a back-translation started from a session that has the client's original in a user message can read that original. Then the check of [ADR 0013](0013-confirming-translations-into-english.md) does not hold.

Trials on Claude Code 2.1.352, from an interactive session in auto mode:

- An ordinary subagent had the reminder, with the maintainer's message.
- A separate process, `claude -p`, started from the same session with the Bash tool, did not. Neither did its transcript.
- In that process, the project's deny rules applied, the `env` of a `--settings` file applied, and the plugin's usage hook stopped a tool call at 95%.
- A headless process never waited for a permission prompt. In the default mode, with `--permission-prompts none`, and in `dontAsk`, a call that needs approval was denied in seconds.
- A headless process emits `rate_limit_event` lines with both windows' use. It runs no status line, so without them the usage file is not updated while it runs.

## Options considered

1. **Run the orchestrating session in a mode that does not copy the messages** (acceptEdits with allow rules). This costs least. But it rests on a behavior that the reports describe and Claude Code does not document. It also does not fit the unattended runs, which rely on auto mode.
2. **Run every role in a separate process now.** One way to start every role. But `qa`, `implement`, `spec`, `design`, and `conventions` have not been tried that way, and `pm` and `architect` start translations and use the Skill tool.
3. **Run the roles that must judge on their own in a separate process** (`review`, `security-review`, and the back-translations), through a script that fixes how the process starts and can take more roles later. The other roles stay in subagents until the next real run shows what they need (#312). Until then, the delivery report says which roles ran in a subagent.

## Decision

Option 3, by the maintainer's decision.

- **The skills say what the context must be, for any tool.** `deliver` runs `review` and `security-review`, and `localize` makes each back-translation, in a separate process that is given only what the step gives it, and none of the session's messages. It is never a subagent of the session, on a tool that copies the session's messages into its subagents. The adapter of the tool names how; on a tool without a launcher, the skill starts a separate process of that tool. The other steps run as [ADR 0105](0105-roles-start-in-their-own-subagents-never-a-fork.md) says.
- **Claude Code's adapter starts them with one script, `adapters/claude/scripts/run_role.py`:**
  - **Fixed roles, fixed arguments, no prompt of the caller's.** It accepts only the roles in its table: `review`, `security-review`, and `back-translation`. It takes a role and its inputs, never a prompt, options, a model, tools, or settings. A review's inputs are commits (full hashes in the repository, the base an ancestor of the head, each other role's commit named by its step), and the script writes the prompt from them. A back-translation's input is a file under `.keyturn/i18n/inbound/<lang>/` that holds the English alone, which `localize` writes next to the inbound file. The prompt goes on stdin. Every argument of `claude` is fixed in the script.
  - **The definitions' tools and model, checked.** `review` and `security-review` run with the tools, the model, and the instructions of their subagent definitions (`reviewer`, `security`), with their skill started as `/keyturn:<skill>`, and with no MCP servers. The run counts only when the process's transcript shows the skill's whole text loaded from this plugin. A process that starts with other tools, another model, or a permission mode other than auto is stopped.
  - **A back-translation never sees the original.** It gets no tools, and a prompt the script writes from the English file and the glossary alone. This closes, for the back-translations, the gap that ADR 0105 left open until #119.
  - **What else the process loads.** It loads what any session in the project loads: `CLAUDE.md`, the person's settings, plugins, and hooks. The script turns auto memory off for it, so what earlier sessions noted stays out.
  - **Never waits.** The process runs in auto mode with `--permission-prompts none`, so it is never left waiting for an answer. It gets `environment-settings.json` (not with Amazon Bedrock), the plugin (for the skill and the usage hook), and the person's permission rules, which Claude Code reads itself. Where auto mode is not available, every run fails, and `deliver` stops.
  - **No GitHub token.** The process gets no `GH_TOKEN` or other GitHub token variable, and an empty `gh` configuration folder. It also loses the variables that point at the starting session (its messaging socket and token, its session ID, and its notes folder). Every other variable passes through, as to the session's own commands. The roles never push or post: `deliver` does, through its scripts.
  - **The usage hook keeps current values.** While the process runs, the script records the windows in each `rate_limit_event` in the usage file. So the hook's hard stop sees the current use, although the starting session's status line does not run meanwhile. A run that records no window for 15 minutes is stopped, and one that never records one does not count, so a change in what Claude Code reports cannot leave the hook on old values unnoticed. This holds only for a process signed in with the plan (its `apiKeySource` is `none`, and no Bedrock, Vertex, or Foundry variable is set): a process on an API key or another provider has no plan windows to report, and its run counts without them.
  - **Nothing left behind, no double run.** Claude Code runs each tool command in a process group of its own, so the script notes, every second, the groups of everything `claude` starts, and stops them with `claude`'s own when `claude` ends, when the starting session closes, at the time limit, and on a signal. One run of a role at a time per repository: an flock on a file in the Git folder, held by the script and by `claude`, which inherits it, so a rerun after a resume is refused while an earlier run of the same role still goes on. A group whose every process left `claude`'s tree within a second of starting is not found: the system gives no other way to find a process that has lost its parent (its environment cannot be read on macOS), so such a command can outlive the run.
  - **What counts.** Exit 0 only when the process exited 0 with a non-empty, successful result, no denied tool call, the usage reported (for a process signed in with the plan), and, for a review, the skill loaded. Exit 1 when it ran but does not count. Exit 2 when it could not start. `deliver` stops for the maintainer on either failure, and names any commit the role made; `localize` stops and says the back-translation could not be made.
  - **The plain way.** The recommended rules allow the script by its full path, as for the GitHub scripts ([ADR 0052](0052-permission-rules-allow-the-github-scripts.md)). They deny `claude -p` and `claude --print` typed by an agent, so the script is the plain way.
- **Until #312 is decided**, the delivery report's "What was not verified" names, in plain words, each role that ran in a subagent, from the steps whose "Notes" do not say `separate process`. It says that its work may reflect what the maintainer said to the session, not only the records.
- **What stays from ADR 0105:** forks stay off and denied, since a fork still gets the whole conversation, and the other roles still start in their own subagents.

## Reasons

- A separate process is the one form tried that does not get the session's messages, and it needs no setting that Claude Code does not have.
- A fixed script keeps the process from becoming a way around the rules. An agent cannot write a prompt for these roles, or choose a model, the tools, or a permission mode. A back-translation cannot be given the original.
- Checking the transcript for the skill, and the start event for the tools, model, and mode, makes a wrong start a failure instead of a role that quietly ran without its skill.
- The skills stay tool-neutral. They say what the context must not hold, and the adapter says how Claude Code gives it ("Separate the 'what' from the 'who'" in [`docs/design/architecture.md`](../design/architecture.md)).

## Consequences

- `deliver` (its rule, the `review` and `security-review` steps, a new reference, and what the `deliver` step gives the documents), `localize` (which writes the English to a file of its own, and a new reference), `writing-the-delivery-documents.md`, the delivery report's template and the worked example, the `pm`, `architect`, `reviewer`, and `security` definitions, the adapter's README and permission rules, `docs/design/roles.md`, and `docs/trying-locally.md` change. The script and its tests are new.
- Each review starts a new process: a few seconds more, and no prompt cache shared with the session. Its use counts against the same subscription windows. The process reports them, and Claude Code's help says that Claude and Claude Code share the plan's limits. With `ANTHROPIC_API_KEY` set, a headless run always uses the key, and is billed as API use.
- If the launcher itself is killed with SIGKILL, its process goes on until its next output, at the latest the end of the tool call it is in, and nothing stops the commands it started then. Meanwhile a rerun is refused, since `claude` still holds the lock.
- The script reads Claude Code's stream and transcript formats (`system/init`, `rate_limit_event`, `result`, and the message that loads a skill). A change to them makes the runs fail, not pass.
- What is still not guaranteed: the roles that run in subagents can still read the maintainer's messages, and the orchestrating agent, which has read them, still writes their prompts. The delivery report says so until #312 is decided.
- For the separate-process reviews, the orchestrating agent writes no words of the prompt, but it still chooses which commits a review is given, and it wrote the documents the change is judged against. The process also loads the project's `CLAUDE.md`, which may hold the maintainer's words.
