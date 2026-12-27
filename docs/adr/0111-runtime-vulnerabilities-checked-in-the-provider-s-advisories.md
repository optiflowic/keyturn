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

Option 3. It adds to [ADR 0054](0054-newest-stable-versions-checked-against-the-runtime.md) and changes none of its decisions: the waiting period, and its exception for a release that fixes a known vulnerability of the release before it, stay as ADR 0054 writes them.

- Whenever `design` writes or changes the design (a first design, a change, or a rerun; not a run that only records answers that change no decision, nor one that answers questions once `implement` has started, [ADR 0058](0058-design-answers-during-implement.md)), it checks the known vulnerabilities of each part's runtime: of the version in use, and of the version it names. The version in use is the one the design on the default branch names, what the last delivery runs; for a design from before the runtime line, the version the gate's workflow or the project's own files set; none in a first design. It looks in the runtime provider's own security advisories (what the provider publishes about vulnerabilities and the releases that fix them, not only its list of releases) and in a vulnerability database that lists the runtime's own vulnerabilities, as at that time, never from memory.
- A release list that does not mark a release as a security release says nothing about its vulnerabilities.
- It also checks, in the provider's own information (its release schedule or support policy), until when the provider supports the release line of each of those versions, and records the date and where it looked.
- A version in use whose release line is supported and that has no known vulnerability is kept: an earlier choice is not made again. When its line's support has ended, the provider no longer publishes advisories for it, so finding none says nothing: its vulnerabilities are written as not known, never "none", and that is never a reason to keep it. Moving to another release line changes what the client gets, so the client is asked on a decision card, and the parts that run on it wait. When it has a known vulnerability, the runtime moves to the newest release of the same release line (one series its provider supports and keeps compatible, as its release policy names it, which may include feature releases: for example Node.js 26.x, Go 1.27.x, or Python 3.12.x) that fixes it and passes ADR 0054's checks; that move needs no ADR and no new agreement, since approving the stack covers the toolchain ([ADR 0015](0015-dependency-kinds.md)). When no release passes (no fix yet, a fix that fails another check, or a fix only in another release line), the version stays, and the client is asked on a decision card, as for a dependency that no option passes; the parts that run on it wait.
- `design.md` gives the results on lines of their own, next to the runtime line: the support's end date of each release line, and, for the version in use and the one named, each vulnerability with the release that fixes it, each with where it was looked and the date. A place that could not be reached is written as `not checked` with why, never "none", and the runtime is then handled as a dependency that could not be checked.
- The rule names no tool or site: what the provider publishes, and which database lists the runtime, differ from one runtime to another.

## Reasons

- A runtime's vulnerabilities are announced by its provider, often after the release that fixes them; the release list alone cannot tell a security release from another one.
- Checking the version in use catches a vulnerability found after an earlier task chose the version, which the newest-release rule alone does not, since an earlier choice is not chosen again.
- Moving only within the release line keeps a security fix small: a release the provider keeps compatible with the one in use, no new agreement, and no change the client sees; a move to another series may break compatibility and changes what the client gets, so the client decides it.
- A runtime past its support gets no more advisories and no more fixes: an empty list of advisories for it is silence, not safety, and only a move to a supported line keeps it safe.
- Writing where it looked lets a reviewer see what the check covered, and `not checked` keeps an unchecked runtime visible instead of reading as safe.

## Consequences

- The `design` skill's runtime rule moves to `references/the-runtime.md`, with the check of the version in use; "Changing the design" points to it, and step 6 checks that the line for its known vulnerabilities has the result.
- The design template, and the worked example, have lines for the runtime's support and its known vulnerabilities, apart from the runtime line that the comparison with the workflow reads.
- A move to a fix within the same release line changes only the runtime's lines and the comparison with the workflow; it is not a changed decision.
- When the gate's workflow sets the runtime's version itself, moving to a fix changes it, so the comparison with the workflow ([ADR 0092](0092-design-compared-with-the-gate-s-workflow.md)) stops the task for the maintainer, as for any change of version. When the workflow reads the version from a file of the project, the developer changes that file, and no stop is needed.
- The gate does not check the runtime's vulnerabilities; that stays with the dependency scans (#269).
