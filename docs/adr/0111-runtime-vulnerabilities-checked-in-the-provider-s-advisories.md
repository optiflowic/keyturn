# 0111. A runtime's known vulnerabilities are checked in its provider's security advisories and in a vulnerability database, for the version in use and for the one chosen

- Status: accepted
- Date: 2026-12-27

## Context

[ADR 0054](0054-newest-stable-versions-checked-against-the-runtime.md) checks the runtime as a dependency, known vulnerabilities included, and lets a release that fixes a known vulnerability of the one before it skip the 7-day waiting period. It does not say where a runtime's vulnerabilities are found, and the `design` skill's example of a source is OSV, which is keyed by package and does not list every runtime's own vulnerabilities.

In the third end-to-end run (#317), Node.js 26.15.1 fixed a critical vulnerability of 26.15.0. Node.js announced it in a separate security advisory after the release, and its release list did not mark 26.15.1 as a security release. `design` read only the release list and wrote that 26.15.1 was not a security release. The task before it had kept 26.15.0, which has the vulnerability, because 26.15.1 was inside the waiting period. So the exception for a fix that does not wait depended on a mark the release list may not have, and nothing asked a later task to look again at the version the project already ran.

## Options considered

1. **Leave the rule as it is, and rely on the gate's dependency scan (#269)**: no change now, but a dependency scan reads the project's packages, not the runtime the workflow installs, and the scan is not built yet.
2. **Name one source per runtime** (for example, Node.js's vulnerability blog, or the Go vulnerability database): precise for the two profiles, but a site moves or changes, and a runtime without a profile has none.
3. **Check, for the runtime, the provider's own security advisories and a vulnerability database, for the version in use and for the one chosen, and record where you looked**: works for any runtime, and a release list without a security mark is never read as "no vulnerability".

## Decision

Option 3, in addition to ADR 0054, which stays as it is:

- Whenever `design` writes or changes the design (a first design, a change, or a rerun; not a run that only answers questions once `implement` has started, [ADR 0058](0058-design-answers-during-implement.md)), it checks the known vulnerabilities of each part's runtime: the version the project already names, if any, and the version it chooses. It looks in the runtime provider's own security advisories (what the provider publishes about vulnerabilities and the releases that fix them, not only its list of releases) and in a vulnerability database, as at that time, never from memory.
- A release list that does not mark a release as a security release says nothing about its vulnerabilities.
- A release that fixes a known vulnerability of the version in use, or of the release before it, is taken without waiting, as ADR 0054 says. When the only release that fixes it changes what the client gets (for example, a new major version), or no release fixes it yet, it is an open question, decided as for any dependency that fails its check.
- The runtime line in `design.md` gives the result and where it was looked. When `design` cannot reach a source, it writes `not checked` with why, never "none".
- The rule names no tool or site: what the provider publishes, and which database lists the runtime, differ from one runtime to another.

## Reasons

- A runtime's vulnerabilities are announced by its provider, often after the release that fixes them; the release list alone cannot tell a security release from another one.
- Checking the version in use catches a vulnerability found after an earlier task chose the version, which the newest-release rule alone does not, since an earlier choice is not chosen again.
- Writing where it looked lets a reviewer see what the check covered, and `not checked` keeps an unchecked runtime visible instead of reading as safe.

## Consequences

- The `design` skill's runtime rule moves to `references/the-runtime.md`, with the check of the version in use; "Changing the design" points to it, and step 6 checks that the runtime line has the result.
- The design template's runtime line, and the worked example's, give the known vulnerabilities and where they were looked.
- Moving the runtime to a fix changes the version the gate's workflow sets, so the comparison with the workflow ([ADR 0092](0092-design-compared-with-the-gate-s-workflow.md)) stops the task for the maintainer, as for any change of version.
- The gate does not check the runtime's vulnerabilities; that stays with the dependency scans (#269).
