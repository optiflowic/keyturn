# 0134. Docker's socket is opened only for a project whose design uses containers, with the maintainer's approval

- Status: accepted; that the maintainer may run such a task in a virtual machine, and the README's recommendation of one, superseded by [0142](0142-on-linux-a-project-whose-tests-start-containers-is-not-supported-for-now.md) (on Linux, a virtual machine included, such a project is not supported for now)
- Date: 2026-12-30

## Context

Some projects' tests need a service, such as a database, and the design says how they get it ([ADR 0090](0090-design-says-how-tests-get-their-services.md)). Often it is a container. The gate passes Docker's address on to its checks when it is a local socket ([ADR 0089](0089-gate-runs-every-check-in-the-same-minimal-environment.md)).

Inside Claude Code's sandbox, on macOS, every Unix socket is refused by default. In the trial, `docker ps` failed: the socket was refused. The documentation, read on 2026-12-30, says:

- `sandbox.network.allowUnixSockets` lists socket paths that sandboxed commands may use, and "allowing `/var/run/docker.sock`, for example, lets a sandboxed command control the Docker daemon". `allowAllUnixSockets` opens every socket, "including the Docker socket, which can give control of the host".
- `sandbox.excludedCommands` runs matching commands outside the sandbox. An entry takes a call out only when it covers every command in it, and a `cd`, a redirection, a subshell, or a full path keeps the call inside. In the trial, `docker *` did not take a compound command out. "The `excludedCommands` list isn't a security boundary."

So a container a test starts can mount the person's home folder, or run anything as the person: with the socket open, the sandbox does almost nothing.

## Options considered

1. **Closed by default, opened per project with the maintainer's approval.** Projects that need no container keep the whole sandbox. One that does can still run its tests, and the weakening is recorded.
2. **Always open.** Every project's tests run, and every project loses most of the sandbox, needed or not.
3. **`docker` commands outside the sandbox (`excludedCommands`).** It did not work for compound commands in the trial, and runs those commands with all of the person's access.

## Decision

Option 1, by the maintainer's decision.

- The adapter's settings open no socket. `excludedCommands` is not used for Docker.
- A project's design that says its tests start a container ("Services the tests need", ADR 0090) needs the maintainer's approval to open Docker's socket. When the socket is not open, `deliver` stops for that approval before `conventions`, and says, in the words of the question, that the sandbox then does almost nothing: a command can control Docker, and through it the machine, including the usage records ([ADR 0137](0137-the-usage-records-are-out-of-the-agents-reach.md)) and the project's sandbox file. The approval is recorded as a resume line in "History" of the task's state file. The maintainer then starts the session again with the script. The script shows the socket and asks yes or no, with the same words. It keeps the answer in the project's sandbox file, where the project's hosts go ([ADR 0133](0133-the-sandbox-s-network-allow-list-keyturn-s-hosts-and-the-project-s.md)), and no agent can write it there. It adds the socket to `allowUnixSockets` ([ADR 0132](0132-agents-commands-run-in-the-tool-s-sandbox-in-strict-mode.md)). `resume` goes on from the stop. When the maintainer declines, the task stays stopped: keyturn does not change the design's services itself, and the maintainer either asks for a change to the request or runs the task in a virtual machine.
- `check_settings.py` fails when `allowAllUnixSockets` is on, and when a socket is allowed without the approval line in the task's "History".
- Every delivery report of a task run with the socket open says the same under "What was not verified".
- `adapters/claude/README.md` recommends, for such a project, running keyturn in a virtual machine, where the containers and the agents are both kept from the person's machine ([ADR 0132](0132-agents-commands-run-in-the-tool-s-sandbox-in-strict-mode.md)).

## Reasons

- Opening the socket undoes nearly all of the sandbox, so it should happen only where the design needs it, and only with the person who owns the machine saying yes.
- Closing it everywhere would stop every project whose tests need a service.
- Excluded commands were tried and did not cover what the agents run.

## Consequences

- A project without containers keeps the whole sandbox. One with them runs, but the delivery report and the question say plainly what was given up.
- The stop, the history line, and the report's line come in the next pull request of #119, with the gate's and `run_role.py`'s handling of Docker as they are.
- When a project's design adds a container later (a change request), the same question is asked then.
