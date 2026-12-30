# 0141. In the sandbox, the agents' tool caches sit in a folder of their own under the gate's cache folder

- Status: proposed
- Date: 2026-12-30

## Context

In the sandbox ([ADR 0132](0132-agents-commands-run-in-the-tool-s-sandbox-in-strict-mode.md)), commands may write only in the working directory, `$TMPDIR`, a few folders the tool names, and the gate's cache folder, which the start script adds so that the gate can run ([ADR 0138](0138-the-gate-checks-out-the-base-and-the-head-in-shared-clones.md)). The gate sets each profile's cache variables (`caches` in `profile.json`) to folders under that folder, for its own checks.

The roles also run the profile's tools outside the gate: `go build` and `go test` while they write the code, `npm ci` in a part. Tried in a session started by the start script, `go build` failed: Go's build cache is in the home folder (`~/Library/Caches/go-build` on macOS), and sandboxed commands may not write there. Neither ADR 0132 nor ADR 0138 says where those tools keep their caches.

## Options considered

1. **The start script sets the profiles' cache variables for the session**: for each profile that `keyturn/config.json` names at HEAD, each variable in its `caches` points to a folder under `<gate's cache folder>/session/`, which the session may already write. Nothing more is writable. The agents' caches are apart from the gate's, so a command run by an agent cannot change what the gate's checks find in their caches.
2. **Allow the tools' usual cache folders** (`~/Library/Caches/go-build`, `~/go/pkg/mod`, `~/.npm`): the tools need no setting, but each profile's folders differ by system, the sandbox grows by folders that other projects on the machine share, and a command in the sandbox could leave in them what the person's own builds later use.
3. **Let each role set the variables itself** (for example to `$TMPDIR`): no setting, but each role and each profile repeats it, and a role that forgets it fails in the sandbox only.

## Decision

Option 1: the start script sets, in the session's environment, each cache variable of the project's profiles to a folder under `<gate's cache folder>/session/`, and creates the folder.

## Reasons

- It adds no writable folder to the sandbox: the gate's cache folder is writable already.
- It keeps the gate's caches apart from the agents': the gate's checks get a small fixed environment, not the session's ([ADR 0089](0089-gate-runs-every-check-in-the-same-minimal-environment.md)), with the gate's own cache folders.
- It reads the variables from the profiles, so a new profile needs no change to the script.

## Consequences

- The agents' commands download and build into the session's cache, not the person's usual one, so the first build of a session on a machine downloads again.
- A profile that is not named in `keyturn/config.json` at HEAD gets no setting; a project that adds a part restarts the session to get it, as it does for the part's hosts ([ADR 0133](0133-the-sandbox-s-network-allow-list-keyturn-s-hosts-and-the-project-s.md)).
