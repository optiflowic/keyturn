# 0126. The gate stops what a profile command left running when it ends, unless the profile declares it as a daemon

- Status: accepted; that the trees the gate checks out are worktrees superseded by [0138](0138-the-gate-checks-out-the-base-and-the-head-in-shared-clones.md) (shared clones)
- Date: 2026-12-28
- Supersedes: the list of profile fields in [0089](0089-gate-runs-every-check-in-the-same-minimal-environment.md) (adds `daemons`)
- Relates to: [0028](0028-gate-interface.md), [0104](0104-security-scans-in-the-profiles-and-the-gate.md)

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
  - `matches` is a regular expression searched for anywhere in its command line. It must match every process of the daemon, its workers too: a process it does not match is stopped. A loose pattern keeps more than the daemon, so it names the daemon's own program or arguments.
  - The list is `[]` when the profile's tools leave nothing running.
- When a command ends, and the profile declares none, the gate kills the command's process group. When it declares some, the gate kills every process still in the group whose command line matches none of them, and lists the group again, up to three times, for a process started meanwhile. It keeps the group of a matching one. After every command it looks again at every group it keeps, so that what a daemon started since is stopped too. It kills a whole group when it cannot list the processes (`ps` missing or failing), when no daemon is left in it, or when other processes still appear after three passes: a daemon is lost, never a leftover kept.
- Each set of worktrees the gate makes keeps its own groups, and stops them when it is removed: at the end of the run, on a pass, a failure, a setup error, or an interruption. The first set's daemons are stopped before the second set, which runs the checks again without QA's folders (ADR 0065), starts; it starts its own. A kept group is stopped only while it still holds a process its declaration matches, so that a group id taken since by another process is never hit. The signals that would interrupt the stopping are held until it is done, and a command interrupted while its leftovers are stopped has its whole group stopped.
- On a timeout or an interruption, the whole group is killed as before, daemons included.

## Reasons

- The result of a check depends only on the commit and the profile, not on what an earlier command left behind.
- A profile names exactly what it keeps, in a field the gate checks. The exception is written down, not guessed, and what stays in a command's process group does not outlive the gate's run, with two exceptions: when the gate itself is killed with no chance to clean up, and when a daemon dies after the last command and leaves other processes in its group (see Consequences).
- The field does not name a language: any project's profile can declare its own daemons (#130).

## Consequences

- `profile.json` has a new required field, `daemons`. `go` and `react-spa` declare none, since their tools leave nothing running, and their READMEs say so.
- A process that leaves the group itself (for example with `setsid`) is not stopped. #341 left that case, and the guarantee is still the group. A daemon that leaves its group cannot usefully be declared either.
- The commands that read a lock file (`pinned.read`, `install_scripts.read`) run in a session of their own too, and their whole group is stopped when they end.
- A declared daemon is kept across the base's and the head's worktrees of one set. The tool that runs it must tell its projects apart, as such servers do.
- When a declared daemon dies after the last command, and processes it started that match no declaration are left in its group, the group is not stopped at the end of the run. The gate stops a kept group only while it still holds a declared daemon: a group with no daemon left may have had its id taken by another process, and stopping it could hit a process that is not the gate's. While commands still run, the look after each command stops such a group; after the last one, those processes outlive the run. The maintainer accepted this gap.
- When the gate is killed with SIGKILL (a hard cancel of the CI job, or the system running out of memory), a kept daemon outlives it. CI's runner is thrown away; on a person's machine, the next run starts its own.
- Between listing a group and killing a process, a process can start, or a process id can be taken again. The gate lists again, up to three times, and the window is small; a declared daemon is the profile's own exception.
- A daemon that keeps the command's output open makes the command wait until its timeout. A declared daemon must close or redirect its output, and the timeout's message says so when the profile declares one.
- The gate reads the group's processes with `ps` (`-A -ww -o pid=,pgid=,stat=,args=`, as on macOS and Linux's procps; zombies are left out). Only a profile that declares daemons needs it; without it, the whole group is stopped.
