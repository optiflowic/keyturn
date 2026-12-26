# 0105. Every role and every back-translation starts in a fresh context of its own, never a fork, and the adapter denies forks

- Status: accepted; that `review`, `security-review`, and the back-translations start in subagents, and "The limit, revised", replaced by [0108](0108-reviews-and-back-translations-run-in-a-separate-process.md)
- Date: 2026-12-24
- Replaces part of: [0101](0101-accepted-fails-and-requests-in-history.md) (its "A limit on independence" consequence)
- Relates to: [0013](0013-confirming-translations-into-english.md), [0035](0035-subagent-tools-and-models.md), [0036](0036-minimal-permission-rules.md) (as superseded by [0041](0041-agents-push-task-branches-and-open-pull-requests.md)), [0088](0088-credentials-kept-from-agents-and-the-processes-they-start.md)

## Context

`deliver` runs every step "in a fresh context" and gives each role only what its step names, and `localize` makes a back-translation "in a context that has not seen the original" ([ADR 0013](0013-confirming-translations-into-english.md)). In the second end-to-end run, `review` quoted the maintainer's message to the orchestrating session, `implement` quoted a decision `deliver` had not given it, and the subagent that made a back-translation had the client's original in its context, so its back-translation was nearly the original (#286). The check of ADR 0013 does not hold when the translator saw the original, and the reviews do not judge on their own when they read the maintainer's expectations.

Claude Code has two kinds of subagent. An ordinary one, a plugin's `keyturn:<role>` included, starts with its own system prompt and the prompt the caller wrote, not the conversation. A fork "inherits the entire conversation so far": the same system prompt, tools, model, and message history as its parent. Fork mode is on by default in recent versions, and the main agent may start a fork on its own. A trial (Claude Code 2.1.352, headless) gave a code word in the parent's first message, and only a fork saw it. Neither `deliver` nor `localize` said which kind to start, and the adapter said that Claude Code picks the subagent by its description; nothing denied forks. ADR 0101 recorded the result as "A limit on independence": until roles run in contexts that share nothing with the orchestrating session, the reviews' independence rests partly on the tool.

## Options considered

1. **Only the settings**: turn fork mode off (`CLAUDE_CODE_FORK_SUBAGENT=0`) and deny `Agent(fork)` in the recommended rules. It works for the sessions that use them, but a session without them forks again, and nothing in the skills says why a fork is wrong.
2. **Only the skills**: say that each role starts in its own subagent and a back-translation in a fresh one, never a fork. It holds wherever the skill is followed, but rests on the agent choosing right every time.
3. **Both**: the skills say what the context must be, in words for any tool, and the Claude Code adapter names the subagent type and stops forks in its settings, so that a wrong choice is refused.

## Decision

Option 3, by the maintainer's decision.

- **The skills.** `deliver` runs every step in a fresh context that starts with nothing of its own: the role's own subagent (the one whose description names the step), or a separate process; never a copy of its conversation (a fork), and never an earlier context continued. `localize` makes each back-translation in a new context that has seen neither the original nor the conversation: a fresh subagent, or a separate process on a tool without subagents, given only the English and the glossary; never a fork, and never one continued from an earlier translation.
- **The adapter.** `adapters/claude/README.md` says to start each role with its type, `keyturn:<name>`, and the translations `pm` and `architect` start as fresh `general-purpose` subagents; their definitions say so. `environment-settings.json` sets `CLAUDE_CODE_FORK_SUBAGENT` to `0` ([ADR 0088](0088-credentials-kept-from-agents-and-the-processes-they-start.md)'s file), and `permission-settings.json` denies `Agent(fork)` ([ADR 0036](0036-minimal-permission-rules.md)'s rules). The deny rule also holds where the environment settings cannot be used (Claude Code on Amazon Bedrock).
- **The limit, revised.** With roles in their own subagents and forks denied, a role starts with only what the orchestrating session writes in its prompt. What is left of ADR 0101's limit:
  - the prompt is still written by the orchestrating agent, which has read the maintainer's messages; the skills say what to give each role, and the reviews still see what their inputs show (the test report's quote of an accepted fail, QA's commits that leave tests out);
  - the settings stop forks only in the sessions that use them: a session started without the recommended rules and settings can still fork, and the skills' words are then all that stops it;
  - a back-translation subagent still has the session's tools, so it could open the client's original, which `localize` keeps under `.keyturn/i18n/inbound/`; nothing but its prompt keeps it from doing so until the translation subagent with fewer tools, or the sandbox, exists (#119).

Tried on Claude Code 2.1.352, headless, with a code word in the parent's message: with no settings, a fork started and knew the word; with only `environment-settings.json`, there was no fork type to start; with only the `Agent(fork)` deny rule, the start was refused by that rule; and an Agent call with no type started a subagent that did not know the word.

## Reasons

- A fork is the one way a subagent gets the parent conversation, and the run's symptoms (quotes of messages never given) match it; naming the kind and denying the other closes it on both sides.
- The skills stay tool-neutral: they say what the context must not hold, and the adapter says which Claude Code feature gives it ("Separate the 'what' from the 'who'" in [`docs/design/architecture.md`](../design/architecture.md)).
- Claude Code applies deny rules itself, in every permission mode and inside subagents, so a fork the agent starts by mistake is refused (tried, below).

## Consequences

- `deliver`, `localize`, the `pm` and `architect` definitions, the adapter's README, both settings files, and their tests change; `docs/trying-locally.md` has a trial with a code word.
- A person who does not use the recommended settings is protected only by the skills' words, as before for every other rule in those files.
- The run's transcripts were not checked, so a fork is the likely cause, not a proven one: the trial in `docs/trying-locally.md` checks it in an interactive session.
- A role that wants context it was not given (a message of the maintainer) no longer finds it; the maintainer passes what a role needs as a decision that `resume` records ([ADR 0101](0101-accepted-fails-and-requests-in-history.md)).
