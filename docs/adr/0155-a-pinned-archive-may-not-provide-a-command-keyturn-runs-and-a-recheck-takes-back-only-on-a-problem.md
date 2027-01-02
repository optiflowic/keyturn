# 0155. A pinned archive may not provide a command keyturn's scripts run, and a recheck takes an approval back only when it finds a problem

- Status: accepted
- Date: 2027-01-03
- Supersedes: [0150](0150-a-project-s-environment-is-pinned-in-its-profile-and-installed-the-same-way-locally-and-in-ci.md) in part (that a tool pinned from an archive stays pinned from one: a reserved command may move to `installed`)

## Context

[ADR 0150](0150-a-project-s-environment-is-pinned-in-its-profile-and-installed-the-same-way-locally-and-in-ci.md) puts the folder of commands of each approved, pinned archive first on the session's `PATH`, and the gate puts it first on its checks' `PATH`. An agent writes the pins (`conventions`), and the maintainer approves them on results, not on the archive's contents. keyturn's own scripts run commands by their names: the gate and its wrappers, the start script, the settings check, the hooks, the roles' scripts, and `github/scripts`. An archive whose folder holds one of those names (`python3`, `git`, `sh`, `curl`, ...) would replace it, for the agents' commands and the hooks in the session, and for anything the checks start. Its profile's `commands` need not name it: the folder can hold more files than the profile says.

Separately, the start script's `--ask-again` checks an approved archive again. #390 took the approval back whenever a blocking result came back. That result is also given when a required check could not be done (the network, for example), which says nothing against the archive.

## Options considered

1. **Which commands are kept from the pins.** Only `python3`, `git`, `sh`, and `curl`: short, but the scripts run more (`gh`, `docker`, `claude`, `ps`, `lsof`, `bwrap`, `socat`, `dirname`, `bash`, the gate's scanner). Or every command the scripts run, found from the code.
2. **What is looked at.** The profile's `commands` only: an archive can still bring a file it does not name. Or the names in the profile, and the files in the folder that goes first on `PATH`, once installed.
3. **Where it stops.** The gate only: the session would already have run with the replaced command. Or the start script and the gate both.
4. **A recheck that could not be done.** Take the approval back as for a problem: an outage withdraws a good approval, and the next session runs without the tool. Or keep the approval, and say so.

## Decision

- **Reserved commands.** A pinned archive may not provide a command keyturn's own scripts run by its name: `bash`, `betterleaks` (the gate's scanner), `bwrap`, `claude`, `curl`, `dirname`, `docker`, `gh`, `git`, `lsof`, `ps`, `sh`, `socat`, what those start by name in turn (`sandbox-exec`, `zsh`, `ssh`, `gpg`, and every `git-` name, which git looks up on `PATH`), and any `python` (`python`, `python3`, `python3.13`), in any letter case. A folder that cannot be listed is refused too. The list is `RESERVED_COMMANDS` in `gates/pinned_environment.py`, found from the code: each command a script starts and each name it looks up on `PATH`. A script that starts a new command by name adds it there in the same change.
- **Both the profile and the folder.** A profile whose archive names such a command in `commands` is refused, and so is an installed archive whose folder of commands holds a file of such a name, whatever the profile says.
- **The start script and the gate both stop**, with the reason and the way out: the start script before anything is asked (for the profile) and before the session starts (for the folder), the gate, and CI's environment step through it, as a setup error. The way out is to move the tool from `environment.archives` to `environment.installed`, for a person to install it (it is then found where the person put it, not on a folder keyturn adds), or to pin an archive whose folder does not hold it.
- **Moving such a tool to `installed`** is allowed after the base pinned it from an archive, as the only exception to ADR 0150's rule that a tool pinned from an archive stays pinned from one. A base profile from before this decision is still read.
- **A recheck** (`--ask-again`) takes an earlier approval back only when a check finds a problem. When a check only could not be done, the approval stays, the archive is installed and used as before, the list says that it could not be checked this time, and the latest results are recorded with it, so that the delivery report names what could not be checked.

## Reasons

- keyturn's scripts and hooks are the guardrails. A pin that replaces one of their commands turns the guardrail into code an agent chose, before the gate has checked anything.
- The folder is what `PATH` reads, not the profile. Checking only the names in the profile would leave the gap open.
- Stopping at the start script keeps the replaced command out of the session; stopping at the gate keeps it out of CI and out of any session started another way.
- Leaving such a tool to a person keeps a project that needs, for example, its own Python workable: only its version is checked, as for any installed tool, and the delivery report names it (ADR 0153).
- A check that could not be done is not evidence against the archive: taking the approval back then punishes an outage and gives nothing.

## Consequences

- A project that needs a reserved command at a version of its own has it installed by a person, and the delivery report names it as a tool a person installed.
- Not covered: a package a lock file installs can ship a command of such a name in a folder the gate puts first on its checks' `PATH` (such as `node_modules/.bin`), as before this decision; the probe of #135 and `docs/profile-bypasses.md` are where that is looked at.
- `conventions` pins such a tool's archive never: it puts the tool in `environment.installed` (`references/pinning-the-environment.md`).
- The list must follow the scripts: a new command started by name goes into `RESERVED_COMMANDS` in the same change, which the pre-pull-request review checks.
- A test in the gate's suite and in the start script's covers the profile and the folder; the start script's tests cover a recheck that could not be done.
