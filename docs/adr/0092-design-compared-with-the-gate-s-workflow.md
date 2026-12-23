# 0092. The design is compared with the gate's workflow, and the task stops in the design step until the workflow follows it

- Status: accepted; that the design never bends to fit the workflow superseded by [0102](0102-maintainer-may-have-the-design-changed-instead-of-the-workflow.md) (it does when the maintainer decides so)
- Date: 2026-12-20
- Supersedes: in [0090](0090-design-says-how-tests-get-their-services.md), the line `Provided by the workflow:`, the stop before `conventions`, and that `deliver` takes the maintainer's word for it

## Context

The maintainer writes the gate's workflow before a project's first task, guessing the stack, the folders, and the tools' versions that the design will choose. Nothing compared the two (#246). In the run of #63 the guess held for the stack, and not for a service the tests needed. [ADR 0090](0090-design-says-how-tests-get-their-services.md) added a stop for services, which trusted the maintainer's word that the workflow provides them.

No agent may change a workflow ([ADR 0042](0042-pm-merges-on-machine-checked-conditions.md)): it is the check of the agents' work. That stays.

## Options considered

1. **The workflow reads everything from the project** (the parts, the versions, the services), so that it never has to change. It is the longer-term question of #214: what the agents write would then decide what the check runs, which needs its own answer.
2. **Find the difference in CI.** The gate fails there, after the code, the tests, and the reviews.
3. **The design step compares the two, and the task stops there when they differ**, with the change to make.

## Decision

Option 3.

- `design` compares its stack, folders, versions, and services with `.github/workflows/keyturn-gate.yml` as the default branch on `origin` has it, on every run. It writes the result in "The gate's workflow" in `design.md`: the blob it read, a row for each, and, when they differ, the change, ready to apply. The design never bends to fit the workflow.
- The change may touch only the set-up of tools, their versions and paths, and services, never what makes the workflow a check.
- The task stops in `design`, waiting for the maintainer, once nothing waits for the client: an answer can still change the design, and with it the change. The maintainer looks at the change, pushes it, and vouches for it ([ADR 0093](0093-workflow-changes-during-a-task-need-a-vouch.md)).
- After the resume, `design` compares again, and `deliver` checks that the vouch is there. The maintainer's word alone does not carry the task on.
- Before `conventions`, `deliver` checks that the default branch's workflow still has the blob the design was compared with, and has `design` compare again when it does not.

## Reasons

- The design step is the first moment at which the stack and the services are known, and nothing is built on them yet. The documents are not fixed until `implement` starts ([ADR 0031](0031-documents-fixed-once-implement-starts.md)), so comparing again needs no redo.
- The maintainer gets a change to read, not a question to work out, and still decides what the check runs.
- A blob is compared by a command, so a workflow that changed after the comparison is not missed.

## Consequences

- `templates/internal/design.md` and the worked example have the section; `design`, `deliver`, and `resume` follow it.
- The comparison itself is the architect's reading of the workflow, not a script's. What it misses, the gate in CI finds before the client is asked ([ADR 0091](0091-ci-gate-passes-before-the-acceptance.md)), and the workflow can then be changed the same way.
- The agents propose a change to their own check. The maintainer reads it before pushing it, and the stop says so.
- A workflow that changes after `conventions` is not compared with the design again, whose documents are fixed by then. The gate's run in CI is the check there too.
- A project without the gate's or the detecting workflow stops before its first task starts, since adding one during a task would bring the keyturn commit it names ([ADR 0093](0093-workflow-changes-during-a-task-need-a-vouch.md)).
- A task that was stopped for a service under ADR 0090 is compared when it resumes.
