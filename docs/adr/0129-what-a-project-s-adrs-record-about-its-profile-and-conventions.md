# 0129. What a project's ADRs record about its profile and conventions

- Status: accepted
- Date: 2026-12-30
- Supersedes: in [0015](0015-dependency-kinds.md), the kind "Development tools the stack profile names", approved by the profile: once a project has its own profile, a development tool is approved by the project's ADR that chose it (below), and a profile in keyturn's pull requests no longer stands in for the client's approval.

## Context

A project's profile and conventions are researched and grown ([ADR 0128](0128-conventions-researched-from-primary-sources-and-grown.md)). Each choice needs a record that says why, so that it is not argued again, can be checked later, and can be replaced when the research is done again. A project already keeps its ADRs in `keyturn/internal/adr/` ("Architecture decision records" in `docs/design/documents.md`).

But a profile and its conventions hold many small rules. An ADR for each would bury the few real choices among many lines that only repeat what an official guide says.

[ADR 0015](0015-dependency-kinds.md) lets a development tool that keyturn's profile names go without the client's approval, since keyturn's own pull requests review the profile. A project's own profile is not reviewed there.

## Options considered

1. **One ADR per rule.** Every rule is traceable, but the ADRs become a list of the official guide, and each later change supersedes many files.
2. **No ADR; each rule cites its source in the conventions.** Light, but a choice between options leaves no record of the options or the reason, and nothing says what a delivery changed or declined.
3. **An ADR for each choice made by comparing options, one line with its source and date for a common practice, and one ADR per delivery for the changes.**

## Decision

Option 3, by the maintainer's decision (#130).

- **A compared choice is an ADR**: what was researched, the options, the sources and their dates, and the reason. When the profile and conventions are made, one ADR compares the options for the profile (its tools, the environment, the forms of suppression and how tests are counted) and holds every rule taken from a source that is not official (ADR 0128), each with its reason. A rule taken from the client's or team's existing conventions names them as its source, and is in that ADR too.
- **A common practice is one line.** A rule the official sources recommend, with no real alternative, is one line of the conventions' table with its source and date, not an ADR of its own.
- **One ADR per delivery for the changes.** What a delivery's `conventions` added, changed, or removed, and the candidates it declined with why, go in one ADR. A delivery that changed nothing makes no ADR: the date of the research and "no change" are written in `conventions.md`.
- **Each line points back.** Each line of the conventions names its ADR or its source.
- **Research again supersedes.** A changed result is a new ADR that supersedes the earlier one, which is never edited.
- **Development tools.** A development tool (one that only checks, formats, or tests the code, and is not part of the deliverable) recorded in the project's ADR needs no client agreement, unless the client asked to be consulted on it ([ADR 0074](0074-decisions-the-client-asked-to-be-consulted-on-need-agreement.md)); otherwise the client sees it for information. Dependencies that ship in the deliverable keep ADR 0015's rules. The scanners' pins are approved by the maintainer (ADR 0120, rewritten in #339).

## Reasons

- The few real choices keep their options and reasons; the many common rules stay one line each, with a source that can be read again.
- One ADR per delivery shows, in one place, what a delivery changed and what it declined, which is what a later delivery and the maintainer need.
- A tool that only checks the code does not change what the client receives. The project's ADR, with its sources, and the probe of the profile (#135) take the place of keyturn's own review.

## Consequences

- None of this runs yet. Today, a development tool is approved by keyturn's `go` and `react-spa` profiles, as ADR 0015 says. #134 and #135 build the comparison ADR, the lines, and the information to the client; #357 and #358 the ADR per delivery and the superseding.
- The project's ADR index grows by at most one ADR per delivery for its conventions, and none for a delivery that changes nothing.
