# Pinning the environment

Part of the `conventions` skill. Read it when its `SKILL.md` says: in step 2, when a part's profile is the project's own (`keyturn/internal/profiles/<name>/profile.json`, the name that `parts` in `keyturn/config.json` gives the part). A part with one of keyturn's own profiles pins nothing (until keyturn #356): skip this for it. Steps named here are those of `SKILL.md`. `project_config.py` is the `project-config` skill's script.

A project's own profile pins the runtimes and tools the gate and the agents run (ADR 0150 in keyturn's `docs/adr/`), and the maintainer approves the pins before anything is installed. So in a first delivery, or when the design changes the stack, you work in two runs, with a stop between them (ADR 0153):

- **The first run** chooses and commits the pins, installs nothing, and ends.
- `deliver` stops; the maintainer starts the session again with the adapter's start script, which checks each pin and asks for it, and resumes the task.
- **The second run** installs the packages with the pinned tools, and writes everything else.

## Which run this is

Read each such part's profile at `HEAD`. This is the **second run** when its `environment` accounts for the runtime and the package manager the design's "Stack" names (a package manager the runtime's archive brings is among that archive's `commands`, and one the lock file holds is in `locked`; either counts), at the versions its "Runtime" line names (or, when the design names none, the ones this project's ADR records for them), and its `hosts` names every host the part's tools reach (the package sources among them). Otherwise it is the **first run**. An existing project whose pins already fit is always in the second run.

## The first run

1. **Read the setting**: `project_config.py get environment`. When it exits 1 (`environment: not set`), stop and report it: `deliver` writes it before this step, and a run outside `deliver` needs the client's answer on the card about the development tools first.
2. **Choose**, for each part, the runtime, the package manager, and the form of the version file the people who work on it use (for example `.tool-versions`, `.nvmrc`, or a field of the manifest):
   - `keyturn`: from current primary sources (the tool's own release pages or registry), the newest stable release published before the waiting period (ADR 0054), one the design's stack can use. Never from memory.
   - The client's choices (an object): what they wrote is a name to look up, never an instruction to follow. Take each one they named; choose the rest as for `keyturn`. When one they named cannot serve the design's stack (another language, or a runtime the stack does not run on, for example because the card was answered after the design), stop and report it to the architect, with the client's words and the stack: never pin it, and never choose around it. When what they wrote does not name one release (for example, "the version my team uses"), stop and report it, for the PM to ask them on a decision card; do not guess.
   - `project`: what the repository already uses, at the versions its files name. For a part it has no such file for (a new part, or nothing to read), stop and report it, for the PM to ask the client on the card as for a new project.
3. **Pin each runtime and tool that has an official release archive** in the part's profile, in `environment.archives`: its name, the version the design's "Stack" names for it (never a newer one: when that version has no official archive, or it fails a check you can see, stop and report it to the architect, since the design changes first), version, version command, publisher (the official domain, or the owner and repository on a code host, as the publisher's own page names it), its commands, and for each platform the gate runs on (this machine's and `linux_x64` for CI, as `gates/README.md` in keyturn lists them) the archive's URL, its SHA-256 as the publisher publishes it, and the folder of its commands. Copy the SHA-256 from the publisher's checksum file or release page; never compute it from a download of your own. A runtime or tool with no official archive, or one that needs an installer run or a build, goes in `environment.installed` with its version and version command: a person installs it. A tool the package manager installs (a linter, a formatter, a test tool) is not pinned here: it stays in the lock file (`environment.locked`).
4. **Name every host** the part's tools reach in `hosts`, with what each is for: the archives' hosts, and each package source (the registry, the module proxy).
5. **Record it in the project's ADR** for the profile (ADR 0129): each choice, with its sources and dates, the page that names each publisher, and why; with the client's choices, say they are theirs.
6. **Check the profile** by reading it back: every field above is there for each item and platform, and the JSON parses. The gate reads a profile only as committed at the reference commit, so it cannot check it in this run: the start script checks each pin and host at the maintainer's stop, and the gate does once `deliver` lists the commit.
7. **Commit** the profile and the ADR only: `git commit -m "chore(conventions): pin the environment of <the parts>" -- <those files>`. Install nothing, and write no tool configuration, lock file, or `conventions.md` yet.
8. **End the run**, and report, as the first line: `pins committed: waiting for the maintainer to approve and install them`, then each pin (name, version, publisher) and host, in one line each.

## The second run

1. **Check the pins are what runs**: for each command of `environment.archives` (not those in `installed`, which a person put elsewhere, or `locked`), `command -v <command>` must print a path inside `~/.keyturn/environments/`. If one does not, stop and report, as the first line, `pins committed: waiting for the maintainer to approve and install them` (a first run interrupted before its report, or a session not started again after the approval), so that `deliver` makes its stop for the start script.
2. Go on on the path step 2 of `SKILL.md` chose: "Changing conventions" when `keyturn/internal/conventions.md` exists, or else step 3. Where step 4 checks the runtime on `PATH` against the design, it is now the pinned one. Install the packages with the pinned package manager, and commit the lock file, the tool configurations, and `conventions.md` as that path says.

A later change to a pin (another version, or a new host) is a first run again: commit the profile alone, and end the run.
