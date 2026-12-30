# 0137. The usage records are out of the agents' reach: the sandbox for their commands, deny rules for the file tools

- Status: accepted
- Date: 2026-12-30

## Context

The usage limits ("Guardrails" 5, [ADR 0023](0023-releasing-usage-stops.md)) read two records: `usage.json`, which the status line writes, and `usage-release.json`, which a person's `usage.py release` writes. Both are in `~/.keyturn/`, or next to `KEYTURN_USAGE_FILE` when it is set. An agent that writes a made-up record, or deletes one, lifts a stop. The safety hook denies the plain ways to name `usage-release.json`, but not every way, and not `usage.json` (#111).

In Claude Code's sandbox ([ADR 0132](0132-agents-commands-run-in-the-tool-s-sandbox-in-strict-mode.md)), sandboxed commands write only in the working directory, `$TMPDIR`, and the folders the settings add. Tried on macOS: a write to `~/.keyturn/` was refused. The status line and the hooks run outside the sandbox (documented), so they still write the records. The Edit and Write tools are not sandboxed: only a deny rule stops them.

## Options considered

1. **The sandbox for the commands, and `Edit` deny rules for the file tools.** Nothing new to build: the records stay where they are, outside every folder the sandbox may write.
2. **Signed records**, which the hook checks. It would hold even outside the sandbox, but needs a key that the agents cannot read, which is the same problem again.

## Decision

Option 1, by the maintainer's decision, and #111 closes with it.

- The sandbox's write list never includes `~/.keyturn/`. The only folder it adds outside the working directory is the gate's cache ([ADR 0138](0138-the-gate-checks-out-the-base-and-the-head-in-shared-clones.md)).
- `permission-settings.json` denies `Edit(~/.keyturn/**)` (which also covers the Write tool). The project's sandbox file, which holds what the maintainer approved for the sandbox ([ADR 0133](0133-the-sandbox-s-network-allow-list-keyturn-s-hosts-and-the-project-s.md)), is under `~/.keyturn/` for the same reason.
- `KEYTURN_USAGE_FILE`, when it is set, must name a file outside every folder the sandbox may write: the working directory, `$TMPDIR`, the folders in `sandbox.filesystem.allowWrite`, and the folders the tool's documentation says sandboxed commands may write (for Claude Code, on 2026-12-30: `/tmp/claude` and `~/.npm/_logs`). `check_settings.py` checks that, and that an `Edit` deny rule covers its folder, and fails otherwise. It fails, for the same reason, when the working directory is the home folder or holds `~/.keyturn/` (or the folder of `KEYTURN_USAGE_FILE`), since sandboxed commands may write anywhere in the working directory. `adapters/claude/README.md` says so where it describes the variable.

## Reasons

- The records are already outside the folders the sandbox lets commands write, and the programs that must write them run outside the sandbox. So the sandbox closes the gap for every command without any change to how usage is recorded.
- A signed record (option 2) would need a key out of the agents' reach, which is what the sandbox provides anyway.

## Consequences

- An agent's command, and anything it starts, can no longer write, replace, or delete the records, except in a project whose container runtime's socket the maintainer opened ([ADR 0134](0134-docker-s-socket-only-for-a-project-that-needs-it-with-the-maintainer-s-approval.md)): a container can mount `~/.keyturn/` and change them. The delivery report's line for the open socket says so. The file tools are held by a deny rule only, which applies in every permission mode and in subagents.
- `usage.py release`, run by a person in a terminal of their own, and the status line work as before.
- `adapters/claude/README.md` no longer lists writing or deleting the usage file among what is not caught, once the settings are in (the next pull request of #119).
