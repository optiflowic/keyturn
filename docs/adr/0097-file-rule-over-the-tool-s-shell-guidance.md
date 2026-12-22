# 0097. The roles' file rule wins over the tool's shell guidance, and the recommended rules deny the shell's file commands

- Status: accepted
- Date: 2026-12-22
- Relates to: [0036](0036-minimal-permission-rules.md), [0041](0041-agents-push-task-branches-and-open-pull-requests.md), [0088](0088-credentials-kept-from-agents-and-the-processes-they-start.md)

## Context

Every role reads, searches, writes, and changes files with the file operations of the tool it runs in, never through the shell ([ADR 0059](0059-roles-write-through-file-operations-and-never-delete-recursively.md), [ADR 0080](0080-roles-read-and-search-files-through-file-operations.md)). In the run of #63, across four sessions, every role broke the rule anyway: `cat`, `grep`, `sed -n`, `tail`, and `git show | grep` to read and search, and `sed -i`, Python scripts, here-documents, and `printf >` to write (#252). It went on after the orchestrating agent wrote in each role's prompt that the skill's rule wins.

A likely cause is Claude Code's auto mode, which adds to every context, the subagents' included, that the shell is fine for reading files with `cat`, `head`, or `sed -n`, searching with `grep` and `find`, and making small changes with `sed` or here-documents. The roles quoted it and said they did not follow it, but used the shell. The skills are written for every tool, so they cannot name one tool's guidance ([Architecture](../design/architecture.md)).

The same run showed a second, related problem: a subagent's report, a back-translation the client was about to confirm, came back with a block of the harness's text in it (`<system-reminder>`). Nobody followed it, but a client who confirms a back-translation must confirm a translation, and nothing else ([ADR 0013](0013-confirming-translations-into-english.md)).

## Options considered

1. **Say it in each subagent definition, back it with deny rules in the recommended permission rules, and have `localize` discard a back-translation that holds anything but the translation**: the definitions are Claude Code's own, so they can name auto mode; a deny rule stops the command whatever the model was told; the back-translation is redone, not cleaned up. The rules are the person's, and they apply to the whole session, so the person's own shell reads in that project are denied too.
2. **A `PreToolUse` hook that denies the commands only in the roles' subagents**: narrower, and a hook is a safety guardrail ("Gates" in [Architecture](../design/architecture.md)). But a hook is always on while the plugin is enabled, in every project, and it would have to parse every command (pipes, redirections, here-documents) to tell a read from the commands the skills name; the deny rules already match each part of a compound command.
3. **Only the sentence in the definitions**: the orchestrator already wrote it in every prompt in the run, and the roles still used the shell.

## Decision

Option 1.

- Each subagent definition in `adapters/claude/agents/` says that the skill's rule on files (for `pm-delivery`, the rule `deliver` gives it) wins over the tool's general guidance on using the shell, names auto mode's suggestion as the example, and names the file tools to use: Read, Grep, Glob, Edit, and Write. Every definition has all five.
- `adapters/claude/permission-settings.json` denies `cat`, `head`, `tail`, `sed`, `awk`, `grep`, `egrep`, `fgrep`, `rg`, `find`, `tee`, and `perl -i` / `perl -pi`. The commands the skills name (keyturn's scripts, `git`, including `git grep` and `git show`, the gate, and the part's tools) stay allowed. A redirection (`>`, `printf >`, a here-document into a file) cannot be matched by a rule; the rule in the skills and the definitions covers it.
- `localize`'s "Writing into English": when a back-translation comes back with anything but the translation (a tagged block such as `<system-reminder>`, or words addressed to the translator), it is discarded whole and done again in a new context, never shown to the writer and never edited into shape.

## Reasons

- ADR 0036 kept the recommended rules minimal so that they would not get in the way of the skills, and ADR 0041 and ADR 0088 added only what guards the remote and the credentials. These rules get in the way of no skill either (no skill tells a role to run them), and they guard a rule every role already has; what they cost falls on the person's own sessions, and the README says so.
- A deny rule holds whatever guidance the context carries; the sentence in the definitions tells the role why, and which tool to use instead, so that a denied command is not retried in another form (each definition already says not to).
- The deny rules match the commands as Claude Code splits a compound command, so `git show <commit>:<path> | grep x` is denied for its `grep` while `git show` alone runs. That is what the rule asks: read the file with Read.
- Discarding a back-translation costs one more small translation; editing one could leave part of the inserted text, or cut part of the translation, and the client would confirm it.

## Consequences

- In a project with the recommended rules, the person's own Claude Code sessions are denied the same commands. The adapter's README says so; a person who does not want it removes those rules (the roles then rely on the sentence alone).
- A profile's tools run by the gate are not affected: the gate runs them as its own subprocesses.
- If a skill ever needs one of these commands, it must use a file operation instead, or this ADR is revisited.
- The rules are a partial guard: a path (`/usr/bin/grep`), a wrapper (`command`, `env`, `xargs`), other flag orders of `perl`, and an interpreter (`python3 -c`) get round them, as does a redirection. The sentence in the definitions carries those cases.
- `Bash(find * -delete)` and `Bash(find * -delete *)` (ADR 0059) are now covered by `Bash(find *)`; they stay, so that removing these rules keeps the guard against recursive deletes.
- A hook (option 2) stays possible if the deny rules prove too broad for the person's own work.
