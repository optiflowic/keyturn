# 0104. A profile names a check for each kind of security scan, the secret scan is the gate's own, and the gate reports each kind not scanned

- Status: accepted; that the profile fixes no version for a scanner, that its `install` text says how its download is verified, that the gate does not install it, and that each scan's pull request decides how its tool is installed, superseded by [0120](0120-the-gate-installs-each-scanner-from-a-pinned-checked-release.md); for the secret scan, failing on every finding at the head and sending it back to the developer, superseded by [0130](0130-the-gate-s-secret-scan-runs-betterleaks-over-every-commit-of-the-range.md)
- Date: 2026-12-24
- Supersedes: the list of profile fields in [0089](0089-gate-runs-every-check-in-the-same-minimal-environment.md) (adds `scans` and `scan_ignores`), and the result lines and the log's fields in [0065](0065-gate-marks-failures-only-in-qa-s-folders.md) and [0037](0037-gate-records-tool-versions.md) (adds `NOT SCANNED` and `not_scanned`), and which failing checks [0065](0065-gate-marks-failures-only-in-qa-s-folders.md) marks (a failing scan never is)

## Context

The stack profiles have no security scans, and each delivery report lists that as a known gap ([Stack profiles](../design/stack-profiles.md)). Phase 5 adds three kinds: static analysis for known vulnerability patterns (SAST, #268), a scan of every locked dependency for known vulnerabilities (#269), and a scan for leaked secrets (#270). They need the same decisions, made once before any of them is added (#267):

- how a profile defines a scan, and how the gate knows that a profile has none;
- how the gate gets the scanner ("Guardrails" 2: the gate's scanners are installed by the gate and never added to the project);
- where the rules and the vulnerability data come from, since the same commit can pass today and fail tomorrow when they change;
- what a scan may send over the network, and what happens when it cannot get its data;
- which findings fail the gate, and how one is let through, while the gate decides without an agent's judgment;
- which files the developer may not change.

keyturn fixes that the three kinds run and fail the gate, not the tools: each profile chooses the tool of a scan that depends on its stack, and the gate the tool of the one that does not, as [ADR 0054](0054-newest-stable-versions-checked-against-the-runtime.md) says, and says why in its README.

## Options considered

1. **A scan is an ordinary entry in `checks`, and nothing else**: the least change. The gate cannot tell a profile that scans for secrets from one that does not, so a missing scan prints nothing and is easy to read as passed.
2. **A scan is an entry in `checks`, and a new field `scans` names, for each kind, that check or `null`**: the scan runs and fails like every other check (a missing tool, a non-zero exit, a timeout), and the gate prints a line for each kind a part's profile has no check for. The kinds are fixed in the gate; the tools are not.
3. **A scan has its own fields (tool, rules, data source, output format) that the gate reads and runs itself**: the gate could check the data's date and parse the findings, the same way for every tool. It ties the gate to a format each tool must be adapted to, and it is more than the first scans need.

## Decision

Option 2, for the two kinds that depend on the stack. Every profile has `scans`, an object with `sast` and `dependencies`, each the name of one of its `checks` or `null`. The gate runs a scan as the check it names, and prints `NOT SCANNED [<part>]: <kinds>: ...` for each kind that is `null`, and records it in the log under `not_scanned`.

The secret scan does not depend on the stack: a leaked key looks the same in Go and in TypeScript, and it can be in any file of the repository, not only in a part's folder. So it is not a kind a profile names: it is the gate's own, one scan defined once for every stack and every part, over the whole repository and every commit in the range (#270). Until it is there, the gate prints `NOT SCANNED: secrets: ...`, with no part, and records it in the log with `part` and `profile` both `null`.

A kind not scanned does not fail the gate, and is also on the gate's last line (`gate: passed, not scanned [<part>]: <kinds>, not scanned: secrets (...)`): it is a known gap, which the delivery report lists under "What was not verified", never a pass.

For the rest, each scan follows these rules, which the pull request that adds it (#268, #269, #270) checks and records in the profile's README (for the secret scan, in the gate's):

- **The scanner**: the check runs a tool the profile lists in `tools`, installed outside the project and never added to its dependencies. As for every tool a profile names, the profile fixes no version: the version is the newest stable release, checked as ADR 0054 says, and the gate records the version it ran through the profile's `versions` command ([ADR 0037](0037-gate-records-tool-versions.md)). The tool's `install` text says how its download is verified (a checksum or a signature the tool publishes). The gate does not install it yet: "Guardrails" 2's "installed by the gate" is met by the person or the CI workflow following that text, until a later change has the gate install it; #268, #269, and #270 each say how theirs is installed in CI.
- **Rules and data**: the rules are the tool's own, at that version, plus any the profile ships in its folder. A dependency scan reads a public vulnerability database at the time it runs; the profile's `versions` command prints the date or version of that data, so that the gate's log records it with the tools' versions (a passing check's own output is not kept).
- **The network**: a scan may send package names and versions, never code.
- **Failing closed**: the gate judges a scan only by its exit code, as every check. So the check exits other than 0 on any finding, on any error, when it cannot reach or read its data, and when it scanned nothing (no lock file, no files, no rules); where the tool exits 0 in any of these, the check wraps it (for example, a flag that fails on findings, and a count of what was scanned). A scan that fails is never marked as failing only because of QA's folders.
- **What fails the gate**: every finding the check reports at the head, whether or not the base had it, since the deliverable ships with it (the maintainer's decision). A finding the base already had is not told apart: it goes back to the developer like any failure, and reaches the maintainer at the rework limit.
- **Letting a finding through**: only by a suppression an accepted ADR allows, read at the base ([ADR 0028](0028-gate-interface.md), [ADR 0038](0038-suppressions-allowed-in-a-folder.md)), for a dependency too. The gate does not judge findings. A scan's ignore and allow files (and the entries in them) let findings through, so they are protected paths, and stricter than a linter config: a profile lists them in a new field, `scan_ignores` (glob patterns, matched anywhere in the repository, as `protected`), which, unlike `protected`, a `conventions` commit may not change either. So no role changes one during a task: the gate fails the developer's change as one to a protected path, and stops on another role's. Only the maintainer changes one, outside a task, together with the accepted ADR that allows each entry, which the gate then reads at the base. The secret scan's ignore files are the gate's own protected paths, named when #270 chooses the tool.
- **Protected paths**: the scan's config and rules are in the profile's `protected`, its ignore and allow files in `scan_ignores`, and its suppression comments in `suppressions`, so the developer cannot change or add them.

Left to the scans' pull requests: how the tool is installed in CI, and how its download is verified (#268, #269, #270); how a check reaches rules the profile ships, since a check gets no path to the profile's folder (#268); how a dependency scan refuses data older than a limit, instead of a stale cache passing offline (#269); and how the gate's secret scan covers the whole repository and every commit in the range, and which tool it runs (#270).

## Reasons

- A missing scan must be visible to the gate, or a delivery report made with a profile that lacks one could read as fully checked; option 1 cannot show it. The `NOT SCANNED` line is written by the gate, not by an agent, so a role cannot leave it out.
- Running a scan as a check reuses what every check already has: a missing tool stops the gate, a non-zero exit fails it, the timeout, the fixed environment ([ADR 0089](0089-gate-runs-every-check-in-the-same-minimal-environment.md)), the mark for QA's folders, and the log. Failing closed on a missing tool, an error exit, and a timeout comes from that; failing closed on findings, missing data, and an empty scan is the check's own duty, as "Failing closed" says.
- Option 3 would fix a format before any tool has been chosen; a later ADR can add it when two tools need the same parsing.
- Failing on every finding at the head, and not only the new ones, is stricter, and a base with findings costs the first task its rework rounds. That is what the client is told is checked; a finding is let through only by an accepted ADR, as other suppressions are.
- An ignore file is a list of findings let through. If `conventions` could change it as it changes a linter config, a task could let its own findings through without an ADR; keeping it out of every role's reach leaves that to the maintainer.
- One secret scan for every stack is simpler than one per profile, covers files outside every part (a `.env` at the root, a CI file), and cannot be left out of a new profile.

## Consequences

- `gates/gate.py` requires `scans` and `scan_ignores` in every profile, protects the paths in `scan_ignores` from every role, checks that each value names one of its checks and that no check stands for two kinds (it cannot check that the named check runs a scanner: the profile's README says what each one runs), and prints and logs each kind not scanned. `go` and `react-spa` have `null` for both kinds and no `scan_ignores` until #268 and #269, and every gate prints the secret scan as not scanned until #270.
- `deliver` and the delivery report can take the kinds not scanned from the gate's log, instead of from each profile's README; changing them to do so is follow-up work.
- Each scan's pull request still decides what its tool needs: the version and its check, the data source, the rules, and the ways around the tool (#268, #269, #270).
- Because the data changes, a gate that passed can fail later on the same commit. A task whose gate fails only on new data is reworked like any other failure; watching a delivered project for new vulnerabilities stays with the operations role (phase 12).
