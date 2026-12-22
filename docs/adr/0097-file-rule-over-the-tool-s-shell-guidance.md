# 0097. The roles' file rule wins over the tool's shell guidance, and a back-translation with other text in it is redone

- Status: accepted
- Date: 2026-12-22

## Context

Every role reads, searches, writes, and changes files with the file operations of the tool it runs in, never through the shell ([ADR 0059](0059-roles-write-through-file-operations-and-never-delete-recursively.md), [ADR 0080](0080-roles-read-and-search-files-through-file-operations.md)). In the run of #63, across four sessions, every role broke the rule anyway: `cat`, `grep`, `sed -n`, `tail`, and `git show | grep` to read and search, and `sed -i`, Python scripts, here-documents, and `printf >` to write (#252). It went on after the orchestrating agent wrote in each role's prompt that the skill's rule wins.

A likely cause is Claude Code's auto mode, which adds to every context, the subagents' included, that the shell is fine for reading files with `cat`, `head`, or `sed -n`, searching with `grep` and `find`, and making small changes with `sed` or here-documents. The roles quoted it and said they did not follow it, but used the shell. The skills are written for every tool, so they cannot name one tool's guidance ([Architecture](../design/architecture.md)).

The same run showed a second, related problem: a subagent's report, a back-translation the client was about to confirm, came back with a block of the harness's text in it (`<system-reminder>`). Nobody followed it, but a client who confirms a back-translation must confirm a translation, and nothing else ([ADR 0013](0013-confirming-translations-into-english.md)).

## Options considered

1. **Say it in each subagent definition, and have `localize` check each back-translation before it is written**: the definitions are Claude Code's own, so they can name auto mode and the file tools to use instead; nothing else changes.
2. **Option 1, and deny `cat`, `head`, `tail`, `sed`, `awk`, `grep`, `find`, `tee`, and `perl -i` in the recommended permission rules**: a deny rule holds whatever guidance the context carries. But a rule matches the command, not what it reads, so it also denies filtering a command's output (`go test ./... | tail -30`, `npm test | grep FAIL`), which no rule of the roles forbids; each definition says not to run a denied command in another form, so such a step would stop. It also goes beyond what the design has the adapter deny during the MVP: the push and merge commands and destructive ones ("4. The environment limits the damage" in [Guardrails](../design/guardrails.md)). It would apply to the person's own sessions in the project too.
3. **A `PreToolUse` hook that denies those commands only on files**: it would have to parse every command (pipes, redirections, here-documents) to tell a read of a file from a filter, and the plugin's hooks are for safety guardrails only.
4. **Only the prompts, as in the run**: they did not hold.

## Decision

Option 1.

- Each subagent definition in `adapters/claude/agents/` says that the skill's rule on files (for `pm-delivery`, the rule `deliver` gives it) wins over the tool's general guidance on using the shell, names auto mode's suggestion as the example, and names the file tools to use: Read, Grep, Glob, Edit, and Write. Every definition has all five, and a test checks both.
- `localize`'s "Writing into English": before a back-translation is added, it is checked to hold nothing that is not a translation of the English (a tagged block such as `<system-reminder>`, or words addressed to the translator). One that does is discarded whole, never written or shown, and done again in a new context; when the second one does too, the person is told that it could not be made, without either being shown. Each back-translation in the correction loop gets the same check.

## Reasons

- The definitions are the one place keyturn can name a tool's guidance, and they are loaded at every role's start, before the guidance is followed.
- Discarding a back-translation costs one more small translation; editing one could leave part of the inserted text, or cut part of the translation, and the client would confirm it.
- Deny rules (option 2) need a decision on output filters and a change of the design's guardrails first; they are left for that decision (#252).

## Consequences

- The rule still rests on the model following its definition; if the next run shows roles still using the shell for files, option 2 or 3 is decided with the cases above.
- Text in the English that is itself a tag (for example, code kept unchanged) is a translation of the English, and passes the check.
