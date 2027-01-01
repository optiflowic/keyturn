# 0125. A script checks the credential settings at the start of each session, without reading a credential

- Status: accepted; that a managed settings file it cannot read stops the check (exit 2), and that it reads `managed-settings.json` alone of the managed sources, replaced by [0149](0149-the-settings-check-reads-every-managed-settings-source.md)
- Date: 2026-12-28
- Replaces part of: [0088](0088-credentials-kept-from-agents-and-the-processes-they-start.md) (that nothing checks the settings are in place)
- Relates to: [0052](0052-permission-rules-allow-the-github-scripts.md), [0020](0020-tool-specific-files-in-adapters.md)

## Context

[ADR 0088](0088-credentials-kept-from-agents-and-the-processes-they-start.md) keeps the person's credentials from the agents in two ways. Deny rules in the person's settings stop the file tools. `adapters/claude/environment-settings.json`, passed with `claude --settings`, keeps the processes from finding the AWS ones; it does not stop another cloud's SDK from finding its files, as ADR 0088 says. Nothing checked that either was in place. A session started without them runs as before, and every delivery report says that it was not checked (#258).

The maintainer decided that the check never has a role read a credential file. If the rule were missing, the read would succeed and show the value. A script checks the settings instead.

## Options considered

1. **A role tries to read a denied location.** It tests the rule as it really applies, but a missing rule exposes the credential. Refused by the maintainer.
2. **A script reads the settings files Claude Code reads, and the session's environment.** It never opens a credential. It can miss a rule given in a way it does not read, such as a `--settings` file's `permissions` or a rule Claude Code would match more widely than the script does. In those cases it stops. It can also pass when Claude Code would not apply a rule it reads (see Consequences).
3. **No check; the report keeps saying it was not checked.** Nothing is built, and nothing is known.

## Decision

Option 2, by the maintainer's decision.

- `adapters/claude/scripts/check_settings.py` checks two things.
  - **The environment.** Every variable `environment-settings.json` sets has that value in the session's commands. It is skipped, and says so (`environment not checked: ...`), when `CLAUDE_CODE_USE_BEDROCK` is on (`1`, `true`, `yes`, or `on`), since the file is not used then. It never prints a variable's value.
  - **The deny rules.** Every `Read` and `Edit` rule of a location under the home folder in `permission-settings.json` is in `permissions.deny` of a settings file Claude Code reads: the managed settings, the user settings (under `CLAUDE_CONFIG_DIR` when set), and the project's shared and local settings. It runs from the repository's root, where keyturn's sessions start, and refuses to run from another folder. When the managed settings set `allowManagedPermissionRulesOnly`, only their rules count. A `permissions` or `deny` of another form than Claude Code reads cannot be checked (exit 2). The same rule counts, written with `~/` or as the absolute `//` path, and so does a rule ending in `/**` on a folder that holds it.
- An allow rule names the command with no argument, as for the other scripts `deliver` runs (ADR 0052).
- Exit 0 when both are in place. Exit 1 with one `missing:` line for each thing missing, and what to do. Exit 2 when it cannot check (a settings file that is not JSON).
- `deliver` runs it when a task starts (`references/starting-a-task.md`, item 1), and `resume` runs it after it checks out the branch of a task that is not done (item 3 of its step 3). On exit 1 or 2, each stops before anything else, with what it printed. `deliver` runs it again before the delivery documents are written; there a failure stops the task as an `error` that can continue `now`, and `resume` runs the check before it goes on. The skills name it as "the adapter's check of the credential settings", so they stay tool-neutral (ADR 0020). A tool whose adapter has none goes on, and the delivery report says the settings were not checked.
- The delivery report no longer lists the credential settings as not checked, since each session that ran a role passed the check. `deliver` runs it again before the report is written, and the report says that the environment was not checked when it prints `environment not checked`. It still says so for a tool with no check.

## Reasons

- It meets the maintainer's limit: no credential is opened, by the script or by a role.
- The check reads what Claude Code reads, so a session whose settings files lack the rules stops before any role runs, except in the cases Consequences lists where Claude Code does not apply what the files say.
- A miss it finds stops the task and names what to add.

## Consequences

- A rule given only in a `--settings` file, or written in a form the script does not read as covering, makes the check fail. The person moves it to the user or project settings, as the adapter's README already says.
- Nothing records that a check passed: the report relies on the procedure. A task started before this version and resumed after it ran its first steps unchecked, and its report does not say so.
- Where it can pass although Claude Code would not apply the rules: a session started with `claude --setting-sources` that leaves out the user or project settings, a settings file Claude Code drops as invalid but the script reads, and `allowManagedPermissionRulesOnly` set by managed settings the script does not read (an MDM profile, the Windows registry, or settings the server manages): it reads only the managed settings file.
- A session on Amazon Bedrock skips the environment, and the report says so only when the last check, before the documents, was skipped: a task resumed after it in a session that is not on Bedrock leaves no trace of the skip, since nothing records a check.
- The check cannot see whether Claude Code applies a rule (for example, a rule a later version reads differently). Only the sandbox (#119) removes that dependence.
