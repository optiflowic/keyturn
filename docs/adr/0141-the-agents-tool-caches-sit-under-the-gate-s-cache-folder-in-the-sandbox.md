# 0141. In the sandbox, each project's tool caches sit in a folder of their own under the gate's cache folder

- Status: accepted
- Date: 2026-12-30

## Context

In the sandbox ([ADR 0132](0132-agents-commands-run-in-the-tool-s-sandbox-in-strict-mode.md)), commands may write only in the working directory, `$TMPDIR`, a few folders the tool names, and the gate's cache folder, which the start script adds so that the gate can run ([ADR 0138](0138-the-gate-checks-out-the-base-and-the-head-in-shared-clones.md)). The gate sets each profile's cache variables (`caches` in `profile.json`) to folders under that folder, for its own checks.

The roles also run the profile's tools outside the gate: `go build` and `go test` while they write the code, `npm ci` in a part. Tried in a session started by the start script, `go build` failed: Go's build cache is in the home folder (`~/Library/Caches/go-build` on macOS), and sandboxed commands may not write there. Neither ADR 0132 nor ADR 0138 says where those tools keep their caches.

## Options considered

1. **The start script sets the profiles' cache variables for the session**: for each profile that `keyturn/config.json` names at HEAD, each variable in its `caches` points to a folder under `<gate's cache folder>/session/<project's key>/`, which the session may already write (the key is the one of the project's sandbox file, ADR 0133). Nothing more is writable. The agents' tools use caches apart from the gate's by default; it is a separation of where the tools write, not an enforced one: a command can still write anywhere in the gate's cache folder, whose contents the gate does not trust ([ADR 0138](0138-the-gate-checks-out-the-base-and-the-head-in-shared-clones.md)).
2. **Allow the tools' usual cache folders** (`~/Library/Caches/go-build`, `~/go/pkg/mod`, `~/.npm`): the tools need no setting, but each profile's folders differ by system, the sandbox grows by folders that other projects on the machine share, and a command in the sandbox could leave in them what the person's own builds later use.
3. **Let each role set the variables itself** (for example to `$TMPDIR`): no setting, but each role and each profile repeats it, and a role that forgets it fails in the sandbox only.

## Decision

Option 1, by the maintainer's decision, with one folder for each project: the start script sets, in the session's environment, each cache variable of the project's profiles to a folder under `<gate's cache folder>/session/<project's key>/`, and creates the folder. `check_settings.py` fails when a variable has another value.

## Reasons

- It adds no writable folder to the sandbox: the gate's cache folder is writable already.
- The agents' tools do not use the gate's caches by default: the gate's checks get a small fixed environment, not the session's ([ADR 0089](0089-gate-runs-every-check-in-the-same-minimal-environment.md)), with the gate's own cache folders. A command that writes to them on purpose is not stopped; the gate does not trust what it finds there (ADR 0138).
- It reads the variables from the profiles, so a new profile needs no change to the script.
- Each project's tools use their own caches: one shared folder would have a project's session use, by default, what another project's agents wrote (a Go module, a build output), which no check of that project looked at. Like the gate's, the folders are not kept from a command that writes to them on purpose.

## Consequences

- The agents' commands download and build into the session's cache, not the person's usual one, so the first build of each project on a machine downloads again, and the same modules are kept once for each project.
- A profile that is not named in `keyturn/config.json` at HEAD gets no setting; a project that adds a part restarts the session to get it, as it does for the part's hosts ([ADR 0133](0133-the-sandbox-s-network-allow-list-keyturn-s-hosts-and-the-project-s.md)).
