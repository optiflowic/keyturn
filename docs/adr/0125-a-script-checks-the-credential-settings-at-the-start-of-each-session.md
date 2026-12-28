# 0125. A script checks the credential settings at the start of each session, without reading a credential

- Status: accepted
- Date: 2026-12-28
- Relates to: [0088](0088-credentials-kept-from-agents-and-the-processes-they-start.md), [0020](0020-tool-specific-files-in-adapters.md)

## Context

[ADR 0088](0088-credentials-kept-from-agents-and-the-processes-they-start.md) keeps the person's credentials from the agents in two ways. Deny rules in the person's settings stop the file tools. `adapters/claude/environment-settings.json`, passed with `claude --settings`, keeps the processes from finding them. Nothing checked that either was in place. A session started without them runs as before, and every delivery report says that it was not checked (#258).

The maintainer decided that the check never has a role read a credential file. If the rule were missing, the read would succeed and show the value. A script checks the settings instead.

## Options considered

1. **A role tries to read a denied location.** It tests the rule as it really applies, but a missing rule exposes the credential. Refused by the maintainer.
2. **A script reads the settings files Claude Code reads, and the session's environment.** It never opens a credential. It can miss a rule given in a way it does not read, such as a `--settings` file's `permissions` or a rule Claude Code would match more widely than the script does. In those cases it stops, never passes falsely.
3. **No check; the report keeps saying it was not checked.** Nothing is built, and nothing is known.

## Decision

Option 2, by the maintainer's decision.

- `adapters/claude/scripts/check_settings.py` checks two things.
  - **The environment.** Every variable `environment-settings.json` sets has that value in the session's commands. It is skipped, and says so (`environment not checked: ...`), when `CLAUDE_CODE_USE_BEDROCK` is set, since the file is not used then. It never prints a variable's value.
  - **The deny rules.** Every `Read` and `Edit` rule of a location under the home folder in `permission-settings.json` is in `permissions.deny` of a settings file Claude Code reads: the managed settings, the user settings (under `CLAUDE_CONFIG_DIR` when set), and the project's shared and local settings. The same rule counts, written with `~/` or as the absolute `//` path, and so does a rule ending in `/**` on a folder that holds it.
- Exit 0 when both are in place. Exit 1 with one `missing:` line for each thing missing, and what to do. Exit 2 when it cannot check (a settings file that is not JSON).
- `deliver` runs it when a task starts (`references/starting-a-task.md`, item 1), and `resume` runs it before it resumes a task that is not done (item 2 of its step 3). On exit 1 or 2, each stops before anything else, with what it printed. The skills name it as "the adapter's check of the credential settings", so they stay tool-neutral (ADR 0020). A tool whose adapter has none goes on, and the delivery report says the settings were not checked.
- The delivery report no longer lists the credential settings as not checked, since each session of the task passed the check. It still says so for a tool with no check, and says that the environment was not checked when the check prints `environment not checked`.

## Reasons

- It meets the maintainer's limit: no credential is opened, by the script or by a role.
- The check reads what Claude Code reads, so a session the rules do not protect stops before any role runs.
- A miss stops the task and names what to add; it never lets a task go on that the settings do not cover.

## Consequences

- A rule given only in a `--settings` file, or written in a form the script does not read as covering, makes the check fail. The person moves it to the user or project settings, as the adapter's README already says.
- The check cannot see whether Claude Code applies a rule (for example, a rule a later version reads differently). Only the sandbox (#119) removes that dependence.
- Tasks started before this version did not run the check. Their reports were written before it existed, so they still say that it was not checked.
