# 0151. A set-user or set-group bit on a folder of a pinned archive is dropped, and one on a file stops the install

- Status: accepted
- Date: 2027-01-02

## Context

[ADR 0150](0150-a-project-s-environment-is-pinned-in-its-profile-and-installed-the-same-way-locally-and-in-ci.md) lists what stops the unpacking of a pinned release archive, which runs outside the sandbox on an archive an agent pinned. One item is "a set-user or set-group bit". It does not tell a file from a folder.

In the trial of #389 on real official archives, Temurin's JDK archive (27.0.1.1+4, for macOS on arm64, its SHA-256 matching the one Adoptium publishes) was refused. 87 of its folders carry a set-group bit, brought from the machine that built it, and none of its files does. Under ADR 0150 as written, a common runtime could not be pinned at all.

On a file, a set-user or set-group bit makes the program run with its owner's or group's rights. On a folder, the set-group bit only makes new files in it take the folder's group; it gives no program any rights. The unpacking already sets every folder to 0755 once every entry has passed, so such a bit never reaches the installed folder.

## Options considered

1. **Keep refusing the bit everywhere**: the JDK, and any archive built the same way, cannot be pinned, and its tools go to "installed by a person", which is weaker (ADR 0150).
2. **Drop the bit on a folder, and keep refusing it on a file**: the bit is never applied on a folder, as the last step removes it anyway; a file with one still stops the install.
3. **Drop the bit everywhere**: files would be installed too, with the bit removed; but a file that carries one is unusual in a release archive, and refusing it keeps that case visible.

## Decision

Option 2, by the maintainer's decision. This replaces, in ADR 0150's list of what stops the unpacking, "a set-user or set-group bit":

- A set-user or set-group bit on a file stops the install, as before.
- On a folder, the bit is dropped, and the unpacking goes on. The last step sets every folder to 0755, so no installed folder keeps it.

## Reasons

- The trial found the bit on the folders of an official archive, whose hash matched the publisher's, so refusing it refuses an archive that is not harmful.
- A folder's set-group bit gives no program any rights, and the last step removes it whatever the archive said, so dropping it adds no risk.
- A file's set-user or set-group bit can give a program rights; an official archive in the trial had none, so refusing it costs nothing and keeps an unusual archive from being installed quietly.

## Consequences

- `gates/pinned_environment.py` checks the bit on files only; a test unpacks a folder that has it and checks the folder's mode is 0755.
- ADR 0150's status line names the part this replaces.
