# 0120. The gate installs each scanner from a release it pins, checked on every run

- Status: accepted
- Date: 2026-12-30
- Supersedes: in [0104](0104-security-scans-in-the-profiles-and-the-gate.md), from "The scanner": that the profile fixes no version for a scanner, that its `install` text says how its download is verified, and that the gate does not install it; from its Consequences and the work left to the scans' pull requests: that each scan's pull request decides the version, its check, and how the tool is installed in CI. In [0089](0089-gate-runs-every-check-in-the-same-minimal-environment.md), as amended by 0104: the list of profile fields (adds `scanners`).

## Context

[ADR 0104](0104-security-scans-in-the-profiles-and-the-gate.md) decided how a profile names its security scans and how the gate reports a kind it does not run. It left one part of #267 open. "Guardrails" 2 says that the gate installs its scanners and never adds them to the project. ADR 0104 meets that only through the person or the CI workflow following the tool's `install` text, "until a later change has the gate install it", with the newest stable release, checked as [ADR 0054](0054-newest-stable-versions-checked-against-the-runtime.md) says and recorded through `versions`. Each scan's issue (#268, #269, #270) would then decide again how its tool is installed, checked, and moved to a new release.

What constrains it:

- A scanner's version decides what fails the gate. With no version fixed, the same commit can pass on one machine and fail on another, or locally and not in CI. [ADR 0091](0091-ci-gate-passes-before-the-acceptance.md) needs the two to agree.
- What the agents' branches can change must not change what a later run installs ([ADR 0113](0113-golangci-lint-from-its-release-archive.md)). The checks run the project's own code (builds and tests) as the same user, so anything on disk that the checks can write is not trusted on a later run. A project's own profile is on the task branch, so it will be a protected path, read from a commit the developer cannot change (#132).
- A scanner is not part of the deliverable, so it never goes into the project's dependencies ([ADR 0015](0015-dependency-kinds.md)).
- keyturn treats no stack specially: each project gets its own profile, kept in the project and written by `conventions` ([ADR 0127](0127-every-project-gets-its-own-profile-and-conventions.md)). So the pins of a project's scans cannot be reviewed in keyturn's pull requests, and the gate can hold no install step for one language.
- The checks run in a fixed environment with an empty home folder, and the gate stops when a tool is another one there than for the caller ([ADR 0089](0089-gate-runs-every-check-in-the-same-minimal-environment.md)). The gate may be run on macOS or Linux, on amd64 or arm64.
- The vulnerability data a dependency scan reads changes every day. That is the scan's purpose, and it is recorded, not pinned (ADR 0104).

## Options considered

1. **Leave it as ADR 0104 has it.** Each tool's `install` text says how to install it, at the newest stable release, checked as ADR 0054 says. This needs nothing new. But the version that runs differs between machines and CI, nothing checks that the installed scanner is the release that was checked, and #268 to #270 each write their own install step.
2. **Pin the release, and have the workflow install it in CI only, as ADR 0113 does for golangci-lint.** Locally, the gate compares the version the tool prints with the pin, and stops on a difference. CI runs the checked bytes. Locally, the check is on a version string, which a different build can print, and every machine still needs its own install step.
3. **Pin the release, and have the gate install it, checked on every run.** Each run checks the pinned archive against its SHA-256 and unpacks it into the run's own temporary folder. The gate runs that copy by its full path. The same steps run locally and in CI, so both run the same bytes.
4. **Run each scanner from a container image pinned by digest.** It is one mechanism for every tool, and the digest checks the bytes. But it needs Docker on every machine that runs the gate, and Docker is not one of keyturn's requirements. A scanner in a container also cannot use the part's toolchain.

## Decision

Option 3, by the maintainer's decision, for the profiles that every project now gets ([ADR 0127](0127-every-project-gets-its-own-profile-and-conventions.md)).

- **Where the pins live.** A profile's new field `scanners` pins each scanner its scan checks run: its name, version, the archive's URL, and a SHA-256 for each platform the project runs the gate on (the machines it is run on and the CI runner). A check names a pinned scanner by its name, and the gate puts that copy's full path in its place. In a project's own profile, the pins are in the project, a protected path, written by `conventions` when the profile is made or researched again ([ADR 0128](0128-conventions-researched-from-primary-sources-and-grown.md)). The gate's own secret scan, which no profile owns, has its pin in a file of the gate's in keyturn (`gates/scanners.json`), moved by the maintainer in a pull request to keyturn that checks the release as ADR 0054 says, as ADR 0113 does.
- **What the gate installs.** For now, only a release archive. A scanner with no release archive (one installed only through a package manager) is decided in the issue that needs it (#268, #269), with an ADR of its own. The gate holds no install step for one language.
- **Installing and checking.** The gate keeps only the downloaded archives, in its cache folder (`~/.cache/keyturn-gate/scanners/`, or under `XDG_CACHE_HOME`, ADR 0089). On every run, it checks the archive against the pinned SHA-256 and unpacks it into a new folder of that run, which no check has written to. A cached archive that the checks changed fails its checksum and is downloaded again. A missing pin for the machine's platform, a failed download, or a wrong checksum stops the gate with exit 2, and the scan is never reported as passed. A run with every archive in the cache needs no network.
- **The tools' check.** A pinned scanner runs by its full path, so ADR 0089's comparison of a tool between the caller's environment and the checks' does not apply to it. The gate records the pinned version with the others (ADR 0037).
- **Checking the official values.** The context that probes the profile (#135), which did not write it, checks in the same run that each pinned checksum is the one the scanner's project publishes, and its signature where one is published, and records the URL of each place it looked. For each checksum it reports one of: matched, did not match, or could not check; for the signature: verified, failed, none published, or could not check. When it cannot reach the official values (for example, the network is refused), it reports that it could not check them, never that they match.
- **The maintainer's approval.** The maintainer approves the scanner part of a project's profile: each scanner's name, version, source, and checksums, and nothing else in the profile. The approval is a resume line in "History" of the task's state file, `(scanner pins approved, by the maintainer's decision: <hash>)`, where `<hash>` is the SHA-256 of that part alone, in a form that does not change with formatting (its JSON with the keys sorted and no whitespace between tokens). A change elsewhere in the profile needs no new approval. While the scanner part does not change, the approval stays valid in later deliveries, and is found in an earlier task's state file. It is checked twice: before `implement` starts, and before the acceptance. Without it, the task stops before `implement` (or, at the second check, before the acceptance), and shows the maintainer, in a few lines they can read as they are, what the probe found for each scanner: each checksum's result (matched, did not match, or could not check), the signature's result (verified, failed, none published, or could not check), and the URL it checked. A checksum that did not match, or a signature that failed, is shown first.
- **The client** is informed of the scanners and their versions, not asked, also when a pin changes.

Not decided here: which tool each scan uses. #268, #269, and #270 each choose theirs, as ADR 0054 says, and add its pin.

## Reasons

- It meets "Guardrails" 2 as written: the gate installs its scanners, and nothing goes into the project.
- The same bytes run locally and in CI, so a scan cannot pass in one and fail in the other because of the tool's version (ADR 0091). Only the data still changes, which ADR 0104 records.
- Checking the archive on every run, and unpacking it into a new folder of that run, keeps a cached copy changed in an earlier run from being used, which a check of the version string (option 2) does not. A check that runs earlier in the same run, as the same user, could still write to that folder; the gate does not close that.
- It needs no Docker (option 4), and no install step for one language in the gate.
- Approving only the scanner part, with a hash that ignores formatting, keeps the maintainer's question to a change in what is installed, and lets one approval serve the deliveries after it.
- Checksums only for the platforms the project runs the gate on keep the values the probe and the maintainer check to the ones that are used.

## Consequences

- None of this runs yet. `gates/gate.py` gets the field, the install step, and the substitution of the path, with tests for each way it fails: no pin for the platform, a failed download, a wrong checksum, and a cache it cannot write. The secret scan's pin file comes with #270; the probe's check, the approval, and its two checks with #135.
- The approval line is written by the orchestrating session, like every resume line, so this record alone does not stop an agent from writing a false approval. It shows that an approval was recorded for that scanner part, not that the maintainer gave it.
- The approval covers only the scanner part. A change elsewhere in the profile, such as a scan's check that runs the scanner with other arguments, or `scan_ignores`, needs no new approval: the probe (#135) and the protected paths (#132) guard those, not the approval.
- A pinned scanner gets no new rules or fixes until its pin moves: in a project, when the profile is researched again (#358), with a new approval; for the gate's own secret scan, when the maintainer moves it in keyturn. A delivered project gets a moved pin of the gate's own scan only with a new plugin version.
- A platform the pin leaves out stops the gate on that machine, with a message that names it.
- The first run on a machine downloads the archives, which needs network access to the release host.
- This pins the scanners only. The other tools a profile names stay unpinned, as ADR 0040 and ADR 0054 leave them (#118), until #133 and #134 decide them per project.
- Once this is built, `docs/design/guardrails.md` 2 and `docs/design/stack-profiles.md` say that the gate installs its scanners.
