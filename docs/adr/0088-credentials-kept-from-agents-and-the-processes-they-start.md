# 0088. The person's credentials are kept from the agents by deny rules, and from the processes they start by their environment, until the sandbox hides them

- Status: accepted; that nothing checks the settings are in place (Consequences) is replaced by [0125](0125-a-script-checks-the-credential-settings-at-the-start-of-each-session.md); hiding the locations with `sandbox.credentials.files` (Consequences, for #119) superseded by [0136](0136-the-sandbox-hides-the-credential-locations-too.md) (`sandbox.filesystem.denyRead`)
- Date: 2026-12-17

## Context

In the run of #63, a test that `qa` wrote built an AWS SDK client without test credentials. On the person's machine the SDK found `~/.aws/` by itself, so the test and every local gate passed; in CI, with no credentials, it failed (#244, #245). Nothing in the recommended permission rules kept an agent from opening `~/.aws/`, `~/.ssh/`, `~/.config/gh/`, or the other places where a developer's machine keeps credentials, and nothing kept a process that an agent started from using them.

What is to be protected: neither the agents nor the processes they start (tests, builds, the gate, a deliverable run to check it) read or use the person's own credentials on the machine they run on (not the agents' token the person gives the session). There are two places to stop it:

- **The tool call**: an agent opens a credential file with the file operations or a shell command.
- **The process**: a program the agent started (a test binary, an SDK, a build tool) opens the file, or reads a credential variable from its environment, itself. This is what happened in #63, and no rule on tool calls sees it.

keyturn runs on more than one agent tool, so the rule belongs in the shared design ("Guardrails" 4), and what carries it out in each tool belongs in its adapter ([ADR 0020](0020-tool-specific-files-in-adapters.md)). During the MVP, agents run without a sandbox ([ADR 0025](0025-mvp-first.md)); the sandbox is #119.

What Claude Code offers, from its documentation on 2026-12-17, and what was tried on Claude Code 2.1.345 on macOS with the AWS SDK for Go (the trials are in the pull request that adds this ADR). What the documentation says and nothing tried is marked "documented":

- Tried: a `Read(~/.aws/**)` deny rule denied the Read tool, `wc -c ~/.aws/config`, and `cat ~/.aws/config | wc -c`, in the session and in a subagent, with those tools otherwise allowed. Documented: such rules also apply to Grep and Glob and to redirections, `Edit(<path>)` rules to the file tools' writes, both in every permission mode; `~/` anchors a path at the home folder; `Write(<path>)` rules are not matched, since writes are checked against `Edit` rules. A program that opens a file itself (`python3 -c "open(...)"`, a test, an SDK) is not stopped: tried, it read `~/.aws/config`.
- A settings file's `env` reaches every command the session runs and its subagents run. With `AWS_CONFIG_FILE` and `AWS_SHARED_CREDENTIALS_FILE` set to `/dev/null` and `AWS_EC2_METADATA_DISABLED=true`, the AWS SDK for Go found no credentials; with `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, and `AWS_SESSION_TOKEN` set to an empty value there, values the session was started with no longer reached the SDK. Tried outside a session with the same values: the AWS CLI (botocore) found no credentials either, and both took the fixed test credentials a test set. `AWS_PROFILE` set to an empty value made botocore fail with `The config profile () could not be found` even with test credentials, and set to `default` both SDKs failed the same way; left unset, both worked, and a profile left set in the shell made both fail rather than use the person's credentials, since no config file has it.
- `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB=1` removes credential variables from the commands' environments. It had no effect when set in a settings file; set when the session starts, it removed the keys and tokens (`GH_TOKEN` stayed) but kept `AWS_PROFILE`, and it also removed `AWS_CONFIG_FILE` and `AWS_SHARED_CREDENTIALS_FILE`, after which the SDK read `~/.aws/` again.
- Documented: the sandbox runs every command and its child processes inside it, and since 2.1.341 hides `~/.ssh`, `~/.aws`, `~/.config/gcloud`, `~/.azure`, `~/.gnupg`, and a few more from them by default (`sandbox.credentials.preset`); `sandbox.credentials.files` hides more. It cannot be turned on for files alone: it also limits the network of every command (in auto mode, the classifier decides each host not listed), and Docker's socket and local ports need settings of their own.

## Options considered

1. **Deny rules only**: the change the issue proposed first. Stops the agents opening the files with the tools, not the process that failed in #63.
2. **Deny rules for the tool call, and the environment for the process**: the deny rules, plus recommended `env` settings that point the AWS SDKs' files at an empty file, turn off the instance metadata service, and empty the AWS key variables; and a rule in `qa` and `implement` that a test passes fixed test credentials itself. Stops what happened in #63 and the plain ways an agent could read the files; does not stop a program that opens a file deliberately, and covers only the AWS SDKs at the process.
3. **Turn on the sandbox now**: hides the files from every process. It changes the MVP's scope ([ADR 0025](0025-mvp-first.md)), and needs the network and Docker settings decided first, which is #119.
4. **`CLAUDE_CODE_SUBPROCESS_ENV_SCRUB`**: removes credential variables, but not files, works only when set at launch, and undoes option 2's redirection of the AWS files.

## Decision

Option 2. The rule goes into "Guardrails" 4: the agents and the processes they start never read or use the person's own credentials on the machine they run on (not the agents' token the person gives the session), stopped at the tool call and at the process, and a test that needs credentials sets fixed test values itself.

- `adapters/claude/permission-settings.json` denies `Read` and `Edit` of the usual credential locations under the home folder (the cloud command-line tools' folders, `~/.ssh`, `~/.config/gh`, `~/.docker/config.json`, `~/.netrc`, Git's and the package registries' credential files, `~/.gnupg`, and Claude Code's own credential file), with every `Read` rule matched by an `Edit` rule.
- `adapters/claude/environment-settings.json` holds the `env` above. The person passes it only to the sessions that run keyturn, with `claude --settings <that file>`, not in the project's or their user settings, so that their own sessions in the project are not changed (the maintainer's decision); tried, a `--settings` file's `env` reaches the session's and its subagents' commands, and a session started without it is unchanged. It names only what was tried, with the AWS SDK for Go; the AWS CLI's botocore was tried outside a session, and other languages' AWS SDKs read the same variables and files, but were not tried; `AWS_PROFILE` is left out, since an empty value breaks botocore, and variables it leaves set in the shell that starts the session (`AWS_WEB_IDENTITY_TOKEN_FILE` with `AWS_ROLE_ARN`, the container credential variables) still give credentials. Other clouds' SDKs find their files in ways no single variable redirects. For them, nothing at the process stops it yet: the deny rules see only the agents' tool calls, and the rule in the skills only asks a test to set its own values, so a test that does not reads the person's file. It stays open until #245 gives the gate its own environment, for the gate's run only, and the sandbox, for every process.
- `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB` is not recommended, since it undoes the AWS redirection.
- `qa` and `implement`: a test that needs credentials sets fixed test values itself (for a cloud SDK: credentials, a region, and, against an emulator, its endpoint), in the client it builds or in the test's own environment, never the machine's; when neither reaches the deliverable's client, QA asks the architect.
- The gate's own environment, the same for every tool (no credential variables, the SDKs' files pointed at an empty file, `HOME` an empty temporary folder, as in CI), is #245's: it is part of running the gate under CI's conditions, and it carries the process-level rule for tools that have no such settings.

This adds to the deny rules of [ADR 0036](0036-minimal-permission-rules.md) and [ADR 0041](0041-agents-push-task-branches-and-open-pull-requests.md); it replaces none of them.

## Reasons

- What failed in #63 was a process, not a tool call, so a rule on tool calls alone (option 1) would not have stopped it. The `env` settings did, in the trial, in the main session and in a subagent.
- The sandbox (option 3) is the only way to keep a file from every process, but it brings the network limits with it, and deciding those is #119's work, after the MVP.
- Option 4 was tried, and made things worse with option 2; it is written down so that nobody adds it later.

## Consequences

- Until the sandbox, the rules and the settings stop an agent or a test from using the person's credentials by accident. They do not stop an agent that deliberately has a program open a credential file (a script, `python3 -c`, a test written to read it), nor one that reads another cloud's files through its SDK. So the machine that runs the agents should hold no strong, long-lived credentials: short-lived sign-ins (for AWS, IAM Identity Center or another session that expires, instead of access keys in `~/.aws/credentials`), and no more than the work needs. `adapters/claude/README.md` and "Guardrails" 4 say so.
- The `env` settings change the environment of the whole session. A person who runs Claude Code itself through Amazon Bedrock signs in with the same AWS variables and files, so the settings would stop its own sign-in too (not tried). During the MVP keyturn offers them no other way: until the sandbox, only the deny rules protect their credentials (the maintainer's decision).
- Nothing checks that the settings are in place when a task starts; every delivery report made without the sandbox says under "What was not verified" that it was not checked. A check at the start is #258.
- A test that relied on the machine's AWS configuration now fails locally as it does in CI, which is the point.
- For #119: turn on `sandbox.credentials.preset` (the default), hide with `sandbox.credentials.files` the locations it leaves out (`~/.config/gh`, `~/.docker/config.json`, `~/.netrc`, `~/.git-credentials`, `~/.npmrc`, `~/.kube`, and the rest of the list above), and set `sandbox.allowUnsandboxedCommands` to `false` and `sandbox.failIfUnavailable` to `true`, so that no command runs outside it. Then the hole above closes, and the delivery report's "no sandbox" line goes.
- The list of locations is the usual ones, not every one; a tool that keeps credentials elsewhere is added when it is found.
