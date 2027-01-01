# 0149. The settings check reads every managed settings source

- Status: accepted
- Replaces part of: [0125](0125-a-script-checks-the-credential-settings-at-the-start-of-each-session.md) (that a managed settings file it cannot read stops the check, and that `managed-settings.json` is the only managed source it reads)
- Date: 2027-01-02

## Context

`check_settings.py` ([ADR 0125](0125-a-script-checks-the-credential-settings-at-the-start-of-each-session.md)) and `start_session.py` ([ADR 0132](0132-agents-commands-run-in-the-tool-s-sandbox-in-strict-mode.md)) read the user's and the project's settings files and one managed file, `managed-settings.json`. Claude Code takes managed settings from more places, and a managed key wins over every other settings file, the session's included: a value such as `sandbox.allowUnsandboxedCommands: true`, or `allowManagedPermissionRulesOnly`, set in one of the others weakens the sandbox or the deny rules unseen (#376).

Claude Code's documentation ("Managed settings", "Server-managed settings", "Settings"; checked on Claude Code 2.1.352) names, for macOS and Linux:

1. Server-managed settings, fetched from Anthropic at startup and cached in `remote-settings.json` in Claude Code's folder (`~/.claude`, or `CLAUDE_CONFIG_DIR`), applied from the cache for 24 hours.
2. On macOS, configuration profiles (MDM) of the preference domain `com.anthropic.claudecode`, with the keys of `managed-settings.json`. The documentation names the domain, not a file: macOS keeps a managed domain's settings in `/Library/Managed Preferences/` (the computer's) and in a folder of the user's name there, which is keyturn's reading, not the documentation's.
3. `managed-settings.json` (`/Library/Application Support/ClaudeCode/`, `/etc/claude-code/`).
4. `managed-settings.d/*.json` beside it, merged after it in alphabetical order; hidden files and other names are ignored.

By default (`managedSourcesBehavior: "first-wins"`), only the highest of these that sets a policy key applies; `"merge"` combines them. Windows sources (the registry) are not listed: keyturn's scripts run on macOS and Linux only.

## Options considered

1. **Read each source as if it applied, and say which could not be read**: the check stops on a weakening value in any of them, and a source it cannot read is named, not a stop.
2. **Work out which source Claude Code applies**, as `first-wins` or `merge` does, and check that one only: closer to Claude Code, but it copies rules that change between versions, and a wrong copy passes a weakening value.
3. **Stop on a source it cannot read**: an organization can keep its settings from its users, so the person could not start at all.

## Decision

Option 1.

- The check reads, highest first, the server-managed settings' cache, the configuration profiles under `/Library/Managed Preferences/` (the computer's, and the user's folder there, on macOS), the managed file, and its drop-ins. In the cache it checks the whole file, and a `settings` object in it too, since the cache's layout is not documented.
- Each is checked as the managed file was, for a weakening value and a value over the session's strict ones.
- For the deny rules, which must be there, the stricter reading is the other way. The sources form three groups, highest first: the server-managed settings, the configuration profiles, and the managed file with its drop-ins (which Claude Code merges). Only the rules of the highest group that sets a policy key count (a key that only chooses how the sources combine is not one): in the file's group, every file's rules; of the two configuration profiles, when both set deny rules, only the rules in both, since one may stand for the other. When a group above it has a source the check cannot read, no managed rule counts, since that group may be the one that applies. The user's and the project's rules count unless the applied group sets `allowManagedPermissionRulesOnly`. With `managedSourcesBehavior: "merge"` (set by a source, and `"first-wins"` by none), Claude Code merges the groups, with the strictest lock: every group's rules count then, and a lock in any source stops the user's and the project's from counting. When the sources disagree, the stricter of each: the first group's rules, and a lock set anywhere.
- In the server-managed settings' cache, the whole file is checked for a weakening value, and the policy and the rules are read from its `settings` object when it has one, so that the cache's own fields are not taken for a policy.
- The sources not read are named by `check_settings.py` and `start_session.py` only; `run_role.py`'s check of the sandbox does not repeat them, since `deliver` takes them from `check_settings.py`'s output.
- A source that is there but cannot be read (a file it may not open, a folder it cannot list, a file that is not JSON or not a property list, `permissions` in a form Claude Code would not read, or a user with no login name for the user's profile) does not stop it: `check_settings.py` prints `managed settings not checked: <why>` for each and `start_session.py` says it too; the delivery report then says the sandbox's settings were not fully checked, and which source.
- Server-managed settings that were never cached on the computer cannot be seen, nor a domain's settings given other than by a configuration profile; and a cache Claude Code no longer applies (older than 24 hours, or of another account) is checked as if it applied. The README says so.

## Reasons

- Checking every source for a weakening value as if it applied, and counting only the applied source's deny rules, is stricter than Claude Code, never looser: a value in a source Claude Code skips stops the check without need, which the person fixes with the organization, but no weakening value in a source it can read, and no rule Claude Code would not apply (but for a stale cache), passes. A weakening value in a source it cannot read passes, named.
- A setting kept from the user is the organization's to keep (the issue leaves changing it out of scope); naming it is what the person and the client can act on.

## Consequences

- `check_settings.py`, `start_session.py`, their tests (with made-up files only), the adapter's README, and `deliver`'s reference for the delivery documents change.
- When Claude Code's documentation adds a managed source, the check and this list change with it.
