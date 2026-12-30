# 0132. The agents' commands run in the tool's own sandbox, in strict mode, and the file tools stay under the permission rules

- Status: accepted
- Date: 2026-12-30

## Context

"Guardrails" 4 says that agents run in a sandbox with only the access they need, and that the network is limited to what the task needs. The MVP ran without one ([ADR 0025](0025-mvp-first.md)). Every delivery report says so under "What was not verified". Each gap #119 collected is closed only by a separation the OS enforces, not by a rule on a command's text: the person's credentials on the same machine ([ADR 0088](0088-credentials-kept-from-agents-and-the-processes-they-start.md)), the spellings a deny rule cannot list, the scripts the rules allow, which run what the agent can change, and the usage records (#111).

What Claude Code offers, from its documentation read on 2026-12-30 (`sandboxing`, `sandbox-reference`, `sandbox-setup`, `sandbox-environments`, `sandbox-troubleshooting`, and the `sandbox` settings in `settings-reference`), and what was tried on Claude Code 2.1.352 on macOS:

- The sandbox covers the Bash tool and every process its commands start, subagents' commands included. It does not cover the Read, Edit, and Write tools, hooks, MCP servers, or the status line, which run outside it.
- Sandboxed commands may write only in the working directory, `$TMPDIR`, and a few folders the documentation names, never in some files inside the working directory (`.git/hooks`, `.git/config`, `.claude`, `.mcp.json`). They reach only the hosts allowed, through a proxy that checks host names.
- The documentation says, in its own words: "Bash sandboxing isn't a security boundary. Anyone who can choose the commands Claude runs, for example through a malicious repository, can get around it." It recommends a container or virtual machine to limit what Claude Code itself can reach.
- `sandbox.allowUnsandboxedCommands: false` stops Claude from retrying a command outside the sandbox. `sandbox.failIfUnavailable: true` stops the session from starting when the sandbox cannot start, instead of running commands without it. `sandbox.network.strictAllowlist: true` refuses a host that is not listed, without asking. All three can be set in a `--settings` file: the documentation says so for the first and the third, and the trials started the sandbox with all three from one. A repository's own settings can neither turn `strictAllowlist` on or off nor undo `allowUnsandboxedCommands: false` set there.
- Tried in a session started with those three settings (`claude -p --settings <file>`): Git commits, branches, fetches, and pushes, the GitHub CLI, package downloads from allowed hosts, local ports, and `claude -p` inside the sandbox worked. A host not listed, writes to the home folder, and reads of `~/.ssh` were refused. The gate, Docker, and browsers did not work as they are ([ADR 0134](0134-docker-s-socket-only-for-a-project-that-needs-it-with-the-maintainer-s-approval.md), [ADR 0135](0135-browsers-run-outside-the-sandbox-and-the-tests-stay-inside.md), [ADR 0138](0138-the-gate-checks-out-the-base-and-the-head-in-shared-clones.md)).
- Codex has a sandbox of its own (`workspace-write`). It covers the file operations as well as the commands, but its local runs cannot allow hosts one by one.

## Options considered

1. **The tool's own sandbox for the commands, and the permission rules for the file tools.** It runs with Claude Code alone, and was tried. The file tools, hooks, and MCP servers stay outside it, and the documentation says it is not a complete barrier.
2. **Anthropic's sandbox runtime (`srt`) around the whole session.** It also covers the file tools, hooks, and MCP servers. It is in beta, and its settings may change.
3. **A container or a virtual machine, required.** It is the strongest separation. It is heavy to set up, and changes how the person works on every project.

## Decision

Option 1, by the maintainer's decision. "Guardrails" 4 keeps the rule for any tool: the agents' commands, and every process they start, run in a sandbox the OS enforces. What carries it out is in each adapter ([ADR 0020](0020-tool-specific-files-in-adapters.md)).

- **Claude Code's sandbox, in strict mode.** `adapters/claude/environment-settings.json` turns it on with `sandbox.enabled`, `sandbox.failIfUnavailable: true`, `sandbox.allowUnsandboxedCommands: false`, and `sandbox.network.strictAllowlist: true`. It lists no `excludedCommands`. Unattended runs must neither stop to ask nor run a command outside the sandbox.
- **Where the settings live.** In the same file, which only the sessions that run keyturn get, with `claude --settings <file>` ([ADR 0088](0088-credentials-kept-from-agents-and-the-processes-they-start.md)). The person's other sessions do not change. Some values differ by machine and by project, and a settings file cannot work them out: the platform's certificate file ([ADR 0133](0133-the-sandbox-s-network-allow-list-keyturn-s-hosts-and-the-project-s.md)), the gate's cache folder as the machine resolves it ([ADR 0138](0138-the-gate-checks-out-the-base-and-the-head-in-shared-clones.md)), an empty folder for `gh`'s configuration ([ADR 0136](0136-the-sandbox-hides-the-credential-locations-too.md)), and the project's hosts and approved exceptions ([ADR 0133](0133-the-sandbox-s-network-allow-list-keyturn-s-hosts-and-the-project-s.md), [ADR 0134](0134-docker-s-socket-only-for-a-project-that-needs-it-with-the-maintainer-s-approval.md)). So a script in the adapter starts keyturn's sessions. It writes the session's settings file from `environment-settings.json`, the project's sandbox file (what the maintainer approved for the project, kept under `~/.keyturn/`, out of the agents' reach, [ADR 0137](0137-the-usage-records-are-out-of-the-agents-reach.md)), and those values. Whatever needs the maintainer's approval, it shows on the screen and asks yes or no, then writes the answer in the project's sandbox file: the maintainer never edits the file by hand. It starts what runs outside the sandbox ([ADR 0135](0135-browsers-run-outside-the-sandbox-and-the-tests-stay-inside.md)), then `claude --settings <that file>`. A repository's own settings cannot add hosts under `strictAllowlist`, so nothing a project commits changes the list.
- **The file tools** stay under the permission rules ([ADR 0041](0041-agents-push-task-branches-and-open-pull-requests.md), [ADR 0052](0052-permission-rules-allow-the-github-scripts.md), [ADR 0088](0088-credentials-kept-from-agents-and-the-processes-they-start.md)), which the sandbox does not replace.
- **The check.** `check_settings.py` ([ADR 0125](0125-a-script-checks-the-credential-settings-at-the-start-of-each-session.md)) also checks that the sandbox is on in the session, with these settings in effect: strict mode, no excluded commands, keyturn's hosts, no setting that weakens it (`enableWeakerNetworkIsolation`, `sandbox.credentials.preset: "none"`, a socket the maintainer did not approve), and the locations of [ADR 0136](0136-the-sandbox-hides-the-credential-locations-too.md) hidden. It never reads a credential. A task does not start or resume without it, as for the credential settings.
- **A stronger choice.** `adapters/claude/README.md` says that a container or a virtual machine also limits the file tools, hooks, and MCP servers, and how to run keyturn in one. It is offered, not required.
- **What is said about the limits.** The project's `README.md` and every delivery report quote the documentation's own sentence that the sandbox is not a security boundary, and list what stays outside it: the file tools (held by the permission rules only), hooks, and the exceptions a project was allowed ([ADR 0134](0134-docker-s-socket-only-for-a-project-that-needs-it-with-the-maintainer-s-approval.md), [ADR 0135](0135-browsers-run-outside-the-sandbox-and-the-tests-stay-inside.md)). The "no sandbox" line goes from the report once a task runs inside the sandbox.

## Reasons

- It closes, for every command and what it starts, the gaps that the permission rules cannot: the spellings a rule does not list, a program that opens a file itself, writes to `.git/hooks` and `.git/config` that an allowed script would run, and hosts nobody allowed.
- It works with Claude Code as it is, and was tried. Option 2 is in beta; option 3 would change how the person works on every project, for a protection that option 1 offers as a choice.
- Strict mode leaves no command outside the sandbox: an unattended run cannot answer a prompt, and a retry outside it would undo the sandbox.
- Keeping the settings in the file passed to keyturn's sessions keeps the person's own sessions as they are, as ADR 0088 decided for the environment.

## Consequences

- The adapter's settings, the check, the README, and the trials in `docs/trying-locally.md` come in the next pull request of #119. Until then, agents still run without a sandbox, and the delivery report says so.
- Commands that wrote outside the working directory and `$TMPDIR` now fail. On macOS, `mktemp -d` with no template does too, since it uses a folder outside `$TMPDIR`; the skills will say to create a scratch folder with a template in `$TMPDIR`.
- A task that runs inside the sandbox is one of the done criteria of the Security stage ([Phases](../design/phases.md#security)): the maintainer runs one end to end once the settings are in.
- The adapters of other tools (Codex) map the same rule to their own sandbox settings when they are written.
