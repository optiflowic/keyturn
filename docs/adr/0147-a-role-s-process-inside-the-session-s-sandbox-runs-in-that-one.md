# 0147. A role's process inside the session's sandbox runs in that one, and the script checks the usage and gives the skill itself

- Status: accepted
- Date: 2027-01-01
- Replaces part of: [0108](0108-reviews-and-back-translations-run-in-a-separate-process.md) (that the process gets `environment-settings.json` as it is; that the skill starts as `/keyturn:<skill>` and the run counts only when the transcript shows it loaded; that the script records the windows in the usage file for the hook, and that a run counts only when a window was recorded); [0132](0132-agents-commands-run-in-the-tool-s-sandbox-in-strict-mode.md) (that every Claude Code process started with `environment-settings.json` turns its own sandbox on: a role's process started inside the session's sandbox runs in that one instead)
- Relates to: [0023](0023-releasing-usage-stops.md), [0123](0123-qa-runs-in-a-separate-process.md), [0133](0133-the-sandbox-s-network-allow-list-keyturn-s-hosts-and-the-project-s.md), [0137](0137-the-usage-records-are-out-of-the-agents-reach.md)

## Context

The first end-to-end trial of #119 started `qa` with `run_role.py` in a session that `start_session.py` started. It ended in 11 seconds and did not count: "the process reported no usage", and "the transcript does not show the skill loaded". Short trials on Claude Code 2.1.352, macOS, found three causes (#380):

- **Two sandboxes.** The script gives the inner `claude -p` `environment-settings.json`, with `sandbox.enabled` and `failIfUnavailable` on. Inside the session's sandbox, the inner process cannot start a sandbox of its own: its socket is refused (`listen EPERM ... srt-mux-<pid>.sock`). Every Bash command then fails with "Sandbox is required but failed to initialize", and the role gives up within seconds. With the inner sandbox off, the same `echo ok` ran, inside the session's sandbox: a process started from a sandboxed command inherits it.
- **The usage file.** The script writes each `rate_limit_event`'s windows to `~/.keyturn/usage.json` for the hook. The sandbox denies that write, as [ADR 0137](0137-the-usage-records-are-out-of-the-agents-reach.md) wants. The process did report its usage, and the run counted it as none.
- **The transcript.** The script checked that the skill loaded by reading the process's transcript under `~/.claude/projects/`. The sandbox denies writes there too, so there was no transcript. The `stream-json` output does not show a skill's text either: with and without `--replay-user-messages`, it shows only the command's name.

Inside the sandbox, the inner process's hooks still run, the plugin's usage hook among them, and can read the usage file; they cannot write `~/.claude/session-env/`, and a hook that makes a file in the system's own temporary folder (`/var/folders/...` on macOS, not the sandbox's `$TMPDIR`) fails. The process can reach `api.anthropic.com` through the session's proxy. A telemetry host Claude Code calls (`http-intake.logs.us5.datadoghq.com`) is refused, and the runs do not need it.

## Options considered

1. **Let the inner sandbox start inside the outer one**, by allowing its socket and folders in the session's settings. It widens the session's sandbox for every command to fix one script, and whether a nested sandbox then works is not documented.
2. **Run the roles' processes outside the sandbox**, started by the start script or a helper outside it. It would undo the sandbox for the roles that judge the work, and need a way for the session to ask something outside to start a process.
3. **One sandbox: the session's.** Inside it, the script starts the process with its own sandbox off, after checking that the sandbox it runs in is real. The script checks the usage itself instead of writing it for the hook, and gives the skill's text in the input instead of reading a transcript.

## Decision

Option 3.

- **One sandbox.** When `run_role.py` runs inside the start script's sandbox, the process gets `environment-settings.json` with its own sandbox turned off and everything else as it is. The whole `sandbox` object becomes `{"enabled": false}`: its strict mode, hosts, and hidden locations are the session's sandbox's to hold, with the checks below. It runs in the session's sandbox, which it inherits, so what its commands may write and reach is what the session's commands may. Outside any sandbox, the process gets `environment-settings.json` as before, and starts its own. The person's deny rules apply either way, as Claude Code reads them itself; the environment, the removed variables, and the empty `gh` folder are as before.
- **"Inside" is checked, not believed.** A variable claims it: `KEYTURN_SANDBOX_SETTINGS`, which the start script sets, or `SANDBOX_RUNTIME`, which the sandbox sets. Before it starts the role, the script checks what the sandbox must refuse: creating a file in `~/.keyturn/` (refused by the system), a tunnel to a host that no keyturn session allows (`example.com`, asked of the sandbox's proxy on this machine, refused), and a connection that does not go through the proxy (to an address of TEST-NET-1, refused by the system). The system's refusal counts in the forms macOS's sandbox gives (`EPERM`) and those a read-only mount or a network namespace gives (`EACCES`, `EROFS`, `ENETUNREACH`, `ENETDOWN`, `EHOSTUNREACH`), as on Linux, where it is not tried yet; a connection that only times out does not count. When one is not refused, or cannot be tried (a missing `~/.keyturn/`, which the start script creates, among them), it starts nothing and exits 2. A claim alone never turns the inner sandbox off, and a run outside any sandbox with neither variable set works as before.
- **The usage stop in the script.** For each `rate_limit_event`, the script checks the windows against the hook's hard limit (`KEYTURN_HARD_LIMIT`, or 90), with what the usage file holds for a window the report leaves out, and honors a person's `usage.py release` as the hook does ([ADR 0023](0023-releasing-usage-stops.md)). At the limit it stops the role at once, and the run does not count. Before it starts the role, it checks the usage file the same way, and starts nothing when a window there is already at the limit, as the hook would deny the first tool call. Inside the sandbox it writes nothing under `~/.keyturn/`; outside, it still records the windows for the hook, and a failed write no longer makes the run not count, since the script checks them itself. A report counts as a report either way. The rules stay: a run with no report for 15 minutes is stopped, and one with none does not count, for a process signed in with the plan.
- **The skill in the input.** The role's input starts with its skill's whole `SKILL.md` (without its frontmatter), read from the plugin the script belongs to, in a block its text cannot close, with the skill's base directory. The script's prompt follows it. The skill is no longer started as `/keyturn:<skill>`, and nothing reads a transcript. `~/.claude/projects/` stays unwritable.
- **What a run that does not count shows.** Before its summary line, the script prints the role's answer and the errors the process reported (failed tool calls, and the result's errors), each on a line of its own (`run_role: answer: ...`, `run_role: error: ...`), cut at 300 characters and 40 lines. The values of variables whose names say they hold a secret, a user and password in an address (as in the sandbox's proxy variables), and the common token forms are replaced with `[hidden]`. The summary line stays the last, for `deliver` to copy.
- **No telemetry host.** `datadoghq` is not added to the allowed hosts.

## Reasons

- One sandbox is what the session's commands already run in, tried and checked by `check_settings.py`; a role's commands get no more and no less. A nested sandbox does not start, and making it start would widen the session's.
- Checking what the sandbox refuses keeps a variable from turning a process's sandbox off outside it: an agent that sets the variable outside the sandbox can still write `~/.keyturn/`, and the check stops there.
- The script reads every report the process makes, so checking the limit there needs no file, and keeps the stop when nothing can be written. Taking the hook's limit and the person's releases keeps one rule for both.
- The skill's text in the input is certain and needs no output format or folder that Claude Code does not promise; the old check read a transcript format and a folder the sandbox denies.
- The answer and the errors on stderr show why a run did not count without reading the process's transcript, which no longer exists inside the sandbox.

## Consequences

- `run_role.py` and its tests, `usage.py` (the hook's stop as a function both use), the `qa` definition's line on its skill, `adapters/claude/README.md`, `docs/trying-locally.md` (a short trial of `run_role.py` inside the sandbox for `qa`, `review`, and `security-review`), and `deliver`'s `a-role-in-a-separate-process.md` change. The plugin's version is bumped.
- The check before each run adds up to a few seconds inside the sandbox, at most 5 seconds for each probe that is not refused at once.
- The skill's text now counts against the role's input on each run, as it did when loaded by the slash command.
- The inner process's hooks still cannot write `~/.claude/session-env/` inside the sandbox; a person's own hook that needs it fails there, as in the session.
- A review's or QA's process still loads the person's `CLAUDE.md`, settings, plugins, and hooks, as [ADR 0108](0108-reviews-and-back-translations-run-in-a-separate-process.md) says.
