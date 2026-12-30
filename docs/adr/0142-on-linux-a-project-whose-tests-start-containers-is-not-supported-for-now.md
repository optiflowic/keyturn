# 0142. On Linux, a project whose tests start containers is not supported for now

- Status: accepted
- Date: 2026-12-30
- Supersedes: in [0134](0134-docker-s-socket-only-for-a-project-that-needs-it-with-the-maintainer-s-approval.md), that the maintainer may run such a task in a virtual machine, and that `adapters/claude/README.md` recommends a virtual machine for such a project

## Context

[ADR 0134](0134-docker-s-socket-only-for-a-project-that-needs-it-with-the-maintainer-s-approval.md) opens Docker's socket to the sandbox only for a project whose design's tests start containers, with the maintainer's approval. When the maintainer declines, it says that they either ask for a change to the request or run the task in a virtual machine, and it has the adapter's README recommend a virtual machine for such a project.

Implementing it (#119) showed that Claude Code's sandbox can allow a single Unix socket (`sandbox.network.allowUnixSockets`) on macOS only. On Linux, the only setting is `allowAllUnixSockets`, which opens every socket on the machine, and which ADR 0134 refuses. A virtual machine runs Linux, so the same holds there. The way ADR 0134 offers does not work.

## Options considered

1. **Not supported on Linux for now**: the start script keeps the socket closed on Linux and says so, the task stays stopped before `conventions`, and nothing recommends a virtual machine. A way to support it is looked for in its own issue (#375).
2. **Allow `allowAllUnixSockets` in a virtual machine only**: such a project runs, but the check cannot tell a virtual machine from the person's own machine, so a setting that opens every socket would pass anywhere.
3. **Keep the recommendation**: it sends the maintainer to a way that stops again.

## Decision

Option 1, by the maintainer's decision. On Linux, a virtual machine included, a project whose design's tests start containers is not supported for now. The start script keeps Docker's socket closed there and says so in one line, `deliver` stops before `conventions` as ADR 0134 says, and the task stays stopped; the maintainer asks for a change to the request (the design's services without containers), or runs the task on macOS. `adapters/claude/README.md` does not recommend a virtual machine for such a project. #375, in the Security stage, looks for a way to support it.

## Reasons

- It recommends nothing that does not work.
- It keeps the rule of ADR 0134 that no setting opens every socket.
- It keeps the virtual machine as the stronger choice for every other project (ADR 0132), where it works.

## Consequences

- On Linux and WSL 2, a project whose tests need containers cannot be delivered until #375 is done.
- The deliver stop's text, the adapter's README, and the script's line say so.
