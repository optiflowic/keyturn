# 0143. The plugin's folder is denied with an `Edit` rule alone

- Status: accepted
- Date: 2026-12-30
- Supersedes: in [0052](0052-permission-rules-allow-the-github-scripts.md), the `Write(/<path to the keyturn plugin>/**)` deny rule

## Context

[ADR 0052](0052-permission-rules-allow-the-github-scripts.md) denies edits to the plugin's folder with two rules, `Edit(/<path to the keyturn plugin>/**)` and `Write(/<path to the keyturn plugin>/**)`, so that an agent cannot change a script the allow rules let run.

In a session started by the start script (#119), Claude Code warned that the `Write` rule "is not matched by file permission checks — only Edit(path) rules are". Its documentation on permissions (https://code.claude.com/docs/en/permissions, read on 2026-12-30) says: "Claude Code checks file permissions against `Edit(path)` and `Read(path)` rules. It accepts a rule with a path other than `*` for one of the tools below but doesn't match a read, search, or edit against it", and "`Edit` rules apply to all built-in tools that edit files", with "use `Edit(docs/**)` in place of `Write(docs/**)`". Tried in a scratch project with only the `Edit` deny rule for a folder, the Write tool's call to create a file there was refused ("File is in a directory that is denied by your permission settings").

## Options considered

1. **Drop the `Write` rule**: the `Edit` rule alone denies the Write tool too, and the warning goes away.
2. **Keep it**: it does nothing, and the warning on every start makes a real warning easier to miss.

## Decision

Option 1, by the maintainer's decision: `adapters/claude/permission-settings.json` denies the plugin's folder with `Edit(/<path to the keyturn plugin>/**)` alone.

## Reasons

- The documentation and the trial agree that the `Edit` rule covers the Write tool.
- A rule that does nothing suggests a protection that is not there.

## Consequences

- A person who copied the rules may keep the old `Write` rule; it does nothing, and Claude Code warns about it.
