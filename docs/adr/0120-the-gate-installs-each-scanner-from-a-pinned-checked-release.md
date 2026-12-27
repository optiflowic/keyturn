# 0120. The gate installs each scanner from a release its profile pins, with the release's checksum

- Status: proposed
- Date: 2026-12-28
- Supersedes (once accepted): in [0104](0104-security-scans-in-the-profiles-and-the-gate.md), "The scanner": that the profile fixes no version for a scanner, and that the gate does not install it yet

## Context

[ADR 0104](0104-security-scans-in-the-profiles-and-the-gate.md) decided how a profile names its security scans and how the gate reports a kind it does not run. It left one part of #267 open. "Guardrails" 2 says that the gate's scanners are installed by the gate and never added to the project. ADR 0104 met this only through the person or the CI workflow following the tool's `install` text, "until a later change has the gate install it". Each scan's issue (#268, #269, #270) would otherwise decide again how its tool is installed, checked, and versioned.

What constrains it:

- A scanner's version decides what the gate fails on. With no version fixed (ADR 0104, after ADR 0054), the same commit can pass on one machine and fail on another, or locally and not in CI (ADR 0091 needs the two to agree).
- What the agents' branches can change must not change what a later run installs ([ADR 0113](0113-golangci-lint-from-its-release-archive.md), #202).
- A scanner is not part of the deliverable, so it never goes into the project's dependencies (ADR 0015).
- The gate runs checks in a minimal environment (ADR 0089), on macOS and Linux, locally and in CI. It must fail closed when it cannot install or check a tool.
- The vulnerability data a dependency scan reads changes every day. That is the scan's purpose, and it is recorded, not pinned (ADR 0104).

## Options considered

1. **Leave it as ADR 0104 has it.** Each tool's `install` text says how a person or CI installs it, at the newest release. This needs nothing new. But nothing checks that the installed scanner is the one the text names, versions differ between machines, and #268 to #270 each write their own install step.
2. **The profile pins each scanner's release (version, and the SHA-256 of each platform's archive), and the gate installs it itself.** It installs into a cache outside the project (`~/.keyturn/tools/<tool>/<version>/`, or `$RUNNER_TEMP` in CI). It checks the archive against the pinned checksum before it unpacks it, and runs only that copy. The gate's workflow does the same through the gate, so the local gate and CI run the same release. Moving to another release is a change to the profile, which is in keyturn and not in the project, so no agent's branch can change it. The maintainer checks the release as ADR 0054 says, as ADR 0113 does for golangci-lint today.
3. **Option 2 without the gate installing it:** the profile pins the release and its checksum, and the person or the workflow installs it. The gate refuses to run a scanner whose `versions` output is not the pinned version. This is less code in the gate, but every machine still needs its own install step. The check is on the version the tool reports, not on the bytes that run.
4. **Run each scanner from a container image pinned by digest.** It is one mechanism for every tool, and the image digest checks the bytes. But it needs Docker on every machine that runs the gate, and Docker is not one of keyturn's requirements. A scanner in a container also cannot read the part's toolchain (govulncheck needs the project's Go).

## Decision

Option 2, once accepted. A profile pins each scanner its `scans` name (and the gate's own secret scan): its version, and for each supported platform, the archive's URL and its SHA-256. The gate:

- installs the scanner into a cache outside the project, keyed by tool and version;
- checks the archive against the pinned SHA-256, and, where the project publishes one, its signature or provenance;
- runs only that copy;
- records the pinned version in its log (ADR 0037).

A missing platform, a failed download, or a wrong checksum stops the gate with exit 2, and the scan is never reported as passed. The gate's workflow runs the same install through the gate.

A tool that a scanner needs from the part's own toolchain is not pinned this way. For example, govulncheck, installed with `go install` at a pinned version, is checked through the Go checksum database, as `go install` already does (ADR 0113).

Not decided here: which tool each scan uses. #268, #269, and #270 each choose theirs, as ADR 0054 says, and add its pin.

## Reasons

- It meets "Guardrails" 2 as written: the gate installs its scanners, and nothing goes into the project.
- The same release runs locally and in CI, so a scan cannot pass in one and fail in the other because of the tool's version (ADR 0091). Only the data still changes, which ADR 0104 already records.
- Pins in the profile cannot be changed by an agent's branch, so the developer cannot pick a scanner that finds less. This is the same rule ADR 0113 applies to golangci-lint in CI, now for every scanner and for the local gate too.
- A checksum checks the bytes that run, which a version string does not (option 3).
- It needs no Docker (option 4), and it keeps #268 to #270 to choosing a tool and its pin.

## Consequences

- `gates/gate.py` gets an install step for pinned tools, with tests for each way it fails: no pin for the platform, a download that fails, a wrong checksum, and an unreadable cache. `profile.json` gets a field for the pins; the profile's `README.md` names the pinned versions.
- Moving a scanner to another release is a pull request to keyturn that changes the pin and bumps the plugin's version. A delivered project gets the new scanner only with a new plugin version.
- The first run on a machine downloads the scanners, which needs network access to the release host. A run with no network fails closed, as a scan that cannot reach its data already does (ADR 0104).
- golangci-lint's install in the workflow (ADR 0113) could later move into the gate the same way. That is not part of this decision.
- `docs/design/guardrails.md` 2 and `docs/design/stack-profiles.md` say that the gate installs its scanners, once this is accepted and built.
