# 0126. The gate stops what a profile command left running when it ends, unless the profile declares it as a daemon

- Status: accepted
- Date: 2026-12-28
- Relates to: [0028](0028-gate-interface.md), [0089](0089-gate-runs-every-check-in-the-same-minimal-environment.md), [0104](0104-security-scans-in-the-profiles-and-the-gate.md)

## Context

Since #341, each profile command runs in a process group of its own, and the gate kills the group on a timeout or when it is interrupted. A command that starts a background process and exits 0 still left that process running. A process left over can change the result of a later check: it holds a port, writes files, or serves stale code. So the same commit could pass or fail depending on what ran before (#344).

Some tools need a process that outlives one command, such as a build tool's server that later commands talk to. Stopping it after each command would make them slower, or make them fail.

The maintainer decided on 2026-12-28 that the gate stops the command's whole process group when the command ends, on success too, and that a profile declares the processes it needs kept. After #130, the declaration is a field every profile has, not a rule for one language.

## Options considered

1. **Leave it to the command.** No change, and a leftover process still changes later results.
2. **Stop the whole group after every command, with no exceptions.** Simple, but a tool whose server must outlive one command cannot be used.
3. **Stop the whole group, except the processes the profile declares, which are kept until the end of the run.** Leftovers are gone, and a tool that needs a server can still be used. Only what the profile names is kept, and nothing outlives the gate.

## Decision

Option 3, by the maintainer's decision.

- Every profile has `daemons`: a list of `{"name", "matches"}`.
  - `name` says what the process is.
  - `matches` is a regular expression on its command line.
  - The list is `[]` when the profile's tools leave nothing running.
- When a command ends, and the profile declares none, the gate kills the command's process group. When it declares some, the gate kills every process still in the group whose command line matches none of them. It keeps the group of a matching one.
- The kept groups are stopped when the run's worktrees are removed: at the end of the run, on a pass, a failure, a setup error, or an interruption.
- On a timeout or an interruption, the whole group is killed as before, daemons included.

## Reasons

- The result of a check depends only on the commit and the profile, not on what an earlier command left behind.
- A profile names exactly what it keeps, in a field the gate checks. The exception is written down, not guessed.
- The field does not name a language: any project's profile can declare its own daemons (#130).

## Consequences

- `profile.json` has a new required field, `daemons`. `go` and `react-spa` declare none, since their tools leave nothing running, and their READMEs say so.
- A process that leaves the group itself (for example with `setsid`) is not stopped. #341 left that case, and the guarantee is still the group.
- A declared daemon is kept across the base's and the head's worktrees in one run. The tool that runs it must tell its projects apart, as such servers do.
- A daemon that keeps the command's output open makes the command wait until its timeout. A declared daemon must close or redirect its output.
- The gate reads the group's processes with `ps`, which every system the gate runs on has.
