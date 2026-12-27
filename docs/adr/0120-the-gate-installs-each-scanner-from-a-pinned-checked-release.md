# 0120. The gate installs each scanner from a release it pins, checked on every run

- Status: accepted
- Date: 2026-12-28
- Supersedes: in [0104](0104-security-scans-in-the-profiles-and-the-gate.md), from "The scanner": that the profile fixes no version for a scanner, that its `install` text says how its download is verified, and that the gate does not install it yet; from its Consequences and the work left to the scans' pull requests: that each scan's pull request decides the version, its check, and how the tool is installed in CI. In [0089](0089-gate-runs-every-check-in-the-same-minimal-environment.md), as amended by 0104: the list of profile fields (adds `scanners`).

## Context

[ADR 0104](0104-security-scans-in-the-profiles-and-the-gate.md) decided how a profile names its security scans and how the gate reports a kind it does not run. It left one part of #267 open. "Guardrails" 2 says that the gate installs its scanners and never adds them to the project. ADR 0104 meets that only through the person or the CI workflow following the tool's `install` text, "until a later change has the gate install it", with the newest stable release, checked as [ADR 0054](0054-newest-stable-versions-checked-against-the-runtime.md) says and recorded through `versions`. Each scan's issue (#268, #269, #270) would then decide again how its tool is installed, checked, and moved to a new release.

What constrains it:

- A scanner's version decides what fails the gate. With no version fixed, the same commit can pass on one machine and fail on another, or locally and not in CI. [ADR 0091](0091-ci-gate-passes-before-the-acceptance.md) needs the two to agree.
- What the agents' branches can change must not change what a later run installs ([ADR 0113](0113-golangci-lint-from-its-release-archive.md)). The checks run the project's own code (builds and tests) as the same user, so anything on disk that the checks can write is not trusted on a later run.
- A scanner is not part of the deliverable, so it never goes into the project's dependencies ([ADR 0015](0015-dependency-kinds.md)).
- The checks run in a fixed environment with an empty home folder, and the gate stops when a tool is another one there than for the caller ([ADR 0089](0089-gate-runs-every-check-in-the-same-minimal-environment.md)). The gate runs on macOS and Linux, on amd64 and arm64.
- The vulnerability data a dependency scan reads changes every day. That is the scan's purpose, and it is recorded, not pinned (ADR 0104).

## Options considered

1. **Leave it as ADR 0104 has it.** Each tool's `install` text says how to install it, at the newest stable release, checked as ADR 0054 says. This needs nothing new. But the version that runs differs between machines and CI, nothing checks that the installed scanner is the release that was checked, and #268 to #270 each write their own install step.
2. **Pin the release in keyturn, and have the workflow install it in CI only, as ADR 0113 does for golangci-lint.** Locally, the gate compares the version the tool prints with the pin, and stops on a difference. CI runs the checked bytes. Locally, the check is on a version string, which a different build can print, and every machine still needs its own install step.
3. **Pin the release in keyturn, and have the gate install it, checked on every run.** Each run checks the pinned archive against its SHA-256 and unpacks it into the run's own temporary folder. The gate runs that copy by its full path. The same steps run locally and in CI, so both run the same bytes.
4. **Run each scanner from a container image pinned by digest.** It is one mechanism for every tool, and the digest checks the bytes. But it needs Docker on every machine that runs the gate, and Docker is not one of keyturn's requirements. A scanner in a container also cannot use the part's toolchain (govulncheck needs the project's Go).

## Decision

Option 3, by the maintainer's decision.

- **Where the pins live.** A profile's new field `scanners` pins each scanner its scan checks run. For each one it gives the version, the archive's URL, and its SHA-256 for each platform the release has, out of linux-amd64, linux-arm64, darwin-amd64, and darwin-arm64. A check names a pinned scanner by its name, and the gate puts that copy's full path in its place. The gate's own secret scan, which no profile owns, has its pin in a file of the gate's (`gates/scanners.json`). The pins are in keyturn, not in the project, so no agent's branch changes them.
- **Installing and checking.** The gate keeps only the downloaded archives, in its cache folder (`~/.cache/keyturn-gate/scanners/`, or under `XDG_CACHE_HOME`, ADR 0089). On every run, it checks the archive against the pinned SHA-256 and unpacks it into a new folder of that run, which no check has written to. A cached archive that the checks changed fails its checksum and is downloaded again. A missing pin for the machine's platform, a failed download, or a wrong checksum stops the gate with exit 2, and the scan is never reported as passed. A run with every archive in the cache needs no network.
- **The tools' check.** A pinned scanner runs by its full path, so ADR 0089's comparison of a tool between the caller's environment and the checks' does not apply to it. The gate records the pinned version with the others (ADR 0037).
- **Moving a pin.** The maintainer moves a pin in a pull request to keyturn. That pull request checks the release as ADR 0054 says, including its signature or provenance where the project publishes one, at pin time, as ADR 0113 does. It names the pinned versions in the profile's `README.md`, and bumps the plugin's version. A scanner with no published signature is checked by the ADR 0054 items alone, and its `README.md` says so.
- **A scanner that is not a release archive.** A scanner shipped only through a package manager is pinned with that manager's hash-checked install, into the run's folder. For example: a requirements file with hashes for `pip install --require-hashes`, or a lock file for `npm ci`, kept in the profile's folder. A Go tool that needs the part's toolchain (govulncheck) is pinned by version and installed with `go install <module>@<version>`, with `GOMODCACHE`, `GOCACHE`, and `GOBIN` set to new folders of that run, never the profile's caches or any folder a check can write, and with `GOFLAGS=-mod=mod`, `GONOSUMDB`, `GONOSUMCHECK`, `GOINSECURE`, and `GOPRIVATE` empty, `GOSUMDB` at its default, and `GOPROXY` at its default. Go does not check an unpacked module folder again, only the downloaded archive, so the install downloads the module, checks it against the Go checksum database, and builds it in folders no check has written to, on every run. The checksum database checks the module's source, not the built binary, and the download and build add time to each run (ADR 0113). The profile's `README.md` says so.

Not decided here: which tool each scan uses. #268, #269, and #270 each choose theirs, as ADR 0054 says, and add its pin.

## Reasons

- It meets "Guardrails" 2 as written: the gate installs its scanners, and nothing goes into the project.
- The same bytes run locally and in CI, so a scan cannot pass in one and fail in the other because of the tool's version (ADR 0091). Only the data still changes, which ADR 0104 records.
- Checking the archive on every run, and unpacking it into a folder no check has written to, keeps a cached copy from being changed between runs, which a check of the version string (option 2) does not.
- It needs no Docker (option 4), and it leaves #268 to #270 only the choice of a tool and its pin.

## Consequences

- `gates/gate.py` gets the field, the install step, and the substitution of the path, with tests for each way it fails: no pin for the platform, a failed download, a wrong checksum, and a cache it cannot write. The secret scan's pin file comes with #270.
- A pinned scanner gets no new rules or fixes until the maintainer moves its pin. Watching for new releases is the maintainer's, as for the golangci-lint pin (ADR 0113). A delivered project gets a moved pin only with a new plugin version.
- Each move of a pin needs up to four checksums. A platform the release does not have, or that the pin leaves out, stops the gate on that machine with a message that names it.
- The first run on a machine downloads the archives, which needs network access to the release host.
- This pins the scanners only. The other tools a profile names stay unpinned, as ADR 0040 and ADR 0054 leave them (#118). golangci-lint's install in the workflow (ADR 0113) could later move into the gate the same way; that is not part of this decision.
- Once this is accepted and built, `docs/design/guardrails.md` 2 and `docs/design/stack-profiles.md` say that the gate installs its scanners.
