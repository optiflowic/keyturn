# 0113. The gate's workflow installs golangci-lint from its release archive, at a pinned version and SHA-256

- Status: accepted; the step for one tool in the workflow template superseded by [0150](0150-a-project-s-environment-is-pinned-in-its-profile-and-installed-the-same-way-locally-and-in-ci.md) for a project's own profile (it pins such a tool in `environment`; the step stays for keyturn's `go` profile until #356), and that its step lives in the workflow template superseded by [0152](0152-the-workflow-template-s-steps-for-keyturn-s-profiles-move-to-its-readme.md) (it moves to `github/README.md`)
- Date: 2026-12-27

## Context

The gate's workflow template (`github/workflows/keyturn-gate.yml`) built golangci-lint with `go install ...@v2.15.0` on every full run. In the third end-to-end run, that step took 120 seconds of a run whose gate took 254, on each of the runs after the pull request was marked ready (#202, part 5). Building from source is also not what golangci-lint's own documentation recommends for CI.

What `go install` checked: the module's version, through the Go checksum database. Any other way must check at least as much, and nothing that runs on the agents' branches may write what a later run installs (#202, "Alternatives Considered").

## Options considered

1. **Keep `go install`**: checked by the Go checksum database, but about two minutes on every full run.
2. **A pinned third-party action that installs golangci-lint**: fast, but one more action to trust, with its own way of choosing and checking the binary.
3. **The release archive, checked against a SHA-256 pinned in the workflow**: one download, no build. The SHA-256 is taken from the project's published checksums file, and the archive's provenance is checked with GitHub's artifact attestation when the version is moved.
4. **A cache of Go's build cache**: fast, but written by runs on the agents' branches, which the gate must not trust.

## Decision

Option 3.

- The step "Install golangci-lint" downloads `golangci-lint-<version>-linux-amd64.tar.gz` from the project's GitHub release over HTTPS, and checks it against `GOLANGCI_LINT_SHA256`, pinned in the step next to `GOLANGCI_LINT_VERSION`. A mismatch fails the job before the binary is extracted or put on `PATH`.
- It also fails on a runner that is not linux-amd64, and when the release was built with an older Go than the one the project's `go.mod` sets up, since such a release cannot lint code for the newer Go. `go install` did not have this limit, since it built with the project's Go.
- The version and the checksum change together, in one commit, as `github/README.md` says. Before the pin is changed, the SHA-256 is compared with the release's checksums file, and the archive's provenance is verified (`gh attestation verify ... --repo golangci/golangci-lint`), which must name the project's release workflow at the version's tag. The version is chosen as [ADR 0054](0054-newest-stable-versions-checked-against-the-runtime.md) says.
- For v2.15.0, both checks passed: the checksums file gives the pinned SHA-256, and the SLSA provenance names `golangci/golangci-lint/.github/workflows/release.yml@refs/tags/v2.15.0`. The binary was built with go1.27.0.

## Reasons

- About two minutes less on every full run of the gate, for the same version.
- A SHA-256 pinned in the workflow fixes the exact bytes, as the actions are pinned to commits: the gate's tools cannot change under a project, and a replaced release asset fails the step. The provenance, checked when the pin changes, ties those bytes to the project's own release workflow.
- The workflow is written by a person and cannot be changed by the agents' token ([ADR 0042](0042-pm-merges-on-machine-checked-conditions.md)), so neither can the pin.

## Consequences

- `github/workflows/keyturn-gate.yml` has the new step; a project takes it when it copies the template again or moves its workflow, as `github/README.md` says.
- `github/README.md` has "Moving golangci-lint to another version".
- When a project's Go is newer than the Go a release was built with, the step stops with a message naming both, and golangci-lint moves to a newer release.
- `github/scripts/test_watch.py` runs the step as written, with the download stood in, and shows that a checksum that does not match, an older Go, and another machine stop it.
