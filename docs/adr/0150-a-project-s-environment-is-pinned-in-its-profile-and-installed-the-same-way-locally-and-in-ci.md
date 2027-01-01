# 0150. A project's environment is pinned in its profile, and installed the same way on the machine and in CI, with no tool named by keyturn

- Status: proposed
- Date: 2027-01-02

## Context

#133 chooses each project's environment (its runtime, package manager, version manager, and package sources) once, fixes it, and runs the gate and CI in it, with nothing in keyturn named for one language. Its choosing part is decided already: one card to the client, once per project, and nothing asked in an existing project; left to keyturn, the choice comes from primary sources, at the newest stable versions, recorded in the project's ADR ([ADR 0054](0054-newest-stable-versions-checked-against-the-runtime.md), [ADR 0128](0128-conventions-researched-from-primary-sources-and-grown.md), [ADR 0129](0129-what-a-project-s-adrs-record-about-its-profile-and-conventions.md)). What is open is how the chosen environment is installed, protected, and used.

The sandbox constrains the answer:

- Inside it, commands write only in the project's folder, the temporary folder, and the gate's cache folder ([ADR 0132](0132-agents-commands-run-in-the-tool-s-sandbox-in-strict-mode.md), [ADR 0141](0141-the-agents-tool-caches-sit-under-the-gate-s-cache-folder-in-the-sandbox.md)). A version manager that installs under the person's home folder does not work there. One that installs in the gate's cache folder works, but the agents' commands can write there too, so an agent could replace the runtime or a tool the gate runs on the machine.
- The script that starts the session reads only keyturn's own profiles for the hosts, the caches, and the browser server. The gate reads a project's own profile already ([ADR 0131](0131-the-gate-reads-a-project-s-own-profile-at-the-reference-commit.md)).
- A project's hosts are approved by the maintainer when the script starts the session ([ADR 0133](0133-the-sandbox-s-network-allow-list-keyturn-s-hosts-and-the-project-s.md)). In the first delivery, `conventions` writes the profile in the middle of the session, so its tools' hosts are not allowed yet; the browser server has the same problem and stops `deliver` after that commit ([ADR 0135](0135-browsers-run-outside-the-sandbox-and-the-tests-stay-inside.md)).
- CI has no sandbox, so an allow list of hosts protects nothing there.

Today the runtime comes from the person or from a step for one language in the workflow template, `golangci-lint` from a step of its own ([ADR 0113](0113-golangci-lint-from-its-release-archive.md)), and a profile's tools from the `install` text of its `tools` ([ADR 0028](0028-gate-interface.md)). The gate already installs its secret scanner from a pinned release archive, checked by SHA-256 ([ADR 0120](0120-the-gate-installs-each-scanner-from-a-pinned-checked-release.md)).

## Options considered

1. **Where the runtime and the tools are installed on the machine.**
   - **By the gate's setup, inside the sandbox, in the gate's cache folder**: nothing runs outside the sandbox, but an agent can replace what the gate runs.
   - **By the person**, with the gate saying what is missing: no download by keyturn, but the pinned versions are not the ones that run.
   - **By the script that starts the session, outside the sandbox, in a folder the agents cannot write**, at versions and hashes the maintainer approved: the pins are what runs, and no agent can replace them, at the cost of a download and an unpacking outside the sandbox.
2. **What installs them.**
   - **One version manager that keyturn chooses and pins**: simple, but keyturn then treats one tool specially ([ADR 0127](0127-every-project-gets-its-own-profile-and-conventions.md)).
   - **The version manager each project chooses**, with an install step for each in CI and in the script: keyturn would hold steps for each tool.
   - **No version manager named by keyturn**: the project's profile pins each runtime and tool as a release archive, with its URL and SHA-256 for each platform, as ADR 0120 does for scanners. keyturn holds only the way to install and check an archive.
3. **When the maintainer approves what a `conventions` commit adds.**
   - **Before `conventions`**, from the design: the versions and hosts are not known yet.
   - **Not at all**: the downloads fail in the sandbox, and the failure says little.
   - **Once, right after that commit**, as for the browser server.
4. **Where the hosts and the package sources are recorded.** In the project's ADR, apart from the hosts; in the profile's `README.md`, as keyturn's profiles do; in `keyturn/config.json`; or in one field of `profile.json`.
5. **How CI sets the environment up.** A part of the workflow template that `conventions` writes for each project, or one keyturn script that the template calls.

## Decision

By the maintainer's decision: for 1, the script that starts the session; for 2, no version manager named by keyturn; for 3, once, right after the commit; for 4, one field of `profile.json`; for 5, one script.

- **The pins.** A project's profile has a new optional field, `environment`. For each runtime and tool that has an official release archive, it gives the name, the version, the command that prints the version, and, for each platform the project runs the gate on (the machines and the CI runner), the archive's URL and SHA-256. It is written by `conventions`, at the reference commit, in a protected path, as the rest of the profile ([ADR 0131](0131-the-gate-reads-a-project-s-own-profile-at-the-reference-commit.md)). keyturn names no version manager. A project may still keep a version manager's file (such as `.tool-versions`) for the people who work on it; its profile protects it, but what the gate, the agents, and CI run is always the pinned archive. "Choose myself" on the card then chooses the runtime, the package manager, and the form of that file, not a tool that keyturn runs.
- **A runtime or tool with no official archive.** A person installs it, from where its publisher says, and the profile records its version and the command that prints it. The gate checks that version before any check runs, and stops (exit 2) when it differs or the tool is missing, saying which version to install. keyturn never picks another source for it, such as a third-party archive or a package of another ecosystem. In CI, the person who copies the template adds its install step, as `github/README.md` says today, and the gate checks the version there too.
- **Tools the package manager installs** (linters, formatters, test tools that the project's packages list) stay in the lock file, with its hashes, and the `pinned` check ([ADR 0040](0040-profile-tools-at-conventions-versions.md)). They are not made into archives.
- **Installed on the machine.** The script that starts the session installs each pinned archive outside the sandbox, into a folder under `~/.keyturn/` that neither the agents' commands nor their file tools can write ([ADR 0137](0137-the-usage-records-are-out-of-the-agents-reach.md)). It checks the archive against the SHA-256 before unpacking it, refuses an entry that would land outside its folder, and runs nothing from the archive to install it. It installs only an archive the maintainer approved, and keeps the approval in the project's sandbox file, as the hosts and the browser tool are kept ([ADR 0133](0133-the-sandbox-s-network-allow-list-keyturn-s-hosts-and-the-project-s.md), [ADR 0135](0135-browsers-run-outside-the-sandbox-and-the-tests-stay-inside.md)). The session's commands, and the gate's checks, find the installed runtime and tools first on `PATH`.
- **The project's profile in the start script.** The script reads the hosts, the caches, the browser server, and `environment` from the project's own profile when it has one, found by its name in `parts` as the gate finds it (the project's, else keyturn's, and both stops), and reads `keyturn/config.json` and that profile at the current branch's `HEAD` commit, never from the working tree.
- **The hosts and the package sources, in one field.** A project's profile has a new optional field, `hosts`: each host its tools reach, with what it is for, the package sources (registries, module proxies, and the like) among them. It is the project's record of its package sources, and the list the start script asks the maintainer to allow. The gate does not read it as a check, and does not fail it as an unknown field. keyturn's own profiles keep their `README.md` section until #356.
- **One stop, with the checks done for the maintainer.** When a `conventions` commit brings a host, a pinned version, or a browser tool version that the sandbox file has not approved, `deliver` stops once, right after that commit, for all of them, as for the browser server (ADR 0135). The maintainer starts the session again with the script, and `resume` goes on. Before it asks anything, the script checks each item and shows the results in one list:
  - the source: an archive's URL, and the browser tool's registry, are HTTPS on the host the profile's `hosts` records for that publisher;
  - the waiting period: the release was published at least 7 days ago, or the project's accepted ADR sets another (ADR 0054), read from the source's own release data; a release marked as the fix of a known vulnerability names that ADR, and the list says so;
  - the hash: the downloaded archive matches the pinned SHA-256, and the checksum the publisher publishes, where it publishes one.

  Each result is passed, failed, or could not check. The maintainer then answers yes or no for each item, as today; an item with a failed or unchecked result cannot be approved in that run, and the list says what to do (start again later, or send the task back to `conventions`). The maintainer does no technical research. This replaces, for the hosts and the browser tool, asking each one on its own (ADR 0133, ADR 0135).
- **CI.** The workflow template calls one keyturn script. It reads `environment` at the reference commit, downloads each archive for the runner's platform, checks it as the start script does, unpacks it, and puts it on `PATH`. The template has no step for one language. As CI has no sandbox, the gate's base checks fail a package whose source is not in `hosts`: the profile names a command that prints each package's source from the lock file, as `pinned` names one that reads the versions, and the hashes stay checked from the lock file.
- **The parts this replaces.** In ADR 0028, that each tool of a profile is installed by its `install` text: for a project's own profile, a tool in `environment` is installed by keyturn, and `install` remains only for a tool with no official archive. In ADR 0040, that every profile tool is pinned through the package files: a tool pinned in `environment` is not. In ADR 0113, the step for one tool in the workflow template: a project's own profile pins such a tool in `environment` instead; the step stays for keyturn's `go` profile until #356.

## Reasons

- The archive, its URL, and its SHA-256 are the same on every machine and in CI, so what the gate runs locally is what CI runs, and keyturn holds one way to install, not one for each tool or language. ADR 0120 already does this for scanners.
- Installing outside the sandbox, into a folder the agents cannot write, is the only option in which the pinned versions are what runs and no agent can replace them. The cost, a download and an unpacking outside the sandbox, is limited by the hash check before unpacking, by running nothing from the archive, and by the maintainer's approval.
- One field for the hosts and the package sources keeps the record and the sandbox's allow list from drifting apart: on the machine, a source not recorded is refused by the sandbox; in CI, by the gate.
- Stopping once, after `conventions` has chosen, is the earliest point at which the versions and hosts are known. The script does the checks a maintainer would otherwise look up, so the maintainer decides on results, not on research.
- A script called by the template keeps the template free of any language, and keeps CI's setup out of what the agents write.

## Consequences

- PR 2 of #133 builds the `environment` and `hosts` fields, the installer shared by the start script and CI, the start script's reading of the project's profile at `HEAD`, the one stop in `deliver`, and the gate's version check and source check, tested with the test profile of #132. PR 3 changes the card, the setting, the workflow template, and the worked example. The exact form of the fields is decided there, in this ADR's terms.
- A runtime or tool with no official archive is weaker than a pinned one. The gate checks only the version the tool says; it does not check where it came from or its bytes, and a tool can say any version. On the machine, it sits where the person put it, which other programs of the person's can write, and which the agents' sandbox may let them read and run. In CI, it comes from a step the person writes. The delivery report names each such tool under "What was not verified".
- The "source" check is only as good as the publisher's host recorded in `hosts`: a release replaced at its official source, with its published checksum replaced too, passes it. The waiting period is what limits that.
- The start script downloads and unpacks archives outside the sandbox, as it already installs the browser tool. A fault in the unpacking code runs with the person's rights.
- In CI, nothing asks the maintainer: CI installs the pins at the reference commit. A pin the maintainer has not approved yet runs there, on the CI runner, not on the person's machine.
- The browser tool and its server are still decided in #134 (which tool, and how a new one is tried), within this stop.
