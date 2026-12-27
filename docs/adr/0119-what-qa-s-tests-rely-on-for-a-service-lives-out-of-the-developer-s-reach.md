# 0119. What QA's tests rely on for a service lives out of the developer's reach

- Status: accepted
- Date: 2026-12-28

## Context

"Services the tests need" in the design says, for each service a test needs (a database, an emulator), its version, who starts it, and how a test reaches it ([ADR 0090](0090-design-says-how-tests-get-their-services.md)). It did not say where the service's setup lives: a compose file, a start script, the helper that waits for the service, its data.

When the gate's workflow starts the service, its setup is in `.github/workflows/`, which no agent may change. When the tests start it (from the beginning, or after the maintainer decides that the design changes instead of the workflow, ADR 0102), its setup moves into the project ([ADR 0102](0102-maintainer-may-have-the-design-changed-instead-of-the-workflow.md)), and nothing kept it out of "Areas the work may change". The developer could then change the service QA's tests check against (its version, its data, whether it starts at all), and QA's tests would check what the developer made (#285).

The maintainer decided where it goes: what only QA's tests use, in QA's folders; what the developer's tests also use, in a protected path. The gate already keeps both from the developer: QA's folders and `.github/workflows/**` are among its protected paths for every commit that is not `qa`'s (or, for the workflow, not any role's). No new check is added.

## Options considered

1. **A column "Where its setup lives" in "Services the tests need"**, filled with a folder of QA's tests or the gate's workflow, and never a path in "Areas the work may change". The existing protection of the gate then covers it.
2. **A new kind of protected path for service setup**, written by a role before `implement`: it would cover a file that both the developer's tests and QA's tests use, but no role that runs before `implement` writes code (`design` writes documents, and `conventions` writes only the profile's linter configs), and it needs a new check.
3. **Leave it to the design's judgment**: no change, and the gap stays.

## Decision

Option 1. The design's template gets the column. What only QA's tests use lives in QA's folders, which only `qa` writes. What the developer's own tests use too lives in the gate's workflow, which only the maintainer changes; the design then also gives how a developer starts the same one. A setup is never in "Areas the work may change". When neither place fits (the developer's tests need a file in the project that the workflow cannot hold), the design asks the maintainer under "Open questions". QA's tests start a service only from a setup in QA's folders, never from one in the developer's areas.

## Reasons

- Both places are already protected by the gate, so the developer cannot change what QA's tests rely on, and no new check is needed.
- Writing it in the design makes the place visible to QA, to the developer, and to the comparison with the gate's workflow (ADR 0092).

## Consequences

- A file that the developer's tests and QA's tests both need, kept in the project, has no place yet: no role writes code before `implement`, and QA's folders are written after it. Such a case stops at "Open questions" for the maintainer. Giving it a place would need a new decision.
- After a decision to change the design instead of the workflow (ADR 0102), the tests start the service, so a setup the developer's tests need too has no protected place: that case, the main use of ADR 0102 when the developer's own tests need the service, usually ends at "Open questions".
- A setup under QA's tests must read nothing from the developer's areas (for example, mount their migrations): otherwise the developer changes it through them. The gate does not check what a setup reads; the design and QA's review of its own tests are what keep it so.
- `design`'s `SKILL.md` names the column only in its checklist ("setup's place"); the template's comment holds the rule. The comparison with the gate's workflow (ADR 0092) still decides from the service alone whether the workflow provides it.
